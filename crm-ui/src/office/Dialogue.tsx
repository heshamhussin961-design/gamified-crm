import {t} from '../i18n';
import './dialogue.css';

const names:Record<string,string>={barq:t("برق"),yusuf:t("يوسف"),salma:t("سلمى"),mirna:t("ميرنا"),mustafa:t("مصطفى"),mahmoud:t("الحاج محمود"),layla:t("ليلى"),dareen:t("دارين"),noor:t("نور"),hana:t("هنا"),farah:t("فرح")};

export function partners(persona:string,role?:string){
  const allowed=Object.keys(names).filter(id=>{
    if(role==='owner'||role==='admin')return true;
    if(role==='accountant')return id==='barq'||id==='mahmoud';
    return role==='manager'&&id!=='mahmoud';
  });
  return allowed.includes(persona)?allowed.filter(id=>id!==persona):[];
}

export function Partner({options,value,change,disabled}:{
  options:string[];value:string;change:(s:string)=>void;disabled:boolean;
}){
  if(!options.length)return null;
  return <label className="vo-peer">
    <span>{t("يتواصل مع")}</span>
    <select data-peer="" value={value} disabled={disabled} onChange={e=>change(e.currentTarget.value)}>
      <option value="">{t("معايا بس")}</option>
      {options.map(id=><option value={id} key={id}>{names[id]}</option>)}
    </select>
  </label>;
}

export type TurnStep={
  step_key?:string;agent?:string;depends_on?:string[];status:string;title:string;
  output?:{reply?:string;partial?:boolean};completed_at?:string;
};
export type Origin={agent:string;targets:string[]};
type Conversation={chat_origin?:Origin;steps?:TurnStep[];status:string};
function known(id:unknown):id is string{
  return typeof id==='string'&&Object.prototype.hasOwnProperty.call(names,id);
}
function replied(s?:TurnStep){
  return !!s&&s.status==='succeeded'&&!s.output?.partial&&
    typeof s.output?.reply==='string'&&!!s.output.reply.trim();
}

// A running worker is not a read receipt. Only a completed answer dependent
// on the persisted message proves that it was handed to the next step.
export function dialogueRows(task:Conversation){
  const origin=task.chat_origin;
  if(!origin||!known(origin.agent)||!Array.isArray(origin.targets)||origin.targets.length!==1)return null;
  const from=origin.agent,to=origin.targets[0];
  if(!known(to)||to===from)return null;
  const steps=Array.isArray(task.steps)?task.steps:[];
  const find=(id:string,owner:string)=>steps.find(s=>s?.step_key===id&&s.agent===owner);
  const first=find('request',from),answer=find('draft',to),review=find('review',from);
  if(steps.length&&(!first||!answer||!review))return null;
  const rows=[
    {id:'request',a:from,b:to,step:first,prev:undefined},
    {id:'draft',a:to,b:from,step:answer,prev:first},
    {id:'review',a:from,b:to,step:review,prev:answer},
  ];
  return rows;
}

export function Dialogue({task}:{task:Conversation}){
  const rows=dialogueRows(task);
  if(!rows)return null;
  const pending=['queued','waiting','planning','running'].includes(task.status);
  return <section data-dialogue="" className="bq-dialogue" aria-label={t("حوار الفريق")}>
    <strong>{t("حوار الفريق")}</strong>
    <div role="log" aria-live="polite" aria-relevant="additions text">
      {rows.map(({step,prev,a,b,id})=>{
        if(!step&&id!=='request')return null;
        const ready=replied(step);
        const received=!!(ready&&replied(prev)&&prev?.step_key&&Array.isArray(step?.depends_on)&&step.depends_on.includes(prev.step_key));
        const state=received?(t("استلم وردّ")):
          ready?(id==='request'?(t("اتسجّلت الرسالة")):(t("اتسجّل الرد"))):
          step?.output?.partial?(t("رد جزئي")):
          !pending||['failed','blocked','cancelled','needs_review'].includes(step?.status||'')?
            (t("مفيش رد مؤكّد")):
          step?.status==='running'?(t("قيد التنفيذ")):(t("في الانتظار"));
        return <article key={id} data-turn={id} data-received={received} data-ready={ready}>
          <div><b>{names[a]} {id==='review'?(t("· مراجعة")):(t("إلى"))+' '+names[b]}</b>
            <small>{state}</small></div>
          {typeof step?.output?.reply==='string'&&step.output.reply&&<p dir="auto">{step.output.reply}</p>}
        </article>;
      })}
    </div>
  </section>;
}
