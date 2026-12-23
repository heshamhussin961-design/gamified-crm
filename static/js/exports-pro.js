/* AlSaeb CRM — professional exports (real Excel + Arabic-perfect PDF via print) */
(function () {
  const isEn = () => localStorage.getItem('alsaeb_lang') === 'en';
  const t = (ar, en) => (isEn() ? en : ar);
  const locale = () => (isEn() ? 'en-US' : LOC());
  const dfmt = d => d ? new Date(d).toLocaleDateString(locale()) : '—';

  // ⚠️ الملف ده كان بيحط قيم قاعدة البيانات في HTML **من غير أي
  // تهريب**. اتمسك بفحص يدوي: في القاعدة ليد اسمه
  //
  //     <img src=x onerror="window.__xss=1">
  //
  // وأول ما حد يضغط «PDF» في شاشة الليدز، الوسم ده كان بيتحقن
  // في الـiframe ويتنفّذ. الـCSP الصارم منع المعالج الـinline في
  // الحالة دي — بس هو مش حاجز كامل: `script-src` بيسمح بـ
  // jsdelivr و unpkg، فحقنة بتحمّل سكربت من هناك كانت هتشتغل،
  // وتقرا توكن الجلسة من نفس الأصل.
  //
  // التهريب هنا مش «تحسين» — هو الفرق بين تقرير وبين تنفيذ كود.
  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  // ⚠️ حقن صيغ إكسل: خلية بتبدأ بـ = أو + أو - أو @ بيعتبرها
  // إكسل **صيغة** وينفّذها لما التقرير يتفتح — حتى لو الملف جاي
  // من عندنا. الحل القياسي: مسافة قبلها فتبقى نص.
  function safeCell(v) {
    if (v == null) return '';
    const s2 = String(v);
    return /^[=+\-@\t\r]/.test(s2) ? " " + s2 : s2;
  }

  const statusEn = {new:'New',contacted:'Contacted',interested:'Interested',meeting_set:'Meeting Set',negotiation:'Negotiation',closed_won:'Won',closed_lost:'Lost',no_answer:'No Answer',not_interested:'Not Interested',rejected:'Rejected',junk:'Junk',qualified:'Qualified',callback:'Callback',follow_up:'Follow-up'};
  const statusAr = {new:'جديد',contacted:'تم التواصل',interested:'مهتم',meeting_set:'موعد محدد',negotiation:'تفاوض',closed_won:'فاز',closed_lost:'خسارة',no_answer:'لم يرد',not_interested:'غير مهتم',rejected:'مرفوض',junk:'غير صالح',qualified:'مؤهل',callback:'معاودة اتصال',follow_up:'متابعة'};
  const stat = s => isEn() ? (statusEn[s]||s||'—') : (statusAr[s]||s||'—');

  // ---------- Excel (real .xlsx) ----------
  //
  // ⚠️ `xlsx.min.js` (٨٦١ ك) بقى **مؤجّل**: كان وسم <script> عادي
  // بيتحمّل في كل فتحة للصفحة، لميزة معظم الجلسات مابتفتحهاش. بقى
  // مسجّل في `_LIB_SRC` جوه admin.html وبيتحمّل من هنا عند أول
  // تصدير.
  //
  // الدالة بقت async — كل اللي بينده عليها بيندهها من غير await
  // (fire-and-forget) والتوست هو اللي بيقول خلص، فمفيش موضع نداء
  // محتاج تعديل.
  async function toXlsx(filename, title, headers, rows, widths) {
    if (!window.XLSX) {
      // `ensureLib` متعرّفة في admin.html. مابنندهش عليها وقت
      // التحميل — بس عند الضغط، فهي موجودة أكيد وقتها.
      if (typeof window.ensureLib === 'function') {
        try {
          toast(t('بيحمّل مكتبة Excel…', 'Loading Excel library…'));
          await window.ensureLib('xlsx');
        } catch (e) { /* ensureLib بيطلّع التوست بتاعه */ return; }
      }
    }
    if (!window.XLSX) {
      toast(t('مكتبة Excel لم تُحمّل — أعد تحميل الصفحة','Excel library not loaded — reload'),'error');
      return;
    }
    const aoa = [[safeCell(title)], [t('تاريخ التصدير','Exported')+': '+new Date().toLocaleString(locale())], [],
                 headers.map(safeCell), ...rows.map(r => r.map(safeCell))];
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    ws['!cols'] = (widths || headers.map(()=>18)).map(w => ({ wch: w }));
    ws['!merges'] = [{s:{r:0,c:0},e:{r:0,c:headers.length-1}},{s:{r:1,c:0},e:{r:1,c:headers.length-1}}];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Report');
    XLSX.writeFile(wb, filename);
    toast(t('تم تصدير Excel ✅','Excel exported ✅'));
  }

  // ---------- PDF (print window, perfect Arabic) ----------
  function toPDF(title, subtitle, headers, rows, summary, groups) {
    const dir = isEn() ? 'ltr' : 'rtl';
    const align = isEn() ? 'left' : 'right';
    const now = new Date().toLocaleString(locale());
    const th = headers.map(h => '<th>'+esc(h)+'</th>').join('');
    const trs = rows.map(r => '<tr>'+r.map(c => '<td>'+esc(c)+'</td>').join('')+'</tr>').join('');
    const sums = (summary||[]).map(s => '<span class="pill">'+esc(s)+'</span>').join('');
    // ⚠️ التوزيعات جزء من التقرير مش زيادة — من غيرها الملف كشف
    // صفوف، واللي بيقراه لازم يعدّ بنفسه عشان يعرف أنهي مصدر أحسن.
    const grpHtml = (groups||[]).map(function(g){
      var gh = (g.headers||[]).map(function(h){return '<th>'+esc(h)+'</th>';}).join('');
      var gr = (g.rows||[]).map(function(r){return '<tr>'+r.map(function(c){return '<td>'+esc(c)+'</td>';}).join('')+'</tr>';}).join('');
      return '<h3 class="gt">'+esc(g.title)+'</h3><table class="gtbl"><thead><tr>'+gh+'</tr></thead><tbody>'+gr+'</tbody></table>';
    }).join('');
    // ⚠️ كان `window.open('', '_blank')` — رابط فاضي معناه `about:blank`،
    // وفي تطبيق الويندوز (Electron) ده بيتسلّم لنظام التشغيل فيطلع
    // دايالوج «Get an app to open this 'about' link»، وبعدها `w`
    // بيرجع فاضي فتظهر لافتة «اسمح بالنوافذ المنبثقة» — يعني تصدير
    // PDF كان مكسور تماماً في البرنامج، والرسالة كانت بتلوم المستخدم.
    //
    // `iframe` مخفي بيطبع من غير أي نافذة منبثقة — شغّال في المتصفح
    // وفي Electron على السواء.
    const html = (
      '<!doctype html><html dir="'+dir+'" lang="'+(isEn()?'en':'ar')+'"><head><meta charset="utf-8"><title>'+title+'</title><style>'+
      '*{font-family:"Segoe UI",Tahoma,Arial,sans-serif;box-sizing:border-box}'+
      'body{margin:24px;color:#1e293b}'+
      '.hd{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:3px solid #2563eb;padding-bottom:10px;margin-bottom:12px}'+
      '.brand{font-size:22px;font-weight:800;color:#2563eb}.brand small{display:block;font-size:11px;color:#64748b;font-weight:600}'+
      '.title{font-size:16px;font-weight:700;margin-top:6px;color:#0f172a}.sub{font-size:12px;color:#64748b;margin-top:2px}'+
      '.meta{font-size:11px;color:#64748b;text-align:'+align+'}'+
      '.pills{margin:8px 0 12px}.pill{display:inline-block;background:#eff6ff;color:#2563eb;border:1px solid #bfdbfe;border-radius:20px;padding:3px 12px;font-size:12px;font-weight:700;margin:2px}'+
      'table{width:100%;border-collapse:collapse;font-size:12px}'+
      'th{background:#2563eb;color:#fff;padding:7px 6px;text-align:'+align+';font-weight:700;border:1px solid #1d4ed8}'+
      'td{padding:6px;border:1px solid #e2e8f0;text-align:'+align+'}'+
      'tr:nth-child(even) td{background:#f8fafc}'+
      '.gt{font-size:13px;font-weight:800;color:#2563eb;margin:16px 0 6px;padding-top:10px;border-top:1px solid #e2e8f0}'+
      '.gtbl{width:auto;min-width:320px;margin-bottom:8px}'+
      '.ft{margin-top:16px;font-size:10px;color:#94a3b8;text-align:center;border-top:1px solid #e2e8f0;padding-top:6px}'+
      '@media print{body{margin:0}@page{margin:12mm}}'+
      '</style></head><body>'+
      '<div class="hd"><div><div class="brand">AL SAEB CRM<small>'+t('نظام إدارة العقارات','Real Estate CRM')+'</small></div><div class="title">'+title+'</div>'+(subtitle?'<div class="sub">'+subtitle+'</div>':'')+'</div>'+
      '<div class="meta">'+t('تاريخ التصدير','Generated')+'<br>'+now+'<br>'+t('عدد السجلات','Records')+': '+rows.length+'</div></div>'+
      '<div class="pills">'+sums+'</div>'+
      '<table><thead><tr>'+th+'</tr></thead><tbody>'+trs+'</tbody></table>'+
      grpHtml+
      '<div class="ft">AL SAEB CRM &bull; '+now+'</div>'+
      '</body></html>'
    );

    // الطباعة بتتنده من الصفحة الأم مش بسكربت جوّه الـsrcdoc — سكربت
    // inline جوّه iframe ممكن يتحجب، ونداء من بره أضمن.
    const frame = document.createElement('iframe');
    frame.setAttribute('aria-hidden', 'true');
    frame.style.cssText = 'position:fixed;left:-9999px;top:0;width:1px;height:1px;border:0;';
    frame.onload = function () {
      try {
        const fw = frame.contentWindow;
        // بعد الطباعة (أو الإلغاء) نشيل الـiframe. لو المتصفح مابيدعمش
        // `afterprint` فيه مؤقّت احتياطي — الحذف المبكّر بيلغي الدايالوج.
        if (fw.onafterprint !== undefined) {
          fw.onafterprint = function () { setTimeout(function () { frame.remove(); }, 100); };
        }
        fw.focus();
        setTimeout(function () { fw.print(); }, 250);
        setTimeout(function () { if (frame.parentNode) frame.remove(); }, 120000);
      } catch (e) {
        frame.remove();
        toast(t('تعذّر تجهيز الطباعة', 'Could not prepare print'), 'error');
      }
    };
    document.body.appendChild(frame);
    frame.srcdoc = html;
  }

  window.AlSaebXlsx = toXlsx;
  window.AlSaebPDF = toPDF;

  // ===== LEADS =====
  async function collectLeads() {
    const g = id => (document.getElementById(id)||{}).value || '';
    const qs = new URLSearchParams({ per_page:'1000' });
    const s=g('leads-status'); if(s) qs.set('status',s);
    const q=(g('leads-search')||'').trim(); if(q) qs.set('search',q);
    const map={'leads-filter-employee':'assigned_to','leads-filter-project':'project_id','leads-filter-source':'source','leads-filter-quality':'quality','leads-filter-date-from':'date_from','leads-filter-date-to':'date_to'};
    Object.keys(map).forEach(k=>{const v=g(k); if(v) qs.set(map[k],v);});
    return (await api('/api/leads?'+qs.toString())).leads || [];
  }
  const H_LEADS = () => isEn()
    ? ['#','Name','Mobile','Email','Source','Campaign','Status','Score','Employee','Contacts','Date']
    : ['#','الاسم','الموبايل','الإيميل','المصدر','الحملة','الحالة','التقييم','الموظف','مرات التواصل','التاريخ'];
  const leadRow = (l,i) => [i+1, l.name||'—', l.phone||'—', l.email||'—', l.source||'—', l.projects?.name||l.campaign_name||'—', stat(l.status), (l.lead_score??'—'), (l.employees?.full_name||l.assigned_employee?.full_name||'—'), l.contact_count||0, dfmt(l.created_at)];
  window.exportLeadsPDF = async function(){ try{ const d=await collectLeads(); if(!d.length) return toast(t('لا توجد ليدز','No leads'),'error'); toPDF(t('تقرير الليدز','Leads Report'),'',H_LEADS(),d.map(leadRow),[t('الإجمالي','Total')+': '+d.length]); }catch(e){toast(e.message,'error');} };
  window.exportLeadsCsv = async function(){ try{ const d=await collectLeads(); if(!d.length) return toast(t('لا توجد ليدز','No leads'),'error'); toXlsx('leads_'+new Date().toISOString().slice(0,10)+'.xlsx', t('تقرير الليدز','Leads Report'), H_LEADS(), d.map(leadRow), [5,20,16,24,14,18,14,8,18,10,14]); }catch(e){toast(e.message,'error');} };
  window.exportLeadsXlsx = window.exportLeadsCsv;

  // ===== OWNERS =====
  const H_OWN = () => isEn() ? ['#','Name','Mobile','Email','Type','Employee','Properties'] : ['#','الاسم','الموبايل','الإيميل','النوع','الموظف','عدد العقارات'];
  const ownRow = (o,i) => [i+1, o.name||'—', o.phone||'—', o.email||'—', (o.type==='company'?t('شركة','Company'):t('فرد','Individual')), (typeof empName==='function'?empName(o.agent_id):'—'), o.listings_count||0];
  function ownRows(){ return (typeof _ownersRows==='function') ? _ownersRows() : (window._ownersCache||[]); }
  window.exportOwnersPDF = function(){ try{ const r=ownRows(); if(!r.length) return toast(t('لا يوجد ملاك','No owners'),'error'); toPDF(t('قائمة الملاك','Owners List'),'',H_OWN(),r.map(ownRow),[t('الإجمالي','Total')+': '+r.length]); }catch(e){toast(e.message,'error');} };
  window.exportOwnersCSV = function(){ try{ const r=ownRows(); if(!r.length) return toast(t('لا يوجد ملاك','No owners'),'error'); toXlsx('owners_'+new Date().toISOString().slice(0,10)+'.xlsx', t('قائمة الملاك','Owners List'), H_OWN(), r.map(ownRow), [5,20,16,24,12,18,12]); }catch(e){toast(e.message,'error');} };

  // ===== MASTER REPORT (مالي + ليدز + أداء موظفين) =====
  function masterData(){ return window._masterReportCache || null; }
  function masterRows(r){
    const f=r.financial||{}, l=r.leads||{}, emps=r.employees||[];
    const rows=[
      [t('الإيرادات','Revenue'), (f.revenue_total||0)+' AED', ''],
      [t('المصروفات','Expenses'), (f.expense_total||0)+' AED', ''],
      [t('صافي الربح','Net Profit'), (f.net_profit||0)+' AED', ''],
      [t('إجمالي الليدز','Total Leads'), l.total||0, ''],
      [t('الفترة بتوقيت دبي','Dubai dates'), r.period_start, r.period_end],
      [t('صفقات الفترة','Deals in period'), f.deals ?? '—', ''],
      [t('إجمالي المبيعات','Total sales'), (f.sales_total ?? '—')+' AED', ''],
      [t('إجمالي العمولات','Total commissions'), (f.commission_total ?? '—')+' AED', ''],
      ['', '', ''],
      [t('— أداء الموظفين (٣٠ يوم) —','— Employee Performance (30d) —'), '', ''],
    ];
    emps.forEach(e => rows.push([e.name||'—', (t('عمولة','Commission')+': '+e.commission+' AED'), (t('صفقات','Deals')+': '+e.deals+' — XP: '+e.xp)]));
    return rows;
  }
  window.exportMasterReportPDF = async function(){
    try{
      const r = masterData(); if(!r) return toast(t('التقرير لسه مافتحش','Report not loaded yet'),'error');
      const H = isEn() ? ['Item','Value','Detail'] : ['البند','القيمة','تفاصيل'];
      toPDF(t('التقرير الشامل','Master Report'), t('مالي + ليدز + أداء الموظفين','Financial + leads + employee performance'), H, masterRows(r), []);
    }catch(e){ toast(e.message,'error'); }
  };
  window.exportMasterReportXlsx = async function(){
    try{
      const r = masterData(); if(!r) return toast(t('التقرير لسه مافتحش','Report not loaded yet'),'error');
      const H = isEn() ? ['Item','Value','Detail'] : ['البند','القيمة','تفاصيل'];
      await toXlsx('master_report_'+new Date().toISOString().slice(0,10)+'.xlsx', t('التقرير الشامل','Master Report'), H, masterRows(r), [24,20,30]);
    }catch(e){ toast(e.message,'error'); }
  };

  // ===== ATTENDANCE (daily) =====
  window.exportAttendancePDF = async function(){ try{
    const date=(document.getElementById('att-date')||{}).value || new Date().toISOString().slice(0,10);
    const recs=(await api('/api/admin/attendance?date='+date)).records||[];
    if(!recs.length) return toast(t('لا يوجد حضور','No attendance'),'error');
    const H=isEn()?['#','Name','Role','Check In','Check Out','Hours','Status']:['#','الاسم','الدور','الحضور','الانصراف','الساعات','الحالة'];
    const tm=x=>x?new Date(x).toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit'}):'—';
    const rows=recs.map((r,i)=>{const e=r.employees||{};return[i+1,e.full_name||'—',e.role||'—',tm(r.check_in),tm(r.check_out),(r.hours_worked?parseFloat(r.hours_worked).toFixed(1)+'h':t('شغّال','Working')),(r.status||'present')];});
    const present=recs.filter(r=>r.check_in).length, out=recs.filter(r=>r.check_out).length;
    const totH=recs.reduce((s,r)=>s+(parseFloat(r.hours_worked)||0),0);
    toPDF(t('تقرير الحضور اليومي','Daily Attendance'),date,H,rows,[t('حاضر','Present')+': '+present,t('انصرفوا','Checked out')+': '+out,t('إجمالي الساعات','Total hrs')+': '+totH.toFixed(1)]);
  }catch(e){toast(e.message,'error');} };
  window.exportAttendanceXlsx = async function(){ try{
    const date=(document.getElementById('att-date')||{}).value || new Date().toISOString().slice(0,10);
    const recs=(await api('/api/admin/attendance?date='+date)).records||[];
    if(!recs.length) return toast(t('لا يوجد حضور','No attendance'),'error');
    const H=isEn()?['#','Name','Email','Role','Check In','Check Out','Hours','Status']:['#','الاسم','الإيميل','الدور','الحضور','الانصراف','الساعات','الحالة'];
    const tm=x=>x?new Date(x).toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit'}):'—';
    const rows=recs.map((r,i)=>{const e=r.employees||{};return[i+1,e.full_name||'—',e.email||'—',e.role||'—',tm(r.check_in),tm(r.check_out),(r.hours_worked?parseFloat(r.hours_worked).toFixed(1):'—'),(r.status||'present')];});
    toXlsx('attendance_'+date+'.xlsx',t('تقرير الحضور اليومي','Daily Attendance')+' — '+date,H,rows,[5,20,24,12,12,12,10,12]);
  }catch(e){toast(e.message,'error');} };

  // ===== MONTHLY ATTENDANCE =====
  const monAr=(window.__months?window.__months():['','يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر']);
  const monEn=['','January','February','March','April','May','June','July','August','September','October','November','December'];
  async function monData(){ const y=(document.getElementById('att-m-year')||{}).value||new Date().getFullYear(); const m=(document.getElementById('att-m-month')||{}).value||(new Date().getMonth()+1); const res=await api('/api/admin/attendance/monthly?year='+y+'&month='+m); return {y,m,rows:(res.summary||(res.data&&res.data.summary)||[])}; }
  window.exportMonthlyPDF = async function(){ try{
    const {y,m,rows}=await monData(); if(!rows.length) return toast(t('لا توجد بيانات','No data'),'error');
    const H=isEn()?['#','Name','Role','Present','Late','Absent','Hours','Avg In','Avg Out','Checkout Days','GPS']:['#','الاسم','الدور','حاضر','متأخر','غائب','الساعات','م.الحضور','م.الانصراف','أيام انصراف','GPS'];
    const rs=rows.map((r,i)=>[i+1,r.full_name||'—',r.role||'—',r.days_present,r.days_late,r.days_absent,(r.total_hours||0).toFixed(1)+'h',r.avg_checkin_time||'—',r.avg_checkout_time||'—',r.days_checked_out||0,r.gps_verified_count||0]);
    const title=t('تقرير الحضور الشهري','Monthly Attendance')+' — '+(isEn()?monEn[m]:monAr[m])+' '+y;
    toPDF(title,'',H,rs,[t('عدد الموظفين','Employees')+': '+rows.length]);
  }catch(e){toast(e.message,'error');} };
  window.exportMonthlyXlsx = async function(){ try{
    const {y,m,rows}=await monData(); if(!rows.length) return toast(t('لا توجد بيانات','No data'),'error');
    const H=isEn()?['#','Name','Role','Present','Late','Absent','Total Hours','Avg In','Avg Out','Checkout Days','GPS Verified']:['#','الاسم','الدور','حاضر','متأخر','غائب','إجمالي الساعات','متوسط الحضور','متوسط الانصراف','أيام انصراف','GPS'];
    const rs=rows.map((r,i)=>[i+1,r.full_name||'—',r.role||'—',r.days_present,r.days_late,r.days_absent,(r.total_hours||0).toFixed(1),r.avg_checkin_time||'—',r.avg_checkout_time||'—',r.days_checked_out||0,r.gps_verified_count||0]);
    toXlsx('attendance_'+y+'_'+m+'.xlsx',t('تقرير الحضور الشهري','Monthly Attendance')+' — '+(isEn()?monEn[m]:monAr[m])+' '+y,H,rs,[5,20,12,9,9,9,13,12,12,12,10]);
  }catch(e){toast(e.message,'error');} };

  // ===== TEAM =====
  window.exportTeamPDF = async function(){ try{
    let m=[]; try{ m=(await api('/api/admin/employees')).employees||[]; }catch(_){ m=(await api('/api/manager/dashboard')).members||[]; }
    if(!m.length) return toast(t('لا يوجد فريق','No team'),'error');
    const H=isEn()?['#','Name','Email','Role','Level','XP','Deals','Coins','Status']:['#','الاسم','الإيميل','الدور','المستوى','النقاط','الصفقات','الكوينز','الحالة'];
    const rows=m.map((x,i)=>[i+1,x.full_name||'—',x.email||'—',x.role||'agent','Lv.'+(x.level||1),(x.total_xp||0),x.total_deals||0,(x.syb_coins||0),x.status||'offline']);
    toPDF(t('تقرير أداء الفريق','Team Performance'),'',H,rows,[t('عدد الأعضاء','Members')+': '+m.length]);
  }catch(e){toast(e.message,'error');} };

  console.log('[exports-pro] loaded');
})();
