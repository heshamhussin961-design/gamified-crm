/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 3 من 9
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ الترتيب والمكان **مهمّين**: الملف ده بيتحمّل من غير `defer`
 *  وفي نفس مكانه القديم بالظبط في القالب. البلوك IIFE بيشتغل
 *  فورًا وممكن يلمس عناصر فوقه في الصفحة — أي نقل أو دمج مع
 *  بلوك تاني بيغيّر حالة الـDOM وقت التشغيل.
 *
 *  السبب: `script-src-elem` كان بيتخالف على /admin، وده بيمنع
 *  شيل `unsafe-inline` من الـCSP. المحتوى اتنقل حرفيًا.
 * ══════════════════════════════════════════════════════════════ */
          function goHome(e) {
            e.preventDefault();
            if (window.alsaeb && window.alsaeb.goLauncher) window.alsaeb.goLauncher();
          }
          // بيبان في برنامج الديسكتوب بس
          if (window.alsaeb && window.alsaeb.goLauncher) {
            document.getElementById('home-btn').style.display = 'flex';
          }
        