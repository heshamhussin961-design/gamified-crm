import { useEffect, useState, type ReactNode } from 'react';
import { TaskProgress, useTaskProgress } from './TaskProgress';
import { AgentBreak } from './AgentBreak';
import { OfficeConversation } from './OfficeConversation';
import { useNavigate } from 'react-router';
import { LoginOutlined, MessageOutlined, BarChartOutlined, CloseOutlined, RobotOutlined, AimOutlined, LoadingOutlined } from '@ant-design/icons';
import { api } from '../api';
import { t } from '../i18n';
import { roleAllows, useMe } from '../me';
import { colors, getRoom, rooms, type Room, type Member, type BreakInfo } from './types';
import { states, position, roomNames, personName, stamp } from './labels';

export function Portrait({m}:{m:Member}){
  const code=[...m.id].reduce((a,b)=>a+b.charCodeAt(0),0);
  return <span className={'vo-avatar '+(m.kind==='agent'?'vo-ai':'vo-tone'+code%4)}>
    {m.kind==='agent'?<RobotOutlined/>:personName(m).split(/\s+/).map(v=>v[0]).slice(0,2).join(' ')}
    <i style={{background:colors[m.state]}}/>
  </span>;
}
function HumanBrief({m}:{m:Member}){
  const [open,setOpen]=useState(false),[message,write]=useState(''),[deadline,schedule]=useState('');
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  async function send(){
    const task=message.trim();
    if(!task||busy)return;
    setBusy(true);setNotice('');
    try{
      const content=[t('تكليف عمل'),task,deadline?t('موعد التسليم')+' · '+deadline:''].filter(Boolean).join('\n');
      await api('/api/chat/messages',{method:'POST',body:{receiver_id:m.ref,content}});
      write('');schedule('');setOpen(false);setNotice(t('اتبعث التكليف في شات الفريق'));
    }catch{setNotice(t('تعذّر إرسال التكليف'));}
    finally{setBusy(false);}
  }
  return <div className="vo-brief">
    {!open?<button onClick={()=>{setOpen(true);setNotice('');}}>{t('تكليف عبر الشات')}</button>:
    <form onSubmit={e=>{e.preventDefault();void send();}}>
      <label>{t('تفاصيل التكليف')}<textarea maxLength={1700} rows={3} required disabled={busy} value={message} onChange={e=>write(e.target.value)}/></label>
      <label>{t('موعد التسليم')}<input type="date" value={deadline} disabled={busy} onChange={e=>schedule(e.target.value)}/></label>
      <button type="button" disabled={busy} onClick={()=>setOpen(false)}>{t('إلغاء')}</button>
      <button className="vo-primary" type="submit" disabled={busy||!message.trim()}>{t('إرسال التكليف')}</button>
    </form>}
    {notice&&<small role="status">{notice}</small>}
  </div>;
}
function TaskDetail({m,refresh,open,toggle,status,children}:{
  m:Member;refresh:()=>void;open:boolean;toggle:()=>void;status?:string;children?:ReactNode;
}){
  const [pending,busy]=useState(false),[notice,notify]=useState('');
  const [confirm,ask]=useState(false);
  const path='/api/agent/workflows/'+encodeURIComponent(m.workflowId!);
  const [cancelled,setCancelled]=useState(false);
  async function cancel(){
    busy(true); ask(false);notify('');
    try{
      const data=await api<{cancelled:boolean}>(path+'/cancel',{method:'POST'});
      if(!data.cancelled)throw Error();
      setCancelled(true);
      if(open)toggle();
      notify(t('تم إيقاف المهمة'));
    }catch{notify(t('تعذّر إيقاف المهمة. راجع حالتها وحاول مجددًا.'));}
    finally{busy(false); refresh();}
  }
  return <div className="vo-task-actions">
    <button disabled={pending} aria-expanded={open} onClick={()=>{ask(false);notify('');toggle();}}>
      {pending?<LoadingOutlined/>:<LoginOutlined/>}{open?t('إغلاق'):t('عرض نتيجة المهمة')}
    </button>
    {children}
    {notice&&<small role="status">{notice}</small>}
    {['queued','planning','running','blocked','needs_review'].includes(status||m.workflowStatus||'')&&!cancelled&&
    (confirm?<div role="group" className="vo-confirm">
      <strong>{t('إيقاف كل خطوات المهمة؟')}</strong>
      <p>{t('سيشمل الإيقاف خطوات باقي الإيجنتات المشاركة في نفس المهمة.')}</p>
      <button onClick={()=>ask(false)}>{t('إلغاء')}</button>
      <button className="vo-danger" disabled={pending} onClick={cancel}>{t('تأكيد الإيقاف')}</button>
    </div>:<button className="vo-danger" disabled={pending} onClick={()=>ask(true)}>{t('إيقاف المهمة')}</button>)}
  </div>;
}
const metricLabels={
  calls:t('مكالمات'),leads:t('عملاء محتملون'),meetings:t('اجتماعات'),deals:t('صفقات'),done:t('خطوات مكتملة'),pending:t('خطوات مفتوحة'),
};
export function Panel({m,close,focus,refresh,stale,stage,move}:{m:Member;move?:(id:string,room?:Room)=>void;stage?:HTMLElement|null;close:()=>void;focus:()=>void;refresh:()=>void;stale:boolean}){
  const {me}=useMe(),navigate=useNavigate();
  const agent=m.kind==='agent', ref=encodeURIComponent(m.ref);
  const chat=me?.id!==m.ref&&roleAllows(me,agent?'agent-chat':'chat')&&!(agent&&me?.role==='manager'&&m.ref==='mahmoud');
  const [watch,setWatch]=useState<{source:'chat'|'roster';id:string}>();
  const receipt=agent&&chat&&!stale&&me?.id&&watch?.source==='chat'?watch.id:undefined;
  const rosterOpen=!stale&&watch?.source==='roster'&&watch.id===m.workflowId;
  useEffect(()=>{
    if(!rosterOpen&&!receipt)setWatch(undefined);
  },[rosterOpen,receipt]);
  const reading=useTaskProgress(rosterOpen?m.workflowId:receipt);
  const progress=<TaskProgress {...reading}/>;
  const [saved,setSaved]=useState<{source:BreakInfo;value:BreakInfo}>();
  const rest=agent&&m.breakInfo&&saved?.source===m.breakInfo?saved.value:m.breakInfo;
  const resting=agent&&rest?.phase==='active';
  const metrics=Object.entries(m.metrics||{}).filter(([key,val])=>key in metricLabels && typeof val==='number');
  return <section className="vo-detail">
    <div className="vo-between"><button className="vo-return" onClick={close}><CloseOutlined/>{t('الرجوع للفريق')}</button>
    <button aria-label={t('تحديد مكانه في المكتب')} title={t('تحديد مكانه في المكتب')} onClick={focus}><AimOutlined/></button></div>
    <header><Portrait m={m}/><h3>{personName(m)} {agent&&<small>AI</small>}</h3>
      <div>{position(m)} · {roomNames[getRoom(m)]}</div>
      <span className="vo-state"><i style={{background:colors[stale?'unknown':m.state]}}/>{states[stale?'unknown':m.state]}</span>
    </header>
    {move&&<div className="vo-travel">
      <label><span>{t('مكان الخريطة فقط')}</span><select aria-label={t('نقل الشخصية على الخريطة')} disabled={resting} value={resting?'break':getRoom(m)}
        onChange={event=>move(m.id,event.target.value as Room)}>
        {rooms.map(room=><option value={room} key={room}>{roomNames[room]}</option>)}
      </select></label>
      {!resting&&m.placedIn&&<button onClick={()=>move(m.id)}>{t('الرجوع للمكان الأصلي')}</button>}
    </div>}
    {agent&&rest&&!stale&&me?.id&&<AgentBreak
      key={JSON.stringify([me.id,m.ref,rest.phase,rest.until])}
      persona={m.ref} info={rest} mayManage={me.role==='owner'||me.role==='admin'}
      onChange={value=>{if(m.breakInfo)setSaved({source:m.breakInfo,value});}} refresh={refresh}/>}
    {chat&&agent&&!stale&&me?.id&&<OfficeConversation key={JSON.stringify([me.id,m.ref])} actor={me.id} organization={me.organization_id} persona={m.ref} role={me.role}
      name={personName(m)} stage={stage} focus={focus} refresh={refresh}
      trackedId={receipt} track={id=>setWatch(id?{source:'chat',id}:undefined)}>
      {receipt&&progress}
    </OfficeConversation>}
    <div className="vo-detail-ops">
      {chat&&<button className={agent?'vo-full-chat':'vo-primary'} onClick={()=>navigate(agent?'/agent?persona='+ref:'/chat?peer='+ref)}><MessageOutlined/>{agent?t('المحادثة الكاملة'):t('فتح المحادثة')}</button>}
      {!agent&&roleAllows(me,'emp-report')&&<button onClick={()=>navigate('/emp-report?employee='+ref)}><BarChartOutlined/>{t('تقرير الموظف')}</button>}
    </div>
    {chat&&!agent&&!stale&&<HumanBrief m={m}/>}
    <div className="vo-info">
      <small>{agent?t('المهمة المسجّلة'):t('آخر نشاط مسجّل')}</small>
      <p>{m.task?(t(m.task)):(agent?t('لا توجد مهمة ظاهرة'):t('لا يوجد نشاط حديث مسجّل'))}</p>
      {typeof m.progress==='number'&&<div className="vo-progress"><progress aria-label={t('تقدّم المهمة')} max={100} value={m.progress}/><bdi>{m.progress}%</bdi></div>}
      {m.updatedAt&&<small>{t('آخر تحديث')} · {stamp(m.updatedAt)}</small>}
      {!stale&&agent&&m.workflowId&&<TaskDetail m={m} key={m.workflowId} refresh={refresh}
        open={rosterOpen} status={reading.task?.id===m.workflowId?reading.task?.status:undefined}
        toggle={()=>setWatch(current=>rosterOpen
          ?current===watch?undefined:current
          :{source:'roster',id:m.workflowId!})}>
        {rosterOpen&&progress}
      </TaskDetail>}
    </div>
    {!!metrics.length&&<div className="vo-numbers">{metrics.map(([key,val])=><div key={key}><strong>{val}</strong><small>{metricLabels[key as keyof typeof metricLabels]}</small></div>)}</div>}
    {!!metrics.length&&<small>{agent?t('ضمن آخر ٥٠ مهمة متاحة لك'):t('إجمالي الأرقام المسجّلة')}</small>}
  </section>;
}
