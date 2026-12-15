import {useEffect,useState,useRef} from 'react';
import {Alert,Button,Drawer,Empty,Form,Input,InputNumber,Modal,Progress,Select,Spin,Tag} from 'antd';
import {ArrowRightOutlined,PlusOutlined,ReloadOutlined,PrinterOutlined,TeamOutlined} from '@ant-design/icons';
import {useNavigate} from 'react-router';
import {PAY_METHOD,opts} from '../labels';
import {api} from '../api';
import {lang,t} from '../i18n';
import {useMe} from '../me';
import {personaRequest} from '../personaRequest';
import {deskRoles,deskNames} from '../siteDesks';
import {SiteFollowup} from './SiteFollowup';
import './Construction.css';

const en=lang==='en';
const labels:Record<string,string>={
 method:t("طريقة الدفع"),cash_out:t("المدفوع فعليًا"),cash_net:t("صافي التدفق النقدي"),
 title:t("البيان"),client:t("العميل أو المالك"),site:t("عنوان الموقع"),
 engineer:t("المهندس المسؤول"),staff:t("حساب موظف الموقع"),
 qty:t("الكمية"),rate:t("سعر الوحدة"),cost:t("تكلفة الوحدة المقدرة"),
 status:t("الحالة"),progress:t("الإنجاز %"),date:t("التاريخ"),due:t("الموعد"),
 retention:t("نسبة الاحتجاز %"),person:t("المسؤول أو الجهة"),
 notes:t("التفاصيل"),unit:t("وحدة القياس"),count:t("عدد العمال"),amount:t("المبلغ بالدرهم"),
 open:t("مفتوح"),closed:t("مغلق"),pending:t("بانتظار القرار"),submitted:t("تم التقديم"),approved:t("معتمد"),rejected:t("مرفوض"),won:t("فوز"),lost:t("خسارة"),initial:t("استلام ابتدائي"),final:t("استلام نهائي"),
 bid:t("إجمالي عرض الكميات"),contract:t("العقد بعد التغييرات"),
 budget:t("تكلفة البنود المقدرة"),change:t("التغيير المعتمد"),costTotal:t("التكلفة الفعلية"),certified:t("إجمالي المستخلصات"),
 dueNet:t("صافي المستحق من العميل"),held:t("الاحتجاز المتبقي"),paid:t("المحصّل من العميل"),
 stock:t("قيمة المخزون"),subdue:t("مستحق لمقاولي الباطن"),forecast:t("الربح التقديري"),remaining:t("باقي قيمة العقد")};
const groups=[t("التعاقد والتسعير"),t("تنفيذ الموقع"),t("التوريد والباطن"),t("المستخلصات والتكلفة"),t("الجودة والتسليم")];
const cash=(v:any)=>v==null?'—':Number(v).toLocaleString('en-US',{maximumFractionDigits:2});
const keys=(spec:any)=>['title',...spec[3].split(' ')];
const numeric=['qty','rate','cost','count','amount','progress','retention'];
const badge=(s:string)=>s==='approved'||s==='closed'||s==='won'?'green':s==='open'||s==='pending'?'orange':'blue';

export function ConstructionPage(){
 const {me}=useMe(),nav=useNavigate();
 const [data,setData]=useState<any>(),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [kind,setKind]=useState(()=>{const v=new URLSearchParams(location.search).get('kind');return v&&/^[a-z]+$/.test(v)&&v!=='project'?v:'survey'}),[form]=Form.useForm(),[edit,setEdit]=useState<any>();
 const [photo,setPhoto]=useState<File>(),[saving,setSaving]=useState(false),[formErr,setFormErr]=useState('');
 const [desk,setDesk]=useState(new URLSearchParams(location.search).get('desk')||'barq'),[output,setOutput]=useState(''),[working,setWorking]=useState(false);
 const [picture,setPicture]=useState(''),[filter,setFilter]=useState('');
 const [focusId,setFocusId]=useState('');
 const register=useRef<HTMLElement>(null);
 const serial=useRef(0);
 async function load(id?:string){
  const n=++serial.current;setBusy(true);setError('');setOutput('');
  try{
   const v=await api('/api/construction'+(id?'?site='+encodeURIComponent(id):''));
   if(n!==serial.current)return undefined;
   setFocusId('');
   setData(v);if(!Object.prototype.hasOwnProperty.call(v.specs,kind))setKind(v.specs.survey?'survey':'daily');
   if(!Object.keys(deskRoles).includes(desk)||(v.role==='accountant'&&!['barq','mahmoud'].includes(desk))||(v.role==='manager'&&desk==='mahmoud'))setDesk('barq');
   return v;
  }catch(e:any){if(n===serial.current)setError(e.message);}
  finally{if(n===serial.current)setBusy(false);}
 }
 useEffect(()=>{void load(new URLSearchParams(location.search).get('site')||undefined);},[]);
 const p=data?.project,entries:any[]=data?.entries||[],stats=data?.stats||{},specs=data?.specs||{};
 const title=(k:string)=>specs[k]?.[en?1:0]||k;
 const fields=(k:string)=>keys(specs[k]);
 const group=specs[kind]?.[2]??0;
 const sourceLead=new URLSearchParams(location.search).get('lead');
 const can=(k:string)=>data?.write.includes(k);
 const opened=useRef(false);
 useEffect(()=>{if(sourceLead&&data?.write?.includes('project')&&!opened.current){
  opened.current=true;open('project');
 }},[data,sourceLead]);
 const choices=Object.keys(specs).filter(k=>k!=='project');
 const options=(k:string):string[]=>data.options[k]||['open','closed'];
 const people=Object.keys(deskRoles).filter(a=>data?.role==='accountant'?['barq','mahmoud'].includes(a):data?.role==='manager'?a!=='mahmoud':data?.role!=='sales_agent');
 function label(k:string,f:string){
   if(f==='ref')return k==='disbursement'?t("البند المطلوب سداده"):title(data.refs[k]);
   if(f==='title'&&k==='project')return t("اسم مشروع الإنشاء");
   if(k==='phase'&&f==='qty')return t("وزن المرحلة");
   if(k==='handover'&&f==='due')return t("نهاية الضمان");
   if(k==='service'&&f==='due')return t("الصيانة التالية");
   if(k==='variation'&&f==='amount')return t("قيمة التغيير (+ أو −)");
   if(['labour','equipment'].includes(k)&&f==='qty')return t("عدد الساعات");
   if(['labour','equipment'].includes(k)&&f==='rate')return t("التكلفة بالساعة");
   if(k==='receipt'&&f==='title')return t("رقم الدفعة أو إذن الاستلام");
   if(k==='certificate'&&f==='amount')return t("قيمة الأعمال الجديدة قبل الاحتجاز");
   return labels[f]||f;
 }
 function open(k:string,r?:any){
   const id=r?.id||crypto.randomUUID();
   setEdit({k,id,site:k==='project'?id:p.id,revision:k==='project'&&!r?0:p.revision,editing:!!r,hasPhoto:r?.photo});
   setFormErr('');setPhoto(undefined);form.resetFields();
   const v:any={date:data.today,status:options(k)[0],progress:0,retention:0,...r};
   if(k==='project'&&!r&&sourceLead&&/^[0-9a-f-]{36}$/i.test(sourceLead)){
     api('/api/leads/'+sourceLead).then(a=>{if(!form.isFieldTouched('client'))form.setFieldValue('client',a.lead?.name||a.name||'');}).catch(e=>setFormErr(e.message));
   }
   form.setFieldsValue(Object.fromEntries(fields(k).map(x=>x.replace('?','')).map(f=>[f,v[f]])));
 }
 async function save(v:any){
   if(saving)return;
   setSaving(true);setFormErr('');
   try{
    const body={...edit,kind:edit.k,data:v,source_lead:edit.k==='project'&&!edit.editing?sourceLead:undefined,image:undefined as string|undefined};
    if(photo){
      if(photo.size>4000000)throw new Error(t("الحد الأقصى للصورة ٤ ميجابايت"));
      body.image=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(reader.error);reader.readAsDataURL(photo);});
    }
    await api('/api/construction',{method:'POST',body});setEdit(undefined);setFilter('');if(sourceLead)nav('/construction',{replace:true});await load(edit.site);
   }catch(e:any){setFormErr(e.message);}finally{setSaving(false);}
 }
 async function runReport(){
   if(working||!me||!p)return;
   setWorking(true);setOutput('');setError('');
   try{
    const r=await personaRequest(me.id,{persona:desk,message:t("تقرير المشروع")+' · '+p.title+' · '+deskRoles[desk],site_report:p.id,language:lang});
    setOutput(r.reply);
   }catch(e:any){setError(e.message);}finally{setWorking(false);}
 }
 function choose(k:string){setFocusId('');setKind(k);setFilter('');setOutput('');const a=specs[k][4];setDesk(people.includes(a)?a:'barq');}
 async function visit(id:string,work?:{id:string;kind:string}){
   const v=await load(id);
   if(!v)return false;
   setFilter('');
   nav('/construction?site='+encodeURIComponent(id),{replace:true});
   if(!work)return true;
   if(!v.entries.some((a:any)=>a.id===work.id&&a.kind===work.kind))return false;
   choose(work.kind);setFocusId(work.id);
   return true;
 }
 useEffect(()=>{if(focusId)register.current?.scrollIntoView({block:'start'});},[focusId,p?.id]);
 const filled=entries.filter(r=>r.kind===kind);
 const rows=focusId?filled.filter(r=>r.id===focusId):filled.filter(r=>!filter||Object.values(r).some(x=>String(x).toLowerCase().includes(filter.toLowerCase()))).reverse();
 function available(r:any){
   const take=r.kind==='receipt'?'issue':r.kind==='order'?'receipt':'';
   return take?(Number(r.qty)-entries.filter(x=>x.kind===take&&x.ref===r.id).reduce((v,x)=>v+Number(x.qty),0)).toLocaleString('en-US',{maximumFractionDigits:3}):'';
 }
 const relation=(id:string)=>entries.find(r=>r.id===id)?.title||'—';
 function input(k:string,f:string){
   if(f==='method')return <Select allowClear options={opts(PAY_METHOD)}/>;
   if(f==='ref'&&k==='disbursement'){
     const options=entries.filter(x=>data.refs[k].includes(x.kind)&&(x.kind!=='order'||x.status==='approved')).map(x=>{
       const total=x.amount!=null?Number(x.amount):Math.round(Number(x.qty)*Number(x.rate)*100+1e-7)/100;
       const used=entries.filter(y=>y.kind===k&&y.ref===x.id&&y.id!==edit?.id).reduce((sum,y)=>sum+Number(y.amount),0);
       const left=Math.round((total-used)*100)/100;
       return {value:x.id,label:title(x.kind)+' · '+x.title+' · '+cash(left)+' AED',disabled:left<=0};
     });
     return <Select showSearch optionFilterProp="label" options={options} notFoundContent={t("سجّل واعتمد الأصل أولًا")}/>;
   }
   if(f==='ref')return <Select showSearch optionFilterProp="label" options={entries.filter(x=>x.kind===data.refs[k]&&(x.kind!=='order'||x.status==='approved')).map(x=>({value:x.id,label:x.title+(available(x)?' · '+available(x):'')}))} notFoundContent={t("سجّل واعتمد الأصل أولًا")}/>;
   if(f==='staff')return <Select allowClear options={data.staff.map((a:any)=>({value:a.id,label:a.full_name}))}/>;
   if(f==='status')return <Select options={options(k).map(value=>({value,label:labels[value]}))}/>;
   if(['date','due'].includes(f))return <Input type="date" max={['disbursement','payment','subpay'].includes(k)?data.today:undefined}/>;
   if(numeric.includes(f))return <InputNumber stringMode style={{width:'100%'}} min={k==='variation'?-999999999:0} max={['progress','retention'].includes(f)?100:999999999} precision={f==='count'?0:f==='qty'?3:2}/>;
   return f==='notes'?<Input.TextArea rows={3} maxLength={3000}/>:<Input maxLength={170}/>;
 }
 if(!data)return error?<Alert type="error" message={error} action={<Button onClick={()=>load()}>{t("إعادة المحاولة")}</Button>}/>:<Spin/>;
 const moneyLabels=['contract','cost','paid','due','budget','forecast','certified','held','subdue','stock','bid','change','remaining','cash_out','cash_net'];
 const moneyName=(k:string)=>labels[k==='cost'?'costTotal':k==='due'?'dueNet':k];
 return <main className="build-site" aria-busy={busy}>
 <div className="cs-toolbar">
  <div><small>AL SAEB / CONSTRUCTION</small><h1>{t("إدارة الإنشاءات")}</h1></div>
  <div className="cs-control"><Select aria-label={t("اختيار المشروع")} showSearch optionFilterProp="label" value={p?.id} disabled={working||busy} onChange={id=>{void visit(id);}} options={data.sites.map((a:any)=>({value:a.id,label:a.title}))}/>
  <SiteFollowup disabled={busy||working} title={title} select={visit}/>
  <Button aria-label={t("تحديث")} onClick={()=>load(p?.id)} disabled={working} loading={busy} icon={<ReloadOutlined/>}/>
  {can('project')&&<Button type="primary" onClick={()=>open('project')} disabled={busy||working} icon={<PlusOutlined/>}>{t("مشروع جديد")}</Button>}</div>
 </div>
 {sourceLead&&can('project')&&<Alert showIcon type="info" message={t("اضغط مشروع جديد لربطه بملف العميل")}/>}
 {error&&<Alert type="error" showIcon message={error}/>}
 {!p?<section className="cs-empty"><Empty description={can('project')?t("أنشئ أول مشروع وحدد الموقع والمهندس ومواعيد التنفيذ"):t("لا يوجد مشروع متاح لحسابك")}/></section>:
 <Spin spinning={busy}>
 <section className="cs-hero">
  <div className="cs-sky" aria-hidden="true"><svg viewBox="0 0 320 140" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M0 135H320M4 133V61H88V133M18 61V39H67V61M4 76H88M4 91H88M4 106H88M4 121H88M32 61V133M60 61V133M105 134V87H224V134M118 87V65H199V87M105 104H224M105 119H224M146 87V134M185 87V134M249 134V18L257 3L266 18V134M249 34L266 50L249 66L266 82L249 98L266 114L249 130M71 26L249 18H308V29H71ZM120 24L257 3L300 18M116 29V56M110 56H122M286 30V43H309V30"/></svg></div>
  <div className="cs-copy"><small>{p.date} — {p.due}</small><h2>{p.title}</h2><div>{p.site} · {p.engineer}{p.client?' · '+p.client:''}</div>
  {p.source_lead&&can('project')&&<Button type="link" onClick={()=>nav('/leads/'+p.source_lead)}>{t("ملف العميل")}</Button>}
  {can('project')&&<Button type="link" onClick={()=>open('project',p)}>{t("تعديل بيانات المشروع")}</Button>}</div>
  <div className="cs-progress"><b>{cash(stats.progress)}%</b><div>{t("إنجاز المراحل حسب الوزن")}</div><Progress percent={Number(stats.progress)} showInfo={false} strokeColor="#8be5c7" trailColor="#ffffff30"/><span>{t("مهام ومراحل متأخرة")} · {stats.overdue}</span></div>
 </section>
 {data.finance&&<section className="cs-panel cs-finance"><div className="cs-grid">{moneyLabels.slice(0,4).map(k=><div key={k}><span>{moneyName(k)}</span><strong dir="ltr">{cash(stats[k])} <small>AED</small></strong></div>)}</div>
 <details><summary>{t("تفصيل التكلفة والاحتجاز والربح")}</summary>
 <div className="cs-grid">{moneyLabels.slice(4).map(k=><div key={k}><span>{moneyName(k)}</span><strong dir="ltr">{cash(stats[k])}</strong></div>)}</div>
 <p>{t("التكلفة تجمع ساعات العمالة والمعدات والصيانة والمواد المصروفة ومستخلصات الباطن والتكاليف الأخرى. الربح التقديري يطرح ميزانية البنود من العقد المعدل. السالب في صافي المستحق دفعة مقدمة. تنتقل التحصيلات والمدفوعات الفعلية فقط إلى الحسابات العامة. عدّل الحركة من المشروع، وسجّل المستحقات هنا حتى السداد.")}</p></details></section>}
<div className="cs-tabs" role="navigation">{groups.map((g,i)=>{
 const first=choices.find(k=>specs[k][2]===i);
 return first?<button type="button" disabled={working} aria-current={group===i} key={i} onClick={()=>choose(first)}><small>0{i+1}</small> {g}</button>:null;
})}</div>
<div className="cs-layout">
<aside className="cs-panel cs-nav">{choices.filter(k=>specs[k][2]===group).map(k=><button key={k} type="button" disabled={working} aria-current={k===kind} onClick={()=>choose(k)}>{title(k)}<b>{entries.filter(r=>r.kind===k).length}</b></button>)}</aside>
<div className="cs-body">
<section ref={register} className="cs-panel cs-register">
{focusId&&<Button type="link" onClick={()=>setFocusId('')}>{t("عرض كل السجلات")}</Button>}
<div className="cs-toolbar"><h3>{title(kind)}</h3>
<div className="cs-control"><Button icon={<PrinterOutlined/>} aria-label={t("طباعة السجل")} onClick={()=>window.print()}/>
{can(kind)&&!(kind==='contract'&&filled.length>0)&&<Button type="primary" icon={<PlusOutlined/>} onClick={()=>open(kind)}>{t("إضافة سجل")}</Button>}</div></div>
{kind==='certificate'&&<p>{t("سجّل قيمة هذه الدفعة فقط دون تكرار المستخلصات السابقة.")}</p>}
{kind==='expense'&&<p>{t("لا تكرر تكلفة مسجلة ضمن العمالة أو المواد أو الباطن أو المعدات.")}</p>}
{!focusId&&filled.length>4&&<Input.Search value={filter} onChange={e=>setFilter(e.target.value)} allowClear placeholder={t("ابحث في السجل")}/>}
{!rows.length?<Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t("لا توجد سجلات هنا")}/>:rows.map(r=><article key={r.id}>
 <div className="cs-row"><b>{r.title}</b>
 {r.status&&<Tag color={badge(r.status)}>{labels[r.status]}</Tag>}
 {r.progress!=null&&<Tag color="blue">{r.progress}%</Tag>}
 {r.due<data.today&&(r.status==='open'||Number(r.progress)<100)&&<Tag color="red">{t("متأخر")}</Tag>}
 {can(kind)&&data.role!=='sales_agent'&&<Button size="small" onClick={()=>open(kind,r)}>{t("تعديل")}</Button>}</div>
 <div className="cs-values">{fields(kind).map(f=>f.replace('?','')).filter(f=>!['title','notes','status','progress'].includes(f)&&r[f]!=null).map(f=><div key={f}><small>{label(kind,f)}</small><div>{f==='ref'?relation(r[f]):f==='method'?PAY_METHOD[r[f]]:numeric.includes(f)?Number(r[f]).toLocaleString('en-US',{maximumFractionDigits:3}):r[f]}</div></div>)}
 {r.rate!=null&&<div><small>{t("الإجمالي")}</small><div>{cash(Number(r.qty)*Number(r.rate))}</div></div>}
 {available(r)&&<div><small>{t("الكمية المتبقية")}</small><div>{available(r)}</div></div>}</div>
 {r.notes&&<p>{r.notes}</p>}
 {r.photo&&<button className="cs-thumb" type="button" onClick={()=>setPicture(r.id)}><img loading="lazy" alt={t("صورة الموقع")} src={'/api/construction/'+p.id+'/photo/'+r.id}/></button>}
 </article>)}
</section>
{people.length>0&&<section className="cs-panel cs-desk"><div className="cs-toolbar"><h3><TeamOutlined/> {t("فريق المشروع")}</h3>
<Button type="link" onClick={()=>nav('/agent?desk='+desk+'&site='+p.id)}>{t("فتح المحادثة")} <ArrowRightOutlined/></Button></div>
<div className="cs-control"><Select aria-label={t("مسؤول التقرير")} disabled={working} value={desk} onChange={v=>{setDesk(v);setOutput('');}} options={people.map(a=>({value:a,label:deskNames[a]+' · '+deskRoles[a]}))}/><Button loading={working} onClick={runReport}>{t("إعداد التقرير وحفظه")}</Button></div>
<p>{t("تقرير محلي من سجلات المشروع، يُحفظ في محادثتك مع المختص دون استخدام رصيد.")}</p>
{output&&<div role="status" className="cs-report">{output}</div>}</section>}
</div></div>
</Spin>}
<Drawer title={edit?title(edit.k):''} width={490} open={!!edit} onClose={()=>!saving&&setEdit(undefined)} destroyOnClose>
 {edit&&<Form form={form} layout="vertical" onFinish={save} preserve={false}>
 {fields(edit.k).map(key=>{const f=key.replace('?','');return <Form.Item name={f} key={f} label={label(edit.k,f)} rules={[{required:!key.endsWith('?'),message:t("أكمل الحقل")}]}>{input(edit.k,f)}</Form.Item>;})}
 {edit.k!=='project'&&!edit.hasPhoto&&<label className="cs-upload">{t("إرفاق صورة حتى ٤ ميجابايت")}<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>setPhoto(e.target.files?.[0])}/></label>}
 {formErr&&<Alert showIcon type="error" message={formErr}/>}
 <Button htmlType="submit" block type="primary" size="large" loading={saving}>{t("حفظ")}</Button>
 </Form>}
</Drawer>
<Modal open={!!picture} onCancel={()=>setPicture('')} footer={null}>{picture&&p&&<img width="100%" alt={t("صورة الموقع")} src={'/api/construction/'+p.id+'/photo/'+picture}/>}</Modal>
</main>;
}
