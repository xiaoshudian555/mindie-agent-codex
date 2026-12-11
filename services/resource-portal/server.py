"""Small HTTPS portal: invitation-bound owners, browser/API authentication, one booking queue."""
import argparse,collections,http.cookies,json,logging,os,secrets,ssl,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from cluster import Cluster
from store import Store,Error

ROOT=Path(__file__).resolve().parent
class App:
 def __init__(self,config):
  self.config=config;self.store=Store(config['database']);self.cluster=Cluster(config);self.attempts=collections.defaultdict(list);self.attempt_lock=threading.Lock()
 def throttle(self,ip):
  with self.attempt_lock:
   now=time.time();attempts=[t for t in self.attempts[ip] if t>now-60]
   if len(attempts)>=10:raise Error(429,'尝试次数过多，请稍后再试')
   self.attempts[ip]=attempts+[now]
 def public_config(self):return {'title':self.config.get('title','冒烟环境资源排队'),'cluster_name':self.config.get('cluster_name','冒烟集群'),'mode':'environment-booking','description':'协作使用登记，不改变 Kubernetes 调度或停止现有负载','admin_username':self.config.get('admin_username','')}

class Handler(BaseHTTPRequestHandler):
 server_version='MindIE-Resource-Portal'
 def log_message(self,fmt,*args):logging.info('%s %s',self.client_address[0],fmt%args)
 def respond(self,status,data,cookie=None):
  raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.headers_common();self.send_header('Content-Length',str(len(raw)))
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers();self.wfile.write(raw)
 def headers_common(self):
  self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");self.send_header('Referrer-Policy','no-referrer')
 def read_json(self):
  try:length=int(self.headers.get('Content-Length','0'))
  except ValueError:raise Error(400,'请求长度无效')
  if length<0 or length>32768:raise Error(413,'请求过大')
  if 'application/json' not in self.headers.get('Content-Type',''):raise Error(415,'请使用 JSON 请求')
  try:data=json.loads(self.rfile.read(length))
  except (ValueError,UnicodeError):raise Error(400,'JSON 无效')
  if not isinstance(data,dict):raise Error(400,'JSON 必须为对象')
  return data
 def authentication(self):
  header=self.headers.get('Authorization','');token=''
  if header.startswith('Bearer '):token=header[7:].strip()
  else:
   cookies=http.cookies.SimpleCookie();cookies.load(self.headers.get('Cookie',''));token=cookies['portal_session'].value if 'portal_session' in cookies else ''
  if not token:raise Error(401,'请先登录')
  return self.server.app.store.authenticate(token),token
 def origin(self):
  origin=self.headers.get('Origin')
  expected=self.server.app.config['public_url'].rstrip('/')
  if origin and origin!=expected:raise Error(403,'请求来源不匹配')
  # Cookie-authenticated writes require same-origin evidence; CLI uses Bearer.
  if self.headers.get('Cookie') and not self.headers.get('Authorization','').startswith('Bearer ') and origin!=expected:raise Error(403,'缺少同源确认')
 def do_GET(self):self.dispatch('GET')
 def do_POST(self):self.dispatch('POST')
 def dispatch(self,method):
  app=self.server.app;path=urlsplit(self.path).path
  try:
   if method=='GET' and path in ['/','/app.js','/style.css']:
    filename={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path];raw=(ROOT/'static'/filename).read_bytes();self.send_response(200);self.headers_common();self.send_header('Content-Type',{'html':'text/html','js':'application/javascript','css':'text/css'}[filename.rsplit('.',1)[1]]+'; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
   if method=='GET' and path=='/api/health':self.respond(200,{'status':'ok',**app.public_config()});return
   if method=='POST':self.origin();data=self.read_json()
   else:data={}
   if method=='POST' and path in ['/api/login','/api/register']:
    app.throttle(self.client_address[0])
    if path=='/api/register':app.store.register(data);self.respond(201,{'ok':True});return
    user,token=app.store.login(data);cookie='portal_session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'+('; Secure' if app.config.get('tls_cert') else '')
    self.respond(200,{'user':user},cookie);return
   if method=='POST' and path in ['/api/device/start','/api/device/poll','/api/agent/refresh']:
    if path!='/api/device/poll':app.throttle(self.client_address[0]+path)
    if path=='/api/device/start':
     result=app.store.device_start(data);result['verification_uri']=app.config['public_url'].rstrip('/')+'/#connect='+result['user_code']
    elif path=='/api/device/poll':result=app.store.device_poll(data)
    else:result=app.store.agent_refresh(data)
    self.respond(200,result);return
   actor,token=self.authentication();result={'ok':True};status=200
   if method=='GET' and path=='/api/me':result={'user':actor,**app.public_config()}
   elif method=='GET' and path=='/api/state':result={'requests':app.store.requests(),'cluster':app.cluster.snapshot(),**app.public_config()}
   elif method=='GET' and path=='/api/whitelist':result={'entries':app.store.whitelist_list(actor)}
   elif method=='GET' and path=='/api/device':result=app.store.device_preview(actor,parse_qs(urlsplit(self.path).query).get('code',[''])[0])
   elif method=='POST' and path=='/api/whitelist':result=app.store.whitelist_set(actor,data)
   elif method=='POST' and path=='/api/device/approve':app.store.device_approve(actor,data)
   elif method=='GET' and path=='/api/tokens':result={'tokens':app.store.list_tokens(actor)}
   elif method=='GET' and path=='/api/audit':app.store.admin(actor);result={'events':app.store.audit()}
   elif method=='POST' and path=='/api/logout':app.store.logout(token)
   elif method=='POST' and path=='/api/password':app.store.change_password(actor,data)
   elif method=='POST' and path=='/api/invites':result=app.store.invite(actor,data);status=201
   elif method=='POST' and path=='/api/tokens':result=app.store.api_token(actor,data);status=201
   elif method=='POST' and path.startswith('/api/tokens/') and path.endswith('/revoke'):app.store.revoke_token(actor,path.split('/')[3])
   elif method=='POST' and path=='/api/requests':result=app.store.submit(actor,data,self.headers.get('Idempotency-Key',''));status=201
   elif method=='POST' and path=='/api/reconcile':app.store.reconcile(actor,app.cluster)
   elif method=='POST' and path.startswith('/api/requests/'):
    parts=path.split('/')
    if len(parts)!=5:raise Error(404,'接口不存在')
    rid,action=parts[3:]
    if action=='cancel':app.store.cancel(actor,rid)
    elif action=='claim':app.store.claim(actor,rid,app.cluster,data)
    elif action=='end':app.store.end(actor,rid,data)
    elif action=='confirm':app.store.confirm(actor,rid,app.cluster,data)
    else:raise Error(404,'操作不存在')
   else:raise Error(404,'接口不存在')
   self.respond(status,result)
  except Error as error:self.respond(error.status,{'error':error.message})
  except Exception:
   logging.exception('request failed: %s %s',method,path);self.respond(503,{'error':'操作未完成；若涉及领取或交接，请查看当前状态，勿重复提交'})

class Server(ThreadingHTTPServer):daemon_threads=True

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);args=parser.parse_args();config=json.loads(Path(args.config).read_text())
 if not config.get('tls_cert') and config['host'] not in ['127.0.0.1','::1']:raise SystemExit('Non-loopback serving requires TLS')
 app=App(config);server=Server((config['host'],config['port']),Handler);server.app=app
 if config.get('tls_cert'):
  context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(config['tls_cert'],config['tls_key']);server.socket=context.wrap_socket(server.socket,server_side=True)
 threading.Thread(target=app.cluster.watch,daemon=True).start();logging.basicConfig(level=logging.INFO)
 try:server.serve_forever()
 finally:app.cluster.stop.set();server.server_close()

if __name__=='__main__':main()
