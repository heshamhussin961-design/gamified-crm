import {useEffect, useState} from 'react';
import {Alert, Button, Drawer, Empty, Input, Progress, Segmented, Spin, Tag} from 'antd';
import {CalendarOutlined} from '@ant-design/icons';
import {api} from '../api';
import {t} from '../i18n';

type Work = {id:string; kind:string; title:string; due:string; person?:string};
type Project = {
  id:string; title:string; engineer:string; due:string; progress:number|string;
  late:number; open:number; actions:Work[];
};
type Board = {today:string; projects:Project[]};
type Props = {
  disabled:boolean;
  title:(kind:string)=>string;
  select:(id:string, work?:Work)=>Promise<boolean>;
};

export function SiteFollowup({disabled,title,select}:Props) {
  const [open,setOpen]=useState(false);
  const [board,setBoard]=useState<Board>();
  const [filter,setFilter]=useState('all');
  const [query,setQuery]=useState('');
  const [error,setError]=useState('');
  useEffect(()=>{
    if(!open)return;
    let active=true;
    setBoard(undefined);
    setError('');
    api('/api/construction?view=followup')
      .then(data=>{if(active)setBoard(data);})
      .catch(err=>{if(active)setError(err.message);});
    return ()=>{active=false;};
  },[open]);

  async function visit(id:string, row?:Work) {
    if(await select(id,row))setOpen(false);
    else setError(t("تعذر فتح السجل، حدّث قائمة المتابعة"));
  }
  const projects=board?.projects||[];
  const day=board?.today||'';
  const needle=query.trim().toLocaleLowerCase();
  const matches=(s:string)=>s.toLocaleLowerCase().includes(needle);
  const late=projects.reduce((n,p)=>n+p.late,0);
  const soon=projects.reduce((n,p)=>n+p.actions.length-p.late,0);
  const list=projects.flatMap(p=>{
    const matchSite=matches(p.title)||matches(p.engineer);
    const actions=p.actions.filter(a=>
      (filter==='all'||(filter==='late'?a.due<day:a.due>=day)) &&
      (matchSite||matches(a.title)||matches(a.person||'')));
    return actions.length||(filter==='all'&&matchSite)?[{...p,actions}]:[];
  });
  return <>
    <Button icon={<CalendarOutlined/>} disabled={disabled} onClick={()=>{setQuery('');setFilter('all');setOpen(true);}}>
      {t("متابعة كل المشاريع")}
    </Button>
    <Drawer title={t("متابعة كل المشاريع")} open={open} onClose={()=>setOpen(false)} width={660}>
      <div className="site-follow">
        {error&&<Alert type="error" showIcon message={error}/>}
        {!board&&!error&&<Spin/>}
        {board&&<>
          <small>{t("المهام والمراحل وملاحظات الاستلام وبلاغات الضمان المفتوحة بتوقيت دبي")} · {day}</small>
          <Segmented block value={filter} onChange={v=>setFilter(String(v))} options={[
            {label:t("كل المشاريع")+' ('+projects.length+')',value:'all'},
            {label:t("متأخر")+' ('+late+')',value:'late'},
            {label:t("خلال ٧ أيام")+' ('+soon+')',value:'soon'}
          ]}/>
          <Input allowClear placeholder={t("ابحث بمشروع أو مسؤول أو بند")} value={query} onChange={e=>setQuery(e.target.value)}/>
          {list.length===0&&<Empty description={t("لا توجد نتائج للمتابعة")}/>}
          {list.map(p=><section className="cs-panel" key={p.id}>
            <div className="cs-toolbar"><strong>{p.title}</strong>
              <Button disabled={disabled} onClick={()=>visit(p.id)}>{t("فتح المشروع")}</Button>
            </div>
            <small>{p.engineer} · {t("موعد المشروع")} {p.due}</small>
            <Progress percent={Number(p.progress)} strokeColor="#269c82"/>
            <small>{t("إجمالي البنود المفتوحة")} · {p.open}</small>
            {p.actions.map(a=><button key={a.id} type="button" disabled={disabled} onClick={()=>visit(p.id,a)}>
              <span><b>{a.title}</b><small>{title(a.kind)}{a.person?' · '+a.person:''}</small></span>
              <Tag color={a.due<day?'red':a.due===day?'gold':'blue'}>{a.due<day?t("متأخر"):a.due===day?t("موعده اليوم"):''} {a.due}</Tag>
            </button>)}
          </section>)}
        </>}
      </div>
    </Drawer>
  </>;
}
