import { createContext, useContext, useEffect, useState } from 'react';
import { Alert, Button, Card, Col, Collapse, Descriptions, Drawer, Empty, Image, Input, InputNumber, Pagination, Row, Segmented, Select, Space, Spin, Statistic, Tabs, Tag, Typography } from 'antd';
import { useApi, PageTitle, Err } from '../hooks';

const REGIONS = ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'Ras Al Khaimah', 'Umm Al Quwain', 'Fujairah'];
const REGION_AR: Record<string,string> = {'Dubai':'دبي','Abu Dhabi':'أبوظبي','Sharjah':'الشارقة','Ajman':'عجمان','Ras Al Khaimah':'رأس الخيمة','Umm Al Quwain':'أم القيوين','Fujairah':'الفجيرة'};
const LABELS: Record<string,string> = {project:'تفاصيل المشروع',overview:'الوصف',media:'الصور والملفات',payment_plan:'خطط السداد',units:'الوحدات', 'points-of-interest':'الموقع والأماكن القريبة',parkings:'مواقف السيارات','partnership-terms':'شروط التعاون','sales-contacts':'فريق المبيعات','broker-contacts':'فريق الوسيط','developer-news':'أخبار المطور','onboarding-video':'فيديو المشروع','marketing-block':'معلومات التسويق','units/statistics':'إحصاءات الوحدات','buildings/statistics':'تفاصيل المباني',id:'المرجع',name:'الاسم',developer:'المطور',description:'الوصف',short_description:'وصف مختصر',construction_start_date:'بدء الإنشاء',construction_end_date:'التسليم',latitude:'خط العرض',longitude:'خط الطول',price:'السعر',min_price:'أقل سعر',price_per_area:'السعر لكل قدم مربع',size:'المساحة بالقدم المربع',status:'الحالة',sale_status:'حالة البيع',bedrooms:'غرف النوم',floor:'الطابق',floor_label:'الطابق',unit_type:'نوع الوحدة',type:'النوع',layout:'مخطط الوحدة',layout_type:'نوع المخطط',building_id:'مرجع المبنى',modified:'آخر تعديل بالمصدر',created:'تاريخ الإضافة',amenities:'المرافق',inventories:'أنواع الوحدات',unit_types:'أنواع العقارات',furnishing:'التأثيث',service_charge:'رسوم الخدمة',resale_conditions:'شروط إعادة البيع',total_area:'المساحة الإجمالية',readiness_progress:'نسبة الإنجاز',general_plan:'المخطط العام',cover_image:'الصورة الرئيسية',brochure:'البروشور',escrow_account:'حساب الضمان',dld_legality:'بيانات دائرة الأراضي',legality_registry:'السجل العقاري',floors:'الطوابق',deposit_description:'الدفعة المقدمة',launch_date:'تاريخ الإطلاق',property_class:'فئة العقار',is_branded_project:'مشروع بعلامة تجارية',commission_rate:'العمولة',commission_payout_days:'مدة صرف العمولة بالأيام',payout_conditions:'شروط صرف العمولة',contract_form_url:'نموذج العقد',documents:'المستندات',developer_contact:'التواصل مع المطور',location:'الموقع',country:'الدولة',region:'الإمارة',district:'المنطقة',sector:'القطاع',village:'الحي',points_of_interest:'الأماكن القريبة',distance:'المسافة بالكيلومتر',time:'مدة الوصول',steps:'الأقساط',has_post_handover:'سداد بعد التسليم',percentage:'النسبة',amount:'المبلغ',date:'التاريخ',images:'الصور',videos:'الفيديوهات',files:'الملفات',links:'الروابط',url:'الرابط',file:'الملف',image:'الصورة',metadata:'مواصفات الملف',results:'البيانات',count:'العدد',total_units:'إجمالي الوحدات',sold_units:'الوحدات المباعة',sold_units_percentage:'نسبة الوحدات المباعة',all_buildings_stats:'إجمالي المباني',buildings:'المباني',max_floor:'أعلى طابق',broker:'الوسيط',logo:'الشعار',email:'البريد',phone:'الهاتف',phone_number:'رقم الهاتف',whatsapp:'واتساب',title:'العنوان',text:'النص',value:'القيمة',label:'البيان',currency:'العملة',available_units:'الوحدات المتاحة',video_reviews:'فيديوهات العرض',post_handover:'بعد التسليم',payment_plan_name:'اسم خطة السداد'};
const VALUES: Record<string,string>={on_sale:'متاح للبيع',sold_out:'مباع بالكامل',under_construction:'قيد الإنشاء',completed:'مكتمل',active:'نشط',handed_over:'تم التسليم',upcoming:'قادم',eoi:'إبداء اهتمام',start_of_sales:'بدء المبيعات',AE:'الإمارات العربية المتحدة',AED:'درهم إماراتي',apartment:'شقة',apartments:'شقق',villa:'فيلا',retail:'تجاري',available:'متاح',sold:'مباع',reserved:'محجوز',interior:'داخلي',exterior:'خارجي',lobby:'الردهة',cover_image:'الصورة الرئيسية',general_plan:'المخطط العام'};
function url(v: unknown): v is string {if(typeof v==='string'&&v.startsWith('/api/offplan/catalog-assets/'))return true;try { const u=new URL(String(v)); return u.protocol==='https:' && !u.username && !u.password; } catch {return false;}}
const date=(v: any)=>v ? new Date(v).toLocaleString('ar-AE') : 'غير متاح';
const price=(v:any)=>v == null ? 'السعر غير متاح' : `${Number(v).toLocaleString('ar-AE')} درهم`;

const FieldLabels=createContext<Record<string,string>>({});
function ArrayValue({items,ar,depth}:{items:any[];ar:boolean;depth:number}) {
 const [page,setPage]=useState(1);useEffect(()=>setPage(1),[items]);
 return <div>{items.slice((page-1)*12,page*12).map((item,i)=><Card size="small" key={i} style={{marginBottom:8}}><Value value={item} ar={ar} depth={depth+1}/></Card>)}{items.length>12&&<Pagination size="small" current={page} pageSize={12} showSizeChanger={false} total={items.length} onChange={setPage} showTotal={n=>`${n} عنصر`}/>}</div>;
}
function Value({value, ar, depth=0}:{value:any;ar:boolean;depth?:number}):any {
 const labels=useContext(FieldLabels);
 if(value==null || value==='')return <Typography.Text type="secondary">غير متاح بالمصدر</Typography.Text>;
 if(typeof value==='boolean')return value?'نعم':'لا';
 if(typeof value==='number')return String(value);
 if(typeof value==='string')return url(value)?<a href={value} target="_blank" rel="noopener noreferrer">فتح الملف أو المصدر ↗</a>:<span style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{ar ? VALUES[value] || value : value}</span>;
 if(Array.isArray(value))return value.length ? <ArrayValue items={value} ar={ar} depth={depth}/>:<Typography.Text type="secondary">لا توجد بيانات بهذا القسم</Typography.Text>;
 const entries=Object.entries(value).filter(([k])=>!['next','previous'].includes(k));
 return <Descriptions column={1} size="small" bordered items={entries.map(([k,v])=>({key:k,label:ar?LABELS[k]||labels[k]||k:k,children:<Value value={v} ar={ar} depth={depth+1}/>}))}/>;
}

function ProjectDrawer({id,onClose}:{id:string|null;onClose:()=>void}) {
 const result=useApi<any>(id?`/api/offplan/catalog/${encodeURIComponent(id)}`:null);
 const [language,setLanguage]=useState('ar');const p=result.data?.project;const ar=language==='ar';
 useEffect(()=>{setLanguage('ar');},[id]);
 const original=p?.original?.sections || {};const translated=p?.arabic || {};const fresh=p?.source_hash===p?.translation_source_hash;
 const sections=Object.entries(original).map(([key,part]:[string,any])=>({key,label:LABELS[key]||key,children:part.status===404?<Empty description="هذا القسم غير متاح بالمصدر"/>:<Value value={ar&&fresh&&translated[key] ? translated[key] : part.data} ar={ar}/>}));
 return <Drawer open={!!id} onClose={onClose} width={1000} title={p?(ar?p.name_ar||p.name:p.name):'تفاصيل المشروع'} styles={{body:{overflowWrap:'anywhere'}}}>
   <Err error={result.error}/>{result.loading&&!p?<Spin/>:p&&<FieldLabels.Provider value={p.arabic_labels || {}}>
    <Space wrap style={{marginBottom:16}}><Segmented value={language} onChange={v=>setLanguage(String(v))} options={[{value:'ar',label:'العربية'},{value:'en',label:'English original'}]}/><Tag>{p.source_region?REGION_AR[p.source_region]||p.source_region:'الإمارة غير محددة بالمصدر'}</Tag>{url(p.source_url)&&<a href={p.source_url} target="_blank" rel="noopener noreferrer">المشروع في المصدر ↗</a>}</Space>
    <Alert style={{marginBottom:16}} type="info" showIcon message={`حُفظ في الصائب: ${date(p.source_synced_at)} · تحديث المصدر: ${date(p.source_updated_at)}`} description="الأسعار والتوافر لقطة من المصدر في وقت التحديث، وتحتاج تأكيد المطور قبل الحجز."/>
    {ar&&!fresh&&<Alert type="warning" showIcon message="الترجمة العربية الكاملة قيد الإعداد؛ النص الأصلي محفوظ" style={{marginBottom:16}}/>}
    {p.local_archive&&<Alert type={p.local_archive.pending?'warning':'success'} style={{marginBottom:16}} message={`نسخ محفوظة على الصائب: ${p.local_archive.local} من ${p.local_archive.total} صورة وملف`} description={p.local_archive.pending?'باقي النسخ قيد النقل؛ الملفات غير المنقولة تفتح من المصدر مؤقتًا':'الصور والملفات الأصلية محفوظة محليًا على الصائب'}/>}
    <Tabs destroyOnHidden items={[
     {key:'summary',label:'نظرة عامة',children:<><Descriptions column={{xs:1,sm:2}} bordered items={[{key:'developer',label:'المطور',children:ar?p.developer_ar||p.developer:p.developer},{key:'price',label:'السعر',children:price(p.price_from)},{key:'location',label:'المكان',children:ar?[p.location_ar||p.location,p.city_ar||REGION_AR[p.city]||p.city].filter(Boolean).join('، '):[p.location,p.city].filter(Boolean).join('، ')},{key:'handover',label:'موعد التسليم بالمصدر',children:p.source_handover||p.handover_date||'غير متاح'},{key:'status',label:'حالة البيع',children:VALUES[p.source_sale_status]||p.source_sale_status||p.status},{key:'count',label:'إجمالي الوحدات',children:p.total_units??'غير متاح'}]}/><Typography.Paragraph style={{whiteSpace:'pre-wrap',marginTop:16}}>{ar&&fresh?p.description_ar||p.description:p.description}</Typography.Paragraph></>},
     {key:'gallery',label:`الصور (${p.images?.length||0})`,children:<Image.PreviewGroup><Row gutter={[12,12]}>{(p.images||[]).filter(url).map((src:string)=><Col xs={12} md={8} key={src}><Image src={src} width="100%" loading="lazy" style={{height:180,objectFit:'cover'}}/></Col>)}</Row></Image.PreviewGroup>},
     {key:'documents',label:'المستندات الأصلية والعربية',children:<Space direction="vertical" style={{width:'100%'}}>{(original.media?.data?.files||[]).map((file:any,i:number)=><Card size="small" key={i}><strong>{file.name||file.file_type||`مستند ${i+1}`}</strong><div>{url(file.file)&&<a href={file.file} target="_blank" rel="noopener noreferrer">فتح المستند الأصلي</a>}</div></Card>)}{(p.document_translations||[]).map((doc:any,i:number)=><Card size="small" key={doc.source_url}><div>النص العربي للمستند {i+1}</div>{doc.arabic_url?<a href={doc.arabic_url}>تحميل النص العربي المترجم</a>:<Typography.Text type="secondary">{doc.status==='needs_ocr'?'المستند المصوّر يحتاج قراءة للنص داخل الصور':doc.status==='extraction_review'?'قراءة المستند تحتاج مراجعة':'ترجمة المستند قيد الإعداد'}</Typography.Text>}</Card>)}{!original.media?.data?.files?.length&&<Empty description="لا توجد مستندات بالمصدر"/>}</Space>},
     {key:'all',label:'كل التفاصيل والملفات',children:<Collapse items={sections} accordion/>}
    ]}/>
   </FieldLabels.Provider>}
 </Drawer>;
}

export default function OffplanCatalog({onManual}:{onManual:()=>void}) {
 const [q,setQ]=useState(''),[developer,setDeveloper]=useState(''),[region,setRegion]=useState(''),[max,setMax]=useState<number|null>(null),[page,setPage]=useState(1),[open,setOpen]=useState<string|null>(null);
 const params=new URLSearchParams({q,developer,region,offset:String((page-1)*24),limit:'24'});if(max!=null)params.set('max_price',String(max));
 const list=useApi<any>('/api/offplan/catalog?'+params),status=useApi<any>('/api/offplan/catalog/status');
 const rows=list.data?.projects||[],s=status.data;
 const change=(fn:()=>void)=>{setPage(1);fn();};
 return <>
  <PageTitle title="مشاريع الإمارات على الخريطة" sub="كل المشاريع المحفوظة في الصائب — صور وتفاصيل وملفات ومصدر كل معلومة" extra={<Button onClick={onManual}>إدارة المشاريع اليدوية</Button>}/>
  <Err error={list.error||status.error}/>
  {s&&<Card style={{marginBottom:16}}><Row gutter={16}><Col xs={12} md={6}><Statistic title="مشاريع المصدر المستوردة" value={s.total}/></Col><Col xs={12} md={6}><Statistic title="المطورون" value={s.developers}/></Col><Col xs={12} md={6}><Statistic title="تفاصيلها مترجمة للعربية" value={s.translated}/></Col><Col xs={12} md={6}><Typography.Text>آخر حفظ ناجح<br/>{date(s.latest_sync)}</Typography.Text></Col></Row><div style={{marginTop:12}}>{s.sync?.status==='complete'?'اكتملت مطابقة قائمة المصدر':'جاري استكمال الاستيراد والمطابقة'} · التحديث المطلوب كل ٣ أيام من حساب كروم</div><div>الصور والملفات الأصلية المحفوظة: {s.assets?.saved||0} من {s.assets?.total||0} · نصوص المستندات المترجمة: {s.documents?.translated||0} من {s.documents?.total||0}</div><div>ميزانية الترجمة المستقلة: {Number(s.translation_budget?.spent_and_reserved_usd||0).toFixed(3)}$ مستخدم أو محجوز من {Number(s.translation_budget?.approved_usd||0).toFixed(2)}$</div></Card>}
  <Space wrap style={{marginBottom:16}}>
   <Input.Search allowClear placeholder="ابحث بالعربية أو باسم المشروع" onSearch={v=>change(()=>setQ(v))} style={{width:270}}/>
   <Select allowClear placeholder="كل الإمارات" style={{width:180}} options={REGIONS.map(r=>({value:r,label:REGION_AR[r]}))} onChange={v=>change(()=>setRegion(v||''))}/>
   <Input.Search allowClear placeholder="اسم أي مطور" onSearch={v=>change(()=>setDeveloper(v))} style={{width:220}}/>
   <InputNumber min={0} placeholder="أقصى سعر بالدرهم" value={max} onChange={v=>change(()=>setMax(v))} style={{width:190}}/>
   <Button onClick={()=>{list.reload();status.reload();}}>تحديث العرض</Button>
  </Space>
  <Spin spinning={list.loading}><Row gutter={[16,16]}>{rows.map((p:any)=><Col xs={24} sm={12} xl={8} key={p.id}><Card hoverable role="button" tabIndex={0} aria-label={`فتح تفاصيل ${p.name_ar||p.name}`} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setOpen(p.id);}}} onClick={()=>setOpen(p.id)} cover={url(p.images?.[0])?<img loading="lazy" alt={p.name_ar||p.name} src={p.images[0]} style={{height:200,objectFit:'cover'}}/>:undefined}><Typography.Title level={5}>{p.name_ar||p.name}</Typography.Title>{p.name_ar&&<Typography.Text type="secondary">{p.name}</Typography.Text>}<div>{p.developer_ar||p.developer}</div><div>{[p.location_ar||p.location,p.city_ar||REGION_AR[p.city]||p.city].filter(Boolean).join(' · ')}</div><div style={{margin:'10px 0',fontWeight:700}}>{price(p.price_from)}</div><Space wrap><Tag>{VALUES[p.source_sale_status]||VALUES[p.status]||p.source_sale_status||p.status}</Tag>{p.translation_status!=='translated'&&p.source&&<Tag>الترجمة قيد الإعداد</Tag>}</Space><div style={{fontSize:12,opacity:.7,marginTop:8}}>آخر حفظ: {date(p.source_synced_at)}</div></Card></Col>)}</Row>{!list.loading&&!rows.length&&<Empty description="لا توجد مشاريع مطابقة"/>}</Spin>
  <Pagination current={page} pageSize={24} showSizeChanger={false} total={list.data?.total||0} onChange={setPage} style={{margin:'24px 0'}} showTotal={n=>`${n} مشروع`}/>
  <ProjectDrawer key={open||'closed'} id={open} onClose={()=>setOpen(null)}/>
 </>;
}
