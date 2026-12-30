import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { t } from '../i18n';
import type { DeskPosition } from './officeScene';
import { workflowStates } from './TeamChatReceipt';

type Task = { agent:string; id:string; title:string; status:string };
type Props = { agents:string[][]; selected:string; busy:boolean; onPick:(id:string)=>void; onTask:(id:string)=>void };
const activeStates=new Set(['queued','planning','running','waiting']);

export function AgentOffice({agents,selected,busy,onPick,onTask}:Props) {
  const host=useRef<HTMLDivElement>(null), pick=useRef(onPick);
  pick.current=(id)=>{if(!busy)onPick(id);};
  const ids=agents.map(a=>a[0]).join(',');
  const [positions,setPositions]=useState<DeskPosition[]>([]);
  const [tasks,setTasks]=useState<Task[]>([]),[state,setState]=useState<'loading'|'ok'|'error'>('loading');
  useEffect(()=>{
    let alive=true,clean:(()=>void)|undefined;
    setPositions([]);
    import('./officeScene').then(({mountOffice})=>{
      if(alive && host.current)clean=mountOffice(host.current,ids.split(','),setPositions,id=>pick.current(id));
    }).catch(()=>{if(alive)setPositions([]);});
    return ()=>{alive=false;clean?.();};
  },[ids]);
  useEffect(()=>{
    let alive=true,timer:ReturnType<typeof setTimeout>,inFlight=false;
    async function refresh(){
      clearTimeout(timer);
      if(inFlight || !alive || document.hidden)return;
      inFlight=true;
      try {
        const r=await api<{desks:Task[]}>('/api/agent/workflows?view=office');
        if(alive){setTasks(r.desks || []);setState('ok');}
      }catch{if(alive)setState('error');}
      finally{inFlight=false;if(alive)timer=setTimeout(refresh,6500);}
    }
    void refresh();document.addEventListener('visibilitychange',refresh);
    return ()=>{alive=false;clearTimeout(timer);document.removeEventListener('visibilitychange',refresh);};
  },[ids]);
  const current=tasks.find(row=>row.agent===selected);
  const person=agents.find(a=>a[0]===selected);
  return <section className="agent-office" aria-label={t("مكتب الفريق")}>
    <header><h3>{t("مكتب الفريق")}</h3><span>{t("محطات العمل")} · {agents.length}</span></header>
    <div className="office-floor">
      <div className="office-canvas" ref={host}/>
      <div className={positions.length?'office-pins projected':'office-pins'} role="tablist" aria-label={t("الإيجنتات")}>
        {agents.map(a=>{
          const pos=positions.find(p=>p.id===a[0]),task=tasks.find(j=>j.agent===a[0]);
          return <button key={a[0]} type="button" role="tab" aria-selected={a[0]===selected} disabled={busy}
            aria-label={a[1]+' · '+a[2]} title={a[1]+' · '+a[2]}
            style={pos?{left:pos.x+'%',top:pos.y+'%'}:undefined}
            onClick={()=>pick.current(a[0])}>
            <i className={state==='ok'&&task&&activeStates.has(task.status)?'working':''}/>{a[1]}
          </button>;
        })}
      </div>
    </div>
    <footer><div><strong>{person?.[1]}</strong><span>{person?.[2]}</span></div>
      {state==='error'?<p role="status">{t("تعذر تحديث الحالة")}</p>:
       current?<button type="button" className="office-task" onClick={()=>onTask(current.id)}>
        {workflowStates[current.status] || current.status} · {current.title}</button>:
       <p>{state==='loading'?t("بنراجع حالة التكليف"):t("لا توجد مهمة مسجلة")}</p>}
    </footer>
  </section>;
}
