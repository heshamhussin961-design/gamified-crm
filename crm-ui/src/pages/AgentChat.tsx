import { companyBrand } from '../companyBrand';
import {useEffect,useRef,useState} from 'react';
import {Alert,Avatar,Button,Card,Drawer,Input,InputNumber,Select,Space,Tag,Typography,Upload} from 'antd';
import {PaperClipOutlined,SendOutlined} from '@ant-design/icons';
import {api} from '../api';
import {useMe} from '../me';
import {PageTitle} from '../hooks';
import {AgentMessageText} from '../components/AgentMessageText';
import {TeamChatReceipt} from '../components/TeamChatReceipt';
import {ChatAccountAction,type ChatAction} from '../components/ChatAccountAction';
import {personaRequest,recoverPersonaRequest} from '../personaRequest';
import {LegacyAgentChatPage} from './LegacyAgentChat';
import './CompanyAgentChat.css';

const agents=[['barq',companyBrand.coordinator_name,'تنسيق الفريق','⚡'],['yusuf','يوسف','المبيعات','💬'],['salma','سلمى','بحث الشركات','🔎'],['mirna','ميرنا','التسويق','📣'],['mustafa','مصطفى','الأمان','🛡️'],['mahmoud','الحاج محمود','الحسابات','🧮'],['layla','ليلى','العقود','⚖️'],['dareen','دارين','التصميم','🎨'],['noor','نور','الدعم','🎧'],['hana','هنا','التحليل','📊'],['farah','فرح','المشاريع','📋']];
type Msg={role:string;content:string;workflow_id?:string;image?:string;image_url?:string;choices?:string[];q?:string;cost_usd?:number;action?:ChatAction};

export function AgentChatPage(){
  const {me}=useMe();
  return me && ['owner','admin','manager','accountant'].includes(me.role) ? <CompanyAgentChatPage/> : <LegacyAgentChatPage/>;
}

function CompanyAgentChatPage(){
  const {me}=useMe();const [persona,setPersona]=useState('barq'),[msgs,setMsgs]=useState<Msg[]>([]),[text,setText]=useState('');
  const [file,setFile]=useState<{name:string,b64:string,mime:string}|null>(null),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[error,setError]=useState('');
  const [usage,setUsage]=useState<any>(null),[cap,setCap]=useState<number|null>(1),[health,setHealth]=useState<any>(null),[jobs,setJobs]=useState<any[]>([]),[selectedJob,setSelectedJob]=useState<string>();
  const box=useRef<HTMLDivElement>(null);const active=agents.find(a=>a[0]===persona)!;
  const page=useRef<HTMLDivElement>(null);const [settingsOpen,setSettingsOpen]=useState(false);
  const allowed=agents.filter(a=>me?.role==='accountant'?['barq','mahmoud'].includes(a[0]):me?.role==='manager'?a[0]!=='mahmoud':true);
  async function refresh(){
    const h=await api<any>('/api/agent/workflows/readiness');setHealth(h);
    const j=await api<any>('/api/agent/workflows');setJobs(j.workflows || []);
    if(['owner','admin'].includes(me?.role || '')){const u=await api<any>('/api/agent/usage');setUsage(u);setCap(u.cap);}
  }
  useEffect(()=>{void refresh().catch(e=>setError(e.message));},[me?.id]);
  useEffect(()=>{let alive=true;setLoading(true);setError('');setMsgs([]);setFile(null);setText('');
    recoverPersonaRequest(me?.id || '',persona).then(r=>{if(alive&&r&&['running','needs_review'].includes(r.status))setError('في طلب سابق لسه نتيجته غير مؤكدة؛ راجع حالته قبل إرسال طلب جديد');return api<any>(`/api/agent/persona-history?persona=${persona}`);}).then(r=>{if(alive)setMsgs(r.messages || []);}).catch(e=>{if(alive)setError(e.message);}).finally(()=>{if(alive)setLoading(false);});
    return()=>{alive=false;};},[persona]);
  useEffect(()=>{if(box.current)box.current.scrollTop=box.current.scrollHeight;},[msgs,busy]);
  useEffect(()=>{
    const element=page.current;if(!element)return;
    const content=element.closest('.ant-layout-content');const shell=content?.parentElement;
    if(shell)shell.scrollTop=0;
    const resize=()=>{
      const viewport=window.visualViewport;
      const bottom=(viewport?.height || window.innerHeight)+(viewport?.offsetTop || 0);
      const nav=document.querySelector('.bottom-nav')?.getBoundingClientRect();
      let padding=0;let ancestor=element.parentElement;
      while(ancestor&&ancestor!==shell){const style=getComputedStyle(ancestor);padding+=(parseFloat(style.paddingBottom)||0)+(parseFloat(style.marginBottom)||0);ancestor=ancestor.parentElement;}
      padding=Math.max(12,padding);
      const end=nav&&nav.height>0?Math.min(bottom-padding,nav.top-12):bottom-padding;
      element.style.height=`${Math.max(180,end-element.getBoundingClientRect().top)}px`;
    };
    const observer=new ResizeObserver(resize);if(shell)observer.observe(shell);
    const wrapper=element.closest('.page-fade');wrapper?.addEventListener('animationend',resize);
    const nav=document.querySelector('.bottom-nav');if(nav)observer.observe(nav);
    resize();window.addEventListener('resize',resize);
    window.visualViewport?.addEventListener('resize',resize);window.visualViewport?.addEventListener('scroll',resize);
    return()=>{observer.disconnect();wrapper?.removeEventListener('animationend',resize);window.removeEventListener('resize',resize);window.visualViewport?.removeEventListener('resize',resize);window.visualViewport?.removeEventListener('scroll',resize);};
  },[]);
  async function ask(q=text,choice?:string){
    if(!q.trim()||busy||loading)return;setBusy(true);setError('');
    const safeQuestion=q.trim().replace(/(?:باس\s*و[رو]د|باسورد|باسوورد|كلم[ةه]\s*(?:ال)?(?:سر|مرور)|pass(?:word|wd|code)|\bpwd\b)[\s\S]*/i,'[بيانات الدخول مخفية؛ تُكتب في الخانة المخصصة]');
    const body={persona,message:safeQuestion,...(choice?{image_choice:choice}:{}),...(file?{file:file.b64,mime_type:file.mime}:{})};
    try {
      const r=await personaRequest(me?.id || '',body);
      const history=await api<any>(`/api/agent/persona-history?persona=${persona}`);
      setMsgs(history.messages || [...msgs,{role:'user',content:safeQuestion},{role:'assistant',content:r.reply,...r}]);setText('');if(!r.choices?.length)setFile(null);
      await refresh();
    }catch(e:any){setError(e.message || 'تعذر إكمال الطلب؛ النتيجة غير مؤكدة');}
    finally{setBusy(false);}
  }
  return <div ref={page} className="company-chat-page">
    <div className="company-chat-title"><PageTitle title={`فريق ${companyBrand.company_name} — المساعد`} extra={<Button onClick={()=>setSettingsOpen(true)}>الإعدادات وسجل التكليفات</Button>}/></div>
    <Space wrap className="company-chat-status">
      <Tag color={health?.worker?.available?'green':'gold'}>{health?.worker?.available?'عامل الفريق متصل':'بنراجع اتصال عامل الفريق'}</Tag>
      <Tag color={health?.openai_configured?'green':'gold'}>{health?.openai_configured?'ChatGPT · OpenAI':'المساعدون في انتظار تفعيل خدمة الذكاء الاصطناعي'}</Tag>
    </Space>
    <div className="company-chat-tabs" role="tablist" aria-label="الإيجنتات">
      {allowed.map(a=><Button key={a[0]} role="tab" aria-selected={persona===a[0]} type={persona===a[0]?'primary':'default'} disabled={busy} onClick={()=>{if(persona!==a[0]){setLoading(true);setPersona(a[0]);}}}>{a[3]} {a[1]} · {a[2]}</Button>)}
    </div>
    <select className="company-chat-agent-select" aria-label="اختار الإيجنت" value={persona} disabled={busy} onChange={e=>{setLoading(true);setPersona(e.target.value);}}>{allowed.map(a=><option key={a[0]} value={a[0]}>{a[3]} {a[1]} · {a[2]}</option>)}</select>
    {error&&<Alert type="error" showIcon message={error} action={<Button size="small" onClick={async()=>{try{const r=await recoverPersonaRequest(me?.id || '',persona);const h=await api<any>(`/api/agent/persona-history?persona=${persona}`);setMsgs(h.messages || []);setError(r&&['running','needs_review'].includes(r.status)?'الطلب لسه غير مؤكد؛ لم يتكرر إرساله':r?.response?.error || '');}catch(e:any){setError(e.message);}}}>راجع الطلب السابق</Button>} style={{marginBottom:12}}/>}
    <Card className="company-chat-card" title={`${active[3]} ${active[1]} · ${active[2]}`}>
      <div ref={box} className="company-chat-messages" role="log" tabIndex={0} aria-label={`محادثة ${active[1]}`}>
        {loading&&<p>بنحمّل المحادثة المحفوظة…</p>}
        {!loading&&!msgs.length&&<p>اطلب شغلك من {active[1]} مباشرة، أو قول «خلي سلمى تبحث عن شركة» أو «خلي الحاج محمود يحسب…»</p>}
        {msgs.map((m,i)=><div key={i} style={{display:'flex',gap:8,marginBottom:14,flexDirection:m.role==='user'?'row-reverse':'row'}}>
          <Avatar style={{flexShrink:0}}>{m.role==='user'?'👤':active[3]}</Avatar>
          <div style={{minWidth:0,maxWidth:'88%',padding:'12px 16px',borderRadius:18,background:m.role==='user'?'var(--bubble-in)':'rgba(37,99,235,.16)'}}>
            <div style={{whiteSpace:'pre-wrap'}}><AgentMessageText text={m.content}/></div>
            {(m.image_url||m.image)&&<a href={m.image_url||m.image} target="_blank" rel="noopener noreferrer"><img src={m.image_url||m.image} alt="الصورة التي أنشأها المساعد" style={{maxWidth:'100%',maxHeight:500,borderRadius:12,marginTop:10}}/></a>}
            {m.choices&&<Space wrap style={{marginTop:8}}>{m.choices.map(c=><Button key={c} disabled={busy} onClick={()=>ask(m.q || text,c)}>{c==='new'?'توليد صورة جديدة':'صورة محفوظة'}</Button>)}</Space>}
            {m.workflow_id&&<TeamChatReceipt id={m.workflow_id}/>}
            {m.action&&<ChatAccountAction action={m.action} onBusy={setBusy} onCompleted={async()=>{const h=await api<any>(`/api/agent/persona-history?persona=${persona}`);setMsgs(h.messages || []);}}/>}
            {Boolean(m.cost_usd)&&<Typography.Text type="secondary">التكلفة التقديرية {Number(m.cost_usd).toFixed(3)}$</Typography.Text>}
          </div>
        </div>)}
        {busy&&<p aria-live="polite">{active[1]} شغال على طلبك…</p>}
      </div>
      <div className="company-chat-composer"><Input.TextArea aria-label="اكتب رسالتك" value={text} maxLength={4000} autoSize={{minRows:2,maxRows:4}} disabled={busy||loading} onChange={e=>setText(e.target.value)} placeholder={`اسأل ${active[1]}…`}/>
      <Space wrap style={{marginTop:8}}>
        <Button aria-label="إرسال" type="primary" icon={<SendOutlined/>} loading={busy} disabled={!text.trim()||loading} onClick={()=>ask()}>إرسال</Button>
        {['owner','admin','manager'].includes(me?.role || '')&&<Button disabled={busy||loading} onClick={()=>ask('افتح نموذج إنشاء حساب موظف')}>إنشاء حساب موظف</Button>}
        <Upload showUploadList={false} accept="image/png,image/jpeg,image/webp,application/pdf" disabled={busy} beforeUpload={f=>{if(f.size>10000000){setError('المرفق أكبر من 10 ميجابايت');return false;}const reader=new FileReader();reader.onload=()=>setFile({name:f.name,mime:f.type,b64:String(reader.result).split(',')[1]});reader.readAsDataURL(f);return false;}}><Button icon={<PaperClipOutlined/>} disabled={busy}>صورة أو PDF</Button></Upload>
        {file&&<Tag closable onClose={()=>setFile(null)}>{file.name}</Tag>}
      </Space>
      </div>
    </Card>
    <Drawer title="الإعدادات وسجل التكليفات" open={settingsOpen} onClose={()=>setSettingsOpen(false)} width={560}>
      <Space wrap style={{marginBottom:16}}>
        {usage&&<span>استهلاك اليوم التقديري {Number(usage.spent).toFixed(3)}$ من {usage.cap}$</span>}
        {me?.role==='owner'&&<><InputNumber aria-label="حد صرف الإيجنتات اليومي بالدولار" min={0} max={50} value={cap} onChange={setCap}/><Button disabled={busy} onClick={async()=>{try{await api('/api/agent/usage/cap',{method:'PUT',body:{cap}});await refresh();}catch(e:any){setError(e.message);}}}>حفظ حد الصرف</Button></>}
      </Space>
    <Card title="سجل تكليفات الفريق" extra={<Button onClick={()=>refresh().catch(e=>setError(e.message))}>تحديث</Button>}>
      <Select aria-label="اختار تكليف سابق" style={{width:'100%'}} placeholder="اختار تكليف لعرض المسؤولين والنتائج" value={selectedJob} onChange={setSelectedJob} options={jobs.map(j=>({value:j.id,label:j.instruction}))}/>
      {selectedJob&&<TeamChatReceipt id={selectedJob}/>}
    </Card>
    </Drawer>
  </div>;
}
