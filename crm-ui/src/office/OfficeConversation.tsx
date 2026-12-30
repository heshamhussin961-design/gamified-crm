import {useEffect, useRef, useState, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {AudioOutlined, CloseOutlined, LoadingOutlined, SendOutlined, PauseOutlined} from '@ant-design/icons';
import {isEn,t,lang} from '../i18n';
import {useDictation} from './useDictation';
import {Partner,partners} from './Dialogue';
import {personaRequest} from '../personaRequest';

type Props={
  actor:string; organization?:string|null; persona:string; role?:string; name:string; stage?:HTMLElement|null;
  focus:()=>void; refresh:()=>void;
  trackedId?:string; track:(id?:string)=>void; children?:ReactNode;
};
type Turn={question:string; answer:string; more:boolean;workflowId?:string};

const issues={
  denied:t('اسمح بالمايك من إعدادات الموقع أو اكتب رسالتك.'),
  silent:t('ما سمعتش كلام واضح. جرّب تاني.'),
  network:t('خدمة الإملاء مش متصلة. اكتب رسالتك أو جرّب تاني.'),
  unavailable:t('تعذّر تشغيل المايك. راجع إعدادات الميكروفون.'),
  unsupported:t('الإملاء مش متاح هنا. استخدم مايك لوحة المفاتيح أو اكتب رسالتك.'),
};
const states={starting:t('بفتح المايك…'),listening:t('بسمعك…'),stopping:t('بحوّل كلامك لنص…')};
const micNote=t('الإملاء بيستخدم خدمة المتصفح اللي ممكن تعالج الصوت أونلاين.');
const join=(a:string,b:string)=>[a.trimEnd(),b].filter(Boolean).join(' ');

export function OfficeConversation({actor,organization,persona,role,name,stage,focus,refresh,trackedId,track,children}:Props){
  const [draft,write]=useState(''), [pending,wait]=useState(''), [notice,notify]=useState('');
  const [peer,choose]=useState('');
  const options=partners(persona,role);
  const target=options.includes(peer)?peer:'';
  const [turns,update]=useState<Turn[]>([]);
  const chat=useRef<HTMLDivElement>(null);
  const active=useRef(true), sending=useRef(false);
  useEffect(()=>{active.current=true;return ()=>{active.current=false;};},[]);
  useEffect(()=>{
    if(chat.current)chat.current.scrollTop=chat.current.scrollHeight;
  },[turns,pending]);
  const [locale,setLocale]=useState<'ar-EG'|'en-US'>(isEn?'en-US':'ar-EG');
  const [dismissed,dismiss]=useState(false);
  const mic=useDictation({onText:text=>write(old=>join(old,text)),locale});
  const live=mic.phase==='idle'?'':states[mic.phase];
  const words=mic.interim?join(draft,mic.interim):draft;
  const micLabel=live?t('إيقاف الإملاء'):t('إملاء بالمايك');
  const last=turns[turns.length-1];
  const tracked=trackedId&&turns.find(turn=>turn.workflowId===trackedId);
  const waiting=t('بيجهّز الرد…');
  const bubble=live||(pending?waiting:notice||draft?'':last?.answer);
  async function submit(){
    const question=draft.trim().replace(/(?:باس\s*و[رو]د|باسورد|باسوورد|كلم[ةه]\s*(?:ال)?(?:سر|مرور)|pass(?:word|wd|code)|\bpwd\b)[\s\S]*/i,t('[بيانات الدخول مخفية؛ تُكتب في الخانة المخصصة]'));
    if(live||!question||draft.length>4000||sending.current)return;
    sending.current=true;
    notify('');wait(question);
    if(stage)focus();
    try{
      const result=await personaRequest(actor,{persona,message:question,...(target?{direct_target:target}:{}),language:lang},...(organization?[organization]:[]));
      if(!active.current)return;
      const answer=typeof result?.reply==='string'?result.reply.trim():'';
      const more=!!(result?.choices?.length||result?.action||result?.image||result?.options?.length||result?.records?.length||result?.confirmations?.length);
      const text=answer||(result?.workflow_id?t('اتسجّلت المهمة في الشات'):t('راجع نتيجة الرسالة في المحادثة الكاملة'));
      const workflowId=typeof result?.workflow_id==='string'&&/^[a-z0-9_-]{1,128}$/i.test(result.workflow_id)
        ?result.workflow_id:undefined;
      update(old=>[...old.slice(-9),{question,answer:text,more,workflowId}]);
      if(workflowId)track(workflowId);
      else if(trackedId&&!turns.slice(-9).some(turn=>turn.workflowId===trackedId))track();
      write('');choose('');
      if(result?.workflow_id)refresh();
    }catch(err:any){
      if(active.current)notify(err?.status===403?t('المحادثة غير متاحة لصلاحياتك'):t('تعذّر تأكيد الإرسال. راجع الشات قبل المحاولة مرة تانية.'));
    }finally{
      if(active.current){wait('');sending.current=false;}
    }
  }
  return <div className="vo-talk">
    {stage&&bubble&&createPortal(<div className="vo-balloon" aria-hidden="true" dir="auto"><span>{bubble}</span></div>,stage)}
    <div className="vo-dialog" ref={chat} role="log" aria-label={t('محادثة مع {0}',name)}>
      {turns.map(({question,answer,more,workflowId},i)=><div key={i}>
        <p className="vo-question" dir="auto">{question}</p>
        <p className="vo-answer" dir="auto">{answer}</p>
        {workflowId&&<button type="button" className="vo-track" aria-expanded={trackedId===workflowId}
          onClick={()=>track(trackedId===workflowId?undefined:workflowId)}>
          {trackedId===workflowId?t('إخفاء المتابعة'):t('متابعة هذه المهمة')}
        </button>}
        {more&&<small>{t('كمّل الخطوة دي في المحادثة الكاملة')}</small>}
      </div>)}
      {pending&&<div><p className="vo-question" dir="auto">{pending}</p><p className="vo-answer"><LoadingOutlined/> {waiting}</p></div>}
    </div>
    {tracked&&<div className="vo-tracked">
      <strong dir="auto">{tracked.question}</strong>
      {children}
    </div>}
    <form onSubmit={e=>{e.preventDefault();void submit();}}>
      <Partner options={options} value={target} change={choose} disabled={!!pending||!!live}/>
      <textarea maxLength={4000} value={words} disabled={!!pending} readOnly={!!live} rows={2} dir="auto"
        aria-label={t('رسالتك إلى {0}',name)} placeholder={t('اسأل {0}…',name)}
        onChange={e=>{write(e.target.value);notify('');dismiss(true);}}/>
      <div className="vo-compose">
        <button type="button" className={'vo-mic'+(live?' vo-mic-on':'')} aria-pressed={!!live}
          aria-label={micLabel} title={live?micLabel:micNote} disabled={!!pending||mic.phase==='stopping'}
          onClick={()=>{
            if(live){mic.stop();return;}
            notify('');dismiss(false);
            if(stage&&mic.supported)focus();
            mic.start();
          }}>
          {live?<PauseOutlined/>:<AudioOutlined/>}{live?t('إيقاف'):t('مايك')}
        </button>
        {live?<button type="button" aria-label={t('إلغاء الإملاء')} onClick={mic.cancel}><CloseOutlined/></button>:
          <select aria-label={t('لغة الإملاء')} value={locale} disabled={!!pending}
            onChange={e=>setLocale(e.target.value==='ar-EG'?'ar-EG':'en-US')}>
            <option value="ar-EG">{t('عربي')}</option><option value="en-US">EN</option>
          </select>}
        <button className="vo-primary" aria-label={t('إرسال للإيجنت')} title={t('إرسال للإيجنت')} type="submit" disabled={!draft.trim()||!!pending||!!live||draft.length>4000}>
          {pending?<LoadingOutlined/>:<SendOutlined/>}
        </button>
      </div>
    </form>
    <small role="status" className="vo-hint">
      {live||(notice?notice:draft.length>4000?t('اختصر الرسالة إلى ٤٠٠٠ حرف قبل الإرسال.'):
        mic.issue&&!dismissed?issues[mic.issue]:draft?t('راجع النص واضغط إرسال') : !pending&&!last?micNote:'')}
    </small>
  </div>;
}
