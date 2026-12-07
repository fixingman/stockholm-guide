"""Scheduled handoff cannot resend a completed test or skip real private evidence."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
from payload_integrity import html_digest
from owner_delivery_handoff import assess
from test_release_authorization import fixture


class OwnerHandoffTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
        self.issue, self.manifest, self.receipt = fixture()
        self.issue.update(issue_number='006', release_mode='owner_only', rehearsal=True, visual_test=True,
                          top3=[{'title':'Explicit test fixture', 'final_review':{
                              'checked_at': self.now.isoformat(), 'organizer_source_url':'https://example.org/event',
                              'event_status':'scheduled', 'booking_status':'unknown'}}])
        self.html = '<html>Approved test fixture</html>'; digest=html_digest(self.html)
        self.manifest.update(issue_number='006', release_channel='smoke', html_sha256=digest)
        self.receipt.update(html_sha256=digest, received_html_sha256=digest, inbox_label_verified=True)
        self.client={'ok':True,'html_sha256':digest,'browser_scenarios':[
            {'width':w,'scheme':s,'ok':True} for w in (320,390,650) for s in ('light','dark')]}
        self.visual={'ok':True,'html_sha256':digest,'visual_scenarios':[
            {'width':w,'scheme':s,'ok':True} for w,s in ((390,'light'),(390,'dark'),(650,'light'))]}
        self.private={'owner':'owner@example.org','to':['owner@example.org'],'cc':[],'bcc':[],
                      'duplicate_check':{'checked_at':self.now.isoformat(),'issue_number':'006',
                                         'owner':'owner@example.org','matching_issue_sent_count':0}}

    def check(self, **kw):
        args=dict(html=self.html,client_qa=self.client,visual_qa=self.visual,
                  expected_source_sha=self.manifest['source_commit_sha'],private=self.private,now=self.now)
        args.update(kw);return assess(self.manifest,self.issue,**args)

    def test_production_candidate_staging_requires_exact_approval_and_never_subscribers(self):
        self.issue.update(release_mode='production',rehearsal=False,visual_test=False,
                          window_start='2026-11-29',window_end='2026-12-12')
        self.manifest['release_channel']='production'
        self.assertFalse(self.check()['authorized'])
        self.private.update(production_staging=True,subject='[TEST] Stockholm Guide #006')
        self.assertFalse(self.check()['authorized'])
        self.private['staging_authorization']={
            'explicit_owner_approval':True, 'issue_number':'006',
            'window_start':self.issue['window_start'], 'window_end':self.issue['window_end'],
            'source_commit_sha':self.manifest['source_commit_sha'],
            'html_sha256':self.manifest['html_sha256'], 'subject':self.private['subject']}
        result=self.check()
        self.assertEqual(result['action'],'SEND_OWNER_ONCE')
        self.assertFalse(result['subscriber_delivery_authorized'])
        self.private['bcc']=['subscriber@example.org']
        self.assertFalse(self.check()['authorized'])
        self.private['bcc']=[]
        self.private['staging_authorization']['html_sha256']='wrong'
        self.assertFalse(self.check()['authorized'])

    def test_exact_fresh_owner_test_requires_real_duplicate_search(self):
        self.assertEqual(self.check()['action'],'SEND_OWNER_ONCE')
        self.private.pop('duplicate_check');self.assertFalse(self.check()['authorized'])

    def test_completed_inbox_receipt_stops_every_retry_without_resending(self):
        self.private={'owner':'owner@example.org','receipt':self.receipt}
        r=self.check(now=self.now+timedelta(days=7))
        self.assertEqual(r['action'],'ALREADY_VERIFIED');self.assertFalse(r['authorized']);self.assertFalse(r['send_again'])

    def test_existing_sent_without_inbox_proof_never_authorizes_resend(self):
        self.private['duplicate_check']['matching_issue_sent_count']=1
        self.assertFalse(self.check()['authorized'])
        self.private['receipt']=dict(self.receipt,inbox_label_verified=False)
        self.assertEqual(self.check()['action'],'BLOCKED')

    def revision(self):
        self.issue.update(window_start='2026-11-29', window_end='2026-12-12')
        subject = '[TEST] Stockholm Guide #006 — revision 2'
        self.private['subject'] = subject
        self.private['revision_authorization'] = {
            'explicit_owner_approval': True, 'issue_number':'006',
            'window_start':self.issue['window_start'], 'window_end':self.issue['window_end'],
            'source_commit_sha':self.manifest['source_commit_sha'],
            'html_sha256':self.manifest['html_sha256'], 'revision_number':2, 'subject':subject}
        old = dict(self.receipt, issue_number='006', source_commit_sha='a'*40,
                   html_sha256='b'*64, received_html_sha256='b'*64)
        self.private['duplicate_check'].update(matching_issue_sent_count=1,
                                                prior_verified_receipts=[old])
        return old

    def test_explicit_revision_of_different_html_can_send_once(self):
        self.revision()
        self.assertEqual(self.check()['action'], 'SEND_OWNER_ONCE')
        self.private['duplicate_check']['matching_issue_sent_count'] = 2
        self.assertFalse(self.check()['authorized'])

    def test_revision_requires_exact_approval_and_distinct_verified_prior_messages(self):
        old = self.revision()
        original = copy.deepcopy(self.private)
        for key, value in [('explicit_owner_approval',False),('html_sha256','c'*64),
                           ('source_commit_sha','c'*40),('revision_number',3),
                           ('window_end','2026-12-13'),('subject','[TEST] different')]:
            p=copy.deepcopy(original);p['revision_authorization'][key]=value
            self.assertFalse(self.check(private=p)['authorized'], key)
        for key, value in [('inbox_label_verified',False),('received',False),
                           ('received_html_sha256','c'*64),('bcc',['other@example.org']),
                           ('html_sha256',self.manifest['html_sha256'])]:
            p=copy.deepcopy(original);p['duplicate_check']['prior_verified_receipts'][0][key]=value
            self.assertFalse(self.check(private=p)['authorized'], key)
        self.private['duplicate_check']['prior_verified_receipts']=[]
        self.assertFalse(self.check()['authorized'])

    def test_wrong_recipient_or_bcc_is_blocked(self):
        for field in ('to','cc','bcc'):
            p=copy.deepcopy(self.private);p[field]=['other@example.org']
            self.assertFalse(self.check(private=p)['authorized'])

    def test_wrong_source_html_or_visual_evidence_is_blocked(self):
        self.assertFalse(self.check(expected_source_sha='other')['authorized'])
        self.assertFalse(self.check(html=self.html+'changed')['authorized'])
        self.assertFalse(self.check(visual_qa=None)['authorized'])
        self.visual['visual_scenarios'][0]=self.visual['visual_scenarios'][1]
        self.assertFalse(self.check()['authorized'])

    def test_stale_event_or_duplicate_snapshot_blocks_new_send(self):
        self.assertFalse(self.check(now=self.now+timedelta(hours=25))['authorized'])
        self.private['duplicate_check']['checked_at']=(self.now-timedelta(minutes=11)).isoformat()
        self.assertFalse(self.check()['authorized'])

    def test_receipt_must_match_source_and_html(self):
        self.private['receipt']=dict(self.receipt,source_commit_sha='other')
        self.assertFalse(self.check()['authorized'])

    def test_production_or_unmarked_issue_never_uses_owner_lane(self):
        self.manifest['release_channel']='production';self.assertFalse(self.check()['authorized'])
        self.manifest['release_channel']='smoke';self.issue['release_mode']='scheduled'
        self.assertFalse(self.check()['authorized'])


if __name__ == '__main__':
    unittest.main()
