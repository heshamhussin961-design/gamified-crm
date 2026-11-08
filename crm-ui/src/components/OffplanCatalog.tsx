import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { Alert, Button, Card, Col, Collapse, Descriptions, Empty, Image, Input, InputNumber, Pagination, Row, Segmented, Select, Space, Spin, Statistic, Tag, Typography } from 'antd';
import { useApi, PageTitle, Err } from '../hooks';

const REGIONS = ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'Ras Al Khaimah', 'Umm Al Quwain', 'Fujairah'];
const REGION_AR: Record<string,string> = {'Dubai':'دبي','Abu Dhabi':'أبوظبي','Sharjah':'الشارقة','Ajman':'عجمان','Ras Al Khaimah':'رأس الخيمة','Umm Al Quwain':'أم القيوين','Fujairah':'الفجيرة'};
const LABELS: Record<string,string> = {project:'تفاصيل المشروع',overview:'الوصف',media:'الصور والملفات',payment_plan:'خطط السداد',units:'الوحدات', 'points-of-interest':'الموقع والأماكن القريبة',parkings:'مواقف السيارات','partnership-terms':'شروط التعاون','sales-contacts':'فريق المبيعات','broker-contacts':'فريق الوسيط','developer-news':'أخبار المطور','onboarding-video':'فيديو المشروع','marketing-block':'معلومات التسويق','units/statistics':'إحصاءات الوحدات','buildings/statistics':'تفاصيل المباني',id:'المرجع',name:'الاسم',developer:'المطور',description:'الوصف',short_description:'وصف مختصر',construction_start_date:'بدء الإنشاء',construction_end_date:'التسليم',latitude:'خط العرض',longitude:'خط الطول',price:'السعر',min_price:'أقل سعر',price_per_area:'السعر لكل قدم مربع',size:'المساحة بالقدم المربع',status:'الحالة',sale_status:'حالة البيع',bedrooms:'غرف النوم',floor:'الطابق',floor_label:'الطابق',unit_type:'نوع الوحدة',type:'النوع',layout:'مخطط الوحدة',layout_type:'نوع المخطط',building_id:'مرجع المبنى',modified:'آخر تعديل بالمصدر',created:'تاريخ الإضافة',amenities:'المرافق',inventories:'أنواع الوحدات',unit_types:'أنواع العقارات',furnishing:'التأثيث',service_charge:'رسوم الخدمة',resale_conditions:'شروط إعادة البيع',total_area:'المساحة الإجمالية',readiness_progress:'نسبة الإنجاز',general_plan:'المخطط العام',cover_image:'الصورة الرئيسية',brochure:'البروشور',escrow_account:'حساب الضمان',dld_legality:'بيانات دائرة الأراضي',legality_registry:'السجل العقاري',floors:'الطوابق',deposit_description:'الدفعة المقدمة',launch_date:'تاريخ الإطلاق',property_class:'فئة العقار',is_branded_project:'مشروع بعلامة تجارية',commission_rate:'العمولة',commission_payout_days:'مدة صرف العمولة بالأيام',payout_conditions:'شروط صرف العمولة',contract_form_url:'نموذج العقد',documents:'المستندات',developer_contact:'التواصل مع المطور',location:'الموقع',country:'الدولة',region:'الإمارة',district:'المنطقة',sector:'القطاع',village:'الحي',points_of_interest:'الأماكن القريبة',distance:'المسافة بالكيلومتر',time:'مدة الوصول',steps:'الأقساط',has_post_handover:'سداد بعد التسليم',percentage:'النسبة',amount:'المبلغ',date:'التاريخ',images:'الصور',videos:'الفيديوهات',files:'الملفات',links:'الروابط',url:'الرابط',file:'الملف',image:'الصورة',metadata:'مواصفات الملف',results:'البيانات',count:'العدد',total_units:'إجمالي الوحدات',sold_units:'الوحدات المباعة',sold_units_percentage:'نسبة الوحدات المباعة',all_buildings_stats:'إجمالي المباني',buildings:'المباني',max_floor:'أعلى طابق',broker:'الوسيط',logo:'الشعار',email:'البريد',phone:'الهاتف',phone_number:'رقم الهاتف',whatsapp:'واتساب',title:'العنوان',text:'النص',value:'القيمة',label:'البيان',currency:'العملة',available_units:'الوحدات المتاحة',video_reviews:'فيديوهات العرض',post_handover:'بعد التسليم',payment_plan_name:'اسم خطة السداد',children:'العناصر الفرعية'};
const VALUES: Record<string,string>={on_sale:'متاح للبيع',sold_out:'مباع بالكامل',under_construction:'قيد الإنشاء',completed:'مكتمل',active:'نشط',handed_over:'تم التسليم',upcoming:'قادم',eoi:'إبداء اهتمام',start_of_sales:'بدء المبيعات',AE:'الإمارات العربية المتحدة',AED:'درهم إماراتي',apartment:'شقة',apartments:'شقق',villa:'فيلا',retail:'تجاري',available:'متاح',sold:'مباع',reserved:'محجوز',interior:'داخلي',exterior:'خارجي',lobby:'الردهة',cover_image:'الصورة الرئيسية',general_plan:'المخطط العام'};
function url(v: unknown): v is string {if(typeof v==='string'&&v.startsWith('/api/offplan/catalog-assets/'))return true;try { const u=new URL(String(v)); return u.protocol==='https:' && !u.username && !u.password; } catch {return false;}}
const date=(v: any)=>v ? new Date(v).toLocaleString('ar-AE') : 'غير متاح';
const projectDate=(v:any)=>v ? /^\d{4}-\d{2}-\d{2}/.test(String(v)) ? String(v).slice(0,10) : new Date(v).toLocaleDateString('ar-AE') : 'غير متاح بالمصدر';
const SALE:Record<string,string>={on_sale:'متاح للبيع',out_of_stock:'لا يوجد مخزون متاح',sold_out:'مباع بالكامل',presale:'ما قبل البيع',eoi:'إبداء اهتمام',announced:'مُعلن عنه',start_of_sales:'بدء المبيعات'};
const CONSTRUCTION:Record<string,string>={under_construction:'تحت الإنشاء',completed:'مكتمل',planned:'مخطط',not_started:'لم يبدأ الإنشاء'};
const price=(v:any)=>v == null ? 'السعر غير متاح' : `${Number(v).toLocaleString('ar-AE')} درهم`;

const FieldLabels=createContext<Record<string,string>>({});
const FileLinks=createContext<any[]>([]);
function ProjectDescription({text}:{text:string}) {
 return (text||'').split(/\n\s*\n/).map((paragraph,index)=>{
  const heading=paragraph.trim().match(/^#{1,6}\s+(.+?)(?:\s+#{1,6})?$/);
  return heading?<Typography.Title level={5} key={index}>{heading[1]}</Typography.Title>:<Typography.Paragraph key={index} style={{whiteSpace:'pre-wrap',lineHeight:1.9}}>{paragraph}</Typography.Paragraph>;
 });
}
function ArrayValue({items,ar,depth}:{items:any[];ar:boolean;depth:number}) {
 const [page,setPage]=useState(1);useEffect(()=>setPage(1),[items]);
 return <div>{items.slice((page-1)*12,page*12).map((item,i)=><Card size="small" key={i} style={{marginBottom:8}}><Value value={item} ar={ar} depth={depth+1}/></Card>)}{items.length>12&&<Pagination size="small" current={page} pageSize={12} showSizeChanger={false} total={items.length} onChange={setPage} showTotal={n=>`${n} عنصر`}/>}</div>;
}
function Value({value, ar, depth=0, field=''}:{value:any;ar:boolean;depth?:number;field?:string}):any {
 const labels=useContext(FieldLabels);const files=useContext(FileLinks);
 if(value==null || value==='')return <Typography.Text type="secondary">غير متاح بالمصدر</Typography.Text>;
 if(typeof value==='boolean')return value?'نعم':'لا';
 if(typeof value==='number')return String(value);
 if(typeof value==='string'){const file=files.find(f=>f.view_url===value||f.source_url===value);return url(value)?<Space wrap><a href={value} target="_blank" rel="noopener noreferrer">عرض الملف أو المصدر ↗</a>{file&&<Button size="small" href={file.download_url}>تحميل</Button>}</Space>:<span style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{ar ? SALE[value] || CONSTRUCTION[value] || VALUES[value] || value : value}</span>;}
 if(Array.isArray(value))return value.length ? <ArrayValue items={value} ar={ar} depth={depth}/>:<Typography.Text type="secondary">لا توجد بيانات بهذا القسم</Typography.Text>;
 const entries=Object.entries(value).filter(([k])=>!['next','previous'].includes(k));
 const metadataLabels:Record<string,string>={size:'حجم الملف بالبايت',width:'العرض بالبكسل',height:'الارتفاع بالبكسل'};
 return <Descriptions column={1} size="small" bordered items={entries.map(([k,v])=>({key:k,label:ar?(field==='metadata'?metadataLabels[k]:undefined)||LABELS[k]||labels[k]||k:k,children:<Value value={v} ar={ar} depth={depth+1} field={k}/>}))}/>;
}

export function OffplanProjectPage() {
 const {id}=useParams();const navigate=useNavigate();const location=useLocation();const back=()=>navigate('/offplan'+(location.state?.catalogueSearch?'?'+location.state.catalogueSearch:''));
 const result=useApi<any>(id?`/api/offplan/catalog/${encodeURIComponent(id)}`:null);
 const [language,setLanguage]=useState('ar');const p=result.data?.project;const ar=language==='ar';
 useEffect(()=>{setLanguage('ar');window.scrollTo(0,0);},[id]);
 if(!p)return <><Button onClick={back}>العودة للمشاريع</Button><Err error={result.error}/>{result.loading&&<Spin/>}</>;
 const original=p.original?.sections||{},translated=p.arabic||{},fresh=p.source_hash===p.translation_source_hash;
 const part=(key:string)=>ar&&fresh&&translated[key]!==undefined?translated[key]:original[key]?.data;
 const files:any[]=p.download_files||[],documents=files.filter(f=>!f.is_image),photos=(p.images||[]).filter(url);
 const label=(f:any)=>({brochure:'بروشور المشروع',floor_plan:'مخططات الوحدات',payment_plan:'خطة السداد',presentation:'عرض المشروع',analytics_report:'تقرير المشروع'} as Record<string,string>)[f.category]||'مستند المشروع';
 const brochure=documents.find(f=>f.category==='brochure');
 const sections=Object.entries(original).filter(([key])=>!['units','payment_plan'].includes(key)).map(([key,value]:[string,any])=>({key,label:LABELS[key]||key,children:value.status===404?<Empty description="هذا القسم غير متاح بالمصدر"/>:<Value value={part(key)} ar={ar}/>}));
 const fileFor=(src:string)=>files.find(f=>f.view_url===src||f.source_url===src);
 return <FieldLabels.Provider value={p.arabic_labels||{}}><FileLinks.Provider value={files}>
  <div style={{maxWidth:1440,margin:'0 auto',overflowWrap:'anywhere'}}>
   <Space wrap style={{marginBottom:18}}><Button onClick={back}>العودة للمشاريع</Button><Button onClick={()=>navigate('/map-view?project='+encodeURIComponent(p.id))}>مكان المشروع على الخريطة</Button><Segmented value={language} onChange={v=>setLanguage(String(v))} options={[{value:'ar',label:'العربية'},{value:'en',label:'English original'}]}/></Space>
   <PageTitle title={ar?p.name_ar||p.name:p.name} sub={[ar?p.developer_ar||p.developer:p.developer,ar?p.location_ar||p.location:p.location,REGION_AR[p.source_region]||p.source_region].filter(Boolean).join(' · ')} extra={brochure?<Button type="primary" href={brochure.download_url}>تحميل بروشور PDF</Button>:undefined}/>
   <Err error={result.error}/>
   {ar&&!fresh&&<Alert type="warning" showIcon message="الترجمة العربية قيد الإعداد؛ كل التفاصيل الأصلية محفوظة" style={{marginBottom:16}}/>}
   {p.source_complete===false&&<Alert type="warning" showIcon message="جزء من بيانات المشروع غير متاح بسبب عطل بالمصدر" description={(p.original?.errors||[]).map((e:any)=>LABELS[e.section]||e.section).join('، ')} style={{marginBottom:16}}/>}
   <Row gutter={[20,20]}>
    <Col xs={24} lg={15}>{photos.length?<Image.PreviewGroup><Image src={photos[0]} alt={p.name} width="100%" style={{height:360,objectFit:'cover',borderRadius:18}}/></Image.PreviewGroup>:<Card><Empty description="لا توجد صورة بالمصدر"/></Card>}</Col>
    <Col xs={24} lg={9}><Card style={{height:'100%'}}><Statistic title="السعر من" value={p.price_from==null?'غير متاح':Number(p.price_from).toLocaleString('ar-AE')} suffix={p.price_from==null?'':'درهم'}/><Descriptions column={1} style={{marginTop:16}} items={[{key:'developer',label:'المطور',children:<Button type="link" style={{padding:0,whiteSpace:'normal',height:'auto'}} onClick={()=>navigate('/developers'+(p.developer_id?'?developer='+encodeURIComponent(p.developer_id):''))}>{ar?p.developer_ar||p.developer:p.developer}</Button>},{key:'construction-start',label:'بدء البناء',children:projectDate(p.source_construction_start)},{key:'handover',label:'موعد التسليم',children:projectDate(p.handover_date)},{key:'sale-status',label:'حالة البيع',children:SALE[p.source_sale_status]||p.source_sale_status||'غير محددة بالمصدر'},{key:'construction-status',label:'حالة الإنشاء',children:CONSTRUCTION[p.source_construction_status]||p.source_construction_status||'غير محددة بالمصدر'},{key:'count',label:'الوحدات بحسب المصدر',children:p.total_units??'غير متاح'}]}/><Space wrap style={{marginTop:16}}><Button href="#project-documents">الملفات والتحميل ({documents.length})</Button><Button href="#project-units">الوحدات والمخططات</Button><Button href="#project-gallery">كل الصور ({photos.length})</Button></Space></Card></Col>
   </Row>
   <Card id="project-documents" title="ملفات المشروع — عرض وتحميل" style={{marginTop:20,scrollMarginTop:24}}>
    <Typography.Paragraph type="secondary">المستندات بلغتها الأصلية؛ الإنجليزي إنجليزي والعربي عربي.</Typography.Paragraph>
    {documents.length?<Row gutter={[12,12]}>{documents.map(f=><Col xs={24} md={12} xl={8} key={f.asset_key}><Card size="small" style={{height:'100%'}}><Tag color="blue">{label(f)}</Tag><Typography.Paragraph style={{marginTop:10,overflowWrap:'anywhere'}}>{f.name}</Typography.Paragraph><Space wrap><Button type="primary" href={f.download_url}>تحميل الملف</Button><Button href={f.view_url} target="_blank" rel="noopener noreferrer">عرض الملف</Button></Space><div style={{marginTop:10,fontSize:12,opacity:.7}}>{f.status==='ready'?'محفوظ داخل النظام':'متاح للتحميل من المصدر؛ حفظه داخل النظام جارٍ'}{f.bytes?` · ${(Number(f.bytes)/1048576).toFixed(1)} MB`:''}</div></Card></Col>)}</Row>:<Empty description="المصدر لم يرفق مستندات لهذا المشروع"/>}
   </Card>
   <Card title="عن المشروع" style={{marginTop:20}}><ProjectDescription text={ar&&fresh?p.description_ar||p.description:p.description}/></Card>
   <Card id="project-gallery" title={`صور المشروع (${photos.length})`} style={{marginTop:20,scrollMarginTop:24}}><Image.PreviewGroup><Row gutter={[16,16]}>{photos.map((src:string,i:number)=><Col xs={24} sm={12} lg={8} key={src}><Image src={src} alt={`${p.name} — صورة ${i+1}`} width="100%" loading="lazy" style={{height:220,objectFit:'cover',borderRadius:10}}/>{fileFor(src)?.download_url&&<Button size="small" href={fileFor(src).download_url} style={{marginTop:8}}>تحميل الصورة</Button>}</Col>)}</Row></Image.PreviewGroup></Card>
   <Card id="project-units" title="كل الوحدات والمخططات" style={{marginTop:20,scrollMarginTop:24}}><Value value={part('units')} ar={ar}/></Card>
   <Card title="خطط السداد" style={{marginTop:20}}><Value value={part('payment_plan')} ar={ar}/></Card>
   <Card title="باقي تفاصيل المشروع" style={{marginTop:20}}><Collapse items={sections} accordion/></Card>
   <Alert style={{marginTop:20}} type="info" message={`آخر حفظ: ${date(p.source_synced_at)} · تحديث المصدر: ${date(p.source_updated_at)}`} description={<>{p.local_archive&&<div>نسخ محفوظة على النظام: {p.local_archive.local} من {p.local_archive.total} صورة وملف</div>}الأسعار والتوافر بحسب وقت التحديث، وتحتاج تأكيد المطور قبل الحجز. {url(p.source_url)&&<a href={p.source_url} target="_blank" rel="noopener noreferrer">فتح المصدر</a>}</>}/>
  </div>
 </FileLinks.Provider></FieldLabels.Provider>;
}

export default function OffplanCatalog({onManual}:{onManual:()=>void}) {
 const navigate=useNavigate();const [filterParams,setFilterParams]=useSearchParams();const developer=filterParams.get('developer')||'';
 const latestFilters=useRef(filterParams);
 useLayoutEffect(()=>{latestFilters.current=filterParams;},[filterParams]);
 const value=(key:string,fallback='')=>filterParams.get(key)||fallback;
 const setFilters=(next:URLSearchParams)=>{latestFilters.current=next;setFilterParams(next);};
 const update=(key:string,v:string)=>{const next=new URLSearchParams(latestFilters.current);if(v)next.set(key,v);else next.delete(key);if(key!=='page')next.delete('page');setFilters(next);};
 const setOpen=(id:string)=>navigate('/offplan/'+encodeURIComponent(id),{state:{catalogueSearch:filterParams.toString()}});
 const page=Math.max(1,Number(value('page','1'))||1),q=value('q'),region=value('region'),max=value('max_price');
 const dateField=value('date_field','construction_start'),sortOrder=value('sort_order','desc');
 const params=new URLSearchParams({q,developer_id:developer,region,offset:String((page-1)*24),limit:'24',date_field:dateField,sort_order:sortOrder});
 for(const key of ['max_price','sale_status','construction_status','date_from','date_to'])if(value(key))params.set(key,value(key));
 const list=useApi<any>('/api/offplan/catalog?'+params),status=useApi<any>('/api/offplan/catalog/status'),developers=useApi<any>('/api/offplan/catalog/developers');
 const rows=list.data?.projects||[],s=status.data;
 const statusOptions=(items:any[],labels:Record<string,string>)=>(items||[]).map((r:any)=>({value:r.status||'__missing__',label:`${r.status?labels[r.status]||VALUES[r.status]||r.status:'غير محددة بالمصدر'} (${r.count})`}));
 return <>
  <PageTitle title="مشاريع الإمارات على الخريطة" sub="كل المشاريع المحفوظة في النظام — صور وتفاصيل وملفات ومصدر كل معلومة" extra={<Button onClick={onManual}>إدارة المشاريع اليدوية</Button>}/>
  <Err error={list.error||status.error}/>
  {s&&<Card style={{marginBottom:16}}><Row gutter={16}><Col xs={12} md={6}><Statistic title="إجمالي المشاريع" value={s.all_projects??s.total}/></Col><Col xs={12} md={6}><Statistic title="إجمالي المطورين" value={s.all_developers??s.developers}/></Col><Col xs={12} md={6}><Statistic title="تفاصيلها مترجمة للعربية" value={s.translated}/></Col><Col xs={12} md={6}><Typography.Text>آخر حفظ ناجح<br/>{date(s.latest_sync)}</Typography.Text></Col></Row><div style={{marginTop:12}}>التحديث كل ٣ أيام · {s.total} مشروع من المصدر{Number(s.all_projects)>Number(s.total)?` و${Number(s.all_projects)-Number(s.total)} مشاريع مضافة يدويًا`:''}</div><div>نسخ الصور والملفات المحفوظة: {s.assets?.saved||0} من {s.assets?.total||0} · الصور المضغوطة: {s.assets?.compressed_images||0} · البروشورات المضغوطة: {s.assets?.compressed_brochures||0} · المستندات المحفوظة بلغتها الأصلية: {s.documents?.total||0}</div><div>ميزانية الترجمة المستقلة: {Number(s.translation_budget?.spent_and_reserved_usd||0).toFixed(3)}$ مستخدم أو محجوز من {Number(s.translation_budget?.approved_usd||0).toFixed(2)}$</div></Card>}
  {s?.incomplete_source_projects>0&&<Alert type="warning" showIcon style={{marginBottom:16}} message={`${s.incomplete_source_projects} مشروع به أقسام غير متاحة بسبب عطل بالمصدر؛ التفاصيل المتاحة محفوظة والجزء الناقص موضح داخل المشروع`}/>}
  <Card size="small" style={{marginBottom:16}}><Row gutter={[12,12]}>
   <Col xs={24} md={12} xl={6}><Input.Search allowClear defaultValue={q} key={q} aria-label="بحث المشاريع" placeholder="ابحث بالعربية أو باسم المشروع" onSearch={v=>update('q',v)}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label="الإمارة" placeholder="كل الإمارات" value={region||undefined} style={{width:'100%'}} options={REGIONS.map(r=>({value:r,label:REGION_AR[r]}))} onChange={v=>update('region',v||'')}/></Col>
   <Col xs={24} md={12} xl={6}><Select showSearch allowClear aria-label="اختيار المطور" placeholder="اختار المطور" value={developer||undefined} loading={developers.loading} optionFilterProp="label" options={(developers.data?.developers||[]).map((d:any)=>({value:String(d.id),label:`${d.name_ar?d.name_ar+' · ':''}${d.name} (${d.project_count})`}))} onChange={v=>update('developer',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><InputNumber min={0} aria-label="أقصى سعر بالدرهم" placeholder="أقصى سعر بالدرهم" value={max?Number(max):null} onChange={v=>update('max_price',v==null?'':String(v))} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label="حالة البيع" placeholder="كل حالات البيع" value={value('sale_status')||undefined} options={statusOptions(s?.sale_statuses,SALE)} onChange={v=>update('sale_status',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label="حالة الإنشاء" placeholder="كل حالات الإنشاء" value={value('construction_status')||undefined} options={statusOptions(s?.construction_statuses,CONSTRUCTION)} onChange={v=>update('construction_status',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select aria-label="التاريخ المستخدم للترتيب والفلترة" value={dateField} onChange={v=>update('date_field',v)} options={[{value:'construction_start',label:'تاريخ بدء البناء'},{value:'handover',label:'موعد التسليم'}]} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select aria-label="ترتيب المشاريع" value={sortOrder} onChange={v=>update('sort_order',v)} options={[{value:'desc',label:'الأحدث أولًا'},{value:'asc',label:'الأقدم أولًا'}]} style={{width:'100%'}}/></Col>
   <Col xs={12} md={6}><label htmlFor="project-date-from">من</label><Input id="project-date-from" aria-label="تاريخ المشروع من" type="date" value={value('date_from')} max={value('date_to')||undefined} onChange={e=>update('date_from',e.target.value)}/></Col>
   <Col xs={12} md={6}><label htmlFor="project-date-to">إلى</label><Input id="project-date-to" aria-label="تاريخ المشروع إلى" type="date" value={value('date_to')} min={value('date_from')||undefined} onChange={e=>update('date_to',e.target.value)}/></Col>
   <Col xs={24} md={12}><Space wrap style={{marginTop:20}}><Button onClick={()=>{list.reload();status.reload();}}>تحديث العرض</Button><Button onClick={()=>setFilters(new URLSearchParams())}>مسح الفلاتر</Button>{developer&&<Button onClick={()=>navigate('/developers?developer='+encodeURIComponent(developer))}>المطور في الدليل</Button>}</Space></Col>
  </Row><div style={{marginTop:12}}>{list.data?.total??'—'} مشروع مطابق · الترتيب حسب {dateField==='handover'?'موعد التسليم':'تاريخ بدء البناء'}{list.data?.missing_date_count>0&&` · ${list.data.missing_date_count} مشروع بلا تاريخ محدد يظهر في نهاية النتائج`}</div></Card>
  <Spin spinning={list.loading}><Row gutter={[16,16]}>{rows.map((p:any)=><Col xs={24} sm={12} xl={8} key={p.id}><Card hoverable role="button" tabIndex={0} aria-label={`فتح تفاصيل ${p.name_ar||p.name}`} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setOpen(p.id);}}} onClick={()=>setOpen(p.id)} cover={url(p.images?.[0])?<img loading="lazy" alt={p.name_ar||p.name} src={p.images[0]} style={{height:200,objectFit:'cover'}}/>:undefined}><Typography.Title level={5}>{p.name_ar||p.name}</Typography.Title>{p.name_ar&&<Typography.Text type="secondary">{p.name}</Typography.Text>}<div>{p.developer_ar||p.developer}</div><div>{[p.location_ar||p.location,p.city_ar||REGION_AR[p.city]||p.city].filter(Boolean).join(' · ')}</div><div style={{margin:'10px 0',fontWeight:700}}>{price(p.price_from)}</div><Space wrap><Tag color={p.source_sale_status==='on_sale'?'green':undefined}>{SALE[p.source_sale_status]||p.source_sale_status||'حالة البيع غير محددة'}</Tag><Tag color={p.source_construction_status==='under_construction'?'blue':undefined}>{CONSTRUCTION[p.source_construction_status]||p.source_construction_status||'حالة الإنشاء غير محددة'}</Tag>{p.translation_status!=='translated'&&p.source&&<Tag>الترجمة قيد الإعداد</Tag>}</Space><div style={{marginTop:10}}>بدء البناء: {projectDate(p.source_construction_start)}<br/>موعد التسليم: {projectDate(p.handover_date)}</div><div style={{fontSize:12,opacity:.7,marginTop:8}}>آخر تحديث بالمصدر: {date(p.source_updated_at||p.source_synced_at)}</div></Card></Col>)}</Row>{!list.loading&&!rows.length&&<Empty description="لا توجد مشاريع مطابقة"/>}</Spin>
  <Pagination current={page} pageSize={24} showSizeChanger={false} total={list.data?.total||0} onChange={v=>update('page',String(v))} style={{margin:'24px 0'}} showTotal={n=>`${n} مشروع`}/>
 </>;
}
