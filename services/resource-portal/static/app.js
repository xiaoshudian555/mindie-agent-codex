'use strict';
const $ = id => document.getElementById(id);
const escape = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const when = value => value ? new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).format(new Date(value*1000)) : '—';
let me=null,state=null,section='overview',register=false,actionContext=null;
const labels={queued:'排队中',claiming:'领取核验中',active:'使用中',release_pending:'待交接确认',releasing:'释放核验中',uncertain:'待核实',finished:'已结束',cancelled:'已取消'};
function tag(state){return `<span class="tag ${state==='active'?'green':['uncertain','release_pending','releasing','claiming'].includes(state)?'amber':''}">${escape(labels[state]||state)}</span>`;}
function notify(message,bad=false){$('message').textContent=message;$('message').className='notice'+(bad?' bad':'');$('message').hidden=false;}
async function api(path,data,idem){
 const options={credentials:'same-origin',headers:{}};
 if(data!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);if(idem)options.headers['Idempotency-Key']=idem;}
 let response;try{response=await fetch(path,options);}catch(e){throw new Error(data===undefined?'连接失败，请稍后刷新':'响应未确认，请先刷新查看状态，勿新建另一份申请');}
 let value;try{value=await response.json();}catch(e){throw new Error('服务响应无法解析，请查看状态');}
 if(!response.ok){const error=new Error(value.error||'操作未完成');error.status=response.status;throw error;}
 return value;
}
function loggedOut(){me=null;state=null;$('app').hidden=true;$('login').hidden=false;document.querySelectorAll('dialog[open]').forEach(d=>d.close());}
async function start(){
 const result=await api('/api/me');me=result.user;$('login').hidden=true;$('app').hidden=false;$('user-badge').textContent=`${me.name} · ${me.username}`;$('admin-panel').hidden=me.role!=='admin';$('audit-panel').hidden=me.role!=='admin';
 $('profile').innerHTML=[['负责人',me.name],['账号',me.username],['团队',me.team||'待补充'],['联系方式',me.contact]].map(([k,v])=>`<div><p>${escape(k)}</p><strong>${escape(v)}</strong></div>`).join('');await refresh();await showDevice();
}
async function refresh(){
 if(!me)return;
 try{state=await api('/api/state');render();if(section==='account'){await renderTokens();if(me.role==='admin')await renderWhitelist();}if(section==='queue'&&me.role==='admin')await renderAudit();}
 catch(e){if(e.status===401)loggedOut();else notify(e.message,true);}
}
function actions(r){
 if(r.user_id!==me.id && !(me.role==='admin'&&r.state==='release_pending'))return '';
 let buttons=[];
 if(r.user_id===me.id){
  if(r.state==='queued'){buttons.push(`<button class="secondary" data-action="claim" data-id="${r.id}">领取</button>`,`<button class="text-button" data-action="cancel" data-id="${r.id}">取消</button>`);}
  if(r.state==='active')buttons.push(`<button class="secondary" data-action="end" data-id="${r.id}">结束并交接</button>`);
 }
 if(me.role==='admin'&&r.state==='release_pending')buttons.push(`<button class="primary" data-action="confirm" data-id="${r.id}">确认交接</button>`);
 return buttons.join('');
}
function render(){
 const rows=state.requests,cluster=state.cluster,active=rows.find(r=>['claiming','active','release_pending','releasing','uncertain'].includes(r.state)),queued=rows.filter(r=>r.state==='queued');
 const nodes=cluster.nodes||[];let npu=0;nodes.forEach(n=>Object.values(n.allocatable).forEach(v=>{const value=Number(v);if(Number.isFinite(value))npu+=value;}));
 $('stats').innerHTML=[['Ready 节点',`${nodes.filter(n=>n.ready).length} / ${nodes.length}`,'节点'],['声明 NPU 总量',nodes.length?npu:'—','K8s 资源单位'],['等待申请',queued.length,'个'],['当前登记',active?active.name:'暂无','负责人']].map(([label,value,note])=>`<div class="stat"><p>${escape(label)}</p><strong>${escape(value)}</strong><small>${escape(note)}</small></div>`).join('');
 $('current').innerHTML=active?`<div class="current-row"><div>${tag(active.state)} <strong>${escape(active.name)}</strong><p>${escape(active.contact)} · ${escape(active.executor)}<br>${escape(active.purpose)}<br>开始 ${when(active.started)} · 预计 ${active.minutes} 分钟${active.started&&Date.now()/1000>active.started+active.minutes*60?' · 已超预计时长，请联系协调':''}</p></div><div class="actions">${actions(active)}</div></div>`:`<div class="empty">${cluster.lease_holder?'集群 Lease 存在未关联的持有人，请管理员核对，暂勿领取。':'暂无平台登记使用人。集群仍可能有现有负载，请查看下方观测并确认交接。'}</div>`;
 $('nodes').innerHTML=nodes.map(n=>`<div class="node"><div class="node-top"><h3>${escape(n.name)}</h3><span class="tag ${n.ready?'green':'red'}">${n.ready?'Ready':'Unknown'}</span></div><p class="ip">${escape(n.ip)}${n.unschedulable?' · 已禁止调度':''}</p><p class="resource"><strong>${escape(Object.values(n.allocatable).join(' / ')||'—')}</strong> 声明 NPU · ${n.requests_unknown?'申请量待核实':`已申请 ${n.requests}`}</p></div>`).join('')||'<div class="empty">尚无有效节点观测，不将缺失数据解释为空闲。</div>';
 $('sample-time').textContent=cluster.sampled_at?`采样 ${new Date(cluster.sampled_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})} · 后台每 30 秒更新`:'等待首次集群观测';$('observe-status').textContent=cluster.status==='ok'?'观测正常':cluster.status==='loading'?'观测中':'观测异常 / 数据可能过期';$('observe-status').className='tag '+(cluster.status==='ok'?'green':'amber');
 $('pods').innerHTML=table(['namespace','Pod','节点','阶段','NPU 申请'],(cluster.pods||[]).map(p=>[escape(p.namespace),escape(p.name),escape(p.node),escape(p.phase),p.npu_requests===null?'待核实':escape(p.npu_requests)]));
 const ordered=[...rows.filter(r=>!['finished','cancelled'].includes(r.state)),...rows.filter(r=>['finished','cancelled'].includes(r.state)).reverse()];
 $('requests').innerHTML=table(['状态','负责人 / 联系方式','用途 / namespace','执行方','提交 / 时长','操作'],ordered.map(r=>[tag(r.state),`${escape(r.name)}<small>${escape(r.contact)}</small>`,`${escape(r.purpose)}<small>${escape(r.namespace||'未指定 namespace')}</small>`,`${escape(r.executor)}<small>${escape(r.session_id)}</small>`,`${when(r.created)}<small>${r.minutes} 分钟</small>`,`<div class="actions">${actions(r)}</div>`]));
 const pending=sessionStorage.getItem('portal-draft-'+me.id);if(pending){try{const d=JSON.parse(pending);if(rows.some(r=>r.user_id===me.id&&r.idem===d.key)){sessionStorage.removeItem('portal-draft-'+me.id);}}catch(e){sessionStorage.removeItem('portal-draft-'+me.id);}}
}
function table(headers,rows){return rows.length?`<table><thead><tr>${headers.map(h=>`<th>${escape(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(c=>`<tr>${c.map(v=>`<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table>`:'<div class="empty">暂无记录</div>';}
async function renderTokens(){const result=await api('/api/tokens');$('tokens').innerHTML=result.tokens.map(t=>`<div class="current-row"><div><strong>${escape(t.label)}</strong><p>有效至 ${when(t.expires)}</p></div><button class="secondary" data-revoke="${escape(t.id)}">撤销</button></div>`).join('')||'<div class="empty">尚未创建 Agent 凭证。</div>';}
async function renderAudit(){const result=await api('/api/audit');$('audit').innerHTML=table(['时间','操作人','动作','说明'],result.events.map(e=>[when(e.at),escape(e.username||'系统'),escape(e.action),escape(e.detail)]));}
function showSecret(title,value,description){$('secret-title').textContent=title;$('secret-value').value=value;$('secret-description').textContent=description;$('secret-modal').showModal();}
function requestModal(){
 const form=$('request-form');let draft;try{draft=JSON.parse(sessionStorage.getItem('portal-draft-'+me.id)||'null');}catch(e){}
 form.reset();if(draft){form.elements.purpose.value=draft.purpose;form.elements.namespace.value=draft.namespace;form.elements.minutes.value=draft.minutes;}
 $('request-modal').showModal();
}
function openAction(type,id){
 actionContext={type,id};$('action-form').reset();const titles={claim:'确认领取环境',end:'结束使用并发起交接',confirm:'管理员确认交接',cancel:'取消排队',token:'创建 Agent 凭证'};
 $('action-title').textContent=titles[type];$('action-description').textContent=type==='claim'?'请先联系现有使用人完成交接。领取仅登记环境负责人，不改变集群调度、不停止业务。':type==='confirm'?'请结合当前集群负载与负责人的说明核实交接。确认后释放平台 Lease，下一位可以领取；不会删除 Pod。':type==='end'?'请先停止本次由你管理的负载，再说明交接情况。需要管理员核实后才结束登记。':type==='cancel'?'仅取消这份未领取的申请。':'凭证绑定你的负责人信息，Agent 不能冒充其他用户或执行管理员操作。';
 $('action-note-label').hidden=['claim','cancel'].includes(type);$('action-form').elements.note.required=!['claim','cancel'].includes(type);$('action-note-label').firstChild.textContent=type==='token'?'Agent 名称 / 用途':'说明';$('handoff-label').hidden=!['claim','confirm'].includes(type);$('action-form').elements.handoff.required=['claim','confirm'].includes(type);$('action-modal').showModal();
}
document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));$('secret-modal').addEventListener('close',()=>{$('secret-value').value='';});
document.querySelectorAll('[data-section]').forEach(b=>b.addEventListener('click',()=>{section=b.dataset.section;['overview','queue','account'].forEach(s=>$(s).hidden=s!==section);document.querySelectorAll('[data-section]').forEach(x=>x.classList.toggle('active',x===b));$('page-title').textContent=b.textContent;refresh();}));
$('auth-toggle').addEventListener('click',()=>{register=!register;$('invite-field').hidden=!register;$('auth-form').elements.invite.required=register;$('auth-title').textContent=register?'受邀注册':'登录资源台';$('auth-submit').textContent=register?'注册账号':'登录';$('auth-toggle').textContent=register?'已有账号，去登录':'我有邀请凭证，注册账号';});
$('auth-form').addEventListener('submit',async e=>{e.preventDefault();$('auth-error').textContent='';const data=Object.fromEntries(new FormData(e.target));const button=$('auth-submit');button.disabled=true;try{if(register){await api('/api/register',data);$('auth-toggle').click();$('auth-error').textContent='注册完成，请登录。';}else{await api('/api/login',data);await start();}}catch(error){$('auth-error').textContent=error.message;}finally{button.disabled=false;}});
$('request-form').addEventListener('submit',async e=>{e.preventDefault();const button=e.target.querySelector('[type=submit]');button.disabled=true;const data=Object.fromEntries(new FormData(e.target));data.minutes=Number(data.minutes);const storage='portal-draft-'+me.id;let old;try{old=JSON.parse(sessionStorage.getItem(storage)||'null');}catch(e){}
 const draft={...data,key:old?old.key:crypto.randomUUID()};sessionStorage.setItem(storage,JSON.stringify(draft));try{await api('/api/requests',data,draft.key);sessionStorage.removeItem(storage);$('request-modal').close();notify('申请已进入共享队列。');await refresh();}catch(error){notify(error.message,true);$('request-modal').close();await refresh();}finally{button.disabled=false;}});
$('action-form').addEventListener('submit',async e=>{e.preventDefault();const button=e.target.querySelector('[type=submit]');button.disabled=true;const data={note:e.target.elements.note.value,handoff_confirmed:e.target.elements.handoff.checked};try{if(actionContext.type==='token'){const result=await api('/api/tokens',{label:data.note});$('action-modal').close();showSecret('Agent 凭证（仅展示一次）',result.token,'请保存到私有文件，使用 MOTOR_QUEUE_TOKEN_FILE 引用。有效期 30 天。');}else{await api(`/api/requests/${actionContext.id}/${actionContext.type}`,data);$('action-modal').close();notify('操作已完成，当前状态已刷新。');}await refresh();}catch(error){$('action-modal').close();notify(error.message,true);await refresh();}finally{button.disabled=false;}});
$('invite-form').addEventListener('submit',async e=>{e.preventDefault();const button=e.target.querySelector('button');button.disabled=true;try{const result=await api('/api/invites',Object.fromEntries(new FormData(e.target)));showSecret('一次性成员邀请',result.invite,`已绑定负责人 ${result.name} · ${result.contact}，48 小时有效。请通过可信渠道发给本人。`);e.target.reset();}catch(error){notify(error.message,true);}finally{button.disabled=false;}});
$('password-form').addEventListener('submit',async e=>{e.preventDefault();try{await api('/api/password',Object.fromEntries(new FormData(e.target)));loggedOut();$('auth-error').textContent='密码已修改，请重新登录；旧 Agent 凭证已撤销。';}catch(error){$('password-modal').close();notify(error.message,true);}});
document.addEventListener('click',async e=>{const b=e.target.closest('[data-action],[data-revoke]');if(!b)return;if(b.dataset.action){openAction(b.dataset.action,b.dataset.id);return;}try{await api('/api/tokens/'+b.dataset.revoke+'/revoke',{});await renderTokens();notify('Agent 凭证已撤销。');}catch(error){notify(error.message,true);}});
$('new-request').onclick=requestModal;$('new-request-queue').onclick=requestModal;$('new-token').onclick=()=>openAction('token');$('change-password').onclick=()=>$('password-modal').showModal();$('refresh').onclick=refresh;$('logout').onclick=async()=>{try{await api('/api/logout',{});}finally{loggedOut();}};
$('reconcile').onclick=async()=>{try{await api('/api/reconcile',{});notify('已按集群 Lease 核对待确认状态，未修改业务负载。');await refresh();}catch(error){notify(error.message,true);}};
$('copy-secret').onclick=async()=>{try{await navigator.clipboard.writeText($('secret-value').value);$('copy-secret').textContent='已复制';setTimeout(()=>$('copy-secret').textContent='复制',1500);}catch(e){$('secret-value').select();}};
start().catch(()=>loggedOut());setInterval(refresh,10000);

function connectCode(){return new URLSearchParams(location.hash.slice(1)).get('connect')||'';}
async function showDevice(){
 const code=connectCode();$('device-panel').hidden=true;if(!code)return;
 if(!me){$('auth-error').textContent='请先登录本人账号，随后确认 Agent 接入。';return;}
 try{const d=await api('/api/device?code='+encodeURIComponent(code));$('device-details').innerHTML=`<p>确认码：<strong>${escape(d.user_code)}</strong></p><p>Agent：${escape(d.label)}<br>会话：${escape(d.session_id)}<br>负责人：${escape(me.name)} · ${escape(me.contact)}<br>有效至 ${when(d.expires)}</p>`;$('device-panel').hidden=false;}
 catch(e){notify(e.message,true);}
}
async function confirmDevice(allow){
 $('device-allow').disabled=true;$('device-deny').disabled=true;
 try{await api('/api/device/approve',{user_code:connectCode(),allow});$('device-panel').hidden=true;history.replaceState(null,'',location.pathname);notify(allow?'已确认。返回 Agent 继续即可，它会自动完成凭证配置。':'已拒绝此次接入。');}
 catch(e){notify(e.message,true);}finally{$('device-allow').disabled=false;$('device-deny').disabled=false;}
}
async function renderWhitelist(){
 const r=await api('/api/whitelist');$('whitelist').innerHTML=table(['账号','负责人 / 联系方式','授权','到期时间'],r.entries.map(w=>[escape(w.username),`${escape(w.name)}<small>${escape(w.contact)}</small>`,!w.enabled?'已禁用':w.expires&&w.expires<=Date.now()/1000?'已到期':w.expires?'临时':'永久',w.expires?when(w.expires):'长期有效']));
}
$('whitelist-form').addEventListener('submit',async e=>{
 e.preventDefault();const button=e.target.querySelector('button');button.disabled=true;
 try{const d=Object.fromEntries(new FormData(e.target));if(d.mode==='temporary'){d.expires=new Date(d.expires).getTime()/1000;if(!Number.isFinite(d.expires))throw new Error('请填写临时到期时间');}else delete d.expires;
 const result=await api('/api/whitelist',d);if(result.invite)showSecret('新成员注册邀请',result.invite,`已绑定账号 ${result.username}。请通过可信渠道发给本人；临时白名单请在到期前完成注册。`);else notify('白名单已更新，旧 Agent 接入已撤销。');await renderWhitelist();}
 catch(e){notify(e.message,true);}finally{button.disabled=false;}
});
$('device-allow').onclick=()=>confirmDevice(true);$('device-deny').onclick=()=>confirmDevice(false);window.addEventListener('hashchange',showDevice);
showDevice();
