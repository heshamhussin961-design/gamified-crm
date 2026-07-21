#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تعديل صفحة الملاك لتطابق صفحة الليدز (شكل + مميزات) — يُطبَّق على السيرفر مباشرة.
آمن: بياخد نسخة احتياطية، بيتأكد من كل مرساة قبل التعديل، وبيتوقف لو حاجة مش مطابقة.
شغّله من جذر المشروع:  python3 apply_owners_parity.py
"""
import os, re, sys, time, shutil

ADMIN = 'templates/admin.html'
APP   = 'app.py'

NEW_SECTION = '    <section data-view="owners" class="view hidden">\n\n      <!-- Page header -->\n      <div class="flex items-start justify-between gap-4 flex-wrap" style="margin-bottom: var(--space-5);">\n        <div>\n          <h1 style="font-size: var(--fs-3xl); font-weight: var(--fw-extrabold); color: var(--color-text); margin: 0; font-family: var(--font-heading);">الملاك</h1>\n          <p style="font-size: var(--fs-sm); color: var(--color-text-muted); margin-top: var(--space-1);">إدارة ملاك العقارات وربطهم بالوحدات</p>\n          <div id="owners-total-badge" style="display:inline-block;margin-top:var(--space-2);background:rgba(37,99,235,.12);color:var(--color-primary);font-weight:var(--fw-bold);font-size:var(--fs-lg);padding:6px 16px;border-radius:999px;">👤 إجمالي الملاك: <span id="own-total">0</span></div>\n        </div>\n        <div class="flex items-center gap-2 flex-wrap">\n          <button onclick="showOwnerModal()" class="btn btn-primary btn-sm"><span>➕</span><span>إضافة مالك</span></button>\n          <button onclick="showOwnerImportModal()" class="btn btn-secondary btn-sm"><span>📤</span><span>استيراد Excel</span></button>\n          <button onclick="exportOwnersCSV()" class="btn btn-ghost btn-sm"><span>📥</span><span>CSV</span></button>\n          <button onclick="exportOwnersPDF()" class="btn btn-ghost btn-sm"><span>📄</span><span>PDF</span></button>\n        </div>\n      </div>\n\n      <!-- Toolbar -->\n      <div class="card-v2" style="padding: var(--space-3); margin-bottom: var(--space-4);">\n        <div class="flex items-center gap-2 flex-wrap" style="margin-bottom: var(--space-3);">\n          <button class="chip own-tab active" data-t="" onclick="ownersSetType(\'\')">الكل</button>\n          <button class="chip own-tab" data-t="individual" onclick="ownersSetType(\'individual\')">👤 أفراد</button>\n          <button class="chip own-tab" data-t="company" onclick="ownersSetType(\'company\')">🏢 شركات</button>\n        </div>\n        <div class="flex items-center gap-3 flex-wrap">\n          <div class="view-toggle-group">\n            <button id="owners-view-table-btn" class="view-toggle active" onclick="setOwnersView(\'table\')"><span>📋</span><span>جدول</span></button>\n            <button id="owners-view-kanban-btn" class="view-toggle" onclick="setOwnersView(\'kanban\')"><span>📊</span><span>كانبان</span></button>\n          </div>\n          <div id="own-sel-bar" class="hidden flex items-center gap-2 flex-wrap">\n            <span style="font-size:var(--fs-sm);color:var(--color-text-muted);">محدّد: <span id="own-sel-count" class="font-bold" style="color:var(--color-primary)">0</span></span>\n            <select id="owners-bulk-emp" class="select" style="max-width:150px" onfocus="if(this.options.length<=1){const src=document.getElementById(\'own-agent-filter\'); if(src){this.innerHTML=src.innerHTML; if(this.options[0])this.options[0].text=\'— اختر موظف —\';}}"><option value="">— اختر موظف —</option></select>\n            <button onclick="ownersBulkAssign()" class="btn btn-secondary btn-sm"><span>👤</span><span>إسناد المحدد</span></button>\n            <select id="owners-bulk-type" class="select" style="max-width:140px"><option value="">— تغيير النوع —</option><option value="individual">فرد</option><option value="company">شركة</option></select>\n            <button onclick="ownersBulkType()" class="btn btn-secondary btn-sm"><span>🏷️</span><span>تطبيق</span></button>\n            <button onclick="exportOwnersCSV()" class="btn btn-ghost btn-sm"><span>📥</span><span>تصدير المحدد</span></button>\n            <button onclick="bulkDeleteOwners()" class="btn btn-danger-ghost btn-sm" style="padding:6px 12px;border-color:rgba(239,68,68,0.3);"><span>🗑️</span><span>مسح المحدد</span></button>\n          </div>\n          <input id="own-q" oninput="ownersOnSearch(this.value)" class="input" style="flex:1;min-width:200px;" placeholder="🔍 بحث بالاسم، الموبايل، الإيميل..." />\n          <button id="owners-adv-toggle" onclick="toggleOwnersAdvanced()" class="btn btn-ghost btn-sm" title="بحث متقدم"><span>🔻</span><span>بحث متقدم</span></button>\n        </div>\n        <div id="owners-advanced-filters" class="hidden" style="margin-top: var(--space-3); padding-top: var(--space-3); border-top: 1px solid var(--color-border);">\n          <div class="flex items-center gap-3 flex-wrap">\n            <select id="own-agent-filter" onchange="ownersSetAgent(this.value)" class="select" style="max-width:180px;"><option value="">كل الموظفين</option></select>\n            <select id="own-filter-type" onchange="ownersSetType(this.value)" class="select" style="max-width:160px;"><option value="">كل الأنواع</option><option value="individual">أفراد</option><option value="company">شركات</option></select>\n            <select id="own-filter-listings" onchange="ownersApplyClient()" class="select" style="max-width:180px;"><option value="">كل الملاك (عقارات)</option><option value="has">عنده عقارات</option><option value="none">بدون عقارات</option></select>\n          </div>\n          <div class="flex items-center gap-3 flex-wrap" style="margin-top: var(--space-2);">\n            <label style="font-size:var(--fs-sm);color:var(--color-text-muted);">من:</label>\n            <input id="own-filter-date-from" type="date" class="input" style="max-width:160px;" onchange="ownersApplyClient()" />\n            <label style="font-size:var(--fs-sm);color:var(--color-text-muted);">إلى:</label>\n            <input id="own-filter-date-to" type="date" class="input" style="max-width:160px;" onchange="ownersApplyClient()" />\n            <button onclick="clearOwnersAdvanced()" class="btn btn-ghost btn-sm" style="margin-inline-start:auto;"><span>✖</span><span>مسح الفلاتر</span></button>\n          </div>\n        </div>\n      </div>\n\n      <!-- TABLE VIEW -->\n      <style id="owners-ux">\n#owners-table-wrap{max-height:calc(100vh - 290px);overflow:auto;scroll-behavior:smooth;border-radius:14px}\n#owners-table-wrap thead th{position:sticky;top:0;z-index:3;background:var(--color-card);box-shadow:0 1px 0 var(--color-border)}\n#owners-body tr{transition:background-color .14s ease}\n#owners-body tr:nth-child(even){background:rgba(148,163,184,.035)}\n#owners-body tr:hover{background:var(--color-card-hover)!important}\n#owners-table-wrap::-webkit-scrollbar{height:9px;width:9px}\n#owners-table-wrap::-webkit-scrollbar-thumb{background:var(--color-border-strong);border-radius:8px}\n      </style>\n      <div id="owners-table-wrap" class="card-v2" style="overflow-x:auto;scroll-behavior:smooth;">\n        <table class="table-v2" style="min-width:720px;">\n          <thead>\n            <tr>\n              <th style="width:40px;"><input type="checkbox" id="own-select-all" class="accent-amber-500 cursor-pointer" onclick="toggleAllOwners(this)" /></th>\n              <th style="width:48px;">#</th>\n              <th>الاسم</th>\n              <th>الموبايل</th>\n              <th>الإيميل</th>\n              <th>النوع</th>\n              <th>الموظف</th>\n              <th>العقارات</th>\n              <th></th>\n            </tr>\n          </thead>\n          <tbody id="owners-body">\n            <tr><td colspan="9" style="padding:var(--space-6);text-align:center;color:var(--color-text-dim);">جاري التحميل…</td></tr>\n          </tbody>\n        </table>\n      </div>\n\n      <!-- KANBAN VIEW -->\n      <div id="owners-kanban-wrap" class="hidden">\n        <div id="owners-kanban" class="kanban-board scrollbar-thin"></div>\n      </div>\n\n      <!-- Pagination -->\n      <div id="own-pager" class="flex items-center justify-center gap-2 mt-4"></div>\n    </section>'
NEW_JS = '// ===== OWNERS: view toggle + kanban + advanced filters (leads-parity) =====\nwindow.ownersViewMode = \'table\';\nwindow._ownFilters = { listings:\'\', dateFrom:\'\', dateTo:\'\' };\nfunction setOwnersView(mode){\n  window.ownersViewMode = mode;\n  var t=document.getElementById(\'owners-view-table-btn\'), k=document.getElementById(\'owners-view-kanban-btn\');\n  if(t) t.classList.toggle(\'active\', mode===\'table\');\n  if(k) k.classList.toggle(\'active\', mode===\'kanban\');\n  var tw=document.getElementById(\'owners-table-wrap\'), kw=document.getElementById(\'owners-kanban-wrap\'), pg=document.getElementById(\'own-pager\');\n  if(tw) tw.classList.toggle(\'hidden\', mode!==\'table\');\n  if(kw) kw.classList.toggle(\'hidden\', mode!==\'kanban\');\n  if(pg) pg.style.display = mode===\'table\' ? \'\' : \'none\';\n  renderOwnersCurrent();\n}\nfunction renderOwnersCurrent(){ if(window.ownersViewMode===\'kanban\') renderOwnersKanban(); else renderOwnersTable(); }\nfunction _ownersVisible(){\n  var arr=(ownersData||[]).slice(); var f=window._ownFilters||{};\n  if(f.listings===\'has\') arr=arr.filter(function(o){return (o.listings_count||0)>0;});\n  else if(f.listings===\'none\') arr=arr.filter(function(o){return !(o.listings_count||0);});\n  if(f.dateFrom){ var df=new Date(f.dateFrom); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)>=df;}); }\n  if(f.dateTo){ var dt=new Date(f.dateTo); dt.setHours(23,59,59,999); arr=arr.filter(function(o){return o.created_at && new Date(o.created_at)<=dt;}); }\n  return arr;\n}\nfunction ownersApplyClient(){\n  window._ownFilters={ listings:(document.getElementById(\'own-filter-listings\')||{}).value||\'\', dateFrom:(document.getElementById(\'own-filter-date-from\')||{}).value||\'\', dateTo:(document.getElementById(\'own-filter-date-to\')||{}).value||\'\' };\n  renderOwnersCurrent();\n}\nfunction toggleOwnersAdvanced(){ var p=document.getElementById(\'owners-advanced-filters\'); if(p) p.classList.toggle(\'hidden\'); }\nfunction clearOwnersAdvanced(){\n  [\'own-filter-listings\',\'own-filter-date-from\',\'own-filter-date-to\',\'own-filter-type\',\'own-agent-filter\'].forEach(function(id){ var el=document.getElementById(id); if(el) el.value=\'\'; });\n  window._ownFilters={ listings:\'\', dateFrom:\'\', dateTo:\'\' };\n  ownersState.type=\'\'; ownersState.agent=\'\'; ownersState.page=1;\n  document.querySelectorAll(\'.own-tab\').forEach(function(el){ el.classList.toggle(\'active\',(el.dataset.t||\'\')===\'\'); });\n  loadOwners();\n}\nfunction renderOwnersKanban(){\n  var wrap=document.getElementById(\'owners-kanban\'); if(!wrap) return;\n  var data=_ownersVisible(); var groups={}, order=[];\n  data.forEach(function(o){ var key=o.agent_id||\'__none__\'; if(!groups[key]){ groups[key]=[]; order.push(key); } groups[key].push(o); });\n  if(!order.length){ wrap.innerHTML=\'<div class="kanban-empty" style="padding:var(--space-6);">لا يوجد ملاك</div>\'; wrap.style.gridTemplateColumns=\'1fr\'; return; }\n  wrap.style.gridTemplateColumns=\'repeat(\'+order.length+\', minmax(260px, 1fr))\';\n  wrap.innerHTML=order.map(function(key){\n    var items=groups[key]; var title=key===\'__none__\'?\'غير مُسند\':empName(key);\n    var cards=items.map(function(o){\n      var badge=o.type===\'company\'?\'🏢 شركة\':\'👤 فرد\';\n      return \'<div class="kanban-card" onclick="openOwnerDetail(\\\'\'+o.id+\'\\\')">\'\n        +\'<div style="display:flex;align-items:flex-start;justify-content:space-between;gap:var(--space-2);margin-bottom:var(--space-2);">\'\n        +\'<div style="flex:1;min-width:0;"><div style="font-weight:var(--fw-semibold);color:var(--color-text);font-size:var(--fs-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">\'+esc(o.name||\'—\')+\'</div>\'\n        +(o.email?\'<div style="font-size:10px;color:var(--color-text-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">\'+esc(o.email)+\'</div>\':\'\')+\'</div>\'\n        +\'<div style="flex-shrink:0;padding:2px 8px;border-radius:var(--radius-full);background:rgba(37,99,235,.1);color:var(--color-primary);font-size:11px;font-weight:var(--fw-bold);">\'+(o.listings_count||0)+\'</div></div>\'\n        +(o.phone?\'<div style="font-family:var(--font-mono);font-size:var(--fs-xs);color:var(--color-text-muted);margin-bottom:var(--space-2);">\'+o.phone+\'</div>\':\'\')\n        +\'<div style="font-size:11px;color:var(--color-text-muted);">\'+badge+\'</div></div>\';\n    }).join(\'\')||\'<div class="kanban-empty">لا يوجد ملاك</div>\';\n    return \'<div class="kanban-column"><div class="kanban-column-header"><div class="kanban-column-title"><span style="width:8px;height:8px;background:var(--color-primary);border-radius:50%;"></span><span>\'+esc(title)+\'</span></div><span class="kanban-column-count">\'+items.length+\'</span></div><div class="kanban-column-body scrollbar-thin">\'+cards+\'</div></div>\';\n  }).join(\'\');\n}\nasync function ownersBulkType(){\n  var sel=document.getElementById(\'owners-bulk-type\'); if(!sel||!sel.value){ toast(\'اختر النوع\',\'error\'); return; }\n  if(!selectedOwnerIds.size){ toast(\'لم تحدد أي مالك\',\'error\'); return; }\n  var t=sel.value, ok=0;\n  for(const id of Array.from(selectedOwnerIds)){ try{ await api(\'/api/owners/\'+id,{method:\'PATCH\',body:{type:t}}); ok++; }catch(e){} }\n  toast(\'تم تحديث \'+ok+\' مالك\'); selectedOwnerIds.clear(); loadOwners();\n}\nasync function ownersBulkAssign(){\n  var sel=document.getElementById(\'owners-bulk-emp\'); if(!sel||!sel.value){ toast(\'اختر موظف\',\'error\'); return; }\n  if(!selectedOwnerIds.size){ toast(\'لم تحدد أي مالك\',\'error\'); return; }\n  var aid=sel.value, ok=0;\n  for(const id of Array.from(selectedOwnerIds)){ try{ await api(\'/api/owners/\'+id,{method:\'PATCH\',body:{agent_id:aid}}); ok++; }catch(e){} }\n  toast(\'تم إسناد \'+ok+\' مالك\'); selectedOwnerIds.clear(); loadOwners();\n}'

def die(msg):
    print("❌ " + msg); sys.exit(1)

if not os.path.exists(ADMIN): die(f"مش لاقي {ADMIN} — شغّل السكريبت من جذر المشروع (/root/gamified-crm).")

src = open(ADMIN, encoding='utf-8').read()

# idempotency: لو متطبّق قبل كده
if 'setOwnersView' in src:
    print("ℹ️ التعديل متطبّق قبل كده على admin.html — تخطّي."); 
else:
    # ---------- 1) استبدال قسم الملاك ----------
    start_marker='    <section data-view="owners" class="view hidden">'
    end_marker='      <div id="own-pager" class="flex items-center justify-center gap-2 mt-4"></div>\n    </section>'
    si=src.find(start_marker); ei=src.find(end_marker)
    if si==-1: die("مرساة بداية قسم الملاك مش موجودة — نسخة admin.html مختلفة عن الإنتاج.")
    if ei==-1 or ei<si: die("مرساة نهاية قسم الملاك مش موجودة.")
    old_section=src[si:ei+len(end_marker)]
    new_section=NEW_SECTION
    src=src.replace(old_section,new_section,1)

    # ---------- 2) ownersSetType ----------
    old_settype="""function ownersSetType(t){ ownersState.type=t; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ var on=el.dataset.t===t; el.classList.toggle('bg-crm-primary',on); el.classList.toggle('text-white',on); el.classList.toggle('text-slate-400',!on); });
  loadOwners();
}"""
    new_settype="""function ownersSetType(t){ ownersState.type=t||''; ownersState.page=1;
  document.querySelectorAll('.own-tab').forEach(function(el){ el.classList.toggle('active',(el.dataset.t||'')===(t||'')); });
  var ft=document.getElementById('own-filter-type'); if(ft) ft.value=t||'';
  loadOwners();
}"""
    if old_settype not in src: die("مرساة ownersSetType مش موجودة.")
    src=src.replace(old_settype,new_settype,1)

    # ---------- 3) loadOwners dispatch ----------
    old_lc='    renderOwnersTable();\n  }catch(err){ body.innerHTML=\'<tr><td colspan="9" class="p-6 text-center text-crm-danger">\'+err.message+\'</td></tr>\'; }'
    new_lc='    renderOwnersCurrent();\n  }catch(err){ body.innerHTML=\'<tr><td colspan="9" class="p-6 text-center text-crm-danger">\'+err.message+\'</td></tr>\'; }'
    if old_lc not in src: die("مرساة loadOwners مش موجودة.")
    src=src.replace(old_lc,new_lc,1)

    # ---------- 4) renderOwnersTable client filters ----------
    old_empty="if(!ownersData.length){ body.innerHTML='<tr><td colspan=\"9\" class=\"p-6 text-center text-slate-500/40\">لا يوجد ملاك</td></tr>'; updateOwnerSelBar(); return; }"
    new_empty="if(!_ownersVisible().length){ body.innerHTML='<tr><td colspan=\"9\" class=\"p-6 text-center text-slate-500/40\">لا يوجد ملاك</td></tr>'; updateOwnerSelBar(); return; }"
    if old_empty not in src: die("مرساة renderOwnersTable(empty) مش موجودة.")
    src=src.replace(old_empty,new_empty,1)
    old_map='body.innerHTML=ownersData.map(function(o,i){'
    new_map='body.innerHTML=_ownersVisible().map(function(o,i){'
    if old_map not in src: die("مرساة renderOwnersTable(map) مش موجودة.")
    src=src.replace(old_map,new_map,1)

    # ---------- 5) JS block ----------
    anchor='function showOwnerModal() {'
    if anchor not in src: die("مرساة showOwnerModal مش موجودة.")
    src=src.replace(anchor, NEW_JS + '\nfunction showOwnerModal() {', 1)

    shutil.copy(ADMIN, ADMIN + '.bak.' + time.strftime('%Y%m%d-%H%M%S'))
    open(ADMIN,'w',encoding='utf-8').write(src)
    # فحص توازن قسم الملاك
    s=src.find('<section data-view="owners"'); e=src.find('</section>',s)+len('</section>'); sec=src[s:e]
    if len(re.findall(r'<div\b',sec))!=len(re.findall(r'</div>',sec)): die("تحذير: توازن div في قسم الملاك غلط — تم الرجوع مطلوب.")
    print("✅ admin.html: صفحة الملاك اتحدّثت (نسخة احتياطية .bak محفوظة).")

# ---------- 6) app.py one-liner (bulk assign) ----------
if os.path.exists(APP):
    a=open(APP,encoding='utf-8').read()
    old_allowed="allowed = ['name', 'phone', 'email', 'type', 'company_name', 'nationality', 'notes']"
    new_allowed="allowed = ['name', 'phone', 'email', 'type', 'company_name', 'nationality', 'notes', 'agent_id']"
    if new_allowed in a:
        print("ℹ️ app.py: تعديل agent_id متطبّق قبل كده.")
    elif old_allowed in a:
        shutil.copy(APP, APP + '.bak.' + time.strftime('%Y%m%d-%H%M%S'))
        a=a.replace(old_allowed,new_allowed,1)
        open(APP,'w',encoding='utf-8').write(a)
        print("✅ app.py: اتضاف agent_id للإسناد الجماعي (نسخة احتياطية .bak محفوظة).")
    else:
        print("⚠️ app.py: ملقيتش سطر allowed المتوقع — سيبته زي ما هو. الإسناد الجماعي مش هيشتغل لحد ما تضيف agent_id يدوي.")
else:
    print("⚠️ مش لاقي app.py.")

print("\nتم. اعمل ريستارت:  systemctl restart alsaeb-crm")
