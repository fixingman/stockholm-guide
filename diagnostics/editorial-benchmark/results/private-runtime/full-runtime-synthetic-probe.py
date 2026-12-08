import copy, json, sys
from datetime import datetime, timezone
from payload_integrity import html_digest
from owner_delivery_handoff import assess
from release_authorization import production_handoff
from delivery_history import project, merge
from recipient_guard import audit
now=datetime(2026,12,13,9,tzinfo=timezone.utc)
sha='a'*40; artifact='b'*40; owner='owner@example.org'; sub='subscriber@example.org'; html='<html>synthetic diagnostic</html>'; digest=html_digest(html)
issue=dict(issue_number='008',date_range='13–26 December 2026',window_start='2026-12-13',window_end='2026-12-26',release_mode='production',rehearsal=False,visual_test=False,top3=[dict(title=str(n),url=f'https://example.org/event{n}',final_review=dict(checked_at=now.isoformat(),organizer_source_url=f'https://example.org/event{n}',event_status='scheduled',booking_status='not_required')) for n in range(3)])
m=dict(release_channel='production',ready_for_delivery=True,issue_number='008',date_range=issue['date_range'],source_commit_sha=sha,html_sha256=digest,editorial_quality={'ready_for_editorial_release':True},freshness={'ready_for_send':True},featured_images=[f'https://example.org/{n}.jpg' for n in range(3)],inline_fallbacks=0,image_checks=[{'ok':True}]*3)
client=dict(ok=True,html_sha256=digest,browser_scenarios=[dict(width=w,scheme=s,ok=True) for w in (320,390,650) for s in ('light','dark')]); visual=dict(ok=True,html_sha256=digest,visual_scenarios=[dict(width=w,scheme=s,ok=True) for w,s in ((390,'light'),(390,'dark'),(650,'light'))])
identity=dict(issue_number='008',window_start=issue['window_start'],window_end=issue['window_end'],source_commit_sha=sha,artifact_commit_sha=artifact,html_sha256=digest)
subject='[TEST] Stockholm Guide #008'; stage=dict(source_commit_sha=sha,html_sha256=digest,received_html_sha256=digest,received=True,inbox_label_verified=True,to=[owner],cc=[],bcc=[],message_id='synthetic-stage',subject=subject)
p=dict(owner=owner,approved_bcc=[sub],release_approval=dict(identity,explicit_owner_approval=True),staging_receipt=stage,duplicate_check=dict(checked_at=now.isoformat(),issue_number='008',owner=owner,mailboxes_checked=2,matching_production_sent_count=0),recipient_config=dict(to=[owner],cc=[],bcc=[sub],suppressed=[],consented=[owner,sub],unsubscribe_mailbox=owner,from_address=owner))
base=dict(html=html,client_qa=client,visual_qa=visual,expected_source_sha=sha,now=now)
def prod(private): return production_handoff(m,issue,private=private,expected_artifact_commit_sha=artifact,**base)
def check(r, expected):
    assert r['action']==expected, r
    return r['action']
sp=dict(production_staging=True,owner=owner,to=[owner],cc=[],bcc=[],subject=subject,staging_authorization=dict(identity,explicit_owner_approval=True,subject=subject),duplicate_check=dict(checked_at=now.isoformat(),issue_number='008',owner=owner,matching_issue_sent_count=0))
r=assess(m,issue,private=sp,**base); out={'owner':check(r,'SEND_OWNER_ONCE')}; assert r['subscriber_delivery_authorized'] is False
out['owner_wrong_bcc']=check(assess(m,issue,private=dict(sp,bcc=[sub]),**base),'BLOCKED')
out['production']=check(prod(p),'SEND_PRODUCTION_ONCE')
for key, mutate in [('duplicate',lambda x:x['duplicate_check'].update(matching_production_sent_count=1)),('suppressed',lambda x:x['recipient_config']['suppressed'].append(sub)),('wrong_bcc',lambda x:x['recipient_config'].update(bcc=['other@example.org'])),('missing_inbox',lambda x:x['staging_receipt'].update(inbox_label_verified=False)),('wrong_digest',lambda x:x['release_approval'].update(html_sha256='wrong'))]:
    q=copy.deepcopy(p); mutate(q); out[key]=check(prod(q),'BLOCKED')
receipt=dict(identity,to=[owner],cc=[],bcc=[sub],sent_label_verified=True,sent_html_sha256=digest,message_id='synthetic-production',subject='Stockholm Guide #008')
q=copy.deepcopy(p); q['duplicate_check']['matching_production_sent_count']=1; q.update(delivery_receipt=receipt,prior_production_authorized=True)
r=prod(q); out['recovery']=check(r,'ALREADY_VERIFIED'); assert not r['authorized'] and not r['send_again']
projection=project(issue,m,dict(owner=owner,approved_bcc=[sub],production_authorized=True,receipt=receipt)); merged=merge(projection,{'records':[]},{'history':[],'top3':[]}); public=json.dumps(merged); assert sub not in public and 'synthetic-production' not in public
out['redaction']='passed'; print(json.dumps({'python':sys.version,'results':out},sort_keys=True))
