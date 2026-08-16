/* ══════════════════════════════════════════════════════════════
 *  emoji-icons.js — استبدال الإيموجي بأيقونات Tabler وقت التشغيل
 * ══════════════════════════════════════════════════════════════
 *
 *  ليه وقت التشغيل مش تعديل المصدر؟
 *  فيه ~١٠٨٠ إيموجي في ١٦٥ نوع، منتشرين في الأزرار والعناوين
 *  والكروت **والرسائل** (toast بترندر textContent مش HTML). تعديل
 *  كل مكان = ١٠٨٠ نقطة كسر محتملة، والرسائل مايصحّش نحط فيها HTML
 *  (هتظهر كنص). الحل: طبقة واحدة بتمشي على **نصوص** الصفحة بعد ما
 *  تترندر وتبدّل حرف الإيموجي بعنصر أيقونة.
 *
 *  ⚠️ **آمن من XSS**: مابنستخدمش innerHTML على نص الصفحة. بنقسّم
 *  النص ونركّب نودات (createTextNode للنص، createElement('i')
 *  للأيقونة) — فأي `<` في النص يفضل نص، مايتفسّرش كوسم.
 *
 *  ⚠️ إشعارات الموبايل بتتبعت من السيرفر كنص — الطبقة دي واجهة بس،
 *  فالإيموجي بيوصل الموبايل زي ما هو (وده صح، مفيش HTML هناك).
 *
 *  الإيموجي اللي ملهوش أيقونة مناسبة بيفضل زي ما هو (fallback).
 * ══════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  // إيموجي → اسم أيقونة Tabler (من غير بادئة ti-)
  var MAP = {
    '✅': 'circle-check', '⚠': 'alert-triangle', '🗑': 'trash', '✏': 'pencil',
    '⏳': 'hourglass', '➕': 'plus', '🔍': 'search', '📅': 'calendar',
    '🏆': 'trophy', '📍': 'map-pin', '📊': 'chart-bar', '🔥': 'flame',
    '📋': 'clipboard', '👤': 'user', '🏠': 'home', '📞': 'phone',
    '🤖': 'robot', '📄': 'file', '📤': 'upload', '💰': 'coin',
    '💬': 'message', '🎯': 'target', '⚡': 'bolt', '💼': 'briefcase',
    '🏢': 'building', '❌': 'circle-x', '🔒': 'lock', '📌': 'pin',
    '📥': 'download', '👥': 'users', '📝': 'note', '👁': 'eye',
    '🏗': 'crane', '📎': 'paperclip', '⬇': 'arrow-down', '💾': 'device-floppy',
    '🗂': 'folders', '📢': 'speakerphone', '🤝': 'handshake', '📦': 'package',
    '🟢': 'circle-filled', '🔑': 'key', '🔗': 'link', '🧠': 'brain',
    '🔻': 'triangle-inverted', '📁': 'folder', '🛂': 'user-check', '📡': 'broadcast',
    '🎉': 'confetti', '🔓': 'lock-open', '🔄': 'refresh', '↩': 'arrow-back-up',
    '🪪': 'id', '🌤': 'cloud', '❄': 'snowflake', '📈': 'trending-up',
    '🥇': 'medal', '🥈': 'medal-2', '🥉': 'medal-2', '📘': 'book',
    '🌐': 'world', '🛏': 'bed', '🌍': 'world', '📧': 'mail',
    '👔': 'hanger', '⏰': 'alarm', '📨': 'mail-forward', '🛡': 'shield',
    '©': 'copyright', '🧾': 'receipt', '📱': 'device-mobile', '🕴': 'user',
    '🚀': 'rocket', '↪': 'arrow-forward-up', '🚨': 'alert-hexagon', '↗': 'arrow-up-right',
    '🔴': 'circle-filled', '🎮': 'device-gamepad-2', '👨': 'user', '👩': 'user',
    '📜': 'file-text', '🏘': 'buildings', '🏛': 'building-bank', '✉': 'mail',
    '🔖': 'bookmark', '💵': 'cash', '📷': 'camera', '🆕': 'sparkles',
    '⬜': 'square', '👀': 'eye', '🗄': 'archive', '🏷': 'tag',
    '📖': 'book-2', '✖': 'x', '🎖': 'award', '⬆': 'arrow-up',
    '🧹': 'eraser', '🎵': 'music', '👻': 'ghost', '🕐': 'clock',
    '⚫': 'circle-filled', '⭐': 'star', '🏡': 'home', 'ℹ': 'info-circle',
    '🛰': 'satellite', '🔵': 'circle-filled', '🔌': 'plug', '▶': 'player-play',
    '📣': 'speakerphone', '🔧': 'tool', '⚙': 'settings', '♻': 'recycle',
    '🔺': 'triangle', '📸': 'camera', '✍': 'signature', '🏁': 'flag',
    '😊': 'mood-smile', '😐': 'mood-neutral', '😞': 'mood-sad', '↘': 'arrow-down-right',
    '⏏': 'player-eject', '🚩': 'flag-2', '📵': 'device-mobile-off', '🗓': 'calendar',
    '🏙': 'building-skyscraper', '🛋': 'sofa', '🏬': 'building-store', '🏭': 'building-factory',
    '🛁': 'bath', '📐': 'ruler', '🎬': 'movie', '🗺': 'map',
    '🏪': 'building-store', '✨': 'sparkles', '📏': 'ruler-2', '🔇': 'volume-off',
    '🏓': 'ball-tennis', '🐦': 'feather', '👋': 'hand-stop', '🟦': 'square-filled',
    '🟩': 'square-filled', '🟥': 'square-filled', '🎂': 'cake', '💍': 'ring',
    '🆔': 'id', '🪙': 'coin', '🖥': 'device-desktop', '💡': 'bulb',
    '🚗': 'car', '☕': 'coffee', '🔔': 'bell', '🚧': 'barrier-block',
    '🧪': 'flask', '📚': 'books', '🏅': 'medal', '❓': 'help-circle',
    '◀': 'caret-left', '📲': 'device-mobile', '🏦': 'building-bank', '🛠': 'tools',
    '💸': 'cash-banknote', '💻': 'device-laptop', '🎥': 'video',
    // صفحات اللعبة/الخريطة/الهبوط (دبي-ثيم: طعام، طبيعة، معالم)
    '👑': 'crown', '🎁': 'gift', '🌙': 'moon', '☀': 'sun', '🌳': 'tree',
    '🫖': 'cup', '💎': 'diamond', '🛣': 'road', '🍽': 'tools-kitchen-2', '🥙': 'bread',
    '🍛': 'bowl', '🥐': 'bread', '🌆': 'building-skyscraper', '🎨': 'palette', '🌅': 'sunrise',
    '🕌': 'building-mosque', '🐟': 'fish', '🌿': 'plant-2', '🥗': 'salad', '🛥': 'sailboat',
    '🍕': 'pizza', '🏖': 'beach', '🍰': 'cake', '🌴': 'beach', '🍜': 'bowl',
    '🥂': 'glass-full', '🍾': 'bottle', '🧑': 'user', '🙌': 'mood-happy', '💃': 'music',
    '👏': 'thumb-up', '👉': 'arrow-right', '🧘': 'yoga', '🏀': 'ball-basketball', '🌇': 'sunset',
    '🔁': 'repeat', '💪': 'barbell', '📩': 'mail', '☎': 'phone', '🎙': 'microphone',
    '🌱': 'seeding', '💫': 'sparkles', '🌲': 'tree', '💳': 'credit-card', '🅿': 'parking'
  };

  // لون للأشكال الملوّنة عشان المعنى مايضيعش (نقطة أونلاين خضرا مثلاً)
  var COLOR = {
    '🟢': '#22c55e', '🔴': '#ef4444', '🔵': '#3b82f6', '⚫': '#64748b',
    '🟩': '#22c55e', '🟥': '#ef4444', '🟦': '#3b82f6'
  };

  var keys = Object.keys(MAP).sort(function (a, b) { return b.length - a.length; });
  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  // الإيموجي + محدّد الشكل الاختياري (️)
  var RE = new RegExp('(' + keys.map(esc).join('|') + ')\\uFE0F?', 'g');

  var SKIP = { INPUT: 1, TEXTAREA: 1, SCRIPT: 1, STYLE: 1, SELECT: 1, OPTION: 1, CODE: 1, PRE: 1 };

  function makeIcon(emoji, name) {
    var i = document.createElement('i');
    i.className = 'ti ti-' + name + ' ei';
    i.setAttribute('aria-hidden', 'true');
    if (COLOR[emoji]) i.style.color = COLOR[emoji];
    return i;
  }

  function processText(node) {
    var t = node.nodeValue;
    if (!t) return;
    RE.lastIndex = 0;
    if (!RE.test(t)) return;
    RE.lastIndex = 0;
    var frag = document.createDocumentFragment();
    var last = 0, m;
    while ((m = RE.exec(t))) {
      if (m.index > last) frag.appendChild(document.createTextNode(t.slice(last, m.index)));
      var emoji = m[1];
      var name = MAP[emoji];
      if (name) frag.appendChild(makeIcon(emoji, name));
      else frag.appendChild(document.createTextNode(m[0]));
      last = m.index + m[0].length;
    }
    if (last < t.length) frag.appendChild(document.createTextNode(t.slice(last)));
    if (node.parentNode) node.parentNode.replaceChild(frag, node);
  }

  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { processText(root); return; }
    if (root.nodeType !== 1) return;
    // ⚠️ نتخطّى عناصر الترجمة (`data-i18n`): `i18n.js` بيعيد كتابة نصّها
    // عند أي تغيير. لو حوّلنا الإيموجي جوّاها، هو يرجّعه، فنحوّله تاني —
    // حلقة لا نهائية بين المراقبين. نسيبها له (إيموجي في عناوين قليلة).
    if (SKIP[root.tagName] || root.isContentEditable || root.hasAttribute('data-i18n')) return;
    // النصوص الأول (استبدالها بيغيّر childNodes)
    var texts = [], k = root.childNodes;
    for (var i = 0; i < k.length; i++) if (k[i].nodeType === 3) texts.push(k[i]);
    for (var j = 0; j < texts.length; j++) processText(texts[j]);
    var kids = root.children;
    for (var c = 0; c < kids.length; c++) walk(kids[c]);
  }

  // المحتوى الديناميكي (toast، كروت بتترندر) — نلحقه بالمراقب.
  //
  // ⚠️ **الأمان ضد التجمّد**: التطبيق فيه مراقبات DOM تانية على كل
  // الصفحة (i18n, polish, dashboard) وبعضها بيعدّل النص وقت التغيير.
  // من غير الحمايات دي، تعديلنا بيشغّلهم وتعديلهم بيشغّلنا → حلقة
  // لا نهائية بتجمّد الصفحة (اتصادت في «العقارات»). الحمايات:
  //   ١. فصل مراقبنا وقت الكتابة (مانشغّلش نفسنا).
  //   ٢. تهدئة ١٥٠ مللي (نسيب موجات المراقبين التانيين تهدأ).
  //   ٣. قاطع دائرة: لو المعالجة اتكررت بجنون في نافذة قصيرة =
  //      حلقة، نطفي المراقب خالص. الصفحة تفضل شغّالة — أهون
  //      بمليون مرة من التجمّد.
  var queue = [], timer = null, disabled = false, hits = 0, winStart = Date.now();
  var obs = new MutationObserver(function (muts) {
    if (disabled) return;
    for (var i = 0; i < muts.length; i++) {
      var a = muts[i].addedNodes;
      for (var j = 0; j < a.length; j++) queue.push(a[j]);
    }
    if (!timer) timer = setTimeout(flush, 150);
  });
  function flush() {
    timer = null;
    var now = Date.now();
    if (now - winStart > 4000) { winStart = now; hits = 0; }
    if (++hits > 40) { disabled = true; obs.disconnect(); return; }  // قاطع الدائرة
    var q = queue; queue = [];
    obs.disconnect();
    try { for (var i = 0; i < q.length; i++) walk(q[i]); } catch (e) { /* ما نكسرش الصفحة */ }
    if (!disabled) obs.observe(document.body, { childList: true, subtree: true });
  }

  function injectStyle() {
    if (document.getElementById('ei-style')) return;
    var st = document.createElement('style');
    st.id = 'ei-style';
    // محاذاة الأيقونة مع النص المجاور
    st.textContent = '.ei{font-style:normal;display:inline-block;line-height:1;vertical-align:-0.125em}';
    (document.head || document.documentElement).appendChild(st);
  }

  function init() {
    injectStyle();
    try { walk(document.body); } catch (e) { /* الطبقة ما تكسرش الصفحة */ }
    obs.observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
