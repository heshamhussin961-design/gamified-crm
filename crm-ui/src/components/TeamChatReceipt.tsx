import {useMe} from '../me';
import { systemText, t } from '../i18n';
import { companyBrand } from '../companyBrand';
import {useEffect,useState} from 'react';
import {api} from '../api';
import {Dialogue} from '../office/Dialogue';
import {AgentMessageText} from './AgentMessageText';
const names:Record<string,string>={barq:companyBrand.coordinator_name,yusuf:t("يوسف"),salma:t("سلمى"),mirna:t("ميرنا"),mustafa:t("مصطفى"),mahmoud:t("الحاج محمود"),layla:t("ليلى"),dareen:t("دارين"),noor:t("نور"),hana:t("هنا"),farah:t("فرح")};
export const workflowStates:Record<string,string>={queued:t("في الانتظار"),planning:t("بيجهّز التكليف"),running:t("شغال"),waiting:t("منتظر زميله"),succeeded:t("اكتمل"),failed:t("تعذر التنفيذ"),blocked:t("متوقف بسبب واضح"),cancelled:t("ملغي"),needs_review:t("النتيجة تحتاج مراجعة")};
const terminal=new Set(['succeeded','failed','blocked','cancelled','needs_review']);
export function TeamChatReceipt({id,showCost=true}:{id:string;showCost?:boolean}) {
  const {me}=useMe();
  if(!me || !id)return null;
  return <Receipt key={JSON.stringify([me.id,me.organization_id,me.role,id])} id={id} showCost={showCost}/>;
}
function Receipt({id,showCost=true}:{id:string;showCost?:boolean}) {
  const [job,setJob]=useState<any>(null),[error,setError]=useState(''),[revision,setRevision]=useState(0);
  useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;
    async function load(){try {const value=await api<any>(`/api/agent/workflows/${id}`,{dedupe:false});if(!alive)return;if(value?.id!==id){setJob(null);setError(t("تعذر تحديث الحالة"));return;}
      setJob(value);setError('');if(terminal.has(value.status))return;}
      catch(e:any){if(!alive)return;if([401,403,404].includes(e.status)){setJob(null);setError(e.message);return;}setError(e.message || t("تعذر تحديث الحالة"));}if(alive)timer=setTimeout(load,5000);}
    void load();return()=>{alive=false;clearTimeout(timer);};},[id,revision]);
  return <section aria-label={t("نتيجة تكليف الزملاء")} style={{marginTop:12,overflowWrap:'anywhere'}}>
    <strong>{job?workflowStates[job.status] || job.status:t("بنراجع حالة التكليف")}</strong>
    {job&&showCost&&job.budget_usd!=null&&<p>{t("تكلفة تقديرية")}{' '}{Number(job.cost_usd || 0).toFixed(3)}{t("$ · حد التكليف")}{' '}{Number(job.budget_usd || 0).toFixed(2)}$</p>}
    {error&&<p role="alert">{error} <button onClick={()=>setRevision(v=>v+1)}>{t("تحديث")}</button></p>}
    {job?.error&&<p role="alert">{systemText(job.error)}</p>}
    {job&&!terminal.has(job.status)&&<button onClick={async()=>{try{await api(`/api/agent/workflows/${id}/cancel`,{method:'POST'});setRevision(v=>v+1);}catch(e:any){if([401,403,404].includes(e.status))setJob(null);setError(e.message);}}}>{t("إلغاء باقي التكليف")}</button>}
    {job?.id===id&&<Dialogue task={job}/>}
    {job?.result?.summary&&<p style={{whiteSpace:'pre-wrap'}}><AgentMessageText text={job.result.summary}/></p>}
    {(job?.steps || []).map((s:any)=><details key={s.step_key} open={s.status!=='succeeded'}>
      <summary>{names[s.agent] || s.agent} · {s.title} · {workflowStates[s.status] || s.status}</summary>
      <p style={{whiteSpace:'pre-wrap'}}><AgentMessageText text={s.output?.reply || systemText(s.error) || t("النتيجة لم تتسجل لسه")}/></p>
      {(s.output?.artifacts || []).map((a:any)=><div key={a.url}>
        {a.width&&a.height&&<img src={a.url} alt={a.name} style={{maxWidth:'100%',borderRadius:10}}/>}
        <a href={a.url} target="_blank" rel="noopener noreferrer">{t("تحميل")}{' '}{a.name}</a>
      </div>)}
      {s.output?.ticket&&<p>{t("رقم تذكرة الدعم:")}{' '}{s.output.ticket.id}</p>}
    </details>)}
    {(job?.result?.human_actions || []).map((v:string,i:number)=><p key={i}>{t("قرار مطلوب:")}{' '}{v}</p>)}
  </section>;
}
