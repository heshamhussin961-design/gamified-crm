import { createContext, useContext, type ReactNode } from 'react';
import { Skeleton } from 'antd';
import '../sections.css';

export const SectionContext = createContext<{ icon?: ReactNode; section?: string }>({});

export function PageTitle({ title, sub, extra }: { title: string; sub?: string; extra?: ReactNode }) {
  const { icon, section } = useContext(SectionContext);
  return (
    <header className="section-heading">
      <div className="section-label">
        {icon && <span className="section-icon" aria-hidden="true">{icon}</span>}
        <div>
          {section && section !== title && section !== sub && <small>{section}</small>}
          <h1>{title}</h1>
          {sub && <p>{sub}</p>}
        </div>
      </div>
      {extra && <div className="section-actions">{extra}</div>}
    </header>
  );
}

export function Kpis({ items, loading }: { items: [string, ReactNode][]; loading?: boolean }) {
  if (!items.length) return null;
  return (
    <dl className="section-metrics" aria-busy={!!loading}>
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{loading ? <Skeleton active paragraph={false} /> :
            typeof value === 'number' ? value.toLocaleString('en-US', { maximumFractionDigits: 12 }) : value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  );
}
