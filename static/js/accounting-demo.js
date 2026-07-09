/* AlSaeb CRM — Accounting (full page): KPIs, charts, status tabs, pagination, audit, confirm-delete */
(function(){
  const isEn=()=>localStorage.getItem('alsaeb_lang')==='en';
  const t=(a,e)=>isEn()?e:a;
  const KEY='alsaeb_accounting_v3';
  const PS=15;
  const fmt=n=>Number(n||0).toLocaleString('en-US');
  const money=n=>fmt(n)+' '+t('د.إ','AED');
  const uid=()=>'ac'+Date.now().toString(36)+Math.random().toString(36).slice(2,6);
  const align=()=>isEn()?'left':'right';
  const monA=['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
  const monE=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const dateFmt=iso=>{ if(!iso)return '—'; const p=String(iso).split('-'); if(p.length<3)return iso; const y=+p[0],m=+p[1],d=+p[2]; return isEn()?`${monE[m-1]} ${d}, ${y}`:`${d} ${monA[m-1]} ${y}`; };
  const meName=()=>{ try{const u=window.currentUser&&(window.currentUser.employee||window.currentUser);return (u&&(u.full_name||u.name||u.email))||'—';}catch(_){return '—';} };

  const EXP_CATS=[['رواتب','Salaries','#3b82f6','👥'],['عمولات','Commissions','#f59e0b','💰'],['تسويق','Marketing','#ec4899','📣'],['إيجار','Rent','#8b5cf6','🏢'],['فواتير','Utilities','#10b981','💡'],['اشتراكات','Subscriptions','#06b6d4','🖥️'],['مواصلات','Transport','#84cc16','🚗'],['صيانة','Maintenance','#f97316','🔧'],['ضيافة','Hospitality','#a855f7','☕'],['رسوم حكومية','Govt Fees','#0ea5e9','🏛️'],['متنوع','Misc','#f43f5e','📦']];
  const INC_CATS=[['عمولة بيع','Sale Commission','#16a34a','🏠'],['عمولة إيجار','Rent Commission','#0d9488','🔑'],['رسوم إدارة','Management Fees','#2563eb','📋'],['أخرى','Other','#64748b','➕']];
  const METHODS=[['تحويل بنكي','Bank Transfer'],['بطاقة','Card'],['نقدي','Cash'],['شيك','Cheque'],['خصم مباشر','Direct Debit']];
  const CATMAP={}; EXP_CATS.concat(INC_CATS).forEach(c=>CATMAP[c[0]]={ar:c[0],en:c[1],color:c[2],icon:c[3]});
  const METHMAP={}; METHODS.forEach(m=>METHMAP[m[0]]=m);
  const catTxt=k=>CATMAP[k]?t(CATMAP[k].ar,CATMAP[k].en):k;
  const catColor=k=>CATMAP[k]?CATMAP[k].color:'#64748b';
  const catIcon=k=>CATMAP[k]?CATMAP[k].icon:'•';
  const methTxt=k=>METHMAP[k]?t(METHMAP[k][0],METHMAP[k][1]):k;
  const ST={paid:['مدفوع','Paid','#dcfce7','#16a34a'],pending:['معلّق','Pending','#fef9c3','#ca8a04'],cancelled:['ملغي','Cancelled','#fee2e2','#dc2626']};
  const stTxt=s=>ST[s]?t(ST[s][0],ST[s][1]):s;
  const stChip=s=>`<span style="font-size:11px;padding:2px 8px;border-radius:12px;font-weight:700;background:${(ST[s]||['','','#eee','#666'])[2]};color:${(ST[s]||['','','#eee','#666'])[3]}">${stTxt(s)}</span>`;

  function seed(){ const E=(date,item,cat,method,status,amount,by)=>({id:uid(),type:'expense',date,item,category:cat,method,status,amount,note:'',by:by||'hussein'}); const I=(date,item,cat,method,status,amount,by)=>({id:uid(),type:'income',date,item,category:cat,method,status,amount,note:'',by:by||'hussein'});
    return [
      E('2026-07-08','رواتب يوليو (دفعة 1)','رواتب','تحويل بنكي','paid',72500,'hussein'),
      E('2026-07-06','حملة Google Ads','تسويق','بطاقة','paid',18000,'Reem'),
      E('2026-07-05','إيجار المكتب — يوليو','إيجار','تحويل بنكي','paid',38000,'hussein'),
      E('2026-07-03','عمولة صفقة فيلا للمندوب','عمولات','تحويل بنكي','paid',25000,'hussein'),
      E('2026-07-02','اشتراك Property Finder','اشتراكات','بطاقة','paid',6200,'mazen'),
      E('2026-07-01','فاتورة كهرباء ومياه (DEWA)','فواتير','خصم مباشر','paid',4800,'Reem'),
      E('2026-06-29','حملة Instagram / Meta','تسويق','بطاقة','paid',12000,'Reem'),
      E('2026-06-28','وقود ومواصلات','مواصلات','نقدي','paid',2300,'mazen'),
      E('2026-06-27','ضيافة عملاء','ضيافة','نقدي','pending',1500,'mazen'),
      E('2026-06-25','اشتراك نظام CRM','اشتراكات','بطاقة','paid',3600,'hussein'),
      E('2026-06-24','صيانة المكتب','صيانة','نقدي','paid',2800,'mazen'),
      E('2026-06-22','عمولة صفقة شقة للمندوب','عمولات','تحويل بنكي','pending',18000,'hussein'),
      E('2026-06-20','رسوم تجديد رخصة تجارية','رسوم حكومية','تحويل بنكي','paid',9500,'hussein'),
      E('2026-06-15','رواتب يونيو (دفعة 2)','رواتب','تحويل بنكي','paid',70000,'hussein'),
      E('2026-05-30','رواتب مايو','رواتب','تحويل بنكي','paid',68000,'hussein'),
      E('2026-05-20','حملة تسويق مايو','تسويق','بطاقة','paid',22000,'Reem'),
      E('2026-05-10','إيجار المكتب — مايو','إيجار','تحويل بنكي','paid',38000,'hussein'),
      I('2026-07-07','عمولة بيع فيلا — إعمار','عمولة بيع','تحويل بنكي','paid',95000,'hussein'),
      I('2026-07-04','عمولة تأجير شقة','عمولة إيجار','تحويل بنكي','paid',12000,'Reem'),
      I('2026-07-01','رسوم إدارة عقارات','رسوم إدارة','تحويل بنكي','paid',8000,'hussein'),
      I('2026-06-26','عمولة بيع شقة — داماك','عمولة بيع','شيك','paid',62000,'hussein'),
      I('2026-06-21','عمولة تأجير محل تجاري','عمولة إيجار','تحويل بنكي','pending',15000,'mazen'),
      I('2026-06-18','عمولة بيع أرض','عمولة بيع','تحويل بنكي','paid',110000,'hussein'),
      I('2026-05-28','عمولة بيع فيلا','عمولة بيع','تحويل بنكي','paid',80000,'hussein'),
      I('2026-05-15','عمولة تأجير','عمولة إيجار','تحويل بنكي','paid',14000,'Reem'),
      I('2026-07-09','عمولة بيع بنتهاوس','عمولة بيع','تحويل بنكي','paid',85000,'hussein'),
      E('2026-04-30','رواتب أبريل','رواتب','تحويل بنكي','paid',66000,'hussein'),
      E('2026-04-12','حملة تسويق أبريل','تسويق','بطاقة','paid',16000,'Reem'),
      E('2026-03-28','رواتب مارس','رواتب','تحويل بنكي','paid',64000,'hussein'),
      E('2026-03-18','إيجار المكتب — مارس','إيجار','تحويل بنكي','paid',38000,'hussein'),
      I('2026-04-24','عمولة بيع شقة','عمولة بيع','تحويل بنكي','paid',72000,'hussein'),
      I('2026-04-08','عمولة تأجير فيلا','عمولة إيجار','تحويل بنكي','paid',10000,'mazen'),
      I('2026-03-22','عمولة بيع تاون هاوس','عمولة بيع','تحويل بنكي','paid',58000,'hussein'),
      I('2026-03-05','رسوم إدارة عقارات','رسوم إدارة','تحويل بنكي','paid',7000,'Reem'),
    ];
  }
  function load(){ try{const d=JSON.parse(localStorage.getItem(KEY)); if(Array.isArray(d)&&d.length) return d;}catch(_){} const s=seed(); persist(s); return s; }
  function persist(a){ localStorage.setItem(KEY, JSON.stringify(a)); }
  let DATA=load();
  let TAB='overview', F={month:'',cat:'',q:'',status:'',period:''}, PAGE=1, EDIT=null, DELET=null;

  const sum=a=>a.reduce((s,x)=>s+Number(x.amount||0),0);
  const inc=()=>DATA.filter(x=>x.type==='income');
  const exp=()=>DATA.filter(x=>x.type==='expense');
  function filtered(type){ let a=DATA.filter(x=>x.type===type);
    if(F.month)a=a.filter(x=>(x.date||'').slice(0,7)===F.month);
    if(F.cat)a=a.filter(x=>x.category===F.cat);
    if(F.status)a=a.filter(x=>x.status===F.status);
    if(F.q){const q=F.q.trim().toLowerCase();a=a.filter(x=>((x.item||'')+' '+catTxt(x.category)+' '+(x.by||'')).toLowerCase().includes(q));}
    return a.sort((x,y)=>(y.date||'').localeCompare(x.date||'')); }
  function months(){ return Array.from(new Set(DATA.map(x=>(x.date||'').slice(0,7)).filter(Boolean))).sort().reverse(); }

  const card=(label,val,sub,color)=>`<div style="background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;padding:15px;flex:1;min-width:150px"><div style="font-size:12px;color:#64748b;font-weight:600">${label}</div><div style="font-size:21px;font-weight:800;color:${color||'#0f172a'};margin-top:4px">${val}</div>${sub?`<div style="font-size:11px;color:#94a3b8;margin-top:2px">${sub}</div>`:''}</div>`;
  function bars(entries){ var by={}; entries.forEach(function(x){by[x.category]=(by[x.category]||0)+ +x.amount;}); var ks=Object.keys(by).sort(function(a,b){return by[b]-by[a];}); var tot=sum(entries)||1;
    if(!ks.length)return '<div style="color:#94a3b8;font-size:13px">'+t('لا توجد بيانات','No data')+'</div>';
    var raw=ks.map(function(k){return by[k]/tot*100;}); var fl=raw.map(Math.floor); var rem=100-fl.reduce(function(s,v){return s+v;},0); var ord=raw.map(function(v,i){return [i,v-fl[i]];}).sort(function(a,b){return b[1]-a[1];}); for(var i=0;i<rem&&i<ord.length;i++){fl[ord[i][0]]++;}
    return ks.map(function(k,i){var pct=fl[i];return '<div style="margin-bottom:9px"><div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:3px"><span>'+catIcon(k)+' '+catTxt(k)+'</span><span style="font-weight:700">'+money(by[k])+' · '+pct+'%</span></div><div style="height:8px;background:var(--color-divider,#e5e7eb);border-radius:6px;overflow:hidden"><div style="height:100%;width:'+pct+'%;background:'+catColor(k)+'"></div></div></div>';}).join('');
  }

  function periodFilter(arr){ return F.period? arr.filter(function(x){return (x.date||'').slice(0,7)===F.period;}) : arr; }
  function prevMonth(ym){ if(!ym)return''; var p=ym.split('-').map(Number); var d=new Date(p[0],p[1]-2,1); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0'); }
  function mSum(arr,ym){ return sum(arr.filter(function(x){return (x.date||'').slice(0,7)===ym;})); }
  function deltaLine(cur,prev,invert){ if(!prev)return '<span style="color:#94a3b8">'+t('لا مقارنة','no prior data')+'</span>'; var d=((cur-prev)/prev*100); var up=d>=0; var good=invert?!up:up; var col=good?'#16a34a':'#dc2626'; return '<span style="color:'+col+';font-weight:700">'+(up?'▲ +':'▼ ')+Math.abs(d).toFixed(1)+'%</span> <span style="color:#64748b">'+t('عن الشهر السابق','vs last month')+'</span>'; }
  function cardU(label,val,valColor,sub,go,bg,bd){ var st='background:'+(bg||'var(--color-surface,#fff)')+';border:1px solid '+(bd||'var(--color-divider,#e5e7eb)')+';border-radius:14px;padding:15px;flex:1;min-width:158px'; var open=go?('<div onclick="ACCT.go(\''+go+'\')" style="cursor:pointer;'+st+'">'):('<div style="'+st+'">'); return open+'<div style="font-size:12px;color:#64748b;font-weight:600">'+label+(go?' ›':'')+'</div><div style="font-size:21px;font-weight:800;color:'+valColor+';margin-top:4px">'+val+'</div><div style="font-size:11px;margin-top:4px;min-height:15px">'+(sub||'')+'</div></div>'; }
  function overview(){
    var P=periodFilter(DATA);
    var I=sum(P.filter(function(x){return x.type==='income';})),X=sum(P.filter(function(x){return x.type==='expense';})),net=I-X;
    var pIn=sum(P.filter(function(x){return x.type==='income'&&x.status==='pending';})),pEx=sum(P.filter(function(x){return x.type==='expense'&&x.status==='pending';}));
    var cm=F.period||months()[0]||'',pm=prevMonth(cm);
    var dInc=deltaLine(mSum(inc(),cm),mSum(inc(),pm),false), dExp=deltaLine(mSum(exp(),cm),mSum(exp(),pm),true);
    var netSub=(net<0?'<span style="color:#dc2626;font-weight:700">▼ '+t('خسارة','Loss')+'</span>':'<span style="color:#16a34a;font-weight:700">▲ '+t('ربح','Profit')+'</span>');
    var pendSub='<span style="color:#64748b">'+t('وارد','In')+': '+fmt(pIn)+' · '+t('صادر','Out')+': '+fmt(pEx)+'</span>';
    var periodOpts='<option value="">'+t('كل الوقت','All time')+'</option>'+months().map(function(m){var mm=+m.slice(5,7);return '<option value="'+m+'" '+(F.period===m?'selected':'')+'>'+(isEn()?monE[mm-1]:monA[mm-1])+' '+m.slice(0,4)+'</option>';}).join('');
    var toolbar='<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0"><span style="font-size:12px;color:#64748b;font-weight:600">'+t('الفترة الزمنية','Period')+':</span><select onchange="ACCT.setPeriod(this.value)" style="padding:8px 10px;border:1px solid var(--color-divider,#e5e7eb);border-radius:8px;background:var(--color-bg,#fff)">'+periodOpts+'</select><button onclick="ACCT.exportOverview(\'xlsx\')" style="background:#059669;color:#fff;border:none;border-radius:8px;padding:8px 12px;font-weight:700;cursor:pointer">⬇ Excel</button><button onclick="ACCT.exportOverview(\'pdf\')" style="background:#475569;color:#fff;border:none;border-radius:8px;padding:8px 12px;font-weight:700;cursor:pointer">⬇ PDF</button></div>';
    var banner = net<0
      ? '<div style="background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;border-radius:12px;padding:12px 16px;font-weight:700;margin-bottom:14px">⚠️ '+t('الشركة في خسارة خلال الفترة المحددة','The company is at a loss for this period')+' — '+t('صافي','Net')+': '+money(net)+'</div>'
      : (I>0?'<div style="background:#f0fdf4;border:1px solid #bbf7d0;color:#15803d;border-radius:12px;padding:12px 16px;font-weight:700;margin-bottom:14px">✅ '+t('الشركة رابحة خلال الفترة المحددة','The company is profitable this period')+' — '+t('صافي الربح','Net profit')+': '+money(net)+'</div>':'');
    var netBg=net<0?'#fef2f2':'var(--color-surface,#fff)',netBd=net<0?'#fecaca':'var(--color-divider,#e5e7eb)',netCol=net<0?'#dc2626':'#2563eb';
    var cards='<div style="display:flex;gap:12px;flex-wrap:wrap;margin:6px 0 4px">'
      +cardU(t('إجمالي الإيرادات','Total Income'),money(I),'#16a34a',dInc,'income')
      +cardU(t('إجمالي المصروفات','Total Expenses'),money(X),'#dc2626',dExp,'expense')
      +cardU(t('صافي الربح','Net Profit'),money(net),netCol,netSub,null,netBg,netBd)
      +cardU(t('مبالغ معلّقة','Pending'),money(pIn+pEx),'#ca8a04',pendSub,null)
      +'</div>';
    var hasChart=!!window.Chart;
    var chartRow=hasChart?'<div style="display:flex;gap:16px;flex-wrap:wrap;margin:14px 0 16px"><div style="flex:2;min-width:320px;background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;padding:16px"><div style="font-weight:700;margin-bottom:10px">📈 '+t('الإيرادات والمصروفات شهرياً','Monthly income & expenses')+'</div><div style="height:250px"><canvas id="acct-line"></canvas></div></div><div style="flex:1;min-width:270px;background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;padding:16px"><div style="font-weight:700;margin-bottom:10px">🍩 '+t('توزيع المصروفات','Expense breakdown')+'</div><div style="height:250px"><canvas id="acct-dough"></canvas></div></div></div>':'';
    var bars2='<div style="display:flex;gap:16px;flex-wrap:wrap;align-items:stretch"><div style="flex:1;min-width:280px;background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;padding:16px"><div style="font-weight:700;margin-bottom:12px">🔻 '+t('المصروفات حسب البند','Expenses by category')+'</div><div style="max-height:300px;overflow:auto">'+bars(periodFilter(exp()))+'</div></div><div style="flex:1;min-width:280px;background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;padding:16px"><div style="font-weight:700;margin-bottom:12px">🔺 '+t('الإيرادات حسب البند','Income by category')+'</div><div style="max-height:300px;overflow:auto">'+bars(periodFilter(inc()))+'</div></div></div>';
    return toolbar+banner+cards+chartRow+bars2;
  }

  function drawCharts(){ if(!window.Chart)return; (window._acctCh||[]).forEach(function(c){try{c.destroy();}catch(_){}}); window._acctCh=[];
    var dg=document.getElementById('acct-dough');
    if(dg){ var src=periodFilter(exp()); var by={}; src.forEach(function(x){by[x.category]=(by[x.category]||0)+ +x.amount;});
      var ent=Object.entries(by).sort(function(a,b){return b[1]-a[1];}); var top=ent.slice(0,6); var rest=ent.slice(6); if(rest.length)top.push(['__other',rest.reduce(function(s,e){return s+e[1];},0)]);
      var data=top.map(function(e){return e[1];}); var tot=data.reduce(function(s,v){return s+v;},0)||1;
      var labels=top.map(function(e){var nm=e[0]==='__other'?t('أخرى','Other'):catTxt(e[0]);return nm+' ('+Math.round(e[1]/tot*100)+'%)';});
      var colors=top.map(function(e){return e[0]==='__other'?'#94a3b8':catColor(e[0]);});
      window._acctCh.push(new Chart(dg,{type:'doughnut',data:{labels:labels,datasets:[{data:data,backgroundColor:colors,borderWidth:2,borderColor:'#ffffff'}]},options:{maintainAspectRatio:false,cutout:'56%',plugins:{legend:{position:'bottom',labels:{font:{size:12},boxWidth:12,padding:8}},tooltip:{callbacks:{label:function(c){return ' '+fmt(c.parsed)+' '+t('د.إ','AED')+' ('+Math.round(c.parsed/tot*100)+'%)';}}}}}})); }
    var ln=document.getElementById('acct-line');
    if(ln){ var ms=months().slice().reverse(); var lbl=ms.map(function(m){var mm=+m.slice(5,7);return (isEn()?monE[mm-1]:monA[mm-1]);});
      var im=ms.map(function(m){return sum(inc().filter(function(x){return x.date.slice(0,7)===m;}));}); var xm=ms.map(function(m){return sum(exp().filter(function(x){return x.date.slice(0,7)===m;}));});
      window._acctCh.push(new Chart(ln,{type:'line',data:{labels:lbl,datasets:[{label:t('إيرادات','Income'),data:im,borderColor:'#16a34a',backgroundColor:'rgba(22,163,74,.12)',tension:.35,fill:true,pointRadius:4,pointBackgroundColor:'#16a34a'},{label:t('مصروفات','Expenses'),data:xm,borderColor:'#dc2626',backgroundColor:'rgba(220,38,38,.12)',tension:.35,fill:true,pointRadius:4,pointBackgroundColor:'#dc2626'}]},options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{legend:{labels:{font:{size:12},boxWidth:14}},tooltip:{callbacks:{label:function(c){return ' '+c.dataset.label+': '+fmt(c.parsed.y)+' '+t('د.إ','AED');}}}},scales:{y:{title:{display:true,text:t('د.إ','AED'),font:{size:11}},ticks:{font:{size:10},callback:function(v){return fmt(v);}}},x:{ticks:{font:{size:11},maxRotation:0,minRotation:0,autoSkip:false}}}}})); }
  }

  function kpisFor(type){ const all=DATA.filter(x=>x.type===type); const paid=sum(all.filter(x=>x.status==='paid')),pend=sum(all.filter(x=>x.status==='pending'));
    const label=type==='expense'?t('إجمالي المصروفات','Total Expenses'):t('إجمالي الإيرادات','Total Income');
    return `<div style="display:flex;gap:12px;flex-wrap:wrap;margin:14px 0">
      ${card(label,money(sum(all)),all.length+' '+t('عملية','entries'),type==='expense'?'#dc2626':'#16a34a')}
      ${card(t('مدفوع','Paid'),money(paid),null,'#16a34a')}
      ${card(t('معلّق','Pending'),money(pend),null,'#ca8a04')}
      ${card(t('عدد العمليات','Entries'),all.length,null,'#8b5cf6')}
    </div>`; }

  function tableTab(type){ const list=filtered(type),tot=sum(list),cats=(type==='expense'?EXP_CATS:INC_CATS);
    const totalPages=Math.max(1,Math.ceil(list.length/PS)); if(PAGE>totalPages)PAGE=totalPages;
    const start=(PAGE-1)*PS, pageRows=list.slice(start,start+PS);
    const catOpts=`<option value="">${t('كل الفئات','All categories')}</option>`+cats.map(c=>`<option value="${c[0]}" ${F.cat===c[0]?'selected':''}>${t(c[0],c[1])}</option>`).join('');
    const monOpts=`<option value="">${t('كل الشهور','All months')}</option>`+months().map(m=>{const mm=+m.slice(5,7);return `<option value="${m}" ${F.month===m?'selected':''}>${(isEn()?monE[mm-1]:monA[mm-1])} ${m.slice(0,4)}</option>`;}).join('');
    const stTab=(v,l)=>`<button onclick="ACCT.filter('status','${v}')" style="padding:5px 12px;border:none;border-radius:20px;font-size:12px;font-weight:700;cursor:pointer;${F.status===v?'background:var(--color-primary,#2563eb);color:#fff':'background:var(--color-divider,#eef2f7);color:#475569'}">${l}</button>`;
    const inp='padding:8px 10px;border:1px solid var(--color-divider,#e5e7eb);border-radius:8px;background:var(--color-bg,#fff)';
    const td='padding:8px 6px;border-bottom:1px solid var(--color-divider,#f1f5f9)';
    const th=`padding:8px 6px;text-align:${align()};position:sticky;top:0;background:var(--color-surface,#fff);z-index:1;font-size:11px;color:#64748b;border-bottom:1px solid var(--color-divider,#e5e7eb)`;
    const rows=pageRows.map(x=>`<tr>
      <td style="${td};white-space:nowrap">${dateFmt(x.date)}</td>
      <td style="${td}">${x.item||'—'}</td>
      <td style="${td}"><span style="display:inline-flex;align-items:center;gap:5px"><span style="width:8px;height:8px;border-radius:50%;background:${catColor(x.category)};display:inline-block"></span>${catTxt(x.category)}</span></td>
      <td style="${td}">${methTxt(x.method)}</td>
      <td style="${td};color:#64748b">${x.by||'—'}</td>
      <td style="${td}">${stChip(x.status)}</td>
      <td style="${td};font-weight:700;color:${type==='income'?'#16a34a':'#dc2626'};white-space:nowrap">${money(x.amount)}</td>
      <td style="${td};white-space:nowrap"><button onclick="ACCT.edit('${x.id}')" title="${t('تعديل','Edit')}" style="background:none;border:none;cursor:pointer;font-size:15px">✏️</button> <button onclick="ACCT.askDel('${x.id}')" title="${t('حذف','Delete')}" style="background:none;border:none;cursor:pointer;font-size:15px">🗑️</button></td>
    </tr>`).join('')||`<tr><td colspan="8" style="text-align:center;color:#94a3b8;padding:24px">${t('لا توجد عمليات','No entries')}</td></tr>`;
    const heads=['التاريخ|Date','البند|Item','الفئة|Category','الدفع|Payment','أضيف بواسطة|Added by','الحالة|Status','المبلغ|Amount','|'];
    const showTo=Math.min(start+PS,list.length);
    return `${kpisFor(type)}
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">${stTab('',t('الكل','All'))}${stTab('paid',t('مدفوع','Paid'))}${stTab('pending',t('معلّق','Pending'))}${stTab('cancelled',t('ملغي','Cancelled'))}</div>
    <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px">
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="acct-q" value="${(F.q||'').replace(/"/g,'&quot;')}" oninput="ACCT.filter('q',this.value)" placeholder="🔍 ${t('بحث','Search')}" style="${inp};min-width:170px">
        <select onchange="ACCT.filter('month',this.value)" style="${inp}">${monOpts}</select>
        <select onchange="ACCT.filter('cat',this.value)" style="${inp}">${catOpts}</select>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <button onclick="ACCT.exportX('${type}')" style="background:#059669;color:#fff;border:none;border-radius:8px;padding:8px 12px;font-weight:700;cursor:pointer">⬇ Excel</button>
        <button onclick="ACCT.exportP('${type}')" style="background:#475569;color:#fff;border:none;border-radius:8px;padding:8px 12px;font-weight:700;cursor:pointer">⬇ PDF</button>
        <button onclick="ACCT.add('${type}')" style="background:var(--color-primary,#2563eb);color:#fff;border:none;border-radius:8px;padding:8px 16px;font-weight:800;cursor:pointer">${type==='expense'?t('+ إضافة مصروف','+ Add expense'):t('+ إضافة إيراد','+ Add income')}</button>
      </div>
    </div>
    <div style="background:var(--color-surface,#fff);border:1px solid var(--color-divider,#e5e7eb);border-radius:14px;overflow:hidden">
      <div style="max-height:50vh;overflow:auto">
        <table style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:${align()}"><thead><tr>${heads.map(h=>`<th style="${th}">${h==='|'?'':t(h.split('|')[0],h.split('|')[1])}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table>
        <div style="position:sticky;bottom:0;background:var(--color-surface,#fff);border-top:2px solid var(--color-divider,#e5e7eb);padding:10px 8px;font-weight:800;text-align:${align()}">${t('إجمالي المعروض','Filtered total')}: <span style="color:${type==='income'?'#16a34a':'#dc2626'}">${money(tot)}</span> · ${list.length} ${t('عملية','entries')}</div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border-top:1px solid var(--color-divider,#eef2f7);font-size:12px;color:#64748b">
        <span>${t('عرض','Showing')} ${list.length?start+1:0}–${showTo} ${t('من','of')} ${list.length}</span>
        <span style="display:flex;gap:6px;align-items:center">
          <button onclick="ACCT.page(-1)" ${PAGE<=1?'disabled':''} style="padding:5px 10px;border:1px solid var(--color-divider,#e5e7eb);border-radius:7px;background:var(--color-bg,#fff);cursor:pointer;${PAGE<=1?'opacity:.4':''}">${t('السابق','Prev')}</button>
          <span>${PAGE}/${totalPages}</span>
          <button onclick="ACCT.page(1)" ${PAGE>=totalPages?'disabled':''} style="padding:5px 10px;border:1px solid var(--color-divider,#e5e7eb);border-radius:7px;background:var(--color-bg,#fff);cursor:pointer;${PAGE>=totalPages?'opacity:.4':''}">${t('التالي','Next')}</button>
        </span>
      </div>
    </div>`; }

  function form(){ if(!EDIT)return ''; const isExp=EDIT.type==='expense',cats=isExp?EXP_CATS:INC_CATS;
    const inp='padding:9px 10px;border:1px solid var(--color-divider,#e5e7eb);border-radius:8px;background:var(--color-bg,#fff);width:100%;box-sizing:border-box';
    const fld=(l,i)=>`<div style="margin-bottom:10px"><label style="font-size:12px;color:#64748b;font-weight:600;display:block;margin-bottom:3px">${l}</label>${i}</div>`;
    return `<div id="acct-form-bg" style="position:fixed;inset:0;z-index:40;background:rgba(15,23,42,.5);display:flex;align-items:center;justify-content:center" onclick="if(event.target.id==='acct-form-bg')ACCT.closeForm()">
      <div dir="${isEn()?'ltr':'rtl'}" style="background:var(--color-bg,#fff);border-radius:16px;padding:20px;width:100%;max-width:440px;max-height:92%;overflow:auto">
        <div style="font-size:17px;font-weight:800;margin-bottom:14px;color:var(--color-primary,#2563eb)">${EDIT.id?t('تعديل','Edit'):t('إضافة','Add')} ${isExp?t('مصروف','Expense'):t('إيراد','Income')}</div>
        ${fld(t('البند / الوصف','Item / Description'),`<input id="f-item" value="${(EDIT.item||'').replace(/"/g,'&quot;')}" style="${inp}">`)}
        ${fld(t('المبلغ (د.إ)','Amount (AED)'),`<input id="f-amount" type="number" min="0" value="${EDIT.amount||''}" style="${inp}">`)}
        ${fld(t('الفئة','Category'),`<select id="f-cat" style="${inp}">${cats.map(c=>`<option value="${c[0]}" ${EDIT.category===c[0]?'selected':''}>${c[3]} ${t(c[0],c[1])}</option>`).join('')}</select>`)}
        ${fld(t('التاريخ','Date'),`<input id="f-date" type="date" value="${EDIT.date||new Date().toISOString().slice(0,10)}" style="${inp}">`)}
        ${fld(t('طريقة الدفع','Payment method'),`<select id="f-method" style="${inp}">${METHODS.map(m=>`<option value="${m[0]}" ${EDIT.method===m[0]?'selected':''}>${t(m[0],m[1])}</option>`).join('')}</select>`)}
        ${fld(t('الحالة','Status'),`<select id="f-status" style="${inp}">${Object.keys(ST).map(k=>`<option value="${k}" ${EDIT.status===k?'selected':''}>${stTxt(k)}</option>`).join('')}</select>`)}
        ${fld(t('ملاحظة (اختياري)','Note (optional)'),`<input id="f-note" value="${(EDIT.note||'').replace(/"/g,'&quot;')}" style="${inp}">`)}
        <div style="display:flex;gap:8px;margin-top:14px">
          <button onclick="ACCT.saveForm()" style="flex:1;background:var(--color-primary,#2563eb);color:#fff;border:none;border-radius:8px;padding:10px;font-weight:800;cursor:pointer">${t('حفظ','Save')}</button>
          <button onclick="ACCT.closeForm()" style="background:var(--color-divider,#e5e7eb);color:#334155;border:none;border-radius:8px;padding:10px 16px;font-weight:700;cursor:pointer">${t('إلغاء','Cancel')}</button>
        </div>
      </div></div>`; }

  function delModal(){ if(!DELET)return ''; const x=DELET;
    return `<div id="acct-del-bg" style="position:fixed;inset:0;z-index:45;background:rgba(15,23,42,.55);display:flex;align-items:center;justify-content:center" onclick="if(event.target.id==='acct-del-bg')ACCT.cancelDel()">
      <div dir="${isEn()?'ltr':'rtl'}" style="background:var(--color-bg,#fff);border-radius:16px;padding:24px;max-width:400px;width:100%;text-align:center">
        <div style="font-size:38px">⚠️</div>
        <div style="font-size:18px;font-weight:800;margin:8px 0;color:#dc2626">${t('تأكيد حذف عملية مالية','Confirm deleting a financial entry')}</div>
        <div style="font-size:13px;color:#64748b;margin-bottom:8px">${t('العملية دي هتتحذف نهائياً ومش هينفع تسترجعها:','This entry will be permanently deleted and cannot be recovered:')}</div>
        <div style="background:var(--color-surface,#f1f5f9);border:1px solid var(--color-divider,#e5e7eb);border-radius:10px;padding:12px;margin-bottom:16px;font-size:13px;text-align:${align()}"><b>${x.item||'—'}</b><br>${catTxt(x.category)} · <b style="color:${x.type==='income'?'#16a34a':'#dc2626'}">${money(x.amount)}</b><br>${dateFmt(x.date)} · ${x.by||'—'}</div>
        <div style="display:flex;gap:8px">
          <button onclick="ACCT.confirmDel()" style="flex:1;background:#dc2626;color:#fff;border:none;border-radius:8px;padding:11px;font-weight:800;cursor:pointer">🗑️ ${t('حذف نهائي','Delete permanently')}</button>
          <button onclick="ACCT.cancelDel()" style="flex:1;background:var(--color-divider,#e5e7eb);color:#334155;border:none;border-radius:8px;padding:11px;font-weight:700;cursor:pointer">${t('إلغاء','Cancel')}</button>
        </div>
      </div></div>`; }

  let _reposition=null,_navHide=null;
  function contentEl(){ const sec=document.querySelector('section[data-view]'); return sec?sec.parentElement:(document.querySelector('main')||document.body); }
  function panel(){ let p=document.getElementById('acct-page'); if(!p){p=document.createElement('div');p.id='acct-page';p.style.cssText='position:fixed;z-index:30;background:var(--color-bg,#f8fafc);overflow:auto;display:none;padding:22px';document.body.appendChild(p);} return p; }
  function place(){ const p=document.getElementById('acct-page'); if(!p||p.style.display==='none')return; const r=contentEl().getBoundingClientRect(); const top=Math.max(0,r.top); p.style.top=top+'px'; p.style.left=r.left+'px'; p.style.width=r.width+'px'; p.style.height=(window.innerHeight-top)+'px'; }

  function renderAll(){ const p=panel();
    const tabBtn=(id,label)=>`<button onclick="ACCT.go('${id}')" style="padding:8px 18px;border:none;border-radius:10px;font-weight:700;cursor:pointer;${TAB===id?'background:var(--color-primary,#2563eb);color:#fff':'background:var(--color-divider,#e5e7eb);color:#334155'}">${label}</button>`;
    const body=TAB==='overview'?overview():tableTab(TAB);
    p.innerHTML=`<div dir="${isEn()?'ltr':'rtl'}" style="max-width:1180px;margin:0 auto">
      <div style="margin-bottom:4px"><div style="font-size:26px;font-weight:800;color:var(--color-primary,#2563eb)">🧾 ${t('الحسابات','Accounts')}</div><div style="font-size:13px;color:#64748b">${t('محاسبة الشركة — مصروفات وإيرادات وصافي الربح','Company accounting — expenses, income & net profit')}</div></div>
      <div style="display:flex;gap:8px;margin:14px 0">${tabBtn('overview',t('نظرة عامة','Overview'))}${tabBtn('expense',t('المصروفات','Expenses'))}${tabBtn('income',t('الإيرادات','Income'))}</div>
      ${body}${form()}${delModal()}
    </div>`;
    if(TAB==='overview') setTimeout(drawCharts,40);
  }

  const ACCT={
    open(){DATA=load();TAB='overview';F={month:'',cat:'',q:'',status:'',period:''};PAGE=1;EDIT=null;DELET=null;const p=panel();p.style.display='block';renderAll();place();
      if(!_reposition){_reposition=()=>place();window.addEventListener('resize',_reposition);window.addEventListener('scroll',_reposition,true);}
      if(!_navHide){_navHide=(e)=>{const nav=e.target.closest('[data-sec],[data-view]');if(nav&&!e.target.closest('#acct-btn')&&!e.target.closest('#acct-page'))ACCT.close();};document.addEventListener('click',_navHide,true);}},
    close(){const p=document.getElementById('acct-page');if(p)p.style.display='none';(window._acctCh||[]).forEach(c=>{try{c.destroy();}catch(_){}});window._acctCh=[];},
    go(tab){TAB=tab;F={month:'',cat:'',q:'',status:'',period:''};PAGE=1;renderAll();},
    filter(k,v){F[k]=v;PAGE=1;renderAll();if(k==='q'){const el=document.getElementById('acct-q');if(el){el.focus();try{el.setSelectionRange(el.value.length,el.value.length);}catch(_){}}}},
    page(d){PAGE=Math.max(1,PAGE+d);renderAll();},
    setPeriod(v){F.period=v;renderAll();},
    exportOverview(kind){const P=(F.period?DATA.filter(x=>(x.date||'').slice(0,7)===F.period):DATA);const I=sum(P.filter(x=>x.type==='income')),X=sum(P.filter(x=>x.type==='expense')),net=I-X;const byX={};P.filter(x=>x.type==='expense').forEach(x=>byX[x.category]=(byX[x.category]||0)+ +x.amount);const byI={};P.filter(x=>x.type==='income').forEach(x=>byI[x.category]=(byI[x.category]||0)+ +x.amount);const H=isEn()?['Item','Value']:['البند','القيمة'];const rows=[[t('إجمالي الإيرادات','Total Income'),money(I)],[t('إجمالي المصروفات','Total Expenses'),money(X)],[t('صافي الربح','Net Profit'),money(net)],['',''],[t('المصروفات حسب البند','Expenses by category'),'']];Object.keys(byX).sort((a,b)=>byX[b]-byX[a]).forEach(k=>rows.push([catTxt(k),money(byX[k])]));rows.push(['','']);rows.push([t('الإيرادات حسب البند','Income by category'),'']);Object.keys(byI).sort((a,b)=>byI[b]-byI[a]).forEach(k=>rows.push([catTxt(k),money(byI[k])]));const title=t('ملخص الحسابات','Accounts Summary')+(F.period?(' — '+F.period):'');if(kind==='xlsx'){if(window.AlSaebXlsx)AlSaebXlsx('accounts_summary.xlsx',title,H,rows,[32,20]);}else{if(window.AlSaebPDF)AlSaebPDF(title,'',H,rows,[t('صافي الربح','Net Profit')+': '+money(net)]);}},
    add(type){EDIT={type,date:new Date().toISOString().slice(0,10),item:'',category:(type==='expense'?'متنوع':'أخرى'),method:'تحويل بنكي',status:'paid',amount:'',note:''};renderAll();},
    edit(id){const x=DATA.find(e=>e.id===id);if(x){EDIT=Object.assign({},x);renderAll();}},
    askDel(id){const x=DATA.find(e=>e.id===id);if(x){DELET=x;renderAll();}},
    cancelDel(){DELET=null;renderAll();},
    confirmDel(){if(DELET){DATA=DATA.filter(e=>e.id!==DELET.id);persist(DATA);DELET=null;renderAll();if(window.toast)toast(t('تم حذف العملية','Entry deleted'));}},
    closeForm(){EDIT=null;renderAll();},
    saveForm(){const g=id=>document.getElementById(id);const item=g('f-item').value.trim();const amount=parseFloat(g('f-amount').value);
      if(!item){alert(t('اكتب البند','Enter the item'));return;} if(!amount||amount<=0){alert(t('اكتب مبلغ صحيح','Enter a valid amount'));return;}
      const rec={type:EDIT.type,item,amount,category:g('f-cat').value,date:g('f-date').value,method:g('f-method').value,status:g('f-status').value,note:g('f-note').value.trim()};
      if(EDIT.id){const i=DATA.findIndex(e=>e.id===EDIT.id);if(i>=0)DATA[i]=Object.assign(DATA[i],rec);}else{rec.id=uid();rec.by=meName();DATA.push(rec);}
      persist(DATA);EDIT=null;renderAll();if(window.toast)toast(t('تم الحفظ ✅','Saved ✅'));},
    exportX(type){const list=filtered(type);if(!list.length){if(window.toast)toast(t('لا توجد بيانات','No data'),'error');return;}const H=isEn()?['Date','Item','Category','Payment','Added by','Status','Amount']:['التاريخ','البند','الفئة','الدفع','أضيف بواسطة','الحالة','المبلغ'];const rows=list.map(x=>[dateFmt(x.date),x.item,catTxt(x.category),methTxt(x.method),x.by||'—',stTxt(x.status),x.amount]);if(window.AlSaebXlsx)AlSaebXlsx('accounting_'+type+'.xlsx',(type==='expense'?t('المصروفات','Expenses'):t('الإيرادات','Income')),H,rows,[14,28,15,14,14,10,12]);},
    exportP(type){const list=filtered(type);if(!list.length){if(window.toast)toast(t('لا توجد بيانات','No data'),'error');return;}const H=isEn()?['Date','Item','Category','Payment','Added by','Status','Amount']:['التاريخ','البند','الفئة','الدفع','أضيف بواسطة','الحالة','المبلغ'];const rows=list.map(x=>[dateFmt(x.date),x.item,catTxt(x.category),methTxt(x.method),x.by||'—',stTxt(x.status),money(x.amount)]);if(window.AlSaebPDF)AlSaebPDF((type==='expense'?t('تقرير المصروفات','Expenses Report'):t('تقرير الإيرادات','Income Report')),'',H,rows,[t('الإجمالي','Total')+': '+money(sum(list))]);}
  };
  window.ACCT=ACCT; window.openAccountingDemo=()=>ACCT.open();

  function role(){try{const u=window.currentUser&&(window.currentUser.employee||window.currentUser);return (u&&u.role)||(typeof currentRole==='function'?currentRole():'');}catch(_){return '';}}
  function canSee(){const r=role();return r===''||r==='admin';}
  function mountBtn(){ if(document.getElementById('acct-btn'))return; if(!canSee())return;
    const ref=document.querySelector('[data-sec]');
    if(ref&&ref.parentNode){const b=ref.cloneNode(true);b.id='acct-btn';b.removeAttribute('data-sec');b.removeAttribute('data-view');const sp=b.querySelector('span');if(sp)sp.textContent=t('الحسابات','Accounts');const ic=b.querySelector('i');if(ic){ic.className='';ic.textContent='🧾';ic.style.fontStyle='normal';}b.classList.remove('active');b.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();ACCT.open();});ref.parentNode.appendChild(b);}
    else{const f=document.createElement('button');f.id='acct-btn';f.textContent='🧾 '+t('الحسابات','Accounts');f.style.cssText='position:fixed;bottom:20px;'+(isEn()?'right':'left')+':20px;z-index:9998;background:#2563eb;color:#fff;border:none;border-radius:30px;padding:12px 18px;font-weight:700;cursor:pointer;box-shadow:0 6px 20px rgba(37,99,235,.4)';f.addEventListener('click',()=>ACCT.open());document.body.appendChild(f);}
  }
  function boot(){[1200,3000,6000].forEach(d=>setTimeout(mountBtn,d));}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
