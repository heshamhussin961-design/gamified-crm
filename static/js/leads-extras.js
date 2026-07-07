(function () {
  'use strict';
  function copyEmps() {
    var src = document.getElementById('leads-filter-employee');
    var dst = document.getElementById('leads-bulk-emp');
    if (src && dst && dst.options.length <= 1 && src.options.length > 1) {
      dst.innerHTML = src.innerHTML;
      if (dst.options[0]) dst.options[0].text = '— اختر موظف —';
    }
  }
  function addHotStatus() {
    var sels = document.querySelectorAll('select');
    for (var s = 0; s < sels.length; s++) {
      var sel = sels[s], hasNew = false, hasHot = false;
      for (var i = 0; i < sel.options.length; i++) {
        var v = sel.options[i].value;
        if (v === 'new') hasNew = true;
        if (v === 'hot') hasHot = true;
      }
      if (hasNew && !hasHot) { try { sel.add(new Option('ساخن 🔥', 'hot')); } catch (e) {} }
    }
  }
  function tick() { try { copyEmps(); } catch (e) {} try { addHotStatus(); } catch (e) {} }
  var n = 0; var iv = setInterval(function () { tick(); if (++n > 120) clearInterval(iv); }, 800);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tick); else tick();
})();
