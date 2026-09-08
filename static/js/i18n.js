/* AlSaeb CRM — runtime AR<->EN i18n engine */
(function () {
  window.getLang = function(){ return localStorage.getItem('alsaeb_lang')==='en' ? 'en' : 'ar'; };
  var DICT = window.I18N_AR_EN || {};
  var RULES = [
    [/^\s*أهلاً\s*[،,]?\s*/, 'Welcome, '],
    [/تقدّم المستوى/g, 'Level progress'],
    [/المستوى\s*·?\s*([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)/g, 'Level $1'],
    [/([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)\s*(?:صفقة|صفقات)/g, '$1 deals'],
    [/([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)\s*ليدز?/g, '$1 leads'],
    [/·\s*الآن/g, '\u00b7 now'],
    [/^\s*الآن\s*$/, 'now'],
    /* ⚠️ النص اللي فيه **رقم متغيّر** مستحيل يبقى في قاموس —
       «٥ رسائل» و«٦ رسائل» مدخلين مختلفين. قياس التغطية على كل
       شاشة طلّع إن دي أكبر كتلة باقية بعد التواريخ.
       القواعد بتمسك الشكل وتسيب الرقم. */
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:رسالة|رسائل)/g, '$1 messages'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:مكالمة|مكالمات)/g, '$1 calls'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:اجتماع|اجتماعات)/g, '$1 meetings'],
    /* ── رسايل السيرفر اللي جوّاها قيمة متغيّرة (f-string في app.py).
       القاموس بيطابق العقدة كاملة، والقيمة بتغيّر النص كل مرة —
       فالقاعدة بتمسك الجزء الثابت وتسيب القيمة زي ما هي. ── */
    [/💰 عمولة متفق عليها:/, '💰 Agreed commission:'],
    [/^\s*مش عارف الاقتراح ده:/, 'Unknown suggestion:'],
    [/^\s*الفعل مانفّذش:/, 'The action did not run:'],
    [/^\s*خطأ في الشراء:/, 'Purchase error:'],
    [/^\s*خطأ في قراءة الملف:/, 'Could not read the file:'],
    [/^\s*تعذّر بدء الحجز \(يمكن فيه حجز نشط بالفعل\):/,
     'Could not start the hold (there may already be an active one):'],
    [/^\s*تعذّر الإنهاء:/, 'Could not end it:'],
    [/^\s*تعذّر التصدير:/, 'Export failed:'],
    [/^\s*تعذّر قراءة الحساب:/, 'Could not read the account:'],
    [/^\s*تعذّر التحديث:/, 'Update failed:'],
    [/بوابة الواتساب مش مستجيبة \((.+?)\) — مفيش QR هيطلع\./,
     'The WhatsApp gateway is not responding ($1) — no QR will appear.'],
    [/^\s*خطأ في تسجيل الحضور:/, 'Check-in error:'],
    [/^\s*خطأ في تسجيل الانصراف:/, 'Check-out error:'],
    [/^\s*خطأ في الخروج التلقائي:/, 'Auto check-out error:'],
    [/^\s*خطأ في الحذف:/, 'Delete error:'],
    [/^\s*خطأ في التحويل:/, 'Transfer error:'],
    [/^\s*خطأ:/, 'Error:'],
    [/^\s*حدث خطأ أثناء الاستيراد:/, 'Import error:'],
    [/^\s*تعذّر فتح الملف:/, 'Could not open the file:'],
    [/^\s*تعذّر حفظ الاختيار:/, 'Could not save your choice:'],
    [/^\s*تعذّر قراءة السجل:/, 'Could not read the log:'],
    [/^\s*فشل تغيير الباسورد:/, 'Password change failed:'],
    [/^\s*فشل تغيير كلمة السر:/, 'Password change failed:'],
    [/^\s*فشل تغيير الإيميل:/, 'Email change failed:'],
    [/^\s*فشل إنشاء حساب الدخول:/, 'Could not create the login account:'],
    [/^\s*اتعمل حساب الدخول بس فشل حفظ بيانات الموظف:/,
     'The login account was created but saving the employee failed:'],
    [/^\s*فشل إرسال المنشور:/, 'Could not send the post:'],
    [/^\s*فشل جلب بيانات الفريق:/, 'Could not load the team data:'],
    [/^\s*فشل التقرير:/, 'Report failed:'],
    [/^\s*فشل التحميل:/, 'Download failed:'],
    [/^\s*فشل الإرسال:/, 'Sending failed:'],
    [/^\s*فشل القفل:/, 'Lock failed:'],
    [/^\s*فشل الفتح:/, 'Unlock failed:'],
    [/^\s*فشل:/, 'Failed:'],
    [/^\s*سحب أرقام ميتا فشل:/, 'Pulling Meta numbers failed:'],
    [/^\s*حالة غير صحيحة\. المسموح:/, 'Invalid status. Allowed:'],
    [/^\s*مقياس غير معروف:/, 'Unknown metric:'],
    [/الحقل\s+(.+?)\s+مطلوب/, 'The field $1 is required'],
    [/قيمة\s*«(.+?)»\s*لازم تكون رقم/, 'The value “$1” must be a number'],
    [/فشل حفظ\s*«(.+?)»:/, 'Could not save “$1”:'],
    [/صلاحيتك ماتسمحش تنشئ حساب بدور\s*«(.+?)»/,
     'Your permissions do not allow creating an account with the role “$1”'],
    [/صلاحيتك ماتسمحش تمنح دور\s*«(.+?)»/,
     'Your permissions do not allow granting the role “$1”'],
    [/الحقول دي بتتظبط من الإدارة مش منك:/, 'These fields are set by management, not by you:'],
    /* ⚠️ لازم تقبل الشكل بعد ما القواعد العامة تشتغل عليه —
       «40 ليد مفتوح» بتبقى «40 leads open» قبل ما توصل هنا. */
    [/كل المندوبين واصلين السقف \(([0-9٠-٩,]+) (?:ليد|leads) (?:مفتوح|open)\)\.?/,
     'All agents have reached the cap ($1 open leads).'],
    [/معاك\s*([0-9٠-٩,]+)\s*(?:ليد|leads)\s*(?:مفتوح|open)\s*والسقف\s*([0-9٠-٩,]+)/,
     'You have $1 open leads and the cap is $2'],
    [/معاك\s*([0-9٠-٩,]+)\s*(?:ليد|leads)\s*(?:مفتوح|open)\s*—\s*تقدر تاخد\s*([0-9٠-٩,]+)\s*بس/,
     'You have $1 open leads — you can take only $2 more'],
    [/بيانات التدريب غير كافية:\s*([0-9٠-٩,]+)\s*(?:ليد|leads) متفاعل و([0-9٠-٩,]+)\s*غير متفاعل/,
     'Not enough training data: $1 engaged leads and $2 not engaged'],
    [/مفيش أرقام صالحة \(skipped=/, 'No valid numbers (skipped='],
    [/🚫 إنت مش في المكتب! المسافة\s*([0-9٠-٩,]+)\s*متر والمسموح\s*([0-9٠-٩,]+)\s*متر — تعالى المكتب وسجّل من هناك/,
     '🚫 You are not at the office! Distance $1 m, allowed $2 m — come to the office and check in from there'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*موظف(?:ين)?/g, '$1 employees'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:عقارات|عقار)/g, '$1 properties'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:مشاريع|مشروع)/g, '$1 projects'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:ساعات|ساعة)/g, '$1 hours'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*بموقع دقيق/g, '$1 geolocated'],
    /* الوقت النسبي — `_ofAgo` بيولّده */
    [/اتضاف\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'added $1d ago'],
    [/رجع للأرشيف\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'released $1d ago'],
    [/استلمته\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'claimed $1d ago'],
    [/من\s*([0-9٠-٩]+)\s*يوم/g, '$1d ago'],
    [/من\s*([0-9٠-٩]+)\s*ساعة/g, '$1h ago'],
    [/من\s*([0-9٠-٩]+)\s*دقيقة/g, '$1m ago'],
    /* الترقيم */
    [/صفحة\s*([0-9٠-٩]+)\s*من\s*([0-9٠-٩,]+)/g, 'Page $1 of $2'],
    [/عرض\s*([0-9٠-٩,]+)\s*[–-]\s*([0-9٠-٩,]+)\s*من\s*([0-9٠-٩,]+)/g,
     'Showing $1–$2 of $3'],
    [/متأخر\s*\(([0-9٠-٩]+%)\)/g, 'Overdue ($1)'],
    [/صفحة\s*([0-9٠-٩]+)\s*\/\s*([0-9٠-٩,]+)/g, 'Page $1 / $2'],
    [/بدون فريق/g, 'No team'],
    /* المسمّيات والحالات جوّه نص مركّب — القاموس بيطابق العقدة
       كاملة، فـ«موظف مبيعات · Level 1» مابيوصلهاش. القواعد بتشتغل
       على جزء من النص. */
    [/مندوب مبيعات نشط/g, 'Active sales agents'],
    [/موظف مبيعات/g, 'Sales agent'],
    [/مدير مبيعات/g, 'Sales manager'],
    [/غير موزّعة/g, 'Unassigned'],
    [/توزيع تلقائي بالتساوي/g, 'Auto-distribute evenly'],
    [/إجمالي الليدز/g, 'Total leads'],
    [/بياناتي الشخصية/g, 'My personal data'],
    [/اتضاف\s+([0-9٠-٩\/\-]+)/g, 'added $1'],
    [/\(متأخرة\)/g, '(overdue)'],
    [/غيّر حالة ليد/g, 'changed a lead status'],
    [/^\s*مسحوب\s*$/, 'Claimed'],
    [/^\s*أرشيف\s*$/, 'Archive'],
    [/^\s*كلاينت\s*$/, 'Client'],
    [/عقار\s*·\s*listings/g, 'Property · listings'],
    [/عام\s*·\s*other/g, 'General · other'],
    /* ── قواعد إضافية: سدّ ثغرات الترجمة (نصوص فيها أسماء/أرقام
       متغيّرة، فمستحيل تبقى في القاموس). القالب بيتترجم، الاسم يفضل. ── */
    [/آخر\s*([0-9٠-٩]+)\s*(?:أيام|يوم)/g, 'Last $1 days'],
    [/آخر\s*([0-9٠-٩]+)\s*(?:hours|ساعة|ساعات)/g, 'Last $1 hours'],
    [/النهاردة\s*\(آخر\s*([0-9٠-٩]+)\s*hours\)/g, 'Today (last $1 hours)'],
    [/([0-9٠-٩]+)\s*leads\s*مفتوح/g, '$1 leads open'],
    [/([0-9٠-٩]+)\s*leads\s*موزّعة/g, '$1 leads assigned'],
    [/([0-9٠-٩]+)\s*فعل/g, '$1 actions'],
    [/([0-9٠-٩]+)\s*حمام/g, '$1 bath'],
    [/([0-9٠-٩.]+)\s*د(?=\s|$|،|·)/g, '$1 min'],
    [/·\s*إيجار/g, '· Rent'],
    [/·\s*بيع/g, '· Sale'],
    /* رسائل النشاط (feed) — القالب ثابت والاسم متغيّر */
    [/(.+?)\s*كتب ملاحظة على\s*(.+)/g, '$1 wrote a note on $2'],
    [/(.+?)\s*حرّك حالة\s*(.+)/g, '$1 moved the status of $2'],
    [/(.+?)\s*اتغيّرت حالته على إيد\s*(.+)/g, "$1's status changed by $2"],
    [/(.+?)\s*رفع السماعة ودق لـ\s*(.+?)\.?\s*ده اللي بنستناه\.?/g, '$1 picked up and called $2. Exactly what we want.'],
    [/(.+?)\s*سجّل حضور/g, '$1 checked in'],
    [/(.+?)\s*سجّل انصراف/g, '$1 checked out'],
    [/رسالة من\s*(.+?)\s*لـ\s*(.+?)\s*—\s*ماشي كده/g, 'Message from $1 to $2 — good'],
    [/📞\s*مكالمة من\s*(.+?)\s*لـ\s*(.+?)\s*—\s*تسجّلت عندي/g, '📞 Call from $1 to $2 — logged'],
    [/(.+?):\s*عمل مكالمة/g, '$1: made a call'],
    [/([0-9٠-٩]+)\s*مندوب/g, '$1 agents'],
    [/تغيير حالة:/g, 'Status changes:'],
    [/ملاحظات:/g, 'Notes:'],
    [/حضور:/g, 'Attendance:'],
    [/انصراف:/g, 'Check-outs:'],
    [/([0-9٠-٩]+)\s*يوم/g, '$1 days'],
    /* لوحة الشرف / رأي «صائب» — أجزاء ثابتة فيها أرقام/أسماء متغيّرة */
    [/([0-9٠-٩]+)\s*حركة محسوبة/g, '$1 actions counted'],
    [/\/\s*يوم/g, '/day'],
    [/آخر حركة/g, 'last action'],
    [/شغّال:\s*([0-9٠-٩]+)\s*حركة في أسبوعين\s*\(([0-9٠-٩.]+)\/day\)،?\s*فوق الحد\.?/g,
     'Active: $1 actions in two weeks ($2/day), over the limit.'],
    [/الحد\s*([0-9٠-٩]+)\s*حركة\/day/g, 'limit $1 actions/day'],
    [/الحد\s*([0-9٠-٩]+)\/day\s*·\s*محسوب من وسيط\s*([0-9٠-٩.]+)\s*لـ/g,
     'Limit $1/day · from a $2 median for'],
    [/التقييم من\s*([0-9٠-٩]+)\s*leads\s*فأكتر/g, 'Rating from $1+ leads'],
    [/([0-9٠-٩]+)\s*agents\s*على\s*([0-9٠-٩]+)\s*days/g, '$1 agents over $2 days'],
    [/معاه\s*([0-9٠-٩]+)\s*leads\s*وصفر حركة محسوبة في أسبوعين\.\s*ده أوضح حالة تستاهل وقفة معاه\.?/g,
     'Has $1 leads and zero counted actions in two weeks. The clearest case worth pausing on.'],
    [/معاهم شغل ومش بيلمسوه:/g, "have work but aren't touching it:"],
    [/أنشط واحد:/g, 'Most active:'],
    [/معاهم ليدز وصفر حركة الأسبوع ده\.\s*أجيبلك أسماءهم؟/g,
     'They have leads and zero activity this week. Want me to fetch their names?'],
    [/ملهمش صاحب\.\s*أوزّع دفعة\s*([0-9٠-٩]+)\s*لكل مندوب؟\s*السقف هيحميك من الإغراق\.?/g,
     'No owner. Distribute a batch of $1 per agent? The cap protects you from overload.'],
    [/مفيش حاجة بتولّع،?\s*بس عندي كلمتين تستاهلوا:/g,
     'Nothing is on fire, but I have a couple of things worth noting:'],
    [/✅ الشركة رابحة خلال الفترة المحددة — صافي الربح:/g,
     '✅ Company is profitable in the selected period — net profit:'],
    [/سحب الليدز الساكتة/g, 'Pull dormant leads'],
    [/(.+?)\s*بعت واتساب لـ\s*(.+)/g, '$1 sent a WhatsApp to $2'],
    /* ══ دفعة أغسطس ٣٠ — نصوص جوّاها رقم/اسم متغيّر ══
       مصدرها `node tools/i18n_audit.js` (فحص بمتصفح حقيقي).
       مستحيل تبقى مداخل قاموس لأن الرقم بيتغيّر، فالقاعدة
       بتمسك القالب وتسيب الرقم زي ما هو. */

    /* اكتمال بيانات الموظفين */
    [/🗂️\s*ناقص\s*([0-9٠-٩?]+)/g, '🗂️ $1 missing'],
    [/^\s*([0-9٠-٩]+)\s*مكمّل\s*$/, '$1 complete'],
    [/^\s*([0-9٠-٩]+)\s*ناقص\s*$/, '$1 missing'],
    [/^\s*من\s*([0-9٠-٩]+)\s*$/, 'of $1'],
    [/اللي لسه:/g, 'Still pending:'],
    [/ناقص\s*([0-9٠-٩]+)\s*من\s*([0-9٠-٩]+):/g, 'missing $1 of $2:'],
    [/تاريخ الميلاد/g, 'Date of birth'],
    [/الجنسية/g, 'Nationality'],
    [/·\s*العنوان\s*·/g, '· Address ·'],
    [/إيميلك الشخصي/g, 'Your personal email'],
    [/اسم شخص للطوارئ/g, 'Emergency contact name'],
    [/رقم الطوارئ/g, 'Emergency contact number'],

    /* المستندات — القالب ثابت والعدد/التاريخ متغيّر */
    [/⚠️\s*مستندات قربت تنتهي\s*\(([0-9٠-٩]+)\)\s*—\s*منها\s*([0-9٠-٩]+)\s*منتهي بالفعل/g,
     '⚠️ Documents expiring soon ($1) — $2 already expired'],
    [/منتهي\s+(?=[0-9٠-٩])/g, 'Expired '],
    [/📅\s*تعيين\s*/g, '📅 Hired '],
    [/📋\s*عام\s*·/g, '📋 General ·'],
    [/👤\s*موظف\s*·/g, '👤 Employee ·'],
    [/رجع للأرشيف\s+(?=[0-9٠-٩])/g, 'Released '],

    /* الأهداف والعدّادات */
    [/🎯\s*([0-9٠-٩][0-9٠-٩.,]*)\s*حركة/g, '🎯 $1 actions'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*حركة/g, '$1 actions'],
    /* ⚠️ لازم تقبل «د.إ» كمان. القاعدة اللي بتحوّلها لـAED واقعة
       تحت في الآخر (تجميلية)، يعني وقت ما القواعد دي بتشتغل النص
       لسه فيه «د.إ». */
    [/💰\s*([0-9٠-٩][0-9٠-٩.,]*)\s*(?:AED|د\.إ)\s*عمولة/g, '💰 $1 AED commission'],
    [/💰\s*([0-9٠-٩][0-9٠-٩.,]*)\s*(?:AED|د\.إ)\s*·\s*يومي/g, '💰 $1 AED · daily'],
    [/مكالمة\s*([0-9٠-٩]+(?:\s*\/\s*[0-9٠-٩]+)?)/g, 'Calls $1'],
    [/ميتنج\s*([0-9٠-٩]+(?:\s*\/\s*[0-9٠-٩]+)?)/g, 'Meetings $1'],
    [/صفقة\s*([0-9٠-٩]+\s*\/\s*[0-9٠-٩]+)/g, 'Deals $1'],
    [/عمولة\s*([0-9٠-٩]+\s*\/\s*[0-9٠-٩]+)/g, 'Commission $1'],
    [/^\s*([0-9٠-٩,]+)\s*إجمالي\s*$/, '$1 total'],
    [/([0-9٠-٩]+%)\s*من اللي اتفتح/g, '$1 of those opened'],
    [/👀\s*شاف العرض\s*([0-9٠-٩]+)\s*مرة\s*—\s*لسه مردّش/g,
     '👀 Viewed the offer $1 time(s) — no reply yet'],
    [/عن الشهر السابق/g, 'vs. previous month'],

    /* ملخّص النشاط اليومي */
    /* ⚠️ المحدّد قبل العام — «مكالمات:» بتاكل نصّ «نتايج المكالمات:»
       وتسيب «نتايج الCalls:» لو اتحطّت الأول */
    [/نتايج المكالمات:/g, 'Call outcomes:'],
    [/واتساب:\s*/g, 'WhatsApp: '],
    [/مكالمات:\s*/g, 'Calls: '],
    [/اجتماعات:\s*/g, 'Meetings: '],
    [/ونسبة الرد على مكالماته\s*([0-9٠-٩]+)\s*٪\.?/g, 'Call answer rate: $1%.'],
    [/📞\s*(.+?)\s*كلّم\s*(.+?)\.\s*يا رب تكون مكالمة بمعنى الكلمة\.?/g,
     '📞 $1 called $2. Hopefully a real conversation.'],
    [/(.+?)\s*عدّل بيانات\s*(.+?)\./g, "$1 edited $2's details."],
    [/تعديل ليد:\s*/g, 'Edit lead: '],

    /* محادثات البوت — «مع خالد/يوسف/سارة» */
    [/·\s*مع\s*خالد/g, '· with Khaled'],
    [/·\s*مع\s*يوسف/g, '· with Yusuf'],
    [/·\s*مع\s*سارة/g, '· with Sara'],

    /* التقارير — العنوان ثابت والفترة متغيّرة */
    [/المصروف\s*\(([^)]+)\)/g, 'Spend ($1)'],
    [/أداء الموظفين\s*\(([^)]+)\)/g, 'Employee performance ($1)'],
    [/أداء كل مندوب في\s*(.+?)\s*مقابل متوسط الفريق/g,
     'Each agent in $1 vs. the team average'],
    [/متوسط الفريق/g, 'Team average'],
    [/مالي \+ ليدز \+ أداء الموظفين/g, 'Financial + leads + employee performance'],
    [/—\s*الأونر والأدمن والمدير بس/g, '— owner, admin and manager only'],

    /* نسخ الأجهزة */
    [/آخر ظهور:\s*/g, 'Last seen: '],
    [/·\s*نسخته:\s*/g, '· build: '],
    [/^\s*Last seen:\s*الآن/, 'Last seen: now'],

    /* «النهاردة» لوحدها — القاعدة الأقدم بتتكسر لأن «آخر» بتتحوّل
       لـ Last قبلها، فبتفضل الكلمة دي معلّقة */
    [/النهاردة/g, 'Today'],

    /* الفاصلة العربية → لاتينية في الوضع الإنجليزي (تجميلي) */
    [/،/g, ','],
    [/د\.إ/g, 'AED'],
    /* الأرقام الهندية (٠-٩) → لاتينية في الوضع الإنجليزي. لازم تفضل
       آخر قاعدة — بتشتغل على أي رقم عربي فاضل. دالة مش نص. */
    [/[٠-٩]/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(d); }]
  ];

  var lang = localStorage.getItem('alsaeb_lang') || 'ar';
  var SKIP = { SCRIPT:1, STYLE:1, NOSCRIPT:1, TEXTAREA:1, CODE:1, PRE:1 };
  function norm(s){ return s.replace(/\s+/g,' ').trim(); }
  function tnode(node){
    if (node.nodeType === 3){
      var p = node.parentNode;
      if (!p || SKIP[p.nodeName]) return;
      if (lang === 'en'){
        if (node.__ar != null) return;
        var raw = node.nodeValue;
        var m = raw.match(/^(\s*)([\s\S]*?)(\s*)$/);
        var key = norm(m[2]);
        if (key){ if(DICT[key]){ node.__ar=raw; node.nodeValue=m[1]+DICT[key]+m[3]; } else { var _rep=m[2],_ch=false; for(var _r=0;_r<RULES.length;_r++){ if(RULES[_r][0].test(_rep)){ _rep=_rep.replace(RULES[_r][0],RULES[_r][1]); _ch=true; } } if(_ch){ node.__ar=raw; node.nodeValue=m[1]+_rep+m[3]; } } }
      } else {
        if (node.__ar != null){ node.nodeValue = node.__ar; node.__ar = null; }
      }
      return;
    }
    if (node.nodeType !== 1 || SKIP[node.nodeName]) return;
    ['placeholder','title','aria-label'].forEach(function(a){
      if (!node.hasAttribute || !node.hasAttribute(a)) return;
      var ak = '__ar_'+a;
      if (lang === 'en'){
        if (node.getAttribute(ak) != null) return;
        var key = norm(node.getAttribute(a));
        if (key && DICT[key]){ node.setAttribute(ak, node.getAttribute(a)); node.setAttribute(a, DICT[key]); }
      } else {
        if (node.getAttribute(ak) != null){ node.setAttribute(a, node.getAttribute(ak)); node.removeAttribute(ak); }
      }
    });
    var ch = node.childNodes;
    for (var i=0;i<ch.length;i++) tnode(ch[i]);
  }
  function apply(){
    document.documentElement.setAttribute('dir', lang==='en'?'ltr':'rtl');
    document.documentElement.setAttribute('lang', lang);
    if (document.body) tnode(document.body);
    var b = document.getElementById('lang-toggle-btn');
    if (b) b.textContent = lang==='en'?'AR':'EN';
  }
  /* ⚠️ نصوص الـcanvas (الرسوم البيانية) — المحرّك مابيشوفهاش.
     المحرّك بيمشي على عُقد الـDOM؛ اللي جوّه <canvas> بيكسل مرسوم،
     مفيش عقدة نص أصلاً. لا الفحص بالمتصفح ولا الاستخراج الثابت
     بيمسكوها — اتكشفت بالبص على لقطة شاشة.
     الحل: الكود اللي بيبني الرسم بينده __t وقت الرسم. */
  window.__t = function (ar) {
    if (lang !== 'en') return ar;
    var k = norm(String(ar == null ? '' : ar));
    return DICT[k] || ar;
  };

  var _MON_AR = ['يناير','فبراير','مارس','أبريل','مايو','يونيو',
                 'يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
  var _MON_EN = ['January','February','March','April','May','June',
                 'July','August','September','October','November','December'];
  // بترجّع مصفوفة الشهور بالفهرس 1-12 (الخانة صفر فاضية) — نفس
  // الشكل اللي الكود القديم بيستخدمه
  window.__months = function () {
    return [''].concat(lang === 'en' ? _MON_EN : _MON_AR);
  };

  /* ⚠️ الاختيار بيتبعت للسيرفر كمان — مش للواجهة بس.
     الإشعارات بتتبني على السيرفر وعمرها ما بتعدّي على المتصفح،
     فمن غير السطر ده الموظف الإنجليزي بيفضل يستلم إشعارات عربي.
     الطلب بيفشل في صمت عن قصد: تفضيل لغة مش سبب يوقّع تبديل اللغة. */
  function _saveLangOnServer(l){
    try {
      if (typeof window.api === 'function') {
        window.api('/api/me/language', { method: 'POST', body: { lang: l } })
          .catch(function(){});
        return;
      }
      var tok = window.accessToken;
      if (!tok) return;
      fetch('/api/me/language', {
        method: 'POST', keepalive: true,
        headers: { 'Content-Type': 'application/json',
                   'Authorization': 'Bearer ' + tok },
        body: JSON.stringify({ lang: l })
      }).catch(function(){});
    } catch (_e) { /* مايوقفش تبديل اللغة */ }
  }
  window.toggleLang = function(){ lang = lang==='en'?'ar':'en'; localStorage.setItem('alsaeb_lang', lang); _saveLangOnServer(lang); try{setTimeout(function(){location.reload();},120);}catch(_){apply();} };
  // ⚠️ اسم خاص بيفضل موجود حتى لو حد غطّى `window.toggleLang`.
  // المحرّك القديم بيتحمّل بعدنا و`function toggleLang(){}`
  // بتاعته بتغطّي بتاعتنا — فبيفوّض هنا (شوف static/i18n.js).
  window.__toggleLangFull = window.toggleLang;
  window.__applyLang = apply;
  // ⚠️ `DICT` اتقرا مرة واحدة فوق (سطر ٤). لما القواميس بقت
  // بتتحمّل **بعد** المحرّك (تأجيل — شوف `i18n-dicts-loader.js`)،
  // `window.I18N_AR_EN` بيبقى كائن **جديد** بعد التحميل، والمرجع
  // القديم بيفضل فاضي. من غير إعادة القراءة دي، الترجمة كانت
  // هتفضل شغّالة بالقواعد بس والقاموس كله يروح — من غير أي خطأ.
  window.__i18nRefresh = function () {
    DICT = window.I18N_AR_EN || {};
    apply();
  };
  // ⚠️ التجميع في إطار واحد (rAF) بدل المعالجة المتزامنة لكل تعديل.
  //
  // رندر جدول الليدز بيولّد **عشرات** التعديلات (skeleton، أزرار سريعة
  // على كل صف، ترقيم، أنيميشن الأرقام...). المعالج القديم كان بيمشي على
  // الشجرة **متزامن مع كل تعديل** — يعني عشرات المرور الكامل في الرندر
  // الواحد، وده كان بيعطّل الصفحة وقت إضافة/تعديل ليد. دلوقتي بنجمّع
  // العُقد المضافة ونعالجها **مرة واحدة** بعد ما الرندر يهدأ.
  var _pendingNodes = [];
  var _queued = false;
  function _flush(){
    _queued = false;
    var batch = _pendingNodes; _pendingNodes = [];
    for (var i=0;i<batch.length;i++){
      var n = batch[i];
      // العقدة ممكن تكون اتشالت قبل ما نوصلها — نتخطّاها بأمان
      if (n && (n.nodeType === 3 || n.nodeType === 1)) { try { tnode(n); } catch(_e){} }
    }
  }
  var mo = new MutationObserver(function(muts){
    if (lang !== 'en') return;
    for (var i=0;i<muts.length;i++){ var a=muts[i].addedNodes; for (var j=0;j<a.length;j++) _pendingNodes.push(a[j]); }
    if (_queued || !_pendingNodes.length) return;
    _queued = true;
    (window.requestAnimationFrame || window.setTimeout)(_flush, 0);
  });
  function boot(){ apply(); if (document.body) mo.observe(document.body,{childList:true,subtree:true}); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
