import { t,isEn } from '../i18n';
import type {Room,State,Member} from './types';

export const roomNames:Record<Room,string>={
  management:t('الإدارة'), sales:t('المبيعات'), marketing:t('التسويق'),support:t('خدمة العملاء'),
  finance:t('الحسابات'),meeting:t('غرفة الاجتماعات'),break:t('غرفة الاستراحة'),kitchen:t('المطبخ'),
};
export const states:Record<State,string>={
  working:t('يعمل الآن'),available:t('متاح'),meeting:t('في اجتماع'), call:t('في مكالمة'),
  break:t('في استراحة'),blocked:t('بانتظار المراجعة'), pending:t('في الانتظار'), offline:t('غير متصل'),unknown:t('الحالة غير معروفة'),
};
const roleNames:Record<string,string>={
  manager:t('مدير'),owner:t('مالك'),admin:t('مدير النظام'),sales_agent:t('مسؤول مبيعات'),telesales:t('مبيعات هاتفية'),
  marketing:t('التسويق'),marketer:t('التسويق'),accountant:t('محاسب'),designer:t('مصمم'),developer:t('مطور'),
  support:t('دعم العملاء'),customer_service:t('دعم العملاء'), finance:t('الحسابات'),
};
export const position=(m:Member)=>roleNames[m.role] || (m.role?t(m.role):t('موظف'));
export const personName=(m:Member)=> m.kind==='agent'?t(m.name):m.name;
export function stamp(input?:string,full=true){
  if(!input || !Number.isFinite(Date.parse(input)))return '—';
  return new Intl.DateTimeFormat(isEn?'en-GB':'ar-EG',{...(full?{month:'short',day:'numeric'}:{}),hour:'2-digit',minute:'2-digit'}).format(new Date(input));
}
export const workflows:Record<string,string>={
  succeeded:t('اكتملت'),running:t('قيد التنفيذ'),planning:t('قيد التخطيط'),queued:t('في الانتظار'),
  failed:t('لم تكتمل'),cancelled:t('ملغاة'),needs_review:t('يحتاج مراجعة'),blocked:t('يحتاج مراجعة'),
};
