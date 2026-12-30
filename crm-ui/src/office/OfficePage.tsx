import { useMotion } from '../useMotion';
import { useEffect, useRef, useState, useMemo, useCallback } from 'react';
import { usePlacement } from './usePlacement';
import { PauseCircleOutlined, PlayCircleOutlined, AppstoreOutlined, EnvironmentOutlined, ExpandOutlined, CompressOutlined, SearchOutlined, PlusOutlined, MinusOutlined, ReloadOutlined, AimOutlined, FilterOutlined, LoadingOutlined, InfoCircleOutlined, TeamOutlined, RobotOutlined, UserOutlined, EyeOutlined, EyeInvisibleOutlined } from '@ant-design/icons';
import { api } from '../api';
import { isManager, useMe, roleAllows } from '../me';
import { isEn, t } from '../i18n';
import { colors, rooms, getRoom, type Member, type Room, type State, type Snapshot } from './types';
import { states, position, roomNames, personName, stamp } from './labels';
import { Panel,Portrait } from './Panel';
import type { Controls } from './scene';
import './office.css';

const tabs=[['all',t('كل الفريق'),<TeamOutlined/>],['human',t('الموظفون'),<UserOutlined/>],['agent',t('الإيجنتات'),<RobotOutlined/>]] as const;
const empty:Member[]=[];
function useSnapshot(){
  const [data,setData]=useState<Snapshot>(),[busy,setBusy]=useState(true),[error,fail]=useState(false);
  const [tick,bump]=useState(0);
  const reload=useCallback(()=>bump(i=>i+1),[]);
  useEffect(()=>{
    let dead=false,loading=false;
    const pull=async()=>{
      if(loading||document.hidden)return;
      setBusy(true);loading=true;
      try{
        const snapshot=await api<Snapshot>('/api/virtual-office',{dedupe:false});
        if(!Array.isArray(snapshot?.members))throw Error();
        if(!dead){setData(snapshot);fail(false);}
      }catch(e:any){
        if(!dead){
          fail(true);
          if([401,403,503].includes(e?.status))setData(undefined);
        }
      }finally{
        loading=false;if(!dead)setBusy(false);
      }
    };
    const onHidden=()=>{if(!document.hidden)void pull();};
    const timer=window.setInterval(pull,30000);
    document.addEventListener('visibilitychange',onHidden);void pull();
    return ()=>{dead=true;clearInterval(timer);document.removeEventListener('visibilitychange',onHidden);};
  },[tick]);
  return {data,busy,error,reload};
}
export default function OfficePage(){
  const {me}=useMe();
  if(!me)return <LoadingOutlined/>;
  if(!isManager(me)||!roleAllows(me,'team'))return <div role="alert">{t('المكتب متاح للإدارة فقط')}</div>;
  return <Workspace key={JSON.stringify([me.id,me.organization_id,me.role])}/>;
}
function Workspace(){
  const {data,busy,error,reload}=useSnapshot();
  const [group,scope]=useState('all'),[room,choose]=useState(''),[state,setState]=useState(''),[query,search]=useState('');
  const [selection,pick]=useState<string|null>(null),[expanded,expand]=useState(false),[flat,simplify]=useState(false);
  const [failed,unavailable]=useState(false),[ready,built]=useState(false),[filters,showFilters]=useState(false),[names,showNames]=useState(true);
  const [host,setHost]=useState<HTMLDivElement|null>(null),canvas=useRef<HTMLCanvasElement>(null),ctrl=useRef<Controls|null>(null);
  const motion=useMotion();
  const [playing,setPlaying]=useState(true);
  const animated=motion.enabled&&playing;
  const source=useMemo(()=>error?data?.members?.map(m=>({...m,state:'unknown' as State}))||empty:data?.members||empty,[data,error]);
  const {members,move}=usePlacement(source,animated&&!failed&&!flat&&!error,selection);
  const relocate=useCallback((id:string,target?:Room)=>{
    move(id,target);
    choose('');search('');setState('');pick(id);
    ctrl.current?.reset();
    if(matchMedia('(max-width:940px)').matches)
      requestAnimationFrame(()=>office.current?.querySelector('.vo-view')?.scrollIntoView({block:'start'}));
  },[move]);
  const list=useMemo(()=>members.filter(m=>(group==='all'||m.kind===group)&&(!room||getRoom(m)===room)&&(!state||m.state===state)
    &&[personName(m),m.name,position(m),roomNames[getRoom(m)]].join(' ').toLowerCase().includes(query.trim().toLowerCase())),[group,room,state,query,members]);
  const ids=useMemo(()=>new Set(list.map(m=>m.id)),[list]);
  const active=members.find(m=>m.id===selection);
  const simple=flat||failed;
  const showMap=members.length>0&&!simple;
  const office=useRef<HTMLDivElement>(null);
  const [info,describe]=useState(false);
  const reset=()=>{scope('all');choose('');setState('');search('');pick(null);};
  function select(m:Member,locate=false){
    pick(m.id);
    if(locate)ctrl.current?.focus(m.id);
    if(matchMedia('(max-width:940px)').matches)requestAnimationFrame(()=>{
      const pane=office.current?.querySelector<HTMLElement>('.vo-roster');
      if(!simple){office.current?.querySelector('.vo-view')?.scrollIntoView({block:'start'});return;}
      if(pane && (pane.getBoundingClientRect().top<0||pane.getBoundingClientRect().top>innerHeight*.58))pane.scrollIntoView({block:'start'});
    });
  }
  useEffect(()=>{
    if(!showMap||!host||!canvas.current)return;
    let dead=false;
    const div=host,node=canvas.current;
    import('./scene').then(({createOffice})=>{
      if(dead)return;
      ctrl.current=createOffice(div,node,()=>unavailable(true),relocate);
      built(true);
    }).catch(()=>{if(!dead)unavailable(true);});
    return ()=>{dead=true;ctrl.current?.dispose();ctrl.current=null;built(false);};
  },[showMap,host,relocate]);
  useEffect(()=>{
    if(ready)ctrl.current?.update(members,ids,active?.id||null,animated);
  },[ready,members,ids,active,animated]);
  useEffect(()=>{
    function escape(e:KeyboardEvent){
      if(e.key!=='Escape')return;
      if(info)describe(false);else if(active){pick(null);ctrl.current?.reset();}else expand(false);
    }
    window.addEventListener('keydown',escape);
    return ()=>window.removeEventListener('keydown',escape);
  },[info,active]);
  useEffect(()=>{if(selection&&!ids.has(selection))pick(null);},[ids,selection]);
  function toggleView(){
    if(failed)unavailable(false);
    simplify(!simple);
  }
  const head=<header className="vo-head">
    <div className="vo-head-name"><div className="vo-brandicon"><AppstoreOutlined/></div><div>
      <h2>{t('المكتب الافتراضي')}</h2>
      <div className="vo-time" title={t('تحديث كل ٣٠ ثانية')}>
        <i style={{background:error?'#e37d27':data?'#10ad89':'#9caec6'}}/>
        {data&&!error?t('تمت المزامنة'):t('آخر تحديث')} · <bdi>{stamp(data?.generatedAt,false)}</bdi>
      </div></div>
    </div>
    <div className="vo-tabs">{tabs.map(([key,label,icon])=><button key={key} aria-pressed={key===group} onClick={()=>{scope(key);pick(null);}}>
      {icon}{label}<b>{key==='all'?members.length:members.filter(m=>m.kind===key).length}</b></button>)}
    </div>
    <div className="vo-tools">
      <button aria-label={t('عن المكتب')} aria-expanded={info} title={t('عن المكتب')} onClick={()=>describe(!info)}><InfoCircleOutlined/></button>
      <button onClick={reload} aria-label={t('تحديث الآن')} title={t('تحديث الآن')} disabled={busy}><ReloadOutlined spin={busy}/></button>
      <button onClick={()=>expand(!expanded)} aria-label={expanded?t('تصغير المكتب'):t('توسيع المكتب')} title={expanded?t('تصغير المكتب'):t('توسيع المكتب')}>{expanded?<CompressOutlined/>:<ExpandOutlined/>}</button>
    </div>
    {info&&<p className="vo-help">{t('اسحب أي شخصية لغرفة أو اختار المكان من بطاقتها. الحركة داخل الخريطة عندك فقط. حالة العمل مأخوذة من النظام.')}</p>}
  </header>;
  const panel=<aside className={'vo-roster'+(active?' vo-open':'')}>
    {active?<Panel move={relocate} stage={showMap?host:null} key={active.id} m={active} close={()=>{pick(null);ctrl.current?.reset();}} focus={()=>{
      if(simple&&!failed)simplify(false);
      if(failed){pick(null);return;}
      ctrl.current?.focus(active.id);
      if(matchMedia('(max-width:940px)').matches)office.current?.querySelector('.vo-view')?.scrollIntoView({block:'start'});
    }} refresh={reload} stale={error}/>:
      <>
        <div className="vo-between"><h3>{t('فريق العمل')} <b>{list.length}</b></h3>
          <button className={room||state?'vo-on':''} aria-label={t('التصفية')} aria-expanded={filters} onClick={()=>showFilters(!filters)}><FilterOutlined/></button>
        </div>
        <label className="vo-search"><SearchOutlined/><input type="search" value={query} onChange={e=>search(e.target.value)} placeholder={t('ابحث بالاسم أو الدور')} aria-label={t('ابحث بالاسم أو الدور')}/></label>
        {filters&&<div className="vo-scope">
          <select value={room} onChange={e=>choose(e.target.value)} aria-label={t('كل الأقسام')}><option value="">{t('كل الأقسام')}</option>{rooms.map(v=><option key={v} value={v}>{roomNames[v]}</option>)}</select>
          <select value={state} onChange={e=>setState(e.target.value)} aria-label={t('كل الحالات')}><option value="">{t('كل الحالات')}</option>{Object.entries(states).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select>
        </div>}
        {(room||state||query)&&<button className="vo-reset" onClick={reset}>{t('مسح الفلاتر')}</button>}
        <div className="vo-list">
          {list.map(m=><button key={m.id} onClick={()=>select(m,true)}>
            <Portrait m={m}/><div><strong>{personName(m)}{m.kind==='agent'&&<small>AI</small>}</strong><span>{position(m)}</span></div>
            <span className="vo-list-state" title={states[m.state]}><i style={{background:colors[m.state]}}/>{states[m.state]}</span>
          </button>)}
          {!list.length&&<p>{t('لا توجد نتائج مطابقة')}</p>}
        </div>
      </>}
  </aside>;
  const roomGrid=<div className="vo-rooms">{rooms.map(zone=>{
    const people=list.filter(m=>getRoom(m)===zone);
    if(!people.length)return null;
    return <section key={zone}><h3>{roomNames[zone]} <b>{people.length}</b></h3>
      {people.map(m=><button className={active?.id===m.id?'vo-on':''} key={m.id} onClick={()=>select(m)}>
        <Portrait m={m}/><span>{personName(m)}</span><small>{states[m.state]}</small></button>)}</section>;
  })}</div>;
  return <div ref={office} className={'vo-office'+(expanded?' vo-wide':'')} dir={isEn?'ltr':'rtl'}>
    {head}
    {data&&(error||data.partial||failed)&&<div className="vo-alert" role="status">
      {error?t('تعذّرت المزامنة. بيانات العرض قديمة.'):data.partial?t('بعض بيانات النشاط غير متاحة.'):''} {failed?t('العرض المبسّط مفعّل لعدم توفر الرسوم ثلاثية الأبعاد.'):''}
    </div>}
    {!data||members.length===0?<section className="vo-empty" role="status">
      {busy?<LoadingOutlined/>:error?t('تعذّر فتح المكتب، حاول مرة أخرى.'):t('لا توجد بيانات متاحة للفريق')}
      {!busy&&<button onClick={reload}>{t('إعادة المحاولة')}</button>}
    </section>:<div className="vo-main">
      <div className="vo-view">
        <div className="vo-float">
          <button onClick={toggleView} aria-label={simple?t('عرض الخريطة'):t('عرض حسب الغرف')} title={simple?t('عرض الخريطة'):t('عرض حسب الغرف')}>{simple?<EnvironmentOutlined/>:<AppstoreOutlined/>}{simple?t('عرض الخريطة'):t('عرض حسب الغرف')}</button>
          {!simple&&!active&&<span className="vo-drag-tip">{t('اسحب أي شخصية لغرفة')}</span>}
          {!simple&&<button aria-label={names?t('إخفاء الأسماء'):t('إظهار الأسماء')} onClick={()=>showNames(!names)}>{names?<EyeOutlined/>:<EyeInvisibleOutlined/>}</button>}
        </div>
        {simple?roomGrid:<div ref={setHost} className={'vo-stage'+(names?'':' vo-no-names')+(ready?' vo-ready':'')}>
          <canvas ref={canvas} aria-label={t('خريطة المكتب')}/>
          {rooms.map(zone=><span data-zone={zone} key={zone}>{roomNames[zone]}</span>)}
          {members.map(m=><button data-person={m.id} data-resting={m.breakInfo?.phase==='active'?'true':undefined} key={m.id} aria-label={personName(m)+' · '+states[m.state]} aria-pressed={active?.id===m.id}
            onClick={()=>select(m,matchMedia('(max-width:940px)').matches)} title={personName(m)+' · '+position(m)+' · '+states[m.state]}>
            <i style={{background:colors[m.state]}}/><span>{personName(m).split(' ')[0]}</span>{m.kind==='agent'&&<b>AI</b>}
          </button>)}
          {!ready&&<div className="vo-empty"><LoadingOutlined/>{t('جاري تجهيز المكتب')}</div>}
        </div>}
        {!list.length&&<button className="vo-none" onClick={reset}>{t('لا توجد نتائج مطابقة')} · {t('مسح الفلاتر')}</button>}
        {!simple&&<div className="vo-zoom">
          <button className="vo-play" disabled={motion.reduced} onClick={()=>{
            if(!motion.enabled){motion.toggle();setPlaying(true);}
            else setPlaying(v=>!v);
          }} aria-pressed={animated}
            title={animated?t('إيقاف الحركة'):t('تشغيل الحركة')} aria-label={animated?t('إيقاف الحركة'):t('تشغيل الحركة')}>
            {animated?<PauseCircleOutlined/>:<PlayCircleOutlined/>}
          </button>
          <button onClick={()=>ctrl.current?.zoom(1.26)} title={t('تكبير الخريطة')} aria-label={t('تكبير الخريطة')}><PlusOutlined/></button>
          <button onClick={()=>ctrl.current?.zoom(1/1.26)} title={t('تصغير الخريطة')} aria-label={t('تصغير الخريطة')}><MinusOutlined/></button>
          <button onClick={()=>ctrl.current?.reset()} title={t('إعادة توسيط الخريطة')} aria-label={t('إعادة توسيط الخريطة')}><AimOutlined/></button>
        </div>}
        <div className="vo-legend">{(Object.keys(states) as State[]).filter(s=>members.some(m=>m.state===s)).map(s=><button key={s} aria-pressed={state===s} onClick={()=>{setState(s===state?'':s);pick(null);}}>
          <i style={{background:colors[s]}}/>{states[s]}</button>)}</div>
      </div>{panel}
    </div>}
  </div>;
}
