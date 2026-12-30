import { isEn, t } from './i18n';
import { WORKFLOW_RECORDED as recorded, SERVER_EN } from './serverMessages';
import {api} from './api';

// The same user can switch tenants without closing the browser tab.
// Keep unresolved R16 receipts reachable. Never copy or delete a different UUID.
function requestSlot(actor:string,persona:string,org?:string|null){
  const legacy=`persona-request:${actor}:${persona}`;
  if(!org)return legacy;
  const scoped='persona-request-v2:'+JSON.stringify([actor,org,persona]);
  return sessionStorage.getItem(scoped)===null && sessionStorage.getItem(legacy)!==null ? legacy : scoped;
}
const workflowId=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;

const review=()=>new Error(t('تعذّر تأكيد تبعية الطلب القديم. راجع سجل المهام قبل إعادة المحاولة.'));

// A pre-tenant reference is not proof that the active organization owns it.
// Read only, even if the server is old, the network fails, or a different account owns it.
async function findPrior(actor:string,org:string,persona:string,id:string,controller:AbortController){
  if(!workflowId.test(id))throw review();
  // This read can reach a suspended document after navigation or a delayed
  // transport. Stop waiting even when the underlying client ignores abort.
  const timer=window.setTimeout(()=>controller.abort(),10_000);
  try {
    const cancelled=new Promise<never>((_,reject)=>{
      controller.signal.addEventListener('abort',()=>reject(review()),{once:true});
    });
    const data=await Promise.race([
      api<any>('/api/agent/workflows?prior_request='+id,{dedupe:false,signal:controller.signal}),
      cancelled,
    ]);
    if(controller.signal.aborted)throw review();
    const receipt=data?.receipt;
    if(receipt?.organization_id!==org||receipt?.actor_id!==actor||receipt?.persona!==persona||
       receipt?.request_id!==id||!workflowId.test(receipt?.workflow_id))throw review();
    return {workflow_id:receipt.workflow_id,status:receipt.status,created:false,reply:recorded};
  } finally {
    window.clearTimeout(timer);
  }
}

// Display only. Leave persisted replies, customer text and unmarked messages alone.
export function workflowNotice(result:{reply?:unknown;workflow_id?:string;created?:boolean;replayed?:boolean},english=isEn){
  const raw=typeof result?.reply==='string'?result.reply.trim():'';
  if(!english||!result?.workflow_id)return raw;
  if(result.created===false&&raw===recorded)
    return SERVER_EN[recorded];
  if((result.created===true||result.replayed===true)&&/^اتسجل التكليف مع [^؛]+؛ النتيجة هتظهر هنا بعد التنفيذ\.$/.test(raw))
    return result.replayed?'This task is already recorded. You can follow its progress here.':'Task assigned. The result will appear here when it is ready.';
  return raw;
}

function releaseReceipt(key:string,id:string){
  if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id===id)sessionStorage.removeItem(key);
}

export async function recoverPersonaRequest(actor:string,persona:string,org?:string|null) {
  return forCurrentProfile(controller=>recoverForProfile(actor,persona,org,controller));
}

async function recoverForProfile(actor:string,persona:string,org:string|null|undefined,controller:AbortController) {
  const key=requestSlot(actor,persona,org);
  const old=JSON.parse(sessionStorage.getItem(key) || 'null');
  if(!old)return null;
  if(org && key===`persona-request:${actor}:${persona}`){
    const confirmed=await findPrior(actor,org,persona,old.request_id,controller);
    if(controller.signal.aborted)throw review();
    if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==old.request_id)throw review();
    return confirmed;
  }
  try {
    const result=await api<any>(`/api/agent/chat-requests/${old.request_id}`,{dedupe:false,signal:controller.signal});
    if(controller.signal.aborted)throw review();
    if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==old.request_id)return null;
    if(['completed','failed'].includes(result.status))releaseReceipt(key,old.request_id);
    return result;
  } catch(e:any) {
    if(controller.signal.aborted)throw review();
    if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==old.request_id)return null;
    if(e.status!==404)throw e;
    releaseReceipt(key,old.request_id);
    return null;
  }
}

async function fingerprintOf(body:Record<string,unknown>){
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(body)));
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
}
/** Keep the same identity across a lost response/reload; never silently retry a POST. */
export async function personaRequest(actor:string,body:Record<string,any>,org?:string|null):Promise<any> {
  return forCurrentProfile(controller=>submitForProfile(actor,body,org,controller));
}

async function forCurrentProfile<T>(run:(controller:AbortController)=>Promise<T>):Promise<T> {
  // A page can leave before even the first fingerprint finishes. Each
  // invocation owns its lifetime, including across back/forward restores.
  const controller=new AbortController();
  const cancel=()=>controller.abort();
  window.addEventListener('pagehide',cancel,{once:true});
  window.addEventListener('barq:profile-reset',cancel,{once:true});
  try {
    return await run(controller);
  } finally {
    window.removeEventListener('pagehide',cancel);
    window.removeEventListener('barq:profile-reset',cancel);
  }
}

async function submitForProfile(actor:string,body:Record<string,any>,org:string|null|undefined,controller:AbortController) {
  const current=()=>{if(controller.signal.aborted)throw review();};
  // Match the server's direct-dialogue identity while keeping the recipient bound.
  const identity={...body};
  if(body.direct_target)delete identity.language;
  const fingerprint=await fingerprintOf(identity);
  current();
  const key=requestSlot(actor,body.persona,org);
  const old=JSON.parse(sessionStorage.getItem(key) || 'null');
  // Older tabs stored the full body hash. Only those two known display languages may differ.
  const legacy=old && body.direct_target && old.fingerprint!==fingerprint &&
    (await Promise.all(['ar','en'].map(language=>fingerprintOf({...body,language})))).includes(old.fingerprint);
  current();
  if(old&&old.fingerprint!==fingerprint&&!legacy)throw new Error(t("طلبك السابق لم تتأكد نتيجته؛ أعد نفس الطلب أولًا لمنع تكرار التنفيذ"));
  // A legacy digest check yields to the event loop. Re-read before writing back.
  if(legacy && JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==old.request_id)
    throw new Error(t("طلبك السابق لم تتأكد نتيجته؛ أعد نفس الطلب أولًا لمنع تكرار التنفيذ"));
  if(org && old && key===`persona-request:${actor}:${body.persona}`){
    const confirmed=await findPrior(actor,org,body.persona,old.request_id,controller);
    current();
    if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==old.request_id)throw review();
    releaseReceipt(key,old.request_id);
    return {...confirmed,reply:workflowNotice(confirmed)};
  }
  const pending=old || {fingerprint,request_id:crypto.randomUUID()};
  sessionStorage.setItem(key,JSON.stringify(pending));
  const release=()=>releaseReceipt(key,pending.request_id);
  try {
    const result=await api<any>('/api/agent/persona-chat',{method:'POST',body:{...body,request_id:pending.request_id}});
    // The server may already have committed. Preserve the exact request ID
    // if the initiating profile has left, even on a late success.
    current();
    // Another request may already own this slot. A late result must not
    // replace its conversation even if this tab is still in the same profile.
    if(JSON.parse(sessionStorage.getItem(key)||'null')?.request_id!==pending.request_id)throw review();
    release();
    const display=workflowNotice(result);
    return display && display!==result.reply?.trim() ? {...result,reply:display} : result;
  } catch(e:any) {
    current();
    if([400,401,403,404,413,422,429].includes(e.status))release();
    throw e;
  }
}
