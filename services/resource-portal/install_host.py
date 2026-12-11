"""Install this portal on an explicitly selected Kubernetes master; owns only its files/RBAC/Lease/unit.
Run as root from its task-owned source directory. No package installs or workload mutations.
"""
import argparse,base64,hashlib,json,os,pwd,secrets,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATA=Path('/var/lib/mindie-resource-portal');ETC=Path('/etc/mindie-resource-portal')
UNIT=Path('/etc/systemd/system/mindie-resource-portal.service');LOGIN=Path('/root/.mindie-resource-portal-initial-login.json')
NAME='mindie-resource-portal';USER='mindie-portal'

def run(command,document=None):
 p=subprocess.run(command,input=json.dumps(document) if document is not None else None,capture_output=True,text=True,timeout=45)
 if p.returncode: raise RuntimeError('Command failed: '+command[0]+' '+(' '.join(command[1:3]))+'; '+p.stderr[:350])
 return p.stdout

def main():
 p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--port',type=int,default=18443);p.add_argument('--context',required=True);p.add_argument('--admin',required=True);p.add_argument('--contact',required=True);a=p.parse_args()
 if os.geteuid()!=0:raise SystemExit('root required for this scoped host installation')
 marker=json.loads((ROOT/'deployment-marker.json').read_text());installation=marker['installation']
 labels={'app.kubernetes.io/managed-by':NAME,'portal-installation':installation}
 for directory in (DATA,ETC):
  if directory.exists():
   old=directory/'deployment-marker.json'
   if not old.exists() or json.loads(old.read_text())!=marker:raise RuntimeError('Unowned path exists: '+str(directory))
  else:directory.mkdir(mode=0o750)
  (directory/'deployment-marker.json').write_text(json.dumps(marker))
 if UNIT.exists() and 'X-Mindie-Portal-Installation='+installation not in UNIT.read_text():raise RuntimeError('Existing service unit is not ours')
 try:
  account=pwd.getpwnam(USER)
  if account.pw_dir!=str(DATA):raise RuntimeError('Existing Linux user has another home')
 except KeyError:
  run(['useradd','--system','--user-group','--home-dir',str(DATA),'--shell','/usr/sbin/nologin',USER]);account=pwd.getpwnam(USER)
 kubectl=['/usr/bin/kubectl','--context',a.context,'--request-timeout=15s']
 def get(kind,name,namespace=None):
  cmd=kubectl+['get',kind,name]+(['-n',namespace] if namespace else [])+['-o','json']
  result=subprocess.run(cmd,capture_output=True,text=True,timeout=25)
  if result.returncode:
   if 'NotFound' in result.stderr:return None
   raise RuntimeError('Cannot inspect Kubernetes resource '+kind)
  return json.loads(result.stdout)
 def apply(doc):
  meta=doc['metadata'];kind=doc['kind'];old=get(kind,meta['name'],meta.get('namespace'))
  if old and any(old['metadata'].get('labels',{}).get(k)!=v for k,v in labels.items()):raise RuntimeError('Kubernetes name already owned: '+kind+'/'+meta['name'])
  meta['labels']=labels
  run(kubectl+['apply','-f','-'],doc)
 apply({'apiVersion':'v1','kind':'Namespace','metadata':{'name':NAME}})
 apply({'apiVersion':'v1','kind':'ServiceAccount','metadata':{'name':NAME,'namespace':NAME}})
 apply({'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRole','metadata':{'name':NAME+'-observer'},'rules':[{'apiGroups':[''],'resources':['nodes','pods'],'verbs':['get','list']}]})
 apply({'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRoleBinding','metadata':{'name':NAME+'-observer'},'subjects':[{'kind':'ServiceAccount','name':NAME,'namespace':NAME}],'roleRef':{'apiGroup':'rbac.authorization.k8s.io','kind':'ClusterRole','name':NAME+'-observer'}})
 apply({'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':'environment-lease','namespace':NAME},'rules':[{'apiGroups':['coordination.k8s.io'],'resources':['leases'],'resourceNames':['smoke-environment'],'verbs':['get','update','patch']}]})
 apply({'apiVersion':'rbac.authorization.k8s.io/v1','kind':'RoleBinding','metadata':{'name':'environment-lease','namespace':NAME},'subjects':[{'kind':'ServiceAccount','name':NAME,'namespace':NAME}],'roleRef':{'apiGroup':'rbac.authorization.k8s.io','kind':'Role','name':'environment-lease'}})
 if not get('lease','smoke-environment',NAME):
  doc={'apiVersion':'coordination.k8s.io/v1','kind':'Lease','metadata':{'name':'smoke-environment','namespace':NAME,'labels':labels},'spec':{'holderIdentity':''}}
  run(kubectl+['create','-f','-'],doc)
 else:
  lease=get('lease','smoke-environment',NAME)
  if lease['metadata'].get('labels',{}).get('portal-installation')!=installation:raise RuntimeError('Lease not owned by this install')
 current=json.loads(run(kubectl+['config','view','--raw','--minify','-o','json']))
 cluster=current['clusters'][0]['cluster'];ca=cluster.get('certificate-authority-data')
 if not ca:ca=base64.b64encode(Path(cluster['certificate-authority']).read_bytes()).decode()
 token=run(kubectl+['create','token',NAME,'-n',NAME,'--duration=720h']).strip()
 payload=json.loads(base64.urlsafe_b64decode(token.split('.')[1]+'==='));expiration=payload.get('exp')
 kube={'apiVersion':'v1','kind':'Config','clusters':[{'name':'smoke','cluster':{'server':cluster['server'],'certificate-authority-data':ca}}],'users':[{'name':'portal','user':{'token':token}}],'contexts':[{'name':'portal','context':{'cluster':'smoke','user':'portal','namespace':NAME}}],'current-context':'portal'}
 kube_path=ETC/'kubeconfig.json';kube_path.write_text(json.dumps(kube));os.chmod(kube_path,0o640)
 cert=ETC/'portal.crt';key=ETC/'portal.key'
 if not cert.exists():run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','365','-keyout',str(key),'-out',str(cert),'-subj','/CN='+a.host,'-addext','subjectAltName=IP:'+a.host])
 os.chmod(key,0o640)
 config={'host':a.host,'port':a.port,'public_url':f'https://{a.host}:{a.port}','title':'Motor 冒烟环境资源台','cluster_name':'冒烟 Kubernetes 集群','admin_username':a.admin,'database':str(DATA/'portal.sqlite3'),'kubeconfig':str(kube_path),'context':'portal','namespace':NAME,'lease':'smoke-environment','tls_cert':str(cert),'tls_key':str(key),'kubernetes_token_expires_at':expiration}
 (ETC/'config.json').write_text(json.dumps(config,ensure_ascii=False,indent=2));os.chmod(ETC/'config.json',0o640)
 sys.path.insert(0,str(ROOT));from store import Store
 store=Store(config['database'])
 with store.tx() as db:exists=db.execute('SELECT 1 FROM users').fetchone()
 if not exists:
  if LOGIN.exists():raise RuntimeError('Initial credential path already exists; refusing overwrite')
  password=secrets.token_urlsafe(22);store.init_admin(a.admin,password,a.admin,'',a.contact)
  fd=os.open(LOGIN,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:json.dump({'url':config['public_url'],'username':a.admin,'password':password,'note':'首次登录后请修改密码；不要分享本文件'},f,ensure_ascii=False,indent=2)
 for directory in (DATA,ETC):
  os.chown(directory,account.pw_uid,account.pw_gid)
  for path in directory.iterdir():os.chown(path,account.pw_uid,account.pw_gid)
 for path in ROOT.rglob('*'):
  if path.is_file():os.chmod(path,0o644)
  else:os.chmod(path,0o755)
 unit='''[Unit]
Description=MindIE smoke environment resource portal
After=network-online.target
Wants=network-online.target
# X-Mindie-Portal-Installation=INSTALLATION
[Service]
Type=simple
User=mindie-portal
Group=mindie-portal
WorkingDirectory=SOURCE
ExecStart=/usr/bin/python3 -B SOURCE/server.py --config /etc/mindie-resource-portal/config.json
Environment=HOME=/var/lib/mindie-resource-portal
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/mindie-resource-portal
UMask=0077
[Install]
WantedBy=multi-user.target
'''.replace('INSTALLATION',installation).replace('SOURCE',str(ROOT))
 UNIT.write_text(unit);run(['systemctl','daemon-reload']);run(['systemctl','enable','--now',NAME]);run(['systemctl','restart',NAME])
 print(json.dumps({'url':config['public_url'],'unit':NAME+'.service','initial_login_file':str(LOGIN),'certificate_file':str(cert),'certificate_sha256':hashlib.sha256(cert.read_bytes()).hexdigest(),'kubernetes_token_expires_at':expiration,'namespace':NAME,'installation':installation}))

if __name__=='__main__':main()
