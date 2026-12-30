import { useId, type ReactNode } from 'react';
import { FilterOutlined, ProfileOutlined } from '@ant-design/icons';
import { t } from './i18n';
import { useEffect, useState } from 'react';
import { Button, Drawer, Tooltip } from 'antd';
import { ColumnHeightOutlined, EyeOutlined } from '@ant-design/icons';

export function DensityButton({english}: {english:boolean}) {
  const [compact, setCompact] = useState(() => {
    try { return localStorage.getItem('barq-density') === 'compact'; }
    catch { return false; }
  });
  useEffect(() => {
    document.documentElement.dataset.density = compact ? 'compact' : 'comfortable';
  }, [compact]);
  const label = english ? 'Compact rows' : t('صفوف مكثّفة');
  function switchRows() {
    setCompact(!compact);
    try { localStorage.setItem('barq-density', compact ? 'comfortable' : 'compact'); }
    catch { /* Per-session display still works when storage is unavailable. */ }
  }
  return <Tooltip title={label}><Button className="ws-density" type="text" aria-label={label}
    aria-pressed={compact} icon={<ColumnHeightOutlined aria-hidden="true"/>} onClick={switchRows}/></Tooltip>;
}

type Specialist = {id:string; name:string; role:string};
export function AgentSelector({items, value, busy, onChange, english}: {
  items:Specialist[]; value:string; busy:boolean; onChange:(id:string)=>void; english:boolean;
}) {
  const label = english ? 'AI assistants' : t('مساعدو الذكاء الاصطناعي');
  const pick = (id:string) => {
    if (!busy && value !== id && items.some(x => x.id === id)) onChange(id);
  };
  return <div role="group" className="ws-agents" aria-label={label}>
    <div className="ws-team" role="tablist" aria-label={label} aria-orientation="vertical">
      {items.map(({id,name,role}) => <button type="button" key={id} role="tab" aria-selected={value===id}
        tabIndex={value===id ? 0 : -1} onKeyDown={e=>{
          if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key)) return;
          e.preventDefault();
          const step = e.key==='ArrowDown' ? 1 : e.key==='ArrowUp' ? -1 : (e.key === 'ArrowRight') === english ? 1 : -1;
          const index = e.key === 'Home' ? 0 : e.key === 'End' ? items.length-1
            : (items.findIndex(x=>x.id===value)+items.length+step)%items.length;
          (e.currentTarget.parentElement?.children[index] as HTMLElement)?.focus();
          pick(items[index].id);
        }}
        disabled={busy} onClick={()=>pick(id)}>
        <span className="ws-avatar" aria-hidden="true">{name.slice(0,1)}</span>
        <span><strong>{name}</strong> <small>{role}</small></span>
      </button>)}
    </div>
    <select aria-label={label} value={value} disabled={busy} onChange={e=>pick(e.target.value)}>
      {items.map(({id,name,role})=><option key={id} value={id}>{name} · {role}</option>)}
    </select>
  </div>;
}

export function LeadPeek({name,fields,open,english}: {
  name:string; fields:[string,string][]; open:()=>void; english:boolean;
}) {
  const [visible,setVisible] = useState(false);
  const title=english?'Preview':t('معاينة');
  return <span onClick={e=>e.stopPropagation()} onKeyDown={e=>e.stopPropagation()}>
    <Tooltip title={title}>
      <Button className="ws-peek" type="text" aria-label={title+' '+name}
        icon={<EyeOutlined aria-hidden="true"/>} onClick={()=>setVisible(true)}/>
    </Tooltip>
    {visible && <Drawer title={<bdi>{name}</bdi>} open placement={english?'right':'left'}
      width="min(420px,100vw)" onClose={()=>setVisible(false)}
      footer={<Button type="primary" block onClick={()=>{setVisible(false);open();}}>
        {english?'Open record':t('فتح السجل')}</Button>}>
      <dl className="ws-details">{fields.map(([key,text])=><div key={key}>
        <dt>{key}</dt><dd><bdi>{text || '—'}</bdi></dd></div>)}</dl>
    </Drawer>}
  </span>;
}

export function LeadControls({inSheet=false, english, count, total, loading, search, tools, children}: {
  inSheet?:boolean; english:boolean; count:number; total?:number; loading:boolean;
  search:ReactNode; tools:ReactNode; children:ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  const id = useId();
  return <div className="lead-controls">
    <div className="lead-quick">
      <div className="lead-find">{search}</div>
      {!inSheet && <Button className="lead-filter-toggle" aria-controls={id} aria-expanded={expanded}
        icon={<FilterOutlined/>} onClick={()=>setExpanded(v=>!v)}>
        {english?'Filters':t('فلاتر')}{count>0 && <span className="filter-count">{count}</span>}
      </Button>}
      {tools}
      <span className="lead-count" role="status" aria-busy={loading}>
        {total == null ? '…' : <><b>{total.toLocaleString('en-US')}</b> {english?(total===1?'result':'results'):t('نتيجة')}</>}
      </span>
    </div>
    <div id={id} className="lead-advanced" hidden={!expanded && !inSheet}>{children}</div>
  </div>;
}

export function LeadsHeading({children}: {children:ReactNode}) {
  return <header className="lead-heading">
    <h1><ProfileOutlined aria-hidden="true"/>{t('الليدز')}</h1>
    {children}
  </header>;
}

export function LeadIdentity({name, children}: {name:string; children:ReactNode}) {
  const initial = Array.from(name.trim())[0] || '—';
  return <div className="lead-identity">
    <span aria-hidden="true" className={'lead-initial tone-'+((initial.codePointAt(0) || 0)%5)}>{initial.toUpperCase()}</span>
    <bdi title={name}>{name}</bdi>{children}
  </div>;
}

export function LeadScore({score}: {score?:number | null}) {
  if(score==null || !Number.isFinite(Number(score))) return <>—</>;
  const width = Math.min(100,Math.max(0,Number(score)));
  return <span className="lead-score" dir="ltr" data-tone={width>=75?'high':width>=50?'mid':'low'}>
    {score}<i aria-hidden="true"><span style={{width:width+'%'}}/></i>
  </span>;
}
