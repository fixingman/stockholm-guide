"""Offline synthetic rehearsal: exact candidate -> stage -> send decision -> receipt -> publication.

No network, email, subscriber addresses or real delivery claims.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import zipfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from payload_integrity import html_digest
from release_stage import seal_bundle
from owner_delivery_handoff import assess as owner_assess
from release_authorization import production_handoff
from delivery_history import project, merge
from verify_published_candidate import verify
from test_release_authorization import fixture


class ProductionHandoffTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,13,9,tzinfo=timezone.utc)
        self.issue,self.manifest,_=fixture()
        self.issue.update(issue_number="008",date_range="13–26 December 2026",
            window_start="2026-12-13",window_end="2026-12-26",
            release_mode="production",rehearsal=False,visual_test=False,
            top3=[{"title":str(n),"url":f"https://example.org/event{n}",
                   "dates": "14 Dec · 19:00", "event_start": "2026-12-14T19:00:00+01:00",
                   "final_review":{"checked_at":self.now.isoformat(),
                   "organizer_source_url":f"https://example.org/event{n}",
                   "event_status":"scheduled","booking_status":"not_required"}} for n in range(3)])
        self.html="<html>sealed synthetic candidate</html>"; self.digest=html_digest(self.html)
        self.sha="a"*40; self.artifact="b"*40
        self.manifest.update(issue_number="008",date_range=self.issue["date_range"],
                             source_commit_sha=self.sha,html_sha256=self.digest)
        self.client={"ok":True,"html_sha256":self.digest,"browser_scenarios":[
            {"width":w,"scheme":s,"ok":True} for w in (320,390,650) for s in ("light","dark")]}
        self.visual={"ok":True,"html_sha256":self.digest,"visual_scenarios":[
            {"width":w,"scheme":s,"ok":True} for w,s in ((390,"light"),(390,"dark"),(650,"light"))]}
        self.owner="owner@example.org"; self.sub="subscriber@example.org"
        self.subject="[TEST] Stockholm Guide #008"
        self.identity={"issue_number":"008","window_start":self.issue["window_start"],
            "window_end":self.issue["window_end"],"source_commit_sha":self.sha,
            "artifact_commit_sha":self.artifact,"html_sha256":self.digest}
        self.stage={"source_commit_sha":self.sha,"html_sha256":self.digest,
            "received_html_sha256":self.digest,"received":True,"inbox_label_verified":True,
            "to":[self.owner],"cc":[],"bcc":[],"message_id":"synthetic-stage","subject":self.subject}
        self.private={"owner":self.owner,"approved_bcc":[self.sub],
            "release_approval":dict(self.identity,explicit_owner_approval=True),
            "staging_receipt":self.stage,
            "duplicate_check":{"checked_at":self.now.isoformat(),"issue_number":"008",
                "owner":self.owner,"mailboxes_checked":2,"matching_production_sent_count":0},
            "recipient_config":{"to":[self.owner],"cc":[],"bcc":[self.sub],
                "suppressed":[],"consented":[self.owner,self.sub],"unsubscribe_mailbox":self.owner,
                "from_address":self.owner}}

    def check(self, **kw):
        args=dict(html=self.html,client_qa=self.client,visual_qa=self.visual,
            expected_source_sha=self.sha,expected_artifact_commit_sha=self.artifact,
            private=self.private,now=self.now)
        args.update(kw)
        return production_handoff(self.manifest,self.issue,**args)

    def test_complete_offline_rehearsal_and_interrupted_delivery_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for name,obj in (("issue.json",self.issue),("delivery-manifest.json",self.manifest),
                ("client-qa.json",self.client),("visual-qa.json",self.visual)):
                (d/name).write_text(json.dumps(obj))
            (d/"outgoing.html").write_text(self.html)
            seal=seal_bundle(d,self.sha,channel="production")
            self.assertEqual(seal["html_sha256"],self.digest)
            self.manifest=json.loads((d/"delivery-manifest.json").read_text())
            stage_private={"production_staging":True,"owner":self.owner,
                "to":[self.owner],"cc":[],"bcc":[],"subject":self.subject,
                "staging_authorization":dict(self.identity,explicit_owner_approval=True,subject=self.subject),
                "duplicate_check":{"checked_at":self.now.isoformat(),"issue_number":"008",
                    "owner":self.owner,"matching_issue_sent_count":0}}
            stage=owner_assess(self.manifest,self.issue,html=self.html,client_qa=self.client,
                visual_qa=self.visual,expected_source_sha=self.sha,private=stage_private,now=self.now)
            self.assertEqual(stage["action"],"SEND_OWNER_ONCE")
            self.assertFalse(stage["subscriber_delivery_authorized"])
            self.assertEqual(self.check()["action"],"SEND_PRODUCTION_ONCE")
            # Synthetic receipt models an actual provider response. Never a real send.
            receipt=dict(self.identity,to=[self.owner],cc=[],bcc=[self.sub],
                sent_label_verified=True,sent_html_sha256=self.digest,
                message_id="synthetic-production",subject="Stockholm Guide #008")
            lost=copy.deepcopy(self.private)
            lost["duplicate_check"]["matching_production_sent_count"]=1
            self.assertEqual(self.check(private=lost)["action"],"BLOCKED")
            recovered=dict(lost,delivery_receipt=receipt,prior_production_authorized=True)
            result=self.check(private=recovered,now=self.now+timedelta(days=2))
            self.assertEqual(result["action"],"ALREADY_VERIFIED")
            self.assertFalse(result["authorized"])
            projection=project(self.issue,self.manifest,{"owner":self.owner,
                "approved_bcc":[self.sub],"production_authorized":True,"receipt":receipt})
            merged=merge(projection,{"records":[]},{"history":[],"top3":[]})
            public=json.dumps(merged)
            self.assertNotIn(self.sub,public)
            self.assertNotIn("synthetic-production",public)
            self.assertEqual(verify(self.issue,self.issue,self.manifest,merged["production_history"],
                html=self.html,client_qa=self.client,visual_qa=self.visual,
                artifact_commit_sha=self.artifact),[])

    def test_extracted_sealed_runtime_executes_without_repository_imports(self):
        # Actual subprocess using only the sealed ZIP's code. Synthetic values
        # only; no Gmail connector, real addresses, or provider calls.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            bundle=root/"bundle"
            bundle.mkdir()
            for name,obj in (("issue.json",self.issue),("delivery-manifest.json",self.manifest),
                ("client-qa.json",self.client),("visual-qa.json",self.visual)):
                (bundle/name).write_text(json.dumps(obj))
            (bundle/"outgoing.html").write_text(self.html)
            seal_bundle(bundle,self.sha,channel="production")
            runtime=root/"extracted"
            runtime.mkdir()
            with zipfile.ZipFile(bundle/"owner-handoff-runtime.zip") as z:
                z.extractall(runtime)
            payload={"manifest":json.loads((bundle/"delivery-manifest.json").read_text()),
                     "issue":self.issue,"html":self.html,"client_qa":self.client,
                     "visual_qa":self.visual,"expected_source_sha":self.sha,
                     "expected_artifact_commit_sha":self.artifact,"private":self.private,
                     "now":self.now.isoformat()}
            code="""import json,sys,copy
from datetime import datetime
from release_authorization import production_handoff
from owner_delivery_handoff import assess
from recipient_guard import audit
p=json.load(sys.stdin)
p["now"]=datetime.fromisoformat(p["now"])
private=p["private"]
good=production_handoff(**p)
duplicate=copy.deepcopy(p)
duplicate["private"]["duplicate_check"]["matching_production_sent_count"]=1
blocked=production_handoff(**duplicate)
receipt=dict(private["release_approval"],to=[private["owner"]],cc=[],bcc=private["approved_bcc"],
    sent_label_verified=True,sent_html_sha256=p["manifest"]["html_sha256"],
    message_id="synthetic-production",subject="Stockholm Guide #008")
duplicate["private"]["delivery_receipt"]=receipt
duplicate["private"]["prior_production_authorized"]=True
recovered=production_handoff(**duplicate)
print(json.dumps([good["action"],blocked["action"],recovered["action"]]))
"""
            env=dict(os.environ)
            env.pop("PYTHONPATH",None)
            result=subprocess.run([sys.executable,"-S","-c",code],cwd=runtime,env=env,
                input=json.dumps(payload),text=True,capture_output=True,check=True)
            self.assertEqual(json.loads(result.stdout),
                ["SEND_PRODUCTION_ONCE","BLOCKED","ALREADY_VERIFIED"])

    def test_wrong_recipient_stale_evidence_and_unapproved_candidate_block(self):
        for mutate in (
            lambda p: p["recipient_config"]["suppressed"].append(self.sub),
            lambda p: p["recipient_config"].update(bcc=["other@example.org"]),
            lambda p: p["staging_receipt"].update(inbox_label_verified=False),
            lambda p: p["duplicate_check"].update(mailboxes_checked=1),
            lambda p: p["release_approval"].update(html_sha256="wrong"),
            lambda p: p["duplicate_check"].update(matching_production_sent_count=1)):
            private=copy.deepcopy(self.private); mutate(private)
            self.assertEqual(self.check(private=private)["action"],"BLOCKED")
        stale=copy.deepcopy(self.private)
        stale["duplicate_check"]["checked_at"]=(self.now+timedelta(hours=25)).isoformat()
        self.assertEqual(self.check(private=stale,now=self.now+timedelta(hours=25))["action"],"BLOCKED")


if __name__=="__main__":
    unittest.main()
