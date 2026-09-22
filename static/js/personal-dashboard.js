(function () {
  'use strict';
  (function muteDenied() {
    function wrap() {
      if (window.toast && !window.toast._pdMute) {
        var o = window.toast;
        window.toast = function (m, t) { try { if (typeof m === 'string' && m.indexOf('مصرّح') !== -1) return; } catch (e) {} return o.apply(this, arguments); };
        window.toast._pdMute = true; return true;
      }
      return false;
    }
    if (!wrap()) { var iv = setInterval(function () { if (wrap()) clearInterval(iv); }, 20); setTimeout(function () { clearInterval(iv); }, 9000); }
  })();
  function callApi(p) { return window.api ? window.api(p) : Promise.reject(); }
  var SL = { new: 'جديد', contacted: 'تم التواصل', interested: 'مهتم', negotiating: 'تفاوض', viewing: 'معاينة', qualified: 'مؤهّل', won: 'مكسوب', closed: 'مغلق', lost: 'خسارة', not_interested: 'غير مهتم', no_answer: 'لا رد', follow_up: 'متابعة' };
  var SC = { new: '#3b82f6', contacted: '#06b6d4', interested: '#22c55e', negotiating: '#eab308', viewing: '#8b5cf6', qualified: '#10b981', won: '#16a34a', closed: '#16a34a', lost: '#ef4444', not_interested: '#94a3b8', no_answer: '#f97316', follow_up: '#a855f7' };
  var charts = {}, running = false, built = false;
  function role(emp) { return (emp && emp.role) || 'admin'; }
  function card(title, inner) { return '<div class="card-v2 pd-card" style="padding:16px 18px"><div style="font-size:14px;font-weight:800;margin-bottom:12px;color:var(--color-text,#0f172a)">' + esc(title) + '</div>' + inner + '</div>'; }
  function mkChart(id, cfg) { var cv = document.getElementById(id); if (!cv || !window.Chart) return; if (charts[id]) { try { charts[id].destroy(); } catch (e) {} } try { charts[id] = new window.Chart(cv.getContext('2d'), cfg); } catch (e) {} }
  function drawActivity(s) { var st = (s && s.stats) || {}; mkChart('pd-activity', { type: 'doughnut', data: { labels: ['رسائل', 'مكالمات', 'صفقات', 'اجتماعات'].map(function (x) { return window.__t ? window.__t(x) : x; }), datasets: [{ data: [st.messages_sent || 0, st.calls_made || 0, st.deals_closed || 0, st.meetings_booked || 0], backgroundColor: ['#25D366', '#2563eb', '#16a34a', '#8b5cf6'], borderWidth: 0 }] }, options: { responsive: true, maintainAspectRatio: false, cutout: '60%', plugins: { legend: { position: 'bottom' } }, animation: { duration: 600 } } }); }
  function drawDaily(s) { var bd = (s && s.stats && s.stats.daily_breakdown) || {}; var days = Object.keys(bd).sort(); var labels = days.map(function (d) { return d.slice(5); }); var data = days.map(function (d) { return bd[d].actions || 0; }); mkChart('pd-daily', { type: 'line', data: { labels: labels.length ? labels : ['—'], datasets: [{ label: (window.__t ? window.__t('أنشطة') : 'أنشطة'), data: data.length ? data : [0], borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,.12)', fill: true, tension: 0.35, pointRadius: 3 }] }, options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }, animation: { duration: 600 } } }); }
  function drawFunnel(leads) { var el = document.getElementById('pd-funnel'); if (!el) return; var counts = {}; (leads || []).forEach(function (l) { var s = l.status || 'new'; counts[s] = (counts[s] || 0) + 1; }); var entries = Object.keys(counts).map(function (s) { return [s, counts[s]]; }).sort(function (a, b) { return b[1] - a[1]; }); if (!entries.length) { el.innerHTML = '<div style="color:var(--color-text-muted,#94a3b8);font-size:13px;padding:10px">لا توجد ليدز متعيّنة ليك بعد</div>'; return; } var max = Math.max.apply(null, entries.map(function (e) { return e[1]; })) || 1; el.innerHTML = entries.map(function (e) { var pct = Math.round(e[1] / max * 100); var c = SC[e[0]] || '#3b82f6'; return '<div style="margin-bottom:9px"><div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:3px"><span>' + (SL[e[0]] || e[0]) + '</span><span style="font-weight:800">' + e[1] + '</span></div><div style="height:8px;border-radius:999px;background:var(--color-divider,#e5e7eb);overflow:hidden"><div style="width:' + pct + '%;height:100%;background:' + c + ';border-radius:999px"></div></div></div>'; }).join(''); }
  function drawQuests(q) { var el = document.getElementById('pd-quests'); if (!el) return; var list = (q && (q.quests || q.data)) || q || []; if (!Array.isArray(list) || !list.length) { el.innerHTML = '<div style="color:var(--color-text-muted,#94a3b8);font-size:13px;padding:10px">لا توجد مهام اليوم</div>'; return; } el.innerHTML = list.slice(0, 6).map(function (t) { var cur = (t.progress != null ? t.progress : (t.current_progress != null ? t.current_progress : 0)); var tgt = t.target || t.goal || t.target_value || t.target_count || 1; var done = t.is_completed || t.completed || cur >= tgt; var pct = Math.min(100, Math.round(cur / (tgt || 1) * 100)); return '<div style="margin-bottom:10px"><div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:3px"><span>' + (done ? '✅ ' : '') + (t.title || t.name || t.description || 'مهمة') + '</span><span style="font-weight:800">' + cur + '/' + tgt + '</span></div><div style="height:7px;border-radius:999px;background:var(--color-divider,#e5e7eb);overflow:hidden"><div style="width:' + pct + '%;height:100%;background:' + (done ? '#16a34a' : '#3b82f6') + ';border-radius:999px"></div></div></div>'; }).join(''); }
  function build(emp, stats, leads, quests) {
    var sec = document.querySelector('section[data-view="dashboard"]'); if (!sec) return;
    var teamIds = ['dash-quick-stats', 'pipeline-cards', 'deals-chart', 'funnel-chart', 'campaigns-chart', 'activity-doughnut', 'team-radar', 'top-hunters', 'dash-recent-feed'];
    Array.prototype.forEach.call(sec.children, function (ch) {
      if (ch.id === 'my-perf' || ch.id === 'pd-personal') return;
      if (ch.querySelector && (ch.querySelector('#my-perf') || ch.querySelector('#pd-personal'))) return;
      var hit = teamIds.some(function (id) { return ch.id === id || (ch.querySelector && ch.querySelector('#' + id)); });
      if (hit) ch.style.display = 'none';
    });
    var host = document.getElementById('pd-personal');
    if (!host) { host = document.createElement('div'); host.id = 'pd-personal'; host.style.cssText = 'display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-top:4px'; var anchor = document.getElementById('my-perf'); if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(host, anchor.nextSibling); else sec.appendChild(host); }
    host.innerHTML = card('📊 نشاطي — آخر 7 أيام', '<div style="height:200px"><canvas id="pd-activity"></canvas></div>') + card('📈 تقدّمي اليومي', '<div style="height:200px"><canvas id="pd-daily"></canvas></div>') + card('🎯 قمع التحويل لليدزي', '<div id="pd-funnel"></div>') + card('✅ مهامي اليوم', '<div id="pd-quests"></div>');
    drawActivity(stats); drawDaily(stats); drawFunnel(leads); drawQuests(quests);
  }
  function run() {
    if (running || built) return; running = true;
    callApi('/api/me').then(function (res) {
      var emp = (res && res.employee) || (res && res.data && res.data.employee) || res || {}; if (emp.employee) emp = emp.employee;
      var r = role(emp);
      // ⚠️ `owner` كان ناقص هنا — فالمالك كان بياخد داشبورد المندوب
      // (أرقامه هو بس) والأرقام الإدارية بتاعة الفريق بتستخبّى.
      if (r === 'admin' || r === 'manager' || r === 'owner') { built = true; running = false; return; }
      if (window.toast && !window.toast._pd) { var o = window.toast; window.toast = function (m, t) { if (typeof m === 'string' && m.indexOf('مصرّح') !== -1) return; return o.apply(this, arguments); }; window.toast._pd = true; }
      Promise.all([callApi('/api/me/stats?days=7').catch(function () { return {}; }), callApi('/api/leads?per_page=200').catch(function () { return {}; }), callApi('/api/quests').catch(function () { return {}; })]).then(function (rr) { var stats = rr[0] || {}; var leads = (rr[1] && (rr[1].leads || rr[1].data)) || []; var quests = rr[2] || {}; build(emp, stats, leads, quests); built = true; running = false; }).catch(function () { running = false; });
    }).catch(function () { running = false; });
  }
  function tick() { var sec = document.querySelector('section[data-view="dashboard"]'); if (!sec || sec.classList.contains('hidden')) return; run(); }
  function init() { tick(); var n = 0; var iv = setInterval(function () { tick(); if (built || ++n > 25) clearInterval(iv); }, 1000); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
