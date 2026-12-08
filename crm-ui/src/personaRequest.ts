import { t } from './i18n';
import {api} from './api';

export async function recoverPersonaRequest(actor:string,persona:string) {
  const key=`persona-request:${actor}:${persona}`;
  const old=JSON.parse(sessionStorage.getItem(key) || 'null');
  if(!old)return null;
  try {
    const result=await api<any>(`/api/agent/chat-requests/${old.request_id}`);
    if(['completed','failed'].includes(result.status))sessionStorage.removeItem(key);
    return result;
  }catch(e:any){if(e.status===404)sessionStorage.removeItem(key);else throw e;return null;}
}

/** Keep the same identity across a lost response/reload; never silently retry a POST. */
export async function personaRequest(actor:string,body:Record<string,any>) {
  const bytes=new TextEncoder().encode(JSON.stringify(body));
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  const fingerprint=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
  const key=`persona-request:${actor}:${body.persona}`;
  const old=JSON.parse(sessionStorage.getItem(key) || 'null');
  if(old&&old.fingerprint!==fingerprint)throw new Error(t("طلبك السابق لم تتأكد نتيجته؛ أعد نفس الطلب أولًا لمنع تكرار التنفيذ"));
  const pending=old || {fingerprint,request_id:crypto.randomUUID()};
  sessionStorage.setItem(key,JSON.stringify(pending));
  try {
    const result=await api<any>('/api/agent/persona-chat',{method:'POST',body:{...body,request_id:pending.request_id}});
    sessionStorage.removeItem(key);return result;
  } catch(e:any) {
    if([400,401,403,404,413,422,424,429].includes(e.status))sessionStorage.removeItem(key);
    throw e;
  }
}
