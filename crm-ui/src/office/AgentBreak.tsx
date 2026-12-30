import {useRef,useState} from 'react';
import {CoffeeOutlined,LoadingOutlined} from '@ant-design/icons';
import {api} from '../api';
import {isEn,t} from '../i18n';
import type {BreakInfo} from './types';

function endTime(until?:string){
  if(!until || !Number.isFinite(Date.parse(until)))return '';
  return new Intl.DateTimeFormat(isEn?'en-GB':'ar-EG',{
    timeZone:'Asia/Dubai',hour:'2-digit',minute:'2-digit',hour12:true,
  }).format(new Date(until));
}

interface Props {
  persona:string;
  info:BreakInfo;
  mayManage:boolean;
  onChange:(next:BreakInfo)=>void;
  refresh:()=>void;
}

export function AgentBreak({persona,info,mayManage,onChange,refresh}:Props){
  const [minutes,setMinutes]=useState(10);
  const [confirm,ask]=useState(false);
  const [busy,setBusy]=useState(false);
  const [notice,notify]=useState('');
  const sending=useRef(false);
  const ready=info.phase==='ready',pending=info.phase==='pending';
  const manage=mayManage&&info.canManage===true;
  if(ready&&!manage)return null;
  const until=endTime(info.until);
  const action=ready?t('تحديد استراحة للإيجنت'):pending?t('إلغاء طلب الاستراحة'):t('إنهاء الاستراحة الآن');
  async function apply(){
    if(!manage||sending.current||!confirm)return;
    sending.current=true;setBusy(true);notify('');
    try{
      const next=await api<BreakInfo>('/api/virtual-office/break',{method:'POST',body:{agent:persona,minutes:ready?minutes:0}});
      if(!next||!['active','pending','ready'].includes(next.phase))throw new Error();
      onChange(next);
    }catch{
      notify(t('تعذّر تأكيد التغيير. راجع حالة الاستراحة قبل المحاولة مجددًا.'));
    }finally{
      sending.current=false;setBusy(false);ask(false);refresh();
    }
  }
  return <div className={'vo-rest'+(ready&&!confirm?'':' vo-rest-open')}>
    {!ready&&<div role="status">
      <strong><CoffeeOutlined aria-hidden/>{pending?t('بعد انتهاء المهمة الحالية'):t('استراحة فعلية')}</strong>
      {pending&&info.minutes&&<small>{t('مدة الراحة {0} دقيقة',info.minutes)}</small>}
      {!pending&&until&&<small>{t('العودة بتوقيت دبي')} <bdi>{until}</bdi></small>}
      <p>{t('المهام الجديدة هتستنى لحد ما الإيجنت يرجع.')}</p>
    </div>}
    {manage&&(confirm?<div role="group" aria-label={action}>
      {ready&&<label><span>{t('مدة الاستراحة')}</span><select disabled={busy} value={minutes}
        onChange={e=>setMinutes(Number(e.target.value))}>
        {[5,10,15,30].map(value=><option key={value} value={value}>{t('{0} دقيقة',value)}</option>)}
      </select></label>}
      <p>{ready?t('هيكمّل شغله الحالي الأول، والمهام الجديدة هتستنى لحد ما يرجع.'):
        pending?t('تلغي طلب الراحة وتسمح باستلام مهام جديدة؟'):t('ينهي الراحة ويرجع للمهام المنتظرة دلوقتي؟')}</p>
      <div className="vo-rest-actions">
        <button disabled={busy} onClick={()=>ask(false)}>{t('تراجع')}</button>
        <button className="vo-primary" disabled={busy} onClick={apply}>
          {busy&&<LoadingOutlined/>}{ready?t('تأكيد الاستراحة'):pending?t('تأكيد الإلغاء'):t('تأكيد العودة')}
        </button>
      </div>
    </div>:<button type="button" aria-label={action} onClick={()=>{notify('');ask(true);}}>
      {ready&&<CoffeeOutlined aria-hidden/>}{action}
    </button>)}
    {notice&&<small role="alert">{notice}</small>}
  </div>;
}
