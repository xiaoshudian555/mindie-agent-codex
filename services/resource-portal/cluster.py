"""Read K8s observations and coordinate a named environment with a native Lease.
This never applies workloads or assigns physical NPUs; bookings are advisory.
"""
import copy,datetime,json,subprocess,threading,time

def stamp(): return datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00','Z')

class Cluster:
 def __init__(self,config): self.config=config;self.lock=threading.Lock();self.cache={'status':'loading','nodes':[],'pods':[],'sampled_at':None};self.stop=threading.Event()
 def run(self,*args,document=None):
  command=[self.config.get('kubectl','/usr/bin/kubectl'),'--kubeconfig',self.config['kubeconfig'],'--context',self.config['context'],'--request-timeout=8s',*args]
  result=subprocess.run(command,input=json.dumps(document) if document is not None else None,capture_output=True,text=True,timeout=12)
  if result.returncode: raise RuntimeError('Kubernetes request failed; inspect service diagnostics')
  return json.loads(result.stdout)
 def lease(self): return self.run('get','lease',self.config['lease'],'-n',self.config['namespace'],'-o','json')
 def holder(self): return self.lease().get('spec',{}).get('holderIdentity') or ''
 def acquire(self,rid):
  doc=self.lease();holder=doc.get('spec',{}).get('holderIdentity') or ''
  if holder==rid: return
  if holder: raise RuntimeError('Environment already held')
  doc.setdefault('spec',{}).update(holderIdentity=rid,acquireTime=stamp(),renewTime=stamp())
  self.run('replace','-f','-','-o','json',document=doc)
 def release(self,rid):
  doc=self.lease();holder=doc.get('spec',{}).get('holderIdentity') or ''
  if not holder:return
  if holder!=rid:raise RuntimeError('Lease belongs to another request')
  doc['spec'].update(holderIdentity='',renewTime=stamp());self.run('replace','-f','-','-o','json',document=doc)
 def refresh(self):
  try:
   nodes=self.run('get','nodes','-o','json')['items'];pods=self.run('get','pods','-A','-o','json')['items'];lease=self.lease()
   out=[];running=[]
   for n in nodes:
    keys=[k for k in n['status'].get('allocatable',{}) if 'ascend' in k.lower() or 'npu' in k.lower()]
    out.append({'name':n['metadata']['name'],'ip':next((x['address'] for x in n['status'].get('addresses',[]) if x['type']=='InternalIP'),''),'ready':any(c['type']=='Ready' and c['status']=='True' for c in n['status'].get('conditions',[])),'unschedulable':n['spec'].get('unschedulable',False),'allocatable':{k:n['status']['allocatable'][k] for k in keys},'requests':0,'requests_unknown':False})
   by_node={x['name']:x for x in out}
   for p in pods:
    if p.get('status',{}).get('phase') in ['Succeeded','Failed']:continue
    spec=p.get('spec',{});resources=[]
    for c in spec.get('containers',[]):
     resources += [(k,v) for k,v in c.get('resources',{}).get('requests',{}).items() if 'ascend' in k.lower() or 'npu' in k.lower()]
    init_npu=any(any('ascend' in k.lower() or 'npu' in k.lower() for k in c.get('resources',{}).get('requests',{})) for c in spec.get('initContainers',[]))
    if not resources and not init_npu:continue
    row={'name':p['metadata']['name'],'namespace':p['metadata']['namespace'],'node':spec.get('nodeName','未调度'),'phase':p.get('status',{}).get('phase','Unknown'),'npu_requests':None}
    if not init_npu and not spec.get('overhead'):
     try:row['npu_requests']=sum(int(v) for _,v in resources)
     except (ValueError,TypeError):pass
    running.append(row)
    if row['node'] in by_node:
     if row['npu_requests'] is None:by_node[row['node']]['requests_unknown']=True
     else:by_node[row['node']]['requests']+=row['npu_requests']
   cache={'status':'ok','sampled_at':stamp(),'nodes':out,'pods':running,'lease_holder':lease.get('spec',{}).get('holderIdentity') or '', 'observation':'Kubernetes 声明资源，非 NPU 实时进程 / HBM 观测'}
   with self.lock:self.cache=cache
  except Exception as error:
   with self.lock:self.cache={**self.cache,'status':'stale' if self.cache.get('sampled_at') else 'unavailable','error':'集群观测失败，旧数据不能作为当前空闲依据'}
 def snapshot(self):
  with self.lock:return copy.deepcopy(self.cache)
 def watch(self):
  while not self.stop.is_set():self.refresh();self.stop.wait(30)
