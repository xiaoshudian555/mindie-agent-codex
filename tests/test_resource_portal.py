import concurrent.futures,importlib.util,json,sys,threading,time
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'services/resource-portal'))
from store import Store,Error

class Lease:
 def __init__(self):self.value='';self.calls=0
 def holder(self):return self.value
 def acquire(self,rid):
  self.calls+=1
  if self.value and self.value!=rid:raise RuntimeError('busy')
  self.value=rid
 def release(self,rid):
  if self.value!=rid:raise RuntimeError('wrong owner')
  self.value=''

@pytest.fixture
def setup(tmp_path):
 s=Store(tmp_path/'portal.sqlite3');s.init_admin('admin','long-passphrase-123','管理员','开发','IM: admin')
 _,token=s.login({'username':'admin','password':'long-passphrase-123'});admin=s.authenticate(token)
 invite=s.invite(admin,{'name':'负责人 A','team':'测试','contact':'IM: person-a'})
 s.register({'username':'person-a','password':'long-passphrase-456','invite':invite['invite'],'name':'冒充他人','contact':'ignored'})
 _,token=s.login({'username':'person-a','password':'long-passphrase-456'});member=s.authenticate(token)
 return s,admin,member,Lease()

def submit(s,actor,key):return s.submit(actor,{'purpose':'验证','minutes':30},key)

def test_owner_is_bound_to_invite_not_supplied_fields(setup):
 s,admin,member,lease=setup
 assert member['name']=='负责人 A' and member['contact']=='IM: person-a'
 with pytest.raises(Error):s.invite(admin,{'name':'missing-contact'})
 with pytest.raises(Error):s.submit({**member,'contact':''},{'purpose':'test','minutes':30},'a')

def test_invite_single_use(setup):
 s,admin,member,lease=setup;invite=s.invite(admin,{'name':'B','contact':'IM: b'})
 s.register({'username':'person-b','password':'long-passphrase-789','invite':invite['invite']})
 with pytest.raises(Error):s.register({'username':'person-c','password':'long-passphrase-789','invite':invite['invite']})

def test_agent_cannot_act_as_admin_and_inherits_owner(setup):
 s,admin,member,lease=setup;raw=s.api_token(admin,{'label':'test-agent'})['token'];agent=s.authenticate(raw)
 assert agent['id']==admin['id'] and agent['kind']=='agent'
 with pytest.raises(Error):s.admin(agent)
 with pytest.raises(Error):submit(s,agent,'missing-session')
 r=s.submit(agent,{'purpose':'agent check','minutes':30,'session_id':'chat-123','owner':'someone-else'},'agent-key')
 assert r['user_id']==admin['id'] and r['executor']=='Agent · test-agent'
 token_id=s.list_tokens(admin)[0]['id'];s.revoke_token(admin,token_id)
 with pytest.raises(Error):s.authenticate(raw)

def test_idempotency_and_payload_conflict(setup):
 s,a,b,l=setup;r=submit(s,b,'key');assert submit(s,b,'key')['id']==r['id']
 with pytest.raises(Error):s.submit(b,{'purpose':'different','minutes':30},'key')
 assert len(s.requests())==1

def test_fifo_and_owner_permissions(setup):
 s,a,b,l=setup;r1=submit(s,a,'one');r2=submit(s,b,'two')
 with pytest.raises(Error):s.claim(b,r2['id'],l,{'handoff_confirmed':True})
 with pytest.raises(Error):s.cancel(b,r1['id'])
 s.cancel(a,r1['id']);s.claim(b,r2['id'],l,{'handoff_confirmed':True});assert l.value==r2['id']

def test_concurrent_claim_one_winner(setup):
 s,a,b,l=setup;r=submit(s,a,'one');barrier=threading.Barrier(2)
 def claim():
  barrier.wait()
  try:s.claim(a,r['id'],l,{'handoff_confirmed':True});return 'ok'
  except Error:return 'blocked'
 with concurrent.futures.ThreadPoolExecutor(2) as pool:out=list(pool.map(lambda _:claim(),range(2)))
 assert 'ok' in out and l.calls==1
 assert s.requests()[0]['state']=='active'

def test_unknown_claim_not_replayed(setup):
 s,a,b,l=setup;r=submit(s,a,'one')
 class Unknown(Lease):
  def acquire(self,rid):self.calls+=1;raise TimeoutError('unknown')
 lease=Unknown()
 with pytest.raises(Error):s.claim(a,r['id'],lease,{'handoff_confirmed':True})
 assert s.requests()[0]['state']=='uncertain'
 with pytest.raises(Error):s.claim(a,r['id'],lease,{'handoff_confirmed':True})
 assert lease.calls==1
 s.reconcile(a,lease);assert s.requests()[0]['state']=='queued'

def test_release_requires_owner_request_and_admin_confirmation(setup):
 s,a,b,l=setup;r=submit(s,b,'one');s.claim(b,r['id'],l,{'handoff_confirmed':True})
 with pytest.raises(Error):s.confirm(a,r['id'],l,{'note':'skip','handoff_confirmed':True})
 s.end(b,r['id'],{'note':'测试完成，负载已自行停止'})
 with pytest.raises(Error):s.confirm(b,r['id'],l,{'note':'self','handoff_confirmed':True})
 assert l.value==r['id']
 s.confirm(a,r['id'],l,{'note':'已核实','handoff_confirmed':True});assert not l.value
 assert s.requests()[0]['state']=='finished'

def test_external_holder_not_overwritten(setup):
 s,a,b,l=setup;r=submit(s,a,'one');l.value='external-owner'
 with pytest.raises(Error):s.claim(a,r['id'],l,{'handoff_confirmed':True})
 s.reconcile(a,l);assert s.requests()[0]['state']=='uncertain' and l.value=='external-owner'

def test_restart_and_password_revocation(setup):
 s,a,b,l=setup;r=submit(s,a,'one');s.claim(a,r['id'],l,{'handoff_confirmed':True})
 reopened=Store(s.path);assert reopened.requests()[0]['state']=='active'
 raw=s.api_token(a,{'label':'agent'})['token']
 s.change_password(a,{'current_password':'long-passphrase-123','new_password':'a-new-long-passphrase'})
 with pytest.raises(Error):s.authenticate(raw)


def test_http_state_keeps_observation_object_and_csrf(setup):
 import http.cookiejar,urllib.request,urllib.error
 from server import App,Server,Handler
 s,admin,member,lease=setup
 app=App({'database':s.path,'public_url':'http://127.0.0.1','cluster_name':'test-smoke'})
 app.store=s
 class Observation:
  def snapshot(self):return {'status':'ok','nodes':[{'name':'real-shape'}],'pods':[]}
 app.cluster=Observation()
 server=Server(('127.0.0.1',0),Handler);server.app=app
 origin='http://127.0.0.1:'+str(server.server_port);app.config['public_url']=origin
 thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
 jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar))
 def call(path,data=None,source=None):
  headers={'Content-Type':'application/json'}
  if source:headers['Origin']=source
  request=urllib.request.Request(origin+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
  return client.open(request,timeout=5)
 try:
  with pytest.raises(urllib.error.HTTPError) as err:call('/api/state')
  assert err.value.code==401
  with call('/api/login',{'username':'admin','password':'long-passphrase-123'},origin) as response:assert response.status==200
  with call('/api/state') as response:result=json.load(response)
  assert result['cluster_name']=='test-smoke'
  assert isinstance(result['cluster'],dict) and result['cluster']['nodes'][0]['name']=='real-shape'
  with pytest.raises(urllib.error.HTTPError) as err:call('/api/requests',{'purpose':'csrf','minutes':5},'https://other.invalid')
  assert err.value.code==403
 finally:server.shutdown();server.server_close();thread.join(timeout=5)
