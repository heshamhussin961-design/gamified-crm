import {companyBrand} from './companyBrand';
import { t } from './i18n';
// كل التسميات العربية في مكان واحد — نفس اللي في الواجهة القديمة.

export const ROLE: Record<string, string> = {
  owner: t('مالك'), admin: t('أدمن'), manager: t('مدير'), sales_agent: t('مندوب مبيعات'),
  telesales: t('تيلي سيلز'), accountant: t('محاسب'),
};
export const ROLE_OPTIONS = ['sales_agent', 'telesales', 'accountant', 'manager', 'admin', 'owner']
  .map((v) => ({ value: v, label: ROLE[v] }));

export const EXPENSE_CAT: Record<string, string> = {
  salary: t('رواتب'), rent: t('إيجار'), marketing: t('تسويق'), ads: t('إعلانات'), commissions: t('عمولات'),
  subscriptions: t('اشتراكات'), utilities: t('فواتير/مرافق'), transport: t('مواصلات'), hospitality: t('ضيافة'),
  government: t('رسوم حكومية'), office: t('مصاريف مكتب'), maintenance: t('صيانة'), misc: t('متنوع'), secondary_sale: t('بيع سكندري'), other: t('أخرى'),
};
export const REVENUE_CAT: Record<string, string> = {
  sale_commission: t('عمولة بيع'), secondary_sale: t('بيع سكندري'), rent_commission: t('عمولة إيجار'), management_fee: t('رسوم إدارة'), other: t('أخرى'),
};
if(companyBrand.construction){
 delete EXPENSE_CAT.secondary_sale;delete EXPENSE_CAT.commissions;
 delete REVENUE_CAT.secondary_sale;delete REVENUE_CAT.sale_commission;delete REVENUE_CAT.rent_commission;
}
export const PAY_METHOD: Record<string, string> = {
  bank_transfer: t('تحويل بنكي'), card: t('بطاقة'), cash: t('نقدي'), cheque: t('شيك'), direct_debit: t('خصم مباشر'),
};
export const PAY_STATUS: Record<string, { label: string; color: string }> = {
  paid: { label: t('مدفوع'), color: 'green' }, pending: { label: t('معلّق'), color: 'gold' }, cancelled: { label: t('ملغي'), color: 'default' },
};

export const TXN_TYPE: Record<string, string> = { sale: t('بيع'), rent: t('إيجار') };
export const TXN_STATUS: Record<string, { label: string; color: string }> = {
  pending: { label: t('قيد الانتظار'), color: 'gold' }, approved: { label: t('موافق عليها'), color: 'blue' },
  completed: { label: t('مكتملة'), color: 'green' }, cancelled: { label: t('ملغية'), color: 'default' },
};

export const SERVICE: Record<string, string> = {
  software: t('أنظمة وبرمجيات'), web: t('مواقع ومتاجر'), mobile: t('تطبيقات موبايل'), ai: t('ذكاء اصطناعي'),
  security: t('أمن سيبراني'), marketing: t('تسويق رقمي'), other: t('أخرى'),
};
export const STAGE: Record<string, { label: string; color: string }> = {
  discovery: { label: t('فهم المتطلبات'), color: 'default' }, design: { label: t('تصميم'), color: 'purple' },
  development: { label: t('تطوير'), color: 'blue' }, testing: { label: t('اختبار'), color: 'cyan' },
  launched: { label: t('اتسلّم'), color: 'green' }, maintenance: { label: t('صيانة'), color: 'geekblue' },
  on_hold: { label: t('متوقف'), color: 'gold' }, cancelled: { label: t('ملغي'), color: 'red' },
};
export const TASK_STATUS: Record<string, { label: string; color: string }> = {
  todo: { label: t('لسه'), color: 'default' }, doing: { label: t('شغّال'), color: 'blue' },
  review: { label: t('مراجعة'), color: 'purple' }, done: { label: t('خلص'), color: 'green' },
};

export const opts = (m: Record<string, string | { label: string }>) =>
  Object.entries(m).map(([value, v]) => ({ value, label: typeof v === 'string' ? v : v.label }));

export const PROPERTY_TYPE: Record<string, string> = {
  apartment: t('شقة'), villa: t('فيلا'), townhouse: t('تاون هاوس'), penthouse: t('بنتهاوس'), studio: t('استوديو'),
  office: t('مكتب'), land: t('أرض'), commercial: t('تجاري'), warehouse: t('مخزن'),
};
export const LISTING_STATUS: Record<string, { label: string; color: string }> = {
  available: { label: t('متاح'), color: 'green' }, reserved: { label: t('محجوز'), color: 'gold' }, sold: { label: t('مباع'), color: 'red' },
  rented: { label: t('مؤجّر'), color: 'purple' }, off_market: { label: t('خارج السوق'), color: 'default' },
};
export const OFFPLAN_STATUS: Record<string, { label: string; color: string }> = {
  upcoming: { label: t('قادم'), color: 'blue' }, active: { label: t('نشط'), color: 'green' }, sold_out: { label: t('نفد'), color: 'red' },
  handed_over: { label: t('تم التسليم'), color: 'default' },
};
