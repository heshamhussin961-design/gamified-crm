import {useEffect,useRef,useState} from 'react';
import {LoadingOutlined} from '@ant-design/icons';
import {api} from '../api';
import {t} from '../i18n';
import {workflows} from './labels';
import {Dialogue,dialogueRows,type Origin,type TurnStep} from './Dialogue';
import './taskProgress.css';

type QueueState={held:boolean;urgent:boolean;can_manage:boolean};
type QueueAction='hold'|'resume'|'urgent'|'normal';
type Task={
  id:string;status:string;result?:{summary?:string};queue?:QueueState;
  chat_origin?:Origin;steps?:TurnStep[];
};

const active=new Set(['queued','planning','running','waiting']);
const label=(status:string)=>status==='waiting'?t('في الانتظار'):workflows[status]||status;

// One open task per panel. Only the exact receipt can supply its result.
export function useTaskProgress(id?:string){
  const [reading,setReading]=useState<{id:string;task?:Task}>();
  const [refresh,bump]=useState(0);
  useEffect(()=>{
    setReading(undefined);
    if(!id)return;
    const selected=id;
    let stopped=false,inFlight=false,finished=false,timer:number|undefined;
    async function pull(){
      window.clearTimeout(timer);
      if(stopped||finished||inFlight||document.hidden)return;
      inFlight=true;
      try{
        const task=await api<Task>('/api/agent/workflows/'+encodeURIComponent(selected),{dedupe:false});
        if(stopped)return;
        if(task?.id!==selected||typeof task.status!=='string'||
          (task.steps&&(!Array.isArray(task.steps)||task.steps.some(s=>!s||typeof s.title!=='string'||typeof s.status!=='string'))))throw new Error();
        setReading({id:selected,task});
        finished=!active.has(task.status);
        if(!finished&&!document.hidden)timer=window.setTimeout(pull,8000);
      }catch{
        finished=true;
        if(!stopped)setReading({id:selected});
      }finally{inFlight=false;}
    }
    document.addEventListener('visibilitychange',pull);
    void pull();
    return ()=>{
      stopped=true;
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange',pull);
    };
  },[id,refresh]);
  const current=reading?.id===id?reading:undefined;
  // A fast GET can complete in the same render batch as an effect's reset.
  // Invalidate the old controls before the next read, and key the new controls
  // by this explicit refresh (ordinary polling must not reset an in-flight POST).
  return {task:current?.task,failed:!!current&&!current.task,generation:refresh,
    retry:()=>{setReading(undefined);bump(n=>n+1);}};
}

function validQueue(value?:QueueState):value is QueueState{
  return typeof value?.held==='boolean'&&typeof value.urgent==='boolean'&&typeof value.can_manage==='boolean';
}

function QueueControls({id,queue,reload}:{id:string;queue:QueueState;reload:()=>void}){
  const [phase,setPhase]=useState<'idle'|'saving'|'uncertain'>('idle');
  const activeRequest=useRef(false);
  useEffect(()=>()=>{activeRequest.current=false;},[]);
  const canManage=queue.can_manage===true;

  async function change(action:QueueAction){
    if(!canManage||activeRequest.current||phase!=='idle')return;
    activeRequest.current=true;
    setPhase('saving');
    try{
      const reply=await api<{id:string;queue:QueueState}>(
        '/api/agent/workflows/'+encodeURIComponent(id)+'/queue',{method:'POST',body:{action}});
      if(!activeRequest.current)return;
      if(reply?.id!==id||!validQueue(reply.queue))throw new Error();
      const accepted=action==='hold'||action==='resume'
        ? reply.queue.held===(action==='hold')
        : reply.queue.urgent===(action==='urgent');
      if(!accepted)throw new Error();
      reload();
    }catch{
      // A lost response could represent a successful write. Only offer a fresh read.
      if(activeRequest.current)setPhase('uncertain');
    }
  }

  return <div className="vo-queue">
    <div className="vo-queue-flags" role="status" aria-atomic="true">
      <span data-active={queue.held}>{queue.held?t('معلّقة مؤقتًا'):t('بانتظار التنفيذ')}</span>
      <span data-active={queue.urgent}>{queue.urgent?t('أولوية عاجلة'):t('أولوية عادية')}</span>
      {phase==='saving'&&<span><LoadingOutlined/> {t('تحديث')}</span>}
    </div>
    {phase==='uncertain'?<>
      <p role="alert">{t('تعذّر تأكيد التغيير. حدّث تفاصيل المهمة قبل المحاولة مجددًا.')}</p>
      <button type="button" onClick={reload}>{t('تحديث تفاصيل المهمة')}</button>
    </>:canManage&&<div className="vo-queue-actions" aria-busy={phase==='saving'}>
      <button type="button" disabled={phase==='saving'} onClick={()=>void change(queue.held?'resume':'hold')}>
        {queue.held?t('استئناف التنفيذ'):t('تأجيل التنفيذ مؤقتًا')}
      </button>
      <button type="button" disabled={phase==='saving'} onClick={()=>void change(queue.urgent?'normal':'urgent')}>
        {queue.urgent?t('إعادة الأولوية العادية'):t('رفع الأولوية')}
      </button>
    </div>}
  </div>;
}

export function TaskProgress({task,failed,retry,generation}:ReturnType<typeof useTaskProgress>){
  if(failed)return <div className="vo-receipt">
    <span role="alert">{t('تعذّر تحميل تفاصيل المهمة')}</span>
    <button type="button" onClick={retry}>{t('إعادة المحاولة')}</button>
  </div>;
  if(!task)return <div className="vo-receipt" role="status"><LoadingOutlined/> {t('تحديث')}</div>;
  const steps=task.steps||[];
  const conversation=dialogueRows(task);
  const done=steps.filter(s=>s.status==='succeeded').length;
  const summary=typeof task.result?.summary==='string'?task.result.summary:'';
  return <section className="vo-steps vo-receipt" data-running={active.has(task.status)}>
    <div role="status" aria-atomic="true">
      <strong>{label(task.status)}</strong>
      {!!steps.length&&<small>{t('خطوات مكتملة {0} من {1}',done,steps.length)}</small>}
    </div>
    {task.status==='queued'&&validQueue(task.queue)&&
      <QueueControls key={JSON.stringify([task.id,generation])} id={task.id} queue={task.queue} reload={retry}/>}
    {!!steps.length&&<progress value={done} max={steps.length} aria-label={t('تقدّم المهمة')}/>}
    <Dialogue task={task}/>
    {summary&&<p dir="auto">{summary}</p>}
    {steps.map((s,i)=>{
      if(conversation?.some(row=>row.step===s))return null;
      const reply=typeof s.output?.reply==='string'?s.output.reply:'';
      return <div key={i}>
        <b><bdi>{s.title}</bdi> · {label(s.status)}</b>
        {reply&&reply!==summary&&<p dir="auto">{reply}</p>}
        {!reply&&!summary&&<p>{t('لا توجد نتيجة مسجّلة لهذه الخطوة بعد.')}</p>}
      </div>;
    })}
  </section>;
}
