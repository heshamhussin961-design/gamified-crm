import { EN } from './en';
import type { ReactNode } from 'react';
import { TeamOutlined, CalendarOutlined, MessageOutlined, PhoneOutlined,
  WalletOutlined, CheckCircleOutlined, ClockCircleOutlined, RiseOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';

const icons = {
  leads:TeamOutlined, won:CheckCircleOutlined, revenue:WalletOutlined, conversion:RiseOutlined,
  calls:PhoneOutlined, messages:MessageOutlined, meetings:CalendarOutlined, followups:ClockCircleOutlined,
};
type Kind = keyof typeof icons;

export function DashboardMetric({name, value, kind, children}: {
  name:string; value?:number|string|null; kind:Kind; children?:ReactNode;
}) {
  const Icon = icons[kind];
  return <article className="overview-metric" data-kind={kind}>
    <div className="overview-label"><Icon aria-hidden="true"/><span>{name}</span></div>
    <div className="overview-value"><bdi>{typeof value==='number' ? value.toLocaleString('en-US') : value ?? '—'}</bdi></div>
    {children}
  </article>;
}

export function DashboardHeading({title, subtitle, items}: {
  title:string; subtitle:string; items:{label:string; value?:number|null}[];
}) {
  return <header className="overview-intro">
    <div><h1>{title}</h1><p>{subtitle}</p></div>
    <dl>{items.map(item=><div key={item.label}>
      <dt>{item.label}</dt><dd>{item.value?.toLocaleString('en-US') ?? '—'}</dd>
    </div>)}</dl>
  </header>;
}

type ReportRow = {date:string; won:boolean; agent:string; source:string};
// The server may return a different language from the active interface.
// Missing report fields must never be presented as zero performance.
export function readLeadReport(input?:{headers?:unknown; rows?:unknown}): ReportRow[] | null {
  if (!Array.isArray(input?.headers) || !Array.isArray(input.rows)) return null;
  const normalize=(value:unknown)=>{
    const raw=String(value).trim();
    return (Object.prototype.hasOwnProperty.call(EN,raw) ? EN[raw] : raw).toLowerCase();
  };
  const headers = input.headers.map(normalize);
  const index = (...names:string[]) => headers.findIndex(h=>names.includes(h));
  const dateIndex=index('date'), statusIndex=index('status');
  const sourceIndex=index('source'), employeeIndex=index('employee','agent');
  if (dateIndex<0 || statusIndex<0) return null;
  const result:ReportRow[]=[];
  for (const row of input.rows) {
    if (!Array.isArray(row) || row[statusIndex]==null) return null;
    const date=String(row[dateIndex]).slice(0,10);
    if (dayjs(date).format('YYYY-MM-DD')!==date) return null;
    const status=normalize(row[statusIndex]);
    const employee=String(row[employeeIndex] ?? '').trim();
    result.push({date, source:String(row[sourceIndex] ?? ''),
      won:['won','won deal','closed_won','closed won'].includes(status),
      agent:['unassigned','—'].includes(normalize(employee)) ? '' : employee});
  }
  return result;
}
