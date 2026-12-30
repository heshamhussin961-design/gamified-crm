import { isEn, lang, t } from '../i18n';
import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { Alert, Button, Card, Col, Collapse, Descriptions, Empty, Image, Input, InputNumber, Pagination, Row, Segmented, Select, Space, Spin, Statistic, Tag, Typography } from 'antd';
import { useApi, PageTitle, Err } from '../hooks';
import { api } from '../api';
import { useCatalogRead } from '../pages/listingData';
import { SourceRefreshStatus } from './SourceRefreshStatus';

async function readCatalog(path: string) {
  const result = await api<any>(path);
  if (!Array.isArray(result?.projects) || !Number.isSafeInteger(result.total) || result.total < 0) {
    throw new Error(t('تعذر تحميل العقارات'));
  }
  return result;
}

async function readCatalogProject(path: string) {
  const result = await api<any>(path);
  if (!result?.project?.id) throw new Error(t('تعذر تحميل تفاصيل المشروع'));
  return result;
}

const REGIONS = ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'Ras Al Khaimah', 'Umm Al Quwain', 'Fujairah'];
const REGION_AR: Record<string,string> = {'Dubai':t("دبي"),'Abu Dhabi':t("أبوظبي"),'Sharjah':t("الشارقة"),'Ajman':t("عجمان"),'Ras Al Khaimah':t("رأس الخيمة"),'Umm Al Quwain':t("أم القيوين"),'Fujairah':t("الفجيرة")};
const LABELS: Record<string,string> = {project:t("تفاصيل المشروع"),overview:t("الوصف"),media:t("الصور والملفات"),payment_plan:t("خطط السداد"),units:t("الوحدات"), 'points-of-interest':t("الموقع والأماكن القريبة"),parkings:t("مواقف السيارات"),'partnership-terms':t("شروط التعاون"),'sales-contacts':t("فريق المبيعات"),'broker-contacts':t("فريق الوسيط"),'developer-news':t("أخبار المطور"),'onboarding-video':t("فيديو المشروع"),'marketing-block':t("معلومات التسويق"),'units/statistics':t("إحصاءات الوحدات"),'buildings/statistics':t("تفاصيل المباني"),id:t("المرجع"),name:t("الاسم"),developer:t("المطور"),description:t("الوصف"),short_description:t("وصف مختصر"),construction_start_date:t("بدء الإنشاء"),construction_end_date:t("التسليم"),latitude:t("خط العرض"),longitude:t("خط الطول"),price:t("السعر"),min_price:t("أقل سعر"),price_per_area:t("السعر لكل قدم مربع"),size:t("المساحة بالقدم المربع"),status:t("الحالة"),sale_status:t("حالة البيع"),bedrooms:t("غرف النوم"),floor:t("الطابق"),floor_label:t("الطابق"),unit_type:t("نوع الوحدة"),type:t("النوع"),layout:t("مخطط الوحدة"),layout_type:t("نوع المخطط"),building_id:t("مرجع المبنى"),modified:t("آخر تعديل بالمصدر"),created:t("تاريخ الإضافة"),amenities:t("المرافق"),inventories:t("أنواع الوحدات"),unit_types:t("أنواع العقارات"),furnishing:t("التأثيث"),service_charge:t("رسوم الخدمة"),resale_conditions:t("شروط إعادة البيع"),total_area:t("المساحة الإجمالية"),readiness_progress:t("نسبة الإنجاز"),general_plan:t("المخطط العام"),cover_image:t("الصورة الرئيسية"),brochure:t("البروشور"),escrow_account:t("حساب الضمان"),dld_legality:t("بيانات دائرة الأراضي"),legality_registry:t("السجل العقاري"),floors:t("الطوابق"),deposit_description:t("الدفعة المقدمة"),launch_date:t("تاريخ الإطلاق"),property_class:t("فئة العقار"),is_branded_project:t("مشروع بعلامة تجارية"),commission_rate:t("العمولة"),commission_payout_days:t("مدة صرف العمولة بالأيام"),payout_conditions:t("شروط صرف العمولة"),contract_form_url:t("نموذج العقد"),documents:t("المستندات"),developer_contact:t("التواصل مع المطور"),location:t("الموقع"),country:t("الدولة"),region:t("الإمارة"),district:t("المنطقة"),sector:t("القطاع"),village:t("الحي"),points_of_interest:t("الأماكن القريبة"),distance:t("المسافة بالكيلومتر"),time:t("مدة الوصول"),steps:t("الأقساط"),has_post_handover:t("سداد بعد التسليم"),percentage:t("النسبة"),amount:t("المبلغ"),date:t("التاريخ"),images:t("الصور"),videos:t("الفيديوهات"),files:t("الملفات"),links:t("الروابط"),url:t("الرابط"),file:t("الملف"),image:t("الصورة"),metadata:t("مواصفات الملف"),results:t("البيانات"),count:t("العدد"),total_units:t("إجمالي الوحدات"),sold_units:t("الوحدات المباعة"),sold_units_percentage:t("نسبة الوحدات المباعة"),all_buildings_stats:t("إجمالي المباني"),buildings:t("المباني"),max_floor:t("أعلى طابق"),broker:t("الوسيط"),logo:t("الشعار"),email:t("البريد"),phone:t("الهاتف"),phone_number:t("رقم الهاتف"),whatsapp:t("واتساب"),title:t("العنوان"),text:t("النص"),value:t("القيمة"),label:t("البيان"),currency:t("العملة"),available_units:t("الوحدات المتاحة"),video_reviews:t("فيديوهات العرض"),post_handover:t("بعد التسليم"),payment_plan_name:t("اسم خطة السداد"),children:t("العناصر الفرعية")};
const VALUES: Record<string,string>={on_sale:t("متاح للبيع"),sold_out:t("مباع بالكامل"),under_construction:t("قيد الإنشاء"),completed:t("مكتمل"),active:t("نشط"),handed_over:t("تم التسليم"),upcoming:t("قادم"),eoi:t("إبداء اهتمام"),start_of_sales:t("بدء المبيعات"),AE:t("الإمارات العربية المتحدة"),AED:t("درهم إماراتي"),apartment:t("شقة"),apartments:t("شقق"),villa:t("فيلا"),retail:t("تجاري"),available:t("متاح"),sold:t("مباع"),reserved:t("محجوز"),interior:t("داخلي"),exterior:t("خارجي"),lobby:t("الردهة"),cover_image:t("الصورة الرئيسية"),general_plan:t("المخطط العام")};
function url(v: unknown): v is string {if(typeof v==='string'&&v.startsWith('/api/offplan/catalog-assets/'))return true;try { const u=new URL(String(v)); return u.protocol==='https:' && !u.username && !u.password; } catch {return false;}}
const date=(v: any)=>v ? new Date(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE') : t("غير متاح");
const projectDate=(v:any)=>v ? /^\d{4}-\d{2}-\d{2}/.test(String(v)) ? String(v).slice(0,10) : new Date(v).toLocaleDateString(isEn ? 'en-AE' : 'ar-AE') : t("غير متاح بالمصدر");
const SALE:Record<string,string>={on_sale:t("متاح للبيع"),out_of_stock:t("لا يوجد مخزون متاح"),sold_out:t("مباع بالكامل"),presale:t("ما قبل البيع"),eoi:t("إبداء اهتمام"),announced:t("مُعلن عنه"),start_of_sales:t("بدء المبيعات")};
const CONSTRUCTION:Record<string,string>={under_construction:t("تحت الإنشاء"),completed:t("مكتمل"),planned:t("مخطط"),not_started:t("لم يبدأ الإنشاء")};
const price=(v:any)=>v == null ? t("السعر غير متاح") : t("{0} درهم", Number(v).toLocaleString(isEn ? 'en-AE' : 'ar-AE'));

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
 return <div>{items.slice((page-1)*12,page*12).map((item,i)=><Card size="small" key={i} style={{marginBottom:8}}><Value value={item} ar={ar} depth={depth+1}/></Card>)}{items.length>12&&<Pagination size="small" current={page} pageSize={12} showSizeChanger={false} total={items.length} onChange={setPage} showTotal={n=>t("{0} عنصر", n)}/>}</div>;
}
function Value({value, ar, depth=0, field=''}:{value:any;ar:boolean;depth?:number;field?:string}):any {
 const labels=useContext(FieldLabels);const files=useContext(FileLinks);
 if(value==null || value==='')return <Typography.Text type="secondary">{t("غير متاح بالمصدر")}</Typography.Text>;
 if(typeof value==='boolean')return value?t("نعم"):t("لا");
 if(typeof value==='number')return String(value);
 if(typeof value==='string'){const file=files.find(f=>f.view_url===value||f.source_url===value);return url(value)?<Space wrap><a href={value} target="_blank" rel="noopener noreferrer">{t("عرض الملف أو المصدر ↗")}</a>{file&&<Button size="small" href={file.download_url}>{t("تحميل")}</Button>}</Space>:<span style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{SALE[value] || CONSTRUCTION[value] || VALUES[value] || value}</span>;}
 if(Array.isArray(value))return value.length ? <ArrayValue items={value} ar={ar} depth={depth}/>:<Typography.Text type="secondary">{t("لا توجد بيانات بهذا القسم")}</Typography.Text>;
 const entries=Object.entries(value).filter(([k])=>!['next','previous'].includes(k));
 const metadataLabels:Record<string,string>={size:t("حجم الملف بالبايت"),width:t("العرض بالبكسل"),height:t("الارتفاع بالبكسل")};
 return <Descriptions column={1} size="small" bordered items={entries.map(([k,v])=>({key:k,label:(field==='metadata'?metadataLabels[k]:undefined)||LABELS[k]||(ar?labels[k]:undefined)||k.replace(/_/g,' '),children:<Value value={v} ar={ar} depth={depth+1} field={k}/>}))}/>;
}

export function OffplanProjectPage() {
 const {id}=useParams();const navigate=useNavigate();const location=useLocation();const back=()=>navigate('/offplan'+(location.state?.catalogueSearch?'?'+location.state.catalogueSearch:''));
 const result=useCatalogRead(id?`/api/offplan/catalog/${encodeURIComponent(id)}`:null,readCatalogProject);
 const [language,setLanguage]=useState<string>(lang);const p=result.data?.project;const ar=language==='ar';
 useEffect(()=>{setLanguage(lang);window.scrollTo(0,0);},[id]);
 if(!p)return <><Button onClick={back}>{t("العودة للمشاريع")}</Button><Err error={result.error}/>{result.error&&<Button onClick={()=>result.reload()}>{t("إعادة المحاولة")}</Button>}{result.loading&&<Spin/>}</>;
 const original=p.original?.sections||{},translated=p.arabic||{},fresh=p.source_hash===p.translation_source_hash;
 const part=(key:string)=>ar&&fresh&&translated[key]!==undefined?translated[key]:original[key]?.data;
 const files:any[]=p.download_files||[],documents=files.filter(f=>!f.is_image),photos=(p.images||[]).filter(url);
 const label=(f:any)=>({brochure:t("بروشور المشروع"),floor_plan:t("مخططات الوحدات"),payment_plan:t("خطة السداد"),presentation:t("عرض المشروع"),analytics_report:t("تقرير المشروع")} as Record<string,string>)[f.category]||t("مستند المشروع");
 const brochure=documents.find(f=>f.category==='brochure');
 const sections=Object.entries(original).filter(([key])=>!['units','payment_plan'].includes(key)).map(([key,value]:[string,any])=>({key,label:LABELS[key]||key,children:value.status===404?<Empty description={t("هذا القسم غير متاح بالمصدر")}/>:<Value value={part(key)} ar={ar}/>}));
 const fileFor=(src:string)=>files.find(f=>f.view_url===src||f.source_url===src);
 return <FieldLabels.Provider value={p.arabic_labels||{}}><FileLinks.Provider value={files}>
  <div style={{maxWidth:1440,margin:'0 auto',overflowWrap:'anywhere'}}>
   <Space wrap style={{marginBottom:18}}><Button onClick={back}>{t("العودة للمشاريع")}</Button><Button onClick={()=>navigate('/map-view?project='+encodeURIComponent(p.id))}>{t("مكان المشروع على الخريطة")}</Button><Segmented value={language} onChange={v=>setLanguage(String(v))} options={[{value:'ar',label:t("العربية")},{value:'en',label:t('الأصل الإنجليزي')}]}/></Space>
   <PageTitle title={ar?p.name_ar||p.name:p.name} sub={[ar?p.developer_ar||p.developer:p.developer,ar?p.location_ar||p.location:p.location,REGION_AR[p.source_region]||p.source_region].filter(Boolean).join(' · ')} extra={brochure?<Button type="primary" href={brochure.download_url}>{t("تحميل بروشور PDF")}</Button>:undefined}/>
   <Err error={result.error}/>
   {ar&&!fresh&&<Alert type="warning" showIcon message={t("الترجمة العربية قيد الإعداد؛ كل التفاصيل الأصلية محفوظة")} style={{marginBottom:16}}/>}
   {p.source_complete===false&&<Alert type="warning" showIcon message={t("جزء من بيانات المشروع غير متاح بسبب عطل بالمصدر")} description={(p.original?.errors||[]).map((e:any)=>LABELS[e.section]||e.section).join(t("، "))} style={{marginBottom:16}}/>}
   <Row gutter={[20,20]}>
    <Col xs={24} lg={15}>{photos.length?<Image.PreviewGroup><Image src={photos[0]} alt={p.name} width="100%" style={{height:360,objectFit:'cover',borderRadius:18}}/></Image.PreviewGroup>:<Card><Empty description={t("لا توجد صورة بالمصدر")}/></Card>}</Col>
    <Col xs={24} lg={9}><Card style={{height:'100%'}}><Statistic title={t("السعر من")} value={p.price_from==null?t("غير متاح"):Number(p.price_from).toLocaleString(isEn ? 'en-AE' : 'ar-AE')} suffix={p.price_from==null?'':t("درهم")}/><Descriptions column={1} style={{marginTop:16}} items={[{key:'developer',label:t("المطور"),children:<Button type="link" style={{padding:0,whiteSpace:'normal',height:'auto'}} onClick={()=>navigate('/developers'+(p.developer_id?'?developer='+encodeURIComponent(p.developer_id):''))}>{ar?p.developer_ar||p.developer:p.developer}</Button>},{key:'construction-start',label:t("بدء البناء"),children:projectDate(p.source_construction_start)},{key:'handover',label:t("موعد التسليم"),children:projectDate(p.handover_date)},{key:'sale-status',label:t("حالة البيع"),children:SALE[p.source_sale_status]||p.source_sale_status||t("غير محددة بالمصدر")},{key:'construction-status',label:t("حالة الإنشاء"),children:CONSTRUCTION[p.source_construction_status]||p.source_construction_status||t("غير محددة بالمصدر")},{key:'count',label:t("الوحدات بحسب المصدر"),children:p.total_units??t("غير متاح")}]}/><Space wrap style={{marginTop:16}}><Button href="#project-documents">{t("الملفات والتحميل (")}{documents.length})</Button><Button href="#project-units">{t("الوحدات والمخططات")}</Button><Button href="#project-gallery">{t("كل الصور (")}{photos.length})</Button></Space></Card></Col>
   </Row>
   <Card id="project-documents" title={t("ملفات المشروع — عرض وتحميل")} style={{marginTop:20,scrollMarginTop:24}}>
    <Typography.Paragraph type="secondary">{t("المستندات بلغتها الأصلية؛ الإنجليزي إنجليزي والعربي عربي.")}</Typography.Paragraph>
    {documents.length?<Row gutter={[12,12]}>{documents.map(f=><Col xs={24} md={12} xl={8} key={f.asset_key}><Card size="small" style={{height:'100%'}}><Tag color="blue">{label(f)}</Tag><Typography.Paragraph style={{marginTop:10,overflowWrap:'anywhere'}}>{f.name}</Typography.Paragraph><Space wrap><Button type="primary" href={f.download_url}>{t("تحميل الملف")}</Button><Button href={f.view_url} target="_blank" rel="noopener noreferrer">{t("عرض الملف")}</Button></Space><div style={{marginTop:10,fontSize:12,opacity:.7}}>{f.status==='ready'?t("محفوظ داخل النظام"):t("متاح للتحميل من المصدر؛ حفظه داخل النظام جارٍ")}{f.bytes?` · ${(Number(f.bytes)/1048576).toFixed(1)} MB`:''}</div></Card></Col>)}</Row>:<Empty description={t("المصدر لم يرفق مستندات لهذا المشروع")}/>}
   </Card>
   <Card title={t("عن المشروع")} style={{marginTop:20}}><ProjectDescription text={ar&&fresh?p.description_ar||p.description:p.description}/></Card>
   <Card id="project-gallery" title={t("صور المشروع ({0})", photos.length)} style={{marginTop:20,scrollMarginTop:24}}><Image.PreviewGroup><Row gutter={[16,16]}>{photos.map((src:string,i:number)=><Col xs={24} sm={12} lg={8} key={src}><Image src={src} alt={t("{0} — صورة {1}", p.name, i+1)} width="100%" loading="lazy" style={{height:220,objectFit:'cover',borderRadius:10}}/>{fileFor(src)?.download_url&&<Button size="small" href={fileFor(src).download_url} style={{marginTop:8}}>{t("تحميل الصورة")}</Button>}</Col>)}</Row></Image.PreviewGroup></Card>
   <Card id="project-units" title={t("كل الوحدات والمخططات")} style={{marginTop:20,scrollMarginTop:24}}><Value value={part('units')} ar={ar}/></Card>
   <Card title={t("خطط السداد")} style={{marginTop:20}}><Value value={part('payment_plan')} ar={ar}/></Card>
   <Card title={t("باقي تفاصيل المشروع")} style={{marginTop:20}}><Collapse items={sections} accordion/></Card>
   <Alert style={{marginTop:20}} type="info" message={t("آخر حفظ: {0} · تحديث المصدر: {1}", date(p.source_synced_at), date(p.source_updated_at))} description={<>{p.local_archive&&<div>{t("نسخ محفوظة على النظام:")}{' '}{p.local_archive.local} {' '}{t("من")}{' '}{p.local_archive.total} {' '}{t("صورة وملف")}</div>}{t("الأسعار والتوافر بحسب وقت التحديث، وتحتاج تأكيد المطور قبل الحجز.")}{' '}{url(p.source_url)&&<a href={p.source_url} target="_blank" rel="noopener noreferrer">{t("فتح المصدر")}</a>}</>}/>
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
 const list=useCatalogRead('/api/offplan/catalog?'+params,readCatalog),status=useApi<any>('/api/offplan/catalog/status'),developers=useApi<any>('/api/offplan/catalog/developers');
 const rows=list.data?.projects||[],s=status.data;
 const statusOptions=(items:any[],labels:Record<string,string>)=>(items||[]).map((r:any)=>({value:r.status||'__missing__',label:`${r.status?labels[r.status]||VALUES[r.status]||r.status:t("غير محددة بالمصدر")} (${r.count})`}));
 return <>
  <PageTitle title={t("مشاريع الإمارات على الخريطة")} sub={t("كل المشاريع المحفوظة في النظام — صور وتفاصيل وملفات ومصدر كل معلومة")} extra={<Button onClick={onManual}>{t("إدارة المشاريع اليدوية")}</Button>}/>
  <Err error={list.error||status.error||developers.error}/>
  <SourceRefreshStatus value={s?.server_refresh} sources={['reelly']} />
  {s&&<Card style={{marginBottom:16}}><Row gutter={16}><Col xs={12} md={6}><Statistic title={t("إجمالي المشاريع")} value={s.all_projects??s.total}/></Col><Col xs={12} md={6}><Statistic title={t("إجمالي المطورين")} value={s.all_developers??s.developers}/></Col><Col xs={12} md={6}><Statistic title={t("تفاصيلها مترجمة للعربية")} value={s.translated}/></Col><Col xs={12} md={6}><Typography.Text>{t("آخر حفظ ناجح")}<br/>{date(s.latest_sync)}</Typography.Text></Col></Row><div style={{marginTop:12}}>{t("التحديث كل ٢٤ ساعة ·")}{' '}{s.total} {' '}{t("مشروع من المصدر")}{Number(s.all_projects)>Number(s.total)?t(" و{0} مشاريع مضافة يدويًا", Number(s.all_projects)-Number(s.total)):''}</div><div>{t("نسخ الصور والملفات المحفوظة:")}{' '}{s.assets?.saved||0} {' '}{t("من")}{' '}{s.assets?.total||0} {' '}{t("· الصور المضغوطة:")}{' '}{s.assets?.compressed_images||0} {' '}{t("· البروشورات المضغوطة:")}{' '}{s.assets?.compressed_brochures||0} {' '}{t("· المستندات المحفوظة بلغتها الأصلية:")}{' '}{s.documents?.total||0}</div><div>{t("ميزانية الترجمة المستقلة:")}{' '}{Number(s.translation_budget?.spent_and_reserved_usd||0).toFixed(3)}{t("$ مستخدم أو محجوز من")}{' '}{Number(s.translation_budget?.approved_usd||0).toFixed(2)}$</div></Card>}
  {s?.incomplete_source_projects>0&&<Alert type="warning" showIcon style={{marginBottom:16}} message={t("{0} مشروع به أقسام غير متاحة بسبب عطل بالمصدر؛ التفاصيل المتاحة محفوظة والجزء الناقص موضح داخل المشروع", s.incomplete_source_projects)}/>}
  <Card size="small" style={{marginBottom:16}}><Row gutter={[12,12]}>
   <Col xs={24} md={12} xl={6}><Input.Search allowClear defaultValue={q} key={q} aria-label={t("بحث المشاريع")} placeholder={t("ابحث بالعربية أو باسم المشروع")} onSearch={v=>update('q',v)}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label={t("الإمارة")} placeholder={t("كل الإمارات")} value={region||undefined} style={{width:'100%'}} options={REGIONS.map(r=>({value:r,label:REGION_AR[r]}))} onChange={v=>update('region',v||'')}/></Col>
   <Col xs={24} md={12} xl={6}><Select showSearch allowClear aria-label={t("اختيار المطور")} placeholder={t("اختار المطور")} value={developer||undefined} loading={developers.loading} optionFilterProp="label" options={(developers.data?.developers||[]).map((d:any)=>({value:String(d.id),label:`${!isEn&&d.name_ar?d.name_ar+' · ':''}${d.name} (${d.project_count})`}))} onChange={v=>update('developer',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><InputNumber min={0} aria-label={t("أقصى سعر بالدرهم")} placeholder={t("أقصى سعر بالدرهم")} value={max?Number(max):null} onChange={v=>update('max_price',v==null?'':String(v))} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label={t("حالة البيع")} placeholder={t("كل حالات البيع")} value={value('sale_status')||undefined} options={statusOptions(s?.sale_statuses,SALE)} onChange={v=>update('sale_status',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select allowClear aria-label={t("حالة الإنشاء")} placeholder={t("كل حالات الإنشاء")} value={value('construction_status')||undefined} options={statusOptions(s?.construction_statuses,CONSTRUCTION)} onChange={v=>update('construction_status',v||'')} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select aria-label={t("التاريخ المستخدم للترتيب والفلترة")} value={dateField} onChange={v=>update('date_field',v)} options={[{value:'construction_start',label:t("تاريخ بدء البناء")},{value:'handover',label:t("موعد التسليم")}]} style={{width:'100%'}}/></Col>
   <Col xs={24} md={12} xl={6}><Select aria-label={t("ترتيب المشاريع")} value={sortOrder} onChange={v=>update('sort_order',v)} options={[{value:'desc',label:t("الأحدث أولًا")},{value:'asc',label:t("الأقدم أولًا")}]} style={{width:'100%'}}/></Col>
   <Col xs={12} md={6}><label htmlFor="project-date-from">{t("من")}</label><Input id="project-date-from" aria-label={t("تاريخ المشروع من")} type="date" value={value('date_from')} max={value('date_to')||undefined} onChange={e=>update('date_from',e.target.value)}/></Col>
   <Col xs={12} md={6}><label htmlFor="project-date-to">{t("إلى")}</label><Input id="project-date-to" aria-label={t("تاريخ المشروع إلى")} type="date" value={value('date_to')} min={value('date_from')||undefined} onChange={e=>update('date_to',e.target.value)}/></Col>
   <Col xs={24} md={12}><Space wrap style={{marginTop:20}}><Button onClick={()=>{list.reload();status.reload();developers.reload();}}>{t("تحديث العرض")}</Button><Button onClick={()=>setFilters(new URLSearchParams())}>{t("مسح الفلاتر")}</Button>{developer&&<Button onClick={()=>navigate('/developers?developer='+encodeURIComponent(developer))}>{t("المطور في الدليل")}</Button>}</Space></Col>
  </Row><div style={{marginTop:12}}>{list.data?.total??'—'} {' '}{t("مشروع مطابق · الترتيب حسب")}{' '}{dateField==='handover'?t("موعد التسليم"):t("تاريخ بدء البناء")}{list.data?.missing_date_count>0&&t(" · {0} مشروع بلا تاريخ محدد يظهر في نهاية النتائج", list.data.missing_date_count)}</div></Card>
  <Spin spinning={list.loading}><Row gutter={[16,16]}>{rows.map((p:any)=><Col xs={24} sm={12} xl={8} key={p.id}><Card hoverable role="button" tabIndex={0} aria-label={t("فتح تفاصيل {0}", (isEn?p.name:p.name_ar||p.name))} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setOpen(p.id);}}} onClick={()=>setOpen(p.id)} cover={url(p.images?.[0])?<img loading="lazy" alt={(isEn?p.name:p.name_ar||p.name)} src={p.images[0]} style={{height:200,objectFit:'cover'}}/>:undefined}><Typography.Title level={5}>{(isEn?p.name:p.name_ar||p.name)}</Typography.Title><div>{(isEn?p.developer:p.developer_ar||p.developer)}</div><div>{[(isEn?p.location:p.location_ar||p.location),(isEn?p.city:p.city_ar||REGION_AR[p.city]||p.city)].filter(Boolean).join(' · ')}</div><div style={{margin:'10px 0',fontWeight:700}}>{price(p.price_from)}</div><Space wrap><Tag color={p.source_sale_status==='on_sale'?'green':undefined}>{SALE[p.source_sale_status]||p.source_sale_status||t("حالة البيع غير محددة")}</Tag><Tag color={p.source_construction_status==='under_construction'?'blue':undefined}>{CONSTRUCTION[p.source_construction_status]||p.source_construction_status||t("حالة الإنشاء غير محددة")}</Tag>{p.translation_status!=='translated'&&p.source&&<Tag>{t("الترجمة قيد الإعداد")}</Tag>}</Space><div style={{marginTop:10}}>{t("بدء البناء:")}{' '}{projectDate(p.source_construction_start)}<br/>{t("موعد التسليم:")}{' '}{projectDate(p.handover_date)}</div><div style={{fontSize:12,opacity:.7,marginTop:8}}>{t("آخر تحديث بالمصدر:")}{' '}{date(p.source_updated_at||p.source_synced_at)}</div></Card></Col>)}</Row>{!list.error&&!list.loading&&!rows.length&&<Empty description={t("لا توجد مشاريع مطابقة")}/>}</Spin>
  <Pagination current={page} pageSize={24} showSizeChanger={false} total={list.data?.total||0} onChange={v=>update('page',String(v))} style={{margin:'24px 0'}} showTotal={n=>t("{0} مشروع", n)}/>
 </>;
}
