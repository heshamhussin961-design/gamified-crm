import {useEffect,useState} from 'react';
import {Alert,Button,Empty,Form,Input,Modal,Pagination,Progress,Spin,Tag} from 'antd';
import {useNavigate,useParams,Link} from 'react-router';
import {api} from '../api';
import {useMe} from '../me';
import {t} from '../i18n';
import './Contracting.css';

const stages:Record<string,string>={
 request:t("طلب أعمال"), survey:t("معاينة"), tender:t("مناقصة"),
 quote:t("عرض سعر"),signed:t("عقد موقّع"), execution:t("تنفيذ"),
 handover:t("استلام ابتدائي"),delivered:t("تسليم نهائي"),lost:t("لم تتم الترسية")
};
const registers:Record<string,string>={request:'survey',survey:'survey',tender:'tender',quote:'quote',signed:'contract',execution:'phase',handover:'handover',delivered:'warranty',lost:'tender'};
type Site={id:string;title:string;stage:string;source_lead?:string;client?:string;engineer:string;due:string;late:number;soon:number;open:number;issues:number;progress:number|null;money?:Record<string,number|string>};
type Book={today:string;finance:boolean;role:string;projects:Site[]};
function useRecord<T>(path:string){
 const [state,set]=useState<{key:string;value?:T;error?:string}>({key:''});
 const [serial,bump]=useState(0);
 useEffect(()=>{let active=true;
 if(path){set({key:path});api<T>(path).then(value=>{if(active)set({key:path,value})}).catch(e=>{if(active)set({key:path,error:e.message})})}
 return ()=>{active=false};
 },[path,serial]);
 return {...(path&&path===state.key?state:{}),reload:()=>bump(i=>i+1)};
}
const fmt=(n:number)=>n.toLocaleString('en-US',{maximumFractionDigits:2});
function Stats({items}:{items:[string,string|number][]}){
 return <div className="build-stats">{items.map(([k,v])=><section key={k}><small>{k}</small><strong dir="ltr">{v}</strong></section>)}</div>
}
function Funnel({rows,select,active}:{rows:Site[];select:(v:string)=>void;active:string}){
 return <div className="build-flow">{Object.entries(stages).map(([k,v])=><button key={k} type="button" aria-pressed={k===active} onClick={()=>select(k===active?'':k)}>{v} <b>{rows.filter(r=>r.stage===k).length}</b></button>)}</div>
}
const metrics:Record<string,string>={
 contract:t("العقود بعد التغييرات المعتمدة"),budget:t("تكلفة المقايسة"),cost:t("تكلفة التنفيذ"),
 certified:t("المستخلصات المعتمدة"),held:t("المحتجز"),due:t("رصيد المستخلصات بعد التحصيل"),
 paid:t("المقبوضات"),cash_out:t("المدفوعات"),cash_net:t("صافي التدفق النقدي"),
 subdue:t("مستحقات الباطن"),stock:t("قيمة المخزون")
};
function Sites({rows,report=false,finance=false}:{rows:Site[];report?:boolean;finance?:boolean}){
 const keys=report&&finance?Object.keys(metrics):[];
 if(!rows.length)return <Empty description={t("لا توجد ملفات مطابقة")}/>;
 return <div className="build-grid"><table><thead><tr><th>{t("ملف الأعمال")}</th><th>{t("المرحلة")}</th><th>{t("نسبة الإنجاز")}</th><th>{t("الموعد")}</th><th>{t("أعمال متأخرة")}</th><th>{t("خلال ٧ أيام")}</th><th>{t("ملاحظات مفتوحة")}</th>{keys.map(k=><th key={k}>{metrics[k]}</th>)}</tr></thead>
 <tbody>{rows.map(r=><tr key={r.id}><td><Link to={'/construction?site='+r.id+'&kind='+(registers[r.stage]||'daily')}>{r.title}</Link><small>{[r.client,r.engineer].filter(Boolean).join(' · ')}</small></td>
 <td><Tag color={r.stage==='lost'?'default':r.stage==='delivered'?'green':'blue'}>{stages[r.stage]}</Tag></td>
 <td>{r.progress==null?'—':<Progress percent={Number(r.progress)} size="small" strokeColor="#12ad9c"/>}</td><td dir="ltr">{r.due}</td>
 <td><b className={r.late?'build-risk':''}>{r.late}</b></td><td>{r.soon}</td><td>{r.issues}</td>
 {keys.map(k=><td dir="ltr" key={k}>{fmt(Number(r.money?.[k]))}</td>)}</tr>)}</tbody></table></div>
}
const portfolio='/api/construction?view=portfolio';
const manage=(role?:string)=>['owner','admin','manager'].includes(role||'');
export function Dashboard(){const {me}=useMe();return me?.role==='telesales'?<Sales/>:<Board/>}
export function Reports(){return <Board report/>}
function Board({report=false}){
 const nav=useNavigate();
 const {value,error,reload}=useRecord<Book>(portfolio);
 const [stage,setStage]=useState(''),[search,setSearch]=useState('');
 const all=value?.projects||[];
 const rows=all.filter(r=>(!stage||stage===r.stage)&&[r.title,r.engineer,r.client].join(' ').toLowerCase().includes(search.trim().toLowerCase()));
 const total=(key:string)=>fmt(rows.reduce((v,r)=>v+Number(r.money?.[key]||0),0));
 const priority=rows.slice().sort((a,b)=>b.late-a.late||b.issues-a.issues||b.soon-a.soon||a.due.localeCompare(b.due));
 return <main className="build-page">
 <header><div><small>ERP + CRM · {value?.today}</small><h1>{report?t("تقارير المشاريع والتكاليف"):t("متابعة أعمال المقاولات")}</h1></div>
 <div className="build-tools"><Button onClick={reload}>{t("تحديث")}</Button>
 {report?<Button onClick={()=>window.print()}>{t("طباعة التقرير")}</Button>:<>
 {manage(value?.role)&&<Button onClick={()=>nav('/leads?new=1')}>{t("عميل جديد")}</Button>}
 <Button type="primary" onClick={()=>nav('/construction')}>{t("فتح إدارة المشاريع")}</Button></>}</div></header>
 {error?<Alert message={error} type="error"/>:!value?<Spin/>:<>
 <Funnel rows={all} active={stage} select={setStage}/>
 <Stats items={[[t("ملفات الأعمال"),rows.length],[t("أعمال متأخرة"),rows.reduce((v,r)=>v+r.late,0)],[t("خلال ٧ أيام"),rows.reduce((v,r)=>v+r.soon,0)],[t("ملاحظات الجودة والسلامة"),rows.reduce((v,r)=>v+r.issues,0)]]}/>
 {value.finance&&<><h3>{t("حركة المشاريع بالدرهم")}</h3><Stats items={(report?Object.keys(metrics):['contract','cost','paid','cash_out']).map(k=>[metrics[k],total(k)])}/></>}
 <section><div className="build-tools"><h3>{report?t("تفاصيل المشاريع"):t("أولويات المتابعة")}</h3>
 <Input.Search style={{maxWidth:280}} allowClear placeholder={t("ابحث بالمشروع أو المهندس")} value={search} onChange={e=>setSearch(e.target.value)}/>
 {!report&&<Link to="/reports">{t("عرض التقرير الكامل")}</Link>}</div>
 {!all.length?<Empty description={t("ابدأ بفتح ملف أعمال من إدارة المشاريع أو من بطاقة العميل")}/>:<Sites rows={report?rows:priority.slice(0,8)} report={report} finance={value.finance}/>}</section>
 </>}</main>
}

type Contact={id:string;name:string;phone:string;email?:string};
export function Sales(){
 const {id}=useParams();const {me}=useMe();const nav=useNavigate();
 const [search,setSearch]=useState(''),[page,setPage]=useState(1),[add,setAdd]=useState(location.search==='?new=1');
 const [busy,setBusy]=useState(false),[problem,setProblem]=useState(''),[note,setNote]=useState('');
 const list=useRecord<{leads:Contact[];total:number}>(id?'':'/api/leads?per_page=15&page='+page+'&search='+encodeURIComponent(search));
 const detail=useRecord<{lead:Contact;notes:{note_text:string;created_at:string}[]}>(id?'/api/leads/'+id:'');
 const jobs=useRecord<Book>(manage(me?.role)?portfolio:'');
 const [stage,setStage]=useState('');
 const all=jobs.value?.projects||[];
 const file=detail.value?.lead;
 useEffect(()=>{setNote('');setProblem('')},[id]);
 async function save(data?:Contact){
  if(busy)return;
  setBusy(true);setProblem('');
  try{
   if(data){
    const r=await api<Contact>('/api/leads',{method:'POST',body:{...data,name:data.name.trim(),source:'manual'}});
    setAdd(false);list.reload();nav('/leads/'+r.id);
   }else if(id&&note.trim()){
    await api('/api/leads/'+id+'/notes',{method:'POST',body:{note_text:note.trim()}});setNote('');detail.reload();
   }
  }catch(e:any){setProblem(e.message)}finally{setBusy(false)}
 }
 const error=list.error||detail.error||jobs.error||(!add&&problem);
 return <main className="build-page">
 <header><div><small>CRM</small><h1>{file?.name||t("عملاء المقاولات وطلبات الأعمال")}</h1></div>
 <div className="build-tools">{id?<Button onClick={()=>nav('/leads')}>{t("كل العملاء")}</Button>:<Button type="primary" onClick={()=>{setProblem('');setAdd(true)}}>{t("عميل جديد")}</Button>}
 {file&&manage(me?.role)&&<Button type="primary" onClick={()=>nav('/construction?lead='+file.id)}>{t("فتح طلب أعمال للعميل")}</Button>}</div></header>
 {error&&<Alert type="error" message={error}/>}
 {id?(file?<><section><b dir="ltr">{file.phone} {file.email}</b>
 <h3>{t("سجل المتابعة")}</h3>
 <Input.TextArea rows={3} maxLength={2000} value={note} placeholder={t("نطاق الأعمال أو نتيجة التواصل والخطوة التالية")} onChange={e=>setNote(e.target.value)}/>
 <Button type="primary" disabled={!note.trim()} loading={busy} onClick={()=>save()}>{t("حفظ المتابعة")}</Button>
 {detail.value?.notes?.map((n,i)=><p key={i}><small>{n.created_at.slice(0,10)}</small>{n.note_text}</p>)}</section>
 {jobs.value&&<section><h3>{t("أعمال العميل")}</h3><Sites rows={all.filter(r=>r.source_lead===id)}/></section>}</>:!error&&<Spin/>):<>
 {jobs.value&&<section><h3>{t("من طلب الأعمال للتسليم")}</h3><Funnel rows={all} select={setStage} active={stage}/>
 {stage&&<Sites rows={all.filter(r=>r.stage===stage)}/>}</section>}
 <section><div className="build-tools"><h3>{t("دليل العملاء")}</h3>
 <Input.Search allowClear style={{maxWidth:360}} placeholder={t("ابحث بالاسم أو الهاتف")} onSearch={s=>{setPage(1);setSearch(s)}}/></div>
 {list.value?<>{list.value.leads.map(c=><Link className="build-client" key={c.id} to={'/leads/'+c.id}><b>{c.name||'—'}</b><span dir="ltr">{c.phone}</span><span>{c.email}</span>
 {jobs.value&&<Tag>{t("ملفات الأعمال")} · {all.filter(r=>r.source_lead===c.id).length}</Tag>}</Link>)}
 {!list.value.leads.length&&<Empty description={t("لا يوجد عملاء مطابقون")}/>}
 <Pagination hideOnSinglePage pageSize={15} current={page} total={list.value.total} onChange={setPage} showSizeChanger={false}/></>:!error&&<Spin/>}</section></>}
 <Modal open={add} title={t("عميل جديد")} destroyOnHidden onCancel={()=>{setAdd(false);setProblem('')}} footer={null}>
 {problem&&<Alert message={problem} type="error"/>}
 <Form layout="vertical" onFinish={save}>
 <Form.Item name="name" label={t("اسم العميل أو المنشأة")} rules={[{required:true,whitespace:true}]}><Input maxLength={150}/></Form.Item>
 <Form.Item name="phone" label={t("رقم الهاتف")} rules={[{required:true,pattern:/^\+?[0-9]{7,15}$/}]}><Input dir="ltr" type="tel" placeholder="+971…"/></Form.Item>
 <Form.Item name="email" label={t("البريد الإلكتروني")} rules={[{type:'email'}]}><Input type="email"/></Form.Item>
 <Button htmlType="submit" type="primary" loading={busy}>{t("حفظ")}</Button></Form></Modal></main>
}
