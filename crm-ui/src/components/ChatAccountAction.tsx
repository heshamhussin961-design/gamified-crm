import { systemText, t } from '../i18n';
import {useEffect,useState} from 'react';
import {Alert,Button,Form,Input,Select,Space,Typography} from 'antd';
import {api} from '../api';

export type ChatAction={id:string;kind:string;status:string;defaults?:Record<string,string>;roles?:string[];result?:any};
const roles:Record<string,string>={owner:t("مالك"),admin:t("أدمن"),manager:t("مدير فريق"),accountant:t("محاسب"),sales_agent:t("موظف مبيعات"),telesales:t("تيلي سيلز")};

/** Secrets live only in the password input and the single HTTPS submit, never chat/storage. */
export function ChatAccountAction({action,onCompleted,onBusy}:{action:ChatAction;onCompleted:()=>Promise<void>;onBusy:(value:boolean)=>void}){
  const [form]=Form.useForm();
  const [current,setCurrent]=useState<ChatAction>(action),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[error,setError]=useState(''),[uncertain,setUncertain]=useState(false);
  async function refresh(){
    const value=await api<ChatAction>(`/api/agent/chat-actions/${action.id}`);setCurrent(value);setUncertain(false);setError('');return value;
  }
  useEffect(()=>{let live=true;
    api<ChatAction>(`/api/agent/chat-actions/${action.id}`).then(value=>{if(live){setCurrent(value);form.setFieldsValue(value.defaults || {});}}).catch(e=>{if(live)setError(e.message);}).finally(()=>{if(live)setLoading(false);});
    return()=>{live=false;form.resetFields();};
  },[action.id]);
  async function execute(values:Record<string,string>){
    setBusy(true);onBusy(true);setError('');
    try{
      const value=await api<ChatAction>(`/api/agent/chat-actions/${action.id}`,{method:'POST',body:values});
      setCurrent(value);setUncertain(false);await onCompleted();
    }catch(e:any){
      setError(e.message || t("تعذر التأكد من النتيجة"));
      // Validation is known to have no effect; a lost response needs a GET, never a retry.
      if(![400,401,403,404,413,422,429].includes(e.status))setUncertain(true);
    }finally{form.setFieldValue('password','');delete values.password;setBusy(false);onBusy(false);}
  }
  const pending=['running','needs_review'].includes(current.status);
  return <div className="chat-account-action" aria-label={t("إنشاء حساب من المحادثة")} style={{marginTop:12,minWidth:0}}>
    {error&&<Alert type="error" showIcon message={error} style={{marginBottom:8}}/>}
    {current.status==='succeeded'?<Alert type="success" showIcon message={t("تم إنشاء الحساب فعليًا")} description={<Space direction="vertical"><span>{current.result?.employee?.full_name}</span><span dir="ltr">{current.result?.employee?.email}</span><span>{roles[current.result?.employee?.role] || current.result?.employee?.role}</span><a href="/app/team">{t("عرض الموظفين")}</a></Space>}/>:
    current.status==='failed'?<Alert type="error" showIcon message={systemText(current.result?.message) || t("لم يكتمل إنشاء الحساب")} description={t("اطلب نموذج حساب جديد لو محتاج تصحح البيانات. الحسابات الموجودة لم تتغير.")}/>:
    pending||uncertain?<Alert type="warning" showIcon message={systemText(current.result?.message) || t("نتيجة الطلب لسه غير مؤكدة؛ لم يتكرر إنشاء الحساب")} action={<Button disabled={busy} onClick={()=>refresh().catch(e=>setError(e.message))}>{t("راجع النتيجة")}</Button>}/>:
    <Form name={`chat-account-${action.id}`} form={form} layout="vertical" onFinish={execute} disabled={busy||loading||Boolean(error)} initialValues={{role:'sales_agent',...action.defaults}}>
      <Form.Item name="full_name" label={t("اسم الموظف")} rules={[{required:true,max:150}]}><Input autoComplete="off"/></Form.Item>
      <Form.Item name="email" label={t("إيميل الدخول")} rules={[{required:true,type:'email',max:254}]}><Input dir="ltr" autoComplete="off"/></Form.Item>
      <Form.Item name="role" label={t("الصلاحية")} rules={[{required:true}]}><Select options={(current.roles || []).map(value=>({value,label:roles[value] || value}))}/></Form.Item>
      <Form.Item name="phone" label={t("الموبايل (اختياري)")} rules={[{max:40}]}><Input dir="ltr"/></Form.Item>
      <Form.Item name="title" label={t("المسمى الوظيفي (اختياري)")} rules={[{max:150}]}><Input/></Form.Item>
      <Form.Item name="password" label={t("الباسورد")} rules={[{required:true,min:8,max:128,message:t("الباسورد من ٨ إلى ١٢٨ حرف")}]}><Input.Password autoComplete="new-password" dir="ltr"/></Form.Item>
      <Typography.Paragraph type="secondary">{t("الباسورد مش بيتحفظ في نص المحادثة ومش بيتبعت للموديل. إنشاء الحساب لا يرسل رسالة للموظف.")}</Typography.Paragraph>
      <Button htmlType="submit" type="primary" loading={busy} disabled={loading||Boolean(error)}>{t("إنشاء الحساب")}</Button>
    </Form>}
    {error&&!pending&&!uncertain&&<Button disabled={busy} onClick={()=>refresh().catch(e=>setError(e.message))}>{t("تحديث الحالة")}</Button>}
  </div>;
}
