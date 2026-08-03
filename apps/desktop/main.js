// AlSaeb CRM — Electron desktop wrapper
// أول تشغيل: شاشة إعداد تطلب رابط السيرفر، وبعدها لانشر يفتح الأدمن/المندوب/اللعبة/الخريطة
const { app, BrowserWindow, ipcMain, Menu, Tray, shell, session } = require('electron');
const path = require('path');
const fs = require('fs');

const CONFIG_PATH = () => path.join(app.getPath('userData'), 'config.json');

function loadConfig() {
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH(), 'utf8'));
  } catch (_) {
    return {};
  }
}

function saveConfig(cfg) {
  fs.writeFileSync(CONFIG_PATH(), JSON.stringify(cfg, null, 2));
}

let win;
let tray = null;
app.isQuitting = false;

function createWindow() {
  win = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 900,
    minHeight: 600,
    backgroundColor: '#0b0f1a',
    icon: path.join(__dirname, 'icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  buildMenu();

  const cfg = loadConfig();
  if (cfg.serverUrl) {
    win.loadFile(path.join(__dirname, 'launcher.html'));
  } else {
    win.loadFile(path.join(__dirname, 'setup.html'));
  }

  // ── X = استخباء جنب الساعة، البرنامج يفضل شغال والإشعارات توصل ──
  win.on('close', (e) => {
    if (!app.isQuitting) {
      e.preventDefault();
      win.hide();
    }
  });

  // افتح اللينكات الخارجية في المتصفح العادي
  win.webContents.setWindowOpenHandler(({ url }) => {
    const cfgNow = loadConfig();
    if (cfgNow.serverUrl && url.startsWith(cfgNow.serverUrl)) return { action: 'allow' };
    shell.openExternal(url);
    return { action: 'deny' };
  });
}

function buildMenu() {
  const go = (route) => () => {
    const cfg = loadConfig();
    if (cfg.serverUrl && win) win.loadURL(cfg.serverUrl.replace(/\/$/, '') + route);
  };
  const template = [
    {
      label: 'AlSaeb',
      submenu: [
        { label: 'الرئيسية (اختيار الواجهة)', click: () => win.loadFile(path.join(__dirname, 'launcher.html')) },
        // ⚠️ «تطبيق المندوب» على /agent اتشال. المسار ده اتلغى من
        // زمان وبقى بيحوّل على /admin — النظام اتوحّد، والمندوب
        // والأدمن بيدخلوا نفس اللوحة وكل واحد بيشوف حسب دوره.
        // بند في قايمة بيوديك لنفس المكان بيخلّي اللي بيستخدمه
        // يفتكر إنه ضغط غلط.
        { label: 'لوحة النظام', click: go('/admin') },
        { label: 'اللعبة 3D', click: go('/world') },
        { label: 'خريطة الرحلة', click: go('/map') },
        { label: 'شجرة المهارات', click: go('/skills') },
        { type: 'separator' },
        {
          label: 'تغيير رابط السيرفر',
          click: () => win.loadFile(path.join(__dirname, 'setup.html'))
        },
        { type: 'separator' },
        { role: 'quit', label: 'خروج' }
      ]
    },
    {
      label: 'عرض',
      submenu: [
        { role: 'reload', label: 'تحديث' },
        { role: 'forceReload', label: 'تحديث إجباري' },
        { role: 'togglefullscreen', label: 'ملء الشاشة' },
        { role: 'zoomIn', label: 'تكبير' },
        { role: 'zoomOut', label: 'تصغير' },
        { role: 'resetZoom', label: 'الحجم الطبيعي' },
        { type: 'separator' },
        { role: 'toggleDevTools', label: 'أدوات المطور' }
      ]
    }
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

// IPC من شاشة الإعداد واللانشر
ipcMain.handle('get-config', () => loadConfig());

ipcMain.handle('save-server-url', async (_e, url) => {
  url = String(url || '').trim().replace(/\/$/, '');
  if (!/^https?:\/\//.test(url)) return { ok: false, error: 'الرابط لازم يبدأ بـ http:// أو https://' };
  // جرّب الاتصال بالسيرفر قبل الحفظ
  try {
    const res = await fetch(url + '/api/config', { signal: AbortSignal.timeout(8000) });
    if (!res.ok) throw new Error('HTTP ' + res.status);
  } catch (err) {
    return { ok: false, error: 'مش قادر أوصل للسيرفر: ' + err.message };
  }
  const cfg = loadConfig();
  cfg.serverUrl = url;
  saveConfig(cfg);
  return { ok: true };
});

ipcMain.handle('go-launcher', () => {
  if (win) win.loadFile(path.join(__dirname, 'launcher.html'));
});

ipcMain.handle('open-route', (_e, route) => {
  const cfg = loadConfig();
  if (cfg.serverUrl && win) win.loadURL(cfg.serverUrl + route);
});

function createTray() {
  if (tray) return;
  tray = new Tray(path.join(__dirname, 'icon.png'));
  tray.setToolTip('AlSaeb CRM — شغال في الخلفية');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'فتح AlSaeb CRM', click: () => { if (win) { win.show(); win.focus(); } else createWindow(); } },
    { type: 'separator' },
    { label: 'خروج نهائي', click: () => { app.isQuitting = true; app.quit(); } },
  ]));
  tray.on('double-click', () => { if (win) { win.show(); win.focus(); } });
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (win) { win.show(); win.focus(); }
  });
}

app.whenReady().then(() => {
  // اسمح بالصوت واللوكيشن وكل الصلاحيات بدون سؤال
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(true));
  session.defaultSession.setPermissionCheckHandler(() => true);

  // ── تشغيل تلقائي مع بدء الويندوز ──
  if (app.isPackaged) {
    app.setLoginItemSettings({ openAtLogin: true, path: process.execPath });
  }

  createWindow();
  createTray();

  // ⚠️ **اتشالت نافذة خفية كانت بتدّعي إنها بتسجّل الحضور تلقائي.**
  // كانت بتفتح `/agent` (مسار ميت) في نافذة مخفية وتستنى دقيقتين
  // «عشان تحديد الموقع وتسجيل الحضور». **مفيش أي كود تسجيل تلقائي
  // في الصفحة** — دوّرنا. فكانت بتحمّل صفحة وتاكل رام دقيقتين وخلاص.
  //
  // والتعليق نفسه كان أخطر من الكود: بيقول للي بيقراه إن فيه ميزة
  // شغّالة وهي مش موجودة، فحد ممكن يعتمد عليها.
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  // مفيش خروج — البرنامج عايش جنب الساعة عشان الإشعارات تفضل توصل.
  // الخروج النهائي من قايمة الأيقونة بس.
});

app.on('before-quit', () => { app.isQuitting = true; });
