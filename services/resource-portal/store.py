"""Persistent owner attribution and one FIFO for the smoke-environment booking."""
import contextlib,functools,hashlib,hmac,json,re,secrets,sqlite3,threading,time,uuid
from pathlib import Path

class Error(Exception):
 def __init__(self,status,message): self.status,self.message=status,message

def required(data,key,limit=500):
 value=data.get(key,'')
 if not isinstance(value,str) or not value.strip() or len(value)>limit: raise Error(400,'请填写有效的 '+key)
 return value.strip()

def password_hash(password,salt):
 if not isinstance(password,str) or len(password)<12 or len(password)>200: raise Error(400,'密码至少 12 位，最多 200 位')
 return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),400000).hex()

def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def serialized(method):
 @functools.wraps(method)
 def call(self,*args,**kwargs):
  with self.operations:return method(self,*args,**kwargs)
 return call

class Store:
 def migrate_access(self):
  with self.tx() as db:
   db.executescript('''
CREATE TABLE IF NOT EXISTS portal_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS whitelist(username TEXT PRIMARY KEY,name TEXT NOT NULL,team TEXT NOT NULL,contact TEXT NOT NULL,enabled INTEGER NOT NULL,expires REAL,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agent_grants(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,label TEXT NOT NULL,refresh_hash TEXT UNIQUE NOT NULL,expires REAL NOT NULL,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS device_flows(hash TEXT PRIMARY KEY,user_code TEXT UNIQUE NOT NULL,label TEXT NOT NULL,session_id TEXT NOT NULL,expires REAL NOT NULL,state TEXT NOT NULL,user_id TEXT,last_poll REAL NOT NULL,unused INTEGER NOT NULL);
''')
   db.execute('BEGIN IMMEDIATE')
   for table,column in [('credentials','grant_id'),('invites','username')]:
    if column not in [r['name'] for r in db.execute('PRAGMA table_info('+table+')')]:db.execute('ALTER TABLE '+table+' ADD COLUMN '+column+" TEXT NOT NULL DEFAULT ''")
   if not db.execute("SELECT 1 FROM portal_meta WHERE key='whitelist_migrated'").fetchone():
    db.execute('INSERT OR IGNORE INTO whitelist SELECT username,name,team,contact,1,NULL,? FROM users',(time.time(),));db.execute("INSERT INTO portal_meta VALUES('whitelist_migrated','1')")
 def __init__(self,path):
  self.operations=threading.RLock()
  self.path=str(path);Path(path).parent.mkdir(parents=True,exist_ok=True)
  with self.tx() as db: db.executescript('''
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,password TEXT NOT NULL,name TEXT NOT NULL,team TEXT NOT NULL,contact TEXT NOT NULL,role TEXT NOT NULL,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS credentials(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS invites(hash TEXT PRIMARY KEY,name TEXT NOT NULL,team TEXT NOT NULL,contact TEXT NOT NULL,expires REAL NOT NULL,used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,idem TEXT NOT NULL,purpose TEXT NOT NULL,namespace TEXT NOT NULL,minutes INTEGER NOT NULL,executor TEXT NOT NULL,session_id TEXT NOT NULL,state TEXT NOT NULL,created REAL NOT NULL,started REAL,ended REAL,note TEXT NOT NULL DEFAULT '',UNIQUE(user_id,idem));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,request_id TEXT,actor TEXT NOT NULL,action TEXT NOT NULL,at REAL NOT NULL,detail TEXT NOT NULL);
''')
  self.migrate_access()
 @contextlib.contextmanager
 def tx(self):
  db=sqlite3.connect(self.path,timeout=10,isolation_level=None);db.row_factory=sqlite3.Row
  try:
   db.execute('PRAGMA journal_mode=WAL');db.execute('BEGIN IMMEDIATE');yield db
   if db.in_transaction: db.commit()
  except BaseException:
   if db.in_transaction: db.rollback()
   raise
  finally: db.close()
 def event(self,db,user,action,request_id=None,detail=''):
  db.execute('INSERT INTO audit(request_id,actor,action,at,detail) VALUES(?,?,?,?,?)',(request_id,user,action,time.time(),detail))
 def public(self,row): return {k:row[k] for k in ['id','username','name','team','contact','role']}
 def admin(self,actor):
  if actor['role']!='admin' or actor['kind']!='web': raise Error(403,'此操作需要管理员网页登录')
 def add_user(self,db,username,password,name,team,contact,role='member'):
  if not re.fullmatch(r'[A-Za-z0-9_.-]{3,40}',username): raise Error(400,'账号请使用 3–40 位字母、数字、下划线或点')
  if not name.strip() or not contact.strip(): raise Error(400,'必须绑定负责人和可联系的 IM / 邮箱')
  salt=secrets.token_hex(16);uid=uuid.uuid4().hex
  try: db.execute('INSERT INTO users VALUES(?,?,?,?,?,?,?,?,?)',(uid,username,salt,password_hash(password,salt),name.strip(),team.strip(),contact.strip(),role,time.time()))
  except sqlite3.IntegrityError: raise Error(409,'账号已存在')
  db.execute('INSERT OR IGNORE INTO whitelist VALUES(?,?,?,?,1,NULL,?)',(username,name.strip(),team.strip(),contact.strip(),time.time()))
  return uid
 def init_admin(self,username,password,name,team,contact):
  with self.tx() as db:
   if db.execute('SELECT 1 FROM users').fetchone(): raise Error(409,'管理员已初始化')
   self.add_user(db,username,password,name,team,contact,'admin')
 def credential(self,db,uid,kind,label,seconds):
  token=secrets.token_urlsafe(36);db.execute('INSERT INTO credentials(hash,user_id,kind,label,expires) VALUES(?,?,?,?,?)',(digest(token),uid,kind,label,time.time()+seconds));return token
 def login(self,data):
  username=required(data,'username',40);password=required(data,'password',200)
  if len(password)<12:raise Error(401,'账号或密码不正确')
  with self.tx() as db:
   user=db.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
   if not user or not hmac.compare_digest(password_hash(password,user['salt']),user['password']): raise Error(401,'账号或密码不正确')
   token=self.credential(db,user['id'],'web','browser',43200)
   return self.public(user),token
 def authenticate(self,token):
  with self.tx() as db:
   row=db.execute('SELECT u.*,c.kind,c.label FROM credentials c JOIN users u ON c.user_id=u.id WHERE c.hash=? AND c.expires>?',(digest(token),time.time())).fetchone()
   if not row: raise Error(401,'请登录，或检查 Agent 凭证是否过期')
   if row['kind']=='agent':self.whitelist_check(db,row['username'])
   return {**self.public(row),'kind':row['kind'],'label':row['label']}
 def logout(self,token):
  with self.tx() as db: db.execute('DELETE FROM credentials WHERE hash=?',(digest(token),))
 def change_password(self,actor,data):
  if actor['kind']!='web': raise Error(403,'请在网页登录后修改密码')
  with self.tx() as db:
   row=db.execute('SELECT * FROM users WHERE id=?',(actor['id'],)).fetchone()
   if not hmac.compare_digest(password_hash(required(data,'current_password',200),row['salt']),row['password']): raise Error(403,'当前密码不正确')
   salt=secrets.token_hex(16);value=password_hash(required(data,'new_password',200),salt)
   db.execute('UPDATE users SET salt=?,password=? WHERE id=?',(salt,value,actor['id']))
   db.execute('DELETE FROM credentials WHERE user_id=?',(actor['id'],));db.execute('DELETE FROM agent_grants WHERE user_id=?',(actor['id'],));db.execute("UPDATE device_flows SET state='denied' WHERE user_id=? AND state='approved'",(actor['id'],));self.event(db,actor['id'],'password_changed')
 def invite(self,actor,data):
  self.admin(actor);name=required(data,'name',80);contact=required(data,'contact',150);team=str(data.get('team',''))[:80]
  token=secrets.token_urlsafe(24)
  with self.tx() as db:
   db.execute('INSERT INTO invites(hash,name,team,contact,expires,used) VALUES(?,?,?,?,?,0)',(digest(token),name,team,contact,time.time()+172800));self.event(db,actor['id'],'invite_created')
  return {'invite':token,'name':name,'contact':contact,'expires_in_hours':48}
 def register(self,data):
  with self.tx() as db:
   inv=db.execute('SELECT * FROM invites WHERE hash=? AND used=0 AND expires>?',(digest(required(data,'invite',200)),time.time())).fetchone()
   if not inv: raise Error(403,'邀请无效、已使用或已过期')
   if inv['username'] and inv['username']!=required(data,'username',40):raise Error(403,'邀请已绑定其他账号')
   if inv['username']:self.whitelist_check(db,inv['username'])
   elif db.execute('SELECT 1 FROM whitelist WHERE username=?',(required(data,'username',40),)).fetchone():raise Error(403,'账号已预留，请使用绑定该账号的邀请')
   self.add_user(db,required(data,'username',40),required(data,'password',200),inv['name'],inv['team'],inv['contact'])
   db.execute('UPDATE invites SET used=1 WHERE hash=?',(inv['hash'],))
 def api_token(self,actor,data):
  if actor['kind']!='web': raise Error(403,'请用网页登录创建 Agent 凭证')
  label=required(data,'label',80)
  with self.tx() as db:
   white=self.whitelist_check(db,actor['username']);token=self.credential(db,actor['id'],'agent',label,min(2592000,(white['expires'] or float('inf'))-time.time()));self.event(db,actor['id'],'agent_token_created',detail=label)
  return {'token':token,'label':label,'expires_in_days':30}
 def list_tokens(self,actor):
  if actor['kind']!='web':raise Error(403,'请网页登录')
  with self.tx() as db:
   old=[dict(x) for x in db.execute("SELECT substr(hash,1,16) id,label,expires FROM credentials WHERE user_id=? AND kind='agent' AND grant_id='' AND expires>?",(actor['id'],time.time()))]
   paired=[{'id':'g-'+x['id'],'label':x['label'],'expires':x['expires'],'automatic':True} for x in db.execute('SELECT * FROM agent_grants WHERE user_id=? AND expires>?',(actor['id'],time.time()))]
   return old+paired
 def revoke_token(self,actor,token_id):
  if actor['kind']!='web':raise Error(403,'无权操作')
  with self.tx() as db:
   if re.fullmatch('g-[a-f0-9]{32}',token_id):
    gid=token_id[2:];db.execute('DELETE FROM credentials WHERE user_id=? AND grant_id=?',(actor['id'],gid));db.execute('DELETE FROM agent_grants WHERE user_id=? AND id=?',(actor['id'],gid))
   elif re.fullmatch('[a-f0-9]{16}',token_id):db.execute("DELETE FROM credentials WHERE user_id=? AND kind='agent' AND substr(hash,1,16)=?",(actor['id'],token_id))
   else:raise Error(400,'凭证标识无效')
 def requests(self):
  with self.tx() as db:
   return [dict(row) for row in db.execute('SELECT r.*,u.username,u.name,u.team,u.contact FROM requests r JOIN users u ON r.user_id=u.id ORDER BY r.created,r.rowid')]
 def submit(self,actor,data,idem):
  if not actor['name'] or not actor['contact']: raise Error(400,'缺少负责人或联系方式，不能入队')
  purpose=required(data,'purpose',300)
  try: minutes=int(data.get('minutes',0))
  except (ValueError,TypeError): raise Error(400,'预计时长无效')
  if minutes<5 or minutes>1440: raise Error(400,'预计时长为 5–1440 分钟')
  namespace=str(data.get('namespace','')).strip()
  if len(namespace)>63:raise Error(400,'namespace 超过 63 个字符')
  if namespace and not re.fullmatch('[a-z0-9]([-a-z0-9]*[a-z0-9])?',namespace): raise Error(400,'namespace 格式无效')
  if not idem or len(idem)>100: raise Error(400,'请求缺少幂等标识')
  session=required(data,'session_id',120) if actor['kind']=='agent' else ''
  executor='Agent · '+actor['label'] if actor['kind']=='agent' else '人工 · 页面'
  with self.tx() as db:
   self.whitelist_check(db,actor['username'])
   old=db.execute('SELECT * FROM requests WHERE user_id=? AND idem=?',(actor['id'],idem)).fetchone()
   if old:
    if any(old[k]!=v for k,v in [('purpose',purpose),('minutes',minutes),('namespace',namespace),('executor',executor),('session_id',session)]): raise Error(409,'同一幂等标识不能提交不同内容')
    return dict(old)
   rid=uuid.uuid4().hex
   db.execute('INSERT INTO requests(id,user_id,idem,purpose,namespace,minutes,executor,session_id,state,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(rid,actor['id'],idem,purpose,namespace,minutes,executor,session,'queued',time.time()))
   self.event(db,actor['id'],'submitted',rid)
   return dict(db.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone())
 def row(self,db,rid,actor,admin=False):
  row=db.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone()
  if not row: raise Error(404,'申请不存在')
  if row['user_id']!=actor['id']:
   if admin: self.admin(actor)
   else: raise Error(403,'只能操作自己的申请')
  return row
 def cancel(self,actor,rid):
  with self.tx() as db:
   row=self.row(db,rid,actor)
   if row['state']=='cancelled': return
   if row['state']!='queued': raise Error(409,'已领取的申请请发起结束使用和交接')
   db.execute("UPDATE requests SET state='cancelled',ended=? WHERE id=?",(time.time(),rid));self.event(db,actor['id'],'cancelled',rid)
 @serialized
 def claim(self,actor,rid,lease,data):
  if data.get('handoff_confirmed') is not True: raise Error(400,'请先确认已完成线下交接；领取不会停止集群现有负载')
  with self.tx() as db:
   self.whitelist_check(db,actor['username'])
   row=self.row(db,rid,actor)
   if row['state']=='active': return
   if row['state']!='queued': raise Error(409,'申请不在排队状态')
   if db.execute("SELECT 1 FROM requests WHERE state IN ('claiming','active','release_pending','releasing','uncertain')").fetchone(): raise Error(409,'环境已有登记使用人或待核实任务')
   head=db.execute("SELECT id FROM requests WHERE state='queued' ORDER BY created,rowid LIMIT 1").fetchone()
   if not head or head['id']!=rid: raise Error(409,'尚未轮到此申请，请按 FIFO 等待')
   db.execute("UPDATE requests SET state='claiming' WHERE id=?",(rid,))
  try: lease.acquire(rid)
  except Exception:
   with self.tx() as db:
    db.execute("UPDATE requests SET state='uncertain' WHERE id=?",(rid,));self.event(db,actor['id'],'claim_uncertain',rid)
   raise Error(503,'集群 Lease 结果待核实，请勿重复领取；管理员可检查并对账')
  with self.tx() as db:
   db.execute("UPDATE requests SET state='active',started=? WHERE id=?",(time.time(),rid));self.event(db,actor['id'],'claimed',rid)
 def end(self,actor,rid,data):
  note=required(data,'note',400)
  with self.tx() as db:
   row=self.row(db,rid,actor)
   if row['state']=='release_pending': return
   if row['state']!='active': raise Error(409,'申请不在使用状态')
   db.execute("UPDATE requests SET state='release_pending',note=? WHERE id=?",(note,rid));self.event(db,actor['id'],'handoff_requested',rid,detail=note)
 @serialized
 def confirm(self,actor,rid,lease,data):
  self.admin(actor);note=required(data,'note',400)
  if data.get('handoff_confirmed') is not True: raise Error(400,'需要管理员明确确认交接')
  with self.tx() as db:
   row=self.row(db,rid,actor,admin=True)
   if row['state']=='finished': return
   if row['state']!='release_pending': raise Error(409,'请先由负责人发起结束使用')
   db.execute("UPDATE requests SET state='releasing' WHERE id=?",(rid,))
  try: lease.release(rid)
  except Exception:
   with self.tx() as db: self.event(db,actor['id'],'release_uncertain',rid)
   raise Error(503,'Lease 释放结果待核实，保持阻塞并等待对账')
  with self.tx() as db:
   db.execute("UPDATE requests SET state='finished',ended=? WHERE id=?",(time.time(),rid));self.event(db,actor['id'],'handoff_confirmed',rid,detail=note)
 @serialized
 def reconcile(self,actor,lease):
  self.admin(actor);holder=lease.holder()
  with self.tx() as db:
   for row in db.execute("SELECT * FROM requests WHERE state IN ('claiming','uncertain','releasing')").fetchall():
    state=None
    if row['id']==holder and row['state'] in ('claiming','uncertain'): state='active'
    elif not holder and row['state']=='releasing': state='finished'
    elif not holder and row['state'] in ('claiming','uncertain'): state='queued'
    if state:
     db.execute('UPDATE requests SET state=?,started=CASE WHEN ?=\'active\' THEN COALESCE(started,?) ELSE started END WHERE id=?',(state,state,time.time(),row['id']));self.event(db,actor['id'],'reconciled',row['id'],detail=state)
 def audit(self):
  with self.tx() as db: return [dict(x) for x in db.execute('SELECT a.*,u.username FROM audit a LEFT JOIN users u ON a.actor=u.id ORDER BY a.id DESC LIMIT 100')]

 def whitelist_check(self,db,username):
  row=db.execute('SELECT * FROM whitelist WHERE username=?',(username,)).fetchone()
  if not row or not row['enabled'] or (row['expires'] is not None and row['expires']<=time.time()):raise Error(403,'负责人不在有效白名单中，请联系管理员')
  return row
 def whitelist_list(self,actor):
  self.admin(actor)
  with self.tx() as db:return [dict(r) for r in db.execute('SELECT * FROM whitelist ORDER BY username')]
 def whitelist_set(self,actor,data):
  self.admin(actor);username=required(data,'username',40)
  if not re.fullmatch(r'[A-Za-z0-9_.-]{3,40}',username):raise Error(400,'账号格式无效')
  mode=required(data,'mode',20)
  if mode not in ('permanent','temporary','disabled'):raise Error(400,'白名单类型无效')
  expires=None
  if mode=='temporary':
   try:expires=float(data.get('expires',0))
   except (ValueError,TypeError):raise Error(400,'临时白名单到期时间无效')
   if not time.time()<expires<=time.time()+366*86400:raise Error(400,'到期时间须在未来一年内')
  with self.tx() as db:
   user=db.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
   if user and user['role']=='admin' and mode!='permanent':raise Error(400,'管理员须保留永久白名单，避免失去接入能力')
   name=user['name'] if user else required(data,'name',80);contact=user['contact'] if user else required(data,'contact',150);team=user['team'] if user else str(data.get('team',''))[:80]
   db.execute('UPDATE invites SET used=1 WHERE username=?',(username,))
   db.execute('INSERT INTO whitelist VALUES(?,?,?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET name=excluded.name,team=excluded.team,contact=excluded.contact,enabled=excluded.enabled,expires=excluded.expires,updated=excluded.updated',(username,name,team,contact,mode!='disabled',expires,time.time()))
   # All old grants remain revoked even if the owner is later re-enabled.
   if user:
    db.execute("DELETE FROM credentials WHERE user_id=? AND kind='agent'",(user['id'],));db.execute('DELETE FROM agent_grants WHERE user_id=?',(user['id'],))
   db.execute("UPDATE device_flows SET state='denied' WHERE user_id=? AND state='approved'",(user['id'],)) if user else None
   self.event(db,actor['id'],'whitelist_'+mode,detail=username)
   result={'username':username,'mode':mode,'expires':expires}
   if not user and mode!='disabled':
    token=secrets.token_urlsafe(24);db.execute('INSERT INTO invites(hash,name,team,contact,expires,used,username) VALUES(?,?,?,?,?,0,?)',(digest(token),name,team,contact,min(time.time()+172800,expires or float('inf')),username));result['invite']=token
   return result
 def device_start(self,data):
  label=required(data,'label',80);session=required(data,'session_id',120)
  secret=secrets.token_urlsafe(36);code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(10));expires=time.time()+600
  with self.tx() as db:
   db.execute('DELETE FROM device_flows WHERE expires<?',(time.time()-86400,))
   db.execute('INSERT INTO device_flows VALUES(?,?,?,?,?,?,?,?,?)',(digest(secret),code,label,session,expires,'pending',None,0,0))
  return {'device_code':secret,'user_code':code,'expires_at':expires,'interval':3}
 def device_preview(self,actor,code):
  if actor['kind']!='web':raise Error(403,'请在网页确认 Agent 接入')
  with self.tx() as db:
   row=db.execute('SELECT * FROM device_flows WHERE user_code=? AND expires>?',(code,time.time())).fetchone()
   if not row or row['state']!='pending':raise Error(404,'接入请求已过期、处理或不存在')
   self.whitelist_check(db,actor['username'])
   return {k:row[k] for k in ['user_code','label','session_id','expires']}
 def device_approve(self,actor,data):
  if actor['kind']!='web':raise Error(403,'请在网页确认 Agent 接入')
  code=required(data,'user_code',20)
  with self.tx() as db:
   self.whitelist_check(db,actor['username'])
   row=db.execute('SELECT * FROM device_flows WHERE user_code=? AND expires>?',(code,time.time())).fetchone()
   if not row or row['state']!='pending':raise Error(409,'接入请求已处理或过期')
   state='approved' if data.get('allow') is True else 'denied'
   db.execute('UPDATE device_flows SET state=?,user_id=? WHERE user_code=?',(state,actor['id'],code));self.event(db,actor['id'],'device_'+state,detail=row['label'])
 def grant_pair(self,db,user,label,gid=None):
  white=self.whitelist_check(db,user['username']);now=time.time();access_exp=min(now+3600,white['expires'] or float('inf'));refresh_exp=min(now+30*86400,white['expires'] or float('inf'));refresh=secrets.token_urlsafe(40);gid=gid or uuid.uuid4().hex
  db.execute('INSERT INTO agent_grants VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET refresh_hash=excluded.refresh_hash,expires=excluded.expires',(gid,user['id'],label,digest(refresh),refresh_exp,now))
  token=self.credential(db,user['id'],'agent',label,access_exp-now)
  db.execute('UPDATE credentials SET grant_id=? WHERE hash=?',(gid,digest(token)))
  return {'access_token':token,'refresh_token':refresh,'expires_at':access_exp,'refresh_expires_at':refresh_exp,'owner':self.public(user)}
 def device_poll(self,data):
  secret=required(data,'device_code',200)
  with self.tx() as db:
   row=db.execute('SELECT * FROM device_flows WHERE hash=?',(digest(secret),)).fetchone();now=time.time()
   if not row or row['expires']<=now:raise Error(401,'接入请求已过期，请重新接入')
   if row['last_poll']>now-2:raise Error(429,'请至少间隔 3 秒查询')
   db.execute('UPDATE device_flows SET last_poll=? WHERE hash=?',(now,row['hash']))
   if row['state']=='pending':return {'status':'pending','expires_at':row['expires']}
   if row['state']=='denied':raise Error(403,'接入已拒绝')
   if row['state']!='approved':raise Error(401,'接入凭证已领取，请重新接入')
   user=db.execute('SELECT * FROM users WHERE id=?',(row['user_id'],)).fetchone()
   if not user:raise Error(401,'负责人账号不存在')
   pair=self.grant_pair(db,user,row['label']);db.execute("UPDATE device_flows SET state='consumed' WHERE hash=?",(row['hash'],));self.event(db,user['id'],'device_connected',detail=row['label']);return {'status':'connected',**pair}
 def agent_refresh(self,data):
  secret=required(data,'refresh_token',200)
  with self.tx() as db:
   grant=db.execute('SELECT * FROM agent_grants WHERE refresh_hash=? AND expires>?',(digest(secret),time.time())).fetchone()
   if not grant:raise Error(401,'接入凭证已撤销或过期，请重新确认接入')
   user=db.execute('SELECT * FROM users WHERE id=?',(grant['user_id'],)).fetchone()
   db.execute('DELETE FROM credentials WHERE grant_id=?',(grant['id'],));pair=self.grant_pair(db,user,grant['label'],grant['id']);self.event(db,user['id'],'agent_refreshed',detail=grant['label']);return pair
