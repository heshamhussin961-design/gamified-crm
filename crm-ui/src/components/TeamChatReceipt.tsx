import { companyBrand } from '../companyBrand';
import {useEffect,useState} from 'react';
import {api} from '../api';
import {AgentMessageText} from './AgentMessageText';
const names:Record<string,string>={barq:companyBrand.coordinator_name,yusuf:'يوسف',salma:'سلمى',mirna:'ميرنا',mustafa:'مصطفى',mahmoud:'الحاج محمود',layla:'ليلى',dareen:'دارين',noor:'نور',hana:'هنا',farah:'فرح'};
const states:Record<string,string>={queued:'في الانتظار',planning:'بيجهّز التكليف',running:'شغال',waiting:'منتظر زميله',succeeded:'اكتمل',failed:'تعذر التنفيذ',blocked:'متوقف بسبب واضح',cancelled:'ملغي',needs_review:'النتيجة تحتاج مراجعة'};
const terminal=new Set(['succeeded','failed','blocked','cancelled','needs_review']);
export function TeamChatReceipt({id}:{id:string}) {
  const [job,setJob]=useState<any>(null),[error,setError]=useState(''),[revision,setRevision]=useState(0);
  useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;
    async function load(){try {const value=await api<any>(`/api/agent/workflows/${id}`);if(!alive)return;setJob(value);setError('');if(terminal.has(value.status))return;}
      catch(e:any){if(alive)setError(e.message || 'تعذر تحديث الحالة');}if(alive)timer=setTimeout(load,5000);}
    void load();return()=>{alive=false;clearTimeout(timer);};},[id,revision]);
  return <section aria-label="نتيجة تكليف الزملاء" style={{marginTop:12,overflowWrap:'anywhere'}}>
    <strong>{job?states[job.status] || job.status:'بنراجع حالة التكليف'}</strong>
    {job&&<p>تكلفة تقديرية {Number(job.cost_usd || 0).toFixed(3)}$ · حد التكليف {Number(job.budget_usd || 0).toFixed(2)}$</p>}
    {error&&<p role="alert">{error} <button onClick={()=>setRevision(v=>v+1)}>تحديث</button></p>}
    {job?.error&&<p role="alert">{job.error}</p>}
    {job&&!terminal.has(job.status)&&<button onClick={async()=>{try{await api(`/api/agent/workflows/${id}/cancel`,{method:'POST'});setRevision(v=>v+1);}catch(e:any){setError(e.message);}}}>إلغاء باقي التكليف</button>}
    {job?.result?.summary&&<p style={{whiteSpace:'pre-wrap'}}><AgentMessageText text={job.result.summary}/></p>}
    {(job?.steps || []).map((s:any)=><details key={s.step_key} open={s.status!=='succeeded'}>
      <summary>{names[s.agent] || s.agent} · {s.title} · {states[s.status] || s.status}</summary>
      <p style={{whiteSpace:'pre-wrap'}}><AgentMessageText text={s.output?.reply || s.error || 'النتيجة لم تتسجل لسه'}/></p>
      {(s.output?.artifacts || []).map((a:any)=><div key={a.url}>
        {a.width&&a.height&&<img src={a.url} alt={a.name} style={{maxWidth:'100%',borderRadius:10}}/>}
        <a href={a.url} target="_blank" rel="noopener noreferrer">تحميل {a.name}</a>
      </div>)}
      {s.output?.ticket&&<p>رقم تذكرة الدعم: {s.output.ticket.id}</p>}
    </details>)}
    {(job?.result?.human_actions || []).map((v:string,i:number)=><p key={i}>قرار مطلوب: {v}</p>)}
  </section>;
}
