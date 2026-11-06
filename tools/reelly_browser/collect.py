"""Save only project data returned by Hussein's already authenticated Chrome.
No cookie, password, token, storage or request header is read or exported.
"""
import argparse,json,pathlib,time
from browser_harness.helpers import cdp
p=argparse.ArgumentParser();p.add_argument('--tab',required=True);p.add_argument('--output',required=True);p.add_argument('--start-script',default=str(pathlib.Path(__file__).with_name('saeb-reelly-collect.js')));args=p.parse_args()
root=pathlib.Path(args.output);root.mkdir(parents=True,exist_ok=True);(root/'projects').mkdir(exist_ok=True)
sid=cdp('Target.attachToTarget',targetId=args.tab,flatten=True)['sessionId']
cdp('Page.enable',session_id=sid)
cdp('Runtime.enable',session_id=sid)
cdp('Emulation.setFocusEmulationEnabled',session_id=sid,enabled=True)
def evaluate(code,timeout=45):
 r=cdp('Runtime.evaluate',session_id=sid,expression=code,awaitPromise=True,returnByValue=True,_response_timeout=timeout)
 if r.get('exceptionDetails'):raise RuntimeError('Chrome catalogue operation failed')
 return r.get('result',{}).get('value')
def save(path,data):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
 for attempt in range(10):
  try:tmp.replace(path);return
  except PermissionError:
   if attempt==9:raise
   time.sleep(.2)

def verified_complete(file):
 row=json.loads(file.read_text(encoding='utf8'));sections=row.get('sections') or {}
 expected={'project','media','points-of-interest','payment_plan','units','units/statistics','buildings/statistics','parkings','partnership-terms','sales-contacts','broker-contacts','developer-news','onboarding-video','marketing-block'}
 return row.get('complete') and not row.get('errors') and set(sections)==expected and all(sections[k].get('status')==200 for k in ('project','media','points-of-interest'))
def start(refresh=False):
 global index
 if refresh:
  hook=pathlib.Path(args.start_script).with_name('saeb-reelly-hook.js').read_text(encoding='utf8')
  script=cdp('Page.addScriptToEvaluateOnNewDocument',session_id=sid,source=hook)['identifier']
  try:
   cdp('Page.navigate',session_id=sid,url='https://find.reelly.io/projects/2390')
   for _ in range(30):
    time.sleep(1)
    try:
     if evaluate('window.__saebCatalogReader?.ready()'):break
    except Exception as ex:
     print(json.dumps({'browser_refresh_wait':type(ex).__name__}),flush=True)
     continue
   else:raise RuntimeError('Browser account requires owner attention; no login attempted')
  finally:cdp('Page.removeScriptToEvaluateOnNewDocument',session_id=sid,identifier=script)
 if args.start_script:
  completed=[int(f.stem) for f in (root/'projects').glob('*.json') if verified_complete(f)]
  evaluate('window.__saebCatalogCompleted='+json.dumps(completed))
  print(json.dumps(evaluate(pathlib.Path(args.start_script).read_text(encoding='utf8'))),flush=True)
 index=evaluate('window.__saebCatalogJob.index');save(root/'index.json',index)
 return time.monotonic()
try:
 cycle=start(refresh=True) if args.start_script else time.monotonic()
 index=evaluate('window.__saebCatalogJob.index');save(root/'index.json',index)
 last=-1
 while True:
  paused=(root/'pause').exists()
  evaluate('window.__saebCatalogJob.paused='+str(paused).lower())
  if time.monotonic()-cycle>360:evaluate('window.__saebCatalogJob.stop_after_current=true')
  data=evaluate('(()=>{const j=window.__saebCatalogJob;return {rows:j.queue.splice(0,20),status:{running:j.running,paused:j.paused,done:j.done,total:j.total,requests:j.requests,failed:j.failed,stopped:j.stopped,started:j.started,finished_at:j.finished_at}}})()')
  for row in data['rows']:save(root/'projects'/f"{row['id']}.json",row)
  save(root/'status.json',data['status'])
  if data['status']['done']//10!=last:
   last=data['status']['done']//10;print(json.dumps(data['status']),flush=True)
  if not data['status']['running']:
   print(json.dumps(data['status']),flush=True)
   accessible={int(r['id']) for r in index['results'] if r.get('has_project_access') is True}
   complete={int(f.stem) for f in (root/'projects').glob('*.json') if verified_complete(f)}
   remaining=len(accessible-complete)
   stop=data['status'].get('stopped') or ''
   if args.start_script and remaining and ((not stop and not data['status'].get('failed')) or (stop.endswith('401') and time.monotonic()-cycle>60)):
    cycle=start(refresh=True);continue
   break
  time.sleep(2)
finally:
 try:evaluate("(()=>{if(window.__saebCatalogJob?.running)window.__saebCatalogJob.stopped='Collector stopped';window.__saebCatalogReader?.stop();})()")
 finally:
  try:cdp('Emulation.setFocusEmulationEnabled',session_id=sid,enabled=False)
  finally:cdp('Target.detachFromTarget',sessionId=sid)
