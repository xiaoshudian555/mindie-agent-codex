"""Agent CLI for the same owner-bound HTTPS queue used by the browser.
Token only from MOTOR_QUEUE_TOKEN_FILE; TLS CA from MOTOR_QUEUE_CA_FILE.
"""
import argparse,json,os,ssl,sys,urllib.request,urllib.error,uuid
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['status','submit','claim','end','cancel']);p.add_argument('--url',default=os.environ.get('MOTOR_QUEUE_URL'));p.add_argument('--request-id');p.add_argument('--purpose');p.add_argument('--namespace',default='');p.add_argument('--minutes',type=int,default=60);p.add_argument('--session-id');p.add_argument('--idempotency-key');p.add_argument('--note');p.add_argument('--handoff-confirmed',action='store_true');args=p.parse_args()
 if not args.url or not args.url.startswith('https://'):p.error('provide an HTTPS --url or MOTOR_QUEUE_URL')
 if not os.environ.get('MOTOR_QUEUE_TOKEN_FILE'):p.error('configure MOTOR_QUEUE_TOKEN_FILE with an owner-bound Agent credential')
 try:token=Path(os.environ['MOTOR_QUEUE_TOKEN_FILE']).read_text().strip();context=ssl.create_default_context(cafile=os.environ.get('MOTOR_QUEUE_CA_FILE'))
 except OSError:p.error('credential or CA file unavailable')
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
 headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'};data=None;path='/api/state'
 if args.action=='submit':
  if not args.purpose or not args.session_id or not args.idempotency_key:p.error('submit needs --purpose, --session-id and a stable --idempotency-key')
  path='/api/requests';headers['Idempotency-Key']=args.idempotency_key;data={'purpose':args.purpose,'namespace':args.namespace,'minutes':args.minutes,'session_id':args.session_id}
 elif args.action!='status':
  if not args.request_id:p.error('operation needs --request-id')
  path='/api/requests/'+args.request_id+'/'+args.action;data={'note':args.note or '', 'handoff_confirmed':args.handoff_confirmed}
 request=urllib.request.Request(args.url.rstrip('/')+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
 try:
  with opener.open(request,timeout=25) as response:print(response.read().decode())
 except urllib.error.HTTPError as error:print(error.read().decode());return 2
 except (TimeoutError,urllib.error.URLError):print(json.dumps({'error':'reply unavailable; reconcile by status before resubmitting','submission_state':'uncertain' if data is not None else 'not_sent'}));return 3
 return 0
if __name__=='__main__':sys.exit(main())
