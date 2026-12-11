import importlib.util,json,sys,time,threading,concurrent.futures
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'services/resource-portal'))
from store import Store,Error,digest

@pytest.fixture
def access(tmp_path):
 s=Store(tmp_path/'portal.db');s.init_admin('admin','long-passphrase-123','Admin','','IM: admin');_,t=s.login({'username':'admin','password':'long-passphrase-123'});a=s.authenticate(t)
 invite=s.invite(a,{'name':'Person','contact':'IM: person'});s.register({'username':'person','password':'long-passphrase-456','invite':invite['invite']});_,t=s.login({'username':'person','password':'long-passphrase-456'});return s,a,s.authenticate(t)

def connect(s,who):
 flow=s.device_start({'label':'my laptop','session_id':'actual-chat'});s.device_approve(who,{'user_code':flow['user_code'],'allow':True});return flow,s.device_poll({'device_code':flow['device_code']})

def test_migration_once_and_reopen_does_not_revive_disabled(access):
 s,a,u=access;s.whitelist_set(a,{'username':'person','mode':'disabled'});s=Store(s.path)
 with s.tx() as db:
  with pytest.raises(Error):s.whitelist_check(db,'person')
 assert any(w['username']=='admin' and w['expires'] is None for w in s.whitelist_list(a))

def test_white_invite_bound_to_account_and_temporary_deadline(access):
 s,a,u=access;deadline=time.time()+300
 inv=s.whitelist_set(a,{'username':'new-owner','name':'New','contact':'IM: new','mode':'temporary','expires':deadline})
 with pytest.raises(Error):s.register({'username':'imposter','password':'long-passphrase-789','invite':inv['invite']})
 s.register({'username':'new-owner','password':'long-passphrase-789','invite':inv['invite']});_,t=s.login({'username':'new-owner','password':'long-passphrase-789'});new=s.authenticate(t)
 _,pair=connect(s,new);assert pair['expires_at']==deadline and pair['refresh_expires_at']==deadline
 with s.tx() as db:db.execute('UPDATE whitelist SET expires=? WHERE username=?',(time.time()-1,'new-owner'))
 with pytest.raises(Error):s.authenticate(pair['access_token'])
 with pytest.raises(Error):s.agent_refresh({'refresh_token':pair['refresh_token']})

def test_only_browser_owner_can_approve_and_no_owner_spoof(access):
 s,a,u=access;raw=s.api_token(a,{'label':'not-web'})['token'];agent=s.authenticate(raw)
 flow=s.device_start({'label':'device','session_id':'chat'})
 with pytest.raises(Error):s.device_approve(agent,{'user_code':flow['user_code'],'allow':True})
 s.device_approve(u,{'user_code':flow['user_code'],'allow':True,'owner':'admin'});pair=s.device_poll({'device_code':flow['device_code']})
 assert s.authenticate(pair['access_token'])['id']==u['id']
 with pytest.raises(Error):s.admin(s.authenticate(pair['access_token']))
 with pytest.raises(Error):s.device_approve(u,{'user_code':flow['user_code'],'allow':True})
 with s.tx() as db:db.execute('UPDATE device_flows SET last_poll=0')
 with pytest.raises(Error):s.device_poll({'device_code':flow['device_code']})

def test_pending_denied_expired_and_invalid_flow(access):
 s,a,u=access;f=s.device_start({'label':'device','session_id':'chat'})
 assert s.device_poll({'device_code':f['device_code']})['status']=='pending'
 with pytest.raises(Error):s.device_poll({'device_code':f['device_code']})
 s.device_approve(u,{'user_code':f['user_code'],'allow':False})
 with s.tx() as db:db.execute('UPDATE device_flows SET last_poll=0')
 with pytest.raises(Error):s.device_poll({'device_code':f['device_code']})
 with pytest.raises(Error):s.device_poll({'device_code':'fabricated'})
 with s.tx() as db:db.execute('UPDATE device_flows SET expires=0')
 with pytest.raises(Error):s.device_preview(u,f['user_code'])

def test_rotation_revocation_no_revival_and_password_change(access):
 s,a,u=access;_,p=connect(s,u);old=p['access_token'];oldrefresh=p['refresh_token'];p=s.agent_refresh({'refresh_token':oldrefresh})
 assert s.authenticate(p['access_token'])['id']==u['id']
 with pytest.raises(Error):s.authenticate(old)
 with pytest.raises(Error):s.agent_refresh({'refresh_token':oldrefresh})
 entry=s.list_tokens(u)[0];assert entry['automatic'];s.revoke_token(u,entry['id'])
 with pytest.raises(Error):s.authenticate(p['access_token'])
 with pytest.raises(Error):s.agent_refresh({'refresh_token':p['refresh_token']})
 _,p=connect(s,u);s.whitelist_set(a,{'username':'person','mode':'disabled'});s.whitelist_set(a,{'username':'person','mode':'permanent'})
 with pytest.raises(Error):s.authenticate(p['access_token'])
 with pytest.raises(Error):s.agent_refresh({'refresh_token':p['refresh_token']})
 _,p=connect(s,u);s.change_password(u,{'current_password':'long-passphrase-456','new_password':'long-new-passphrase-123'})
 with pytest.raises(Error):s.agent_refresh({'refresh_token':p['refresh_token']})

def test_white_block_submit_claim_but_allow_safe_cancel(access):
 s,a,u=access;r=s.submit(u,{'purpose':'test','minutes':10},'stable');s.whitelist_set(a,{'username':'person','mode':'disabled'})
 with pytest.raises(Error):s.submit(u,{'purpose':'test','minutes':10},'other')
 with pytest.raises(Error):s.claim(u,r['id'],None,{'handoff_confirmed':True})
 s.cancel(u,r['id']);assert s.requests()[0]['state']=='cancelled'
 with pytest.raises(Error):s.whitelist_set(u,{'username':'person','mode':'permanent'})
 with pytest.raises(Error):s.whitelist_set(a,{'username':'admin','mode':'disabled'})

def test_concurrent_refresh_single_winner(access):
 s,a,u=access;_,p=connect(s,u)
 def run(_):
  try:return s.agent_refresh({'refresh_token':p['refresh_token']})['access_token']
  except Error:return None
 with concurrent.futures.ThreadPoolExecutor(2) as pool:results=list(pool.map(run,range(2)))
 assert len([r for r in results if r])==1

def test_client_real_https_enrollment_storage_refresh_and_trust(access,tmp_path,monkeypatch):
 import os,ssl,subprocess,urllib.error
 from server import App,Server,Handler
 scripts=Path(__file__).resolve().parents[1]/'plugins/mindie-agent/skills/motor-resources/scripts';sys.path.insert(0,str(scripts))
 from queue_auth import Client,AccessError
 s,a,u=access;cert=tmp_path/'tls.crt';key=tmp_path/'tls.key'
 subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-keyout',str(key),'-out',str(cert),'-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1'],check=True,capture_output=True,timeout=15)
 app=App({'database':s.path,'public_url':'https://127.0.0.1','tls_cert':str(cert)})
 class Observation:
  def snapshot(self):return {'status':'ok','nodes':[],'pods':[]}
 app.cluster=Observation();server=Server(('127.0.0.1',0),Handler);server.app=app;url='https://127.0.0.1:'+str(server.server_port);app.config['public_url']=url
 ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(str(cert),str(key));server.socket=ctx.wrap_socket(server.socket,server_side=True);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
 monkeypatch.delenv('MOTOR_QUEUE_TOKEN_FILE',raising=False);monkeypatch.delenv('MOTOR_QUEUE_CA_FILE',raising=False);monkeypatch.setenv('MOTOR_QUEUE_STATE_DIR',str(tmp_path/'private'))
 try:
  with pytest.raises(urllib.error.URLError):Client(url).call('/api/health')
  monkeypatch.setenv('MOTOR_QUEUE_CA_FILE',str(cert));c=Client(url);c.response_time=time.time()-44;normalized=c.local_expiry({'expires_at':c.response_time+300});assert 297<normalized['_local_expires_at']-time.time()<301
  token,pending=c.access('laptop','real-test-session');assert not token and pending['connection_required'] and 'device_code' not in pending
  s.device_approve(u,{'user_code':pending['user_code'],'allow':True})
  with c.lock():p=c.load('pending.json');p['next_poll']=0;c.save('pending.json',p)
  token,pending=c.access('laptop','real-test-session');assert token and pending is None
  assert c.call('/api/state',token=token)['cluster']['status']=='ok'
  assert c.access('laptop','real-test-session')[0]==token
  assert (c.directory/'credentials.json').stat().st_mode&0o077==0
  with c.lock():pair=c.load('credentials.json');oldrefresh=pair['refresh_token'];pair['_local_expires_at']=0;c.save('credentials.json',pair)
  token2,_=c.access('laptop','real-test-session');assert token2!=token
  with pytest.raises(Error):s.authenticate(token)
  with pytest.raises(Error):s.agent_refresh({'refresh_token':oldrefresh})
  s.whitelist_set(a,{'username':'person','mode':'disabled'})
  with pytest.raises(AccessError) as err:c.call('/api/state',token=token2)
  assert err.value.code in (401,403)
 finally:server.shutdown();server.server_close();t.join(timeout=5)


def test_reserved_account_and_reissued_invite_cannot_use_old_authorization(access):
 s,a,u=access
 body={'username':'reserved','name':'Owner','contact':'IM: owner','mode':'permanent'}
 old=s.whitelist_set(a,body)['invite'];legacy=s.invite(a,{'name':'Other','contact':'IM: other'})['invite'];new=s.whitelist_set(a,body)['invite']
 for token in (old,legacy):
  with pytest.raises(Error):s.register({'username':'reserved','password':'long-passphrase-789','invite':token})
 s.register({'username':'reserved','password':'long-passphrase-789','invite':new})
