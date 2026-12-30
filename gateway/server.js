/**
 * 📲 AlSaeb WhatsApp Gateway (Baileys, multi-account)
 * ===================================================
 * Holds one live WhatsApp-Web socket per linked account, exposes a small HTTP
 * API for the Flask CRM, and bridges events back to Flask:
 *   - connection/QR  → POST {FLASK_URL}/api/wa/gateway/status
 *   - inbound msgs   → POST {FLASK_URL}/api/wa/gateway/inbound
 *   - history sync   → POST {FLASK_URL}/api/wa/gateway/history  (on first link)
 *
 * ⚠️ Unofficial WhatsApp Web automation — use a dedicated number; ban risk.
 *
 * Env: PORT, FLASK_URL, WA_GATEWAY_SECRET, WA_SESSIONS_DIR, LOG_LEVEL
 */
'use strict';

const express = require('express');
const {
  default: makeWASocket,
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
} = require('@whiskeysockets/baileys');
const QRCode = require('qrcode');
const axios = require('axios');
const pino = require('pino');
const path = require('path');
const fs = require('fs');

const PORT = process.env.PORT || 8088;
const FLASK_URL = (process.env.FLASK_URL || 'http://localhost:5000').replace(/\/$/, '');
const SECRET = process.env.WA_GATEWAY_SECRET || '';
const SESS_DIR = process.env.WA_SESSIONS_DIR || path.join(__dirname, 'sessions');
const SYNC_HISTORY = ['1', 'true', 'yes', 'on'].includes((process.env.WA_SYNC_HISTORY || '1').toLowerCase());
const MEDIA_DIR = process.env.WA_MEDIA_DIR || path.join(__dirname, 'temp_media');

const logger = pino({ level: process.env.LOG_LEVEL || 'warn' });
const sessions = {}; // accountId -> { sock, qr, status, phone, historySynced }
const durableInbound = process.env.WA_DURABLE_INBOUND === '1';
let inboundOutbox;
if (durableInbound) {
  inboundOutbox = require('./inbound-outbox').createOutbox(path.join(MEDIA_DIR, 'events'),
    async payload => axios.post(`${FLASK_URL}/api/wa/gateway/inbound`, payload,
      { headers: { 'X-Gateway-Secret': SECRET }, timeout: 12000 }));
  setInterval(() => inboundOutbox.flush().catch(() => logger.warn('CRM inbound delivery pending')), 10000).unref();
}

// ─────────────────────────────────────────────────────────────
//  السر مطلوب — الخدمة مابتقومش من غيره
// ─────────────────────────────────────────────────────────────
//
// ⚠️ الحارس كان `if (SECRET && ...)` — يعني السر الناقص كان **بيلغي
// الحراسة** بدل ما يقفل الخدمة. وقتها أي حد يوصل للمنفذ كان يقدر:
//   • يبعت رسايل واتساب من رقم الشركة (POST /accounts/:id/send)
//   • يفصل الحسابات المربوطة (POST /accounts/:id/logout)
//   • يقرا الـQR ويشوف حالة كل حساب
//
// مابنكتفيش بالرفض وقت الطلب — بنمنع الإقلاع أصلاً. السبب إن
// الجيتواي من غير سر **مالوش أي فايدة**: كل حدث بيطلع منه رايح
// لفلاسك بهيدر `X-Gateway-Secret`، وفلاسك بيفشل مقفول
// (`_verify_gateway_secret`) فبيرفضه. يعني خدمة شغّالة بسر ناقص
// = واجهة تحكم مكشوفة من غير أي وظيفة مقابلها.
//
// نفس فلسفة `FILE_SIGN_KEY` في app.py: نظام واقف أحسن من نظام
// شغّال بحماية وهمية.
if (!SECRET) {
  console.error(
    '\n❌ WA_GATEWAY_SECRET مطلوب — الجيتواي مش هيقوم من غيره.\n' +
      '   من غير السر، واجهة التحكم (إرسال/فصل/QR) بتبقى مكشوفة\n' +
      '   لأي حد يوصل للمنفذ، وفلاسك بيرفض كل حدث جاي منها أصلاً.\n\n' +
      '   ولّد واحد:  node -e "console.log(require(\'crypto\').randomBytes(32).toString(\'hex\'))"\n' +
      '   وحطّه في .env باسم WA_GATEWAY_SECRET (نفس القيمة للجيتواي وفلاسك).\n'
  );
  process.exit(1);
}

// مقارنة ثابتة الزمن — `!==` بتقف عند أول بايت مختلف، فزمن الرد
// بيسرّب طول البادئة الصحيحة ويخلّي تخمين السر بايت-بايت ممكن.
const crypto = require('crypto');
const SECRET_BUF = Buffer.from(SECRET);

function secretOk(given) {
  if (typeof given !== 'string') return false;
  const buf = Buffer.from(given);
  // timingSafeEqual بترمي لو الطولين مختلفين — الطول مش سري
  if (buf.length !== SECRET_BUF.length) return false;
  return crypto.timingSafeEqual(buf, SECRET_BUF);
}

const app = express();
app.use(express.json({ limit: '8mb' }));

// Health check is public; everything else requires the shared secret.
app.get('/health', (req, res) => res.json({ ok: true, accounts: Object.keys(sessions).length }));
app.use((req, res, next) => {
  if (!secretOk(req.headers['x-gateway-secret'])) {
    return res.status(401).json({ ok: false, error: 'unauthorized' });
  }
  next();
});

// ⚠️ `/media` لازم يفضل **تحت** الميدلوير ده.
//
// كان متسجّل فوقه بأربع سطور، يعني كل ميديا الواتساب المحمّلة
// (صور العملاء، مستنداتهم، صور الهويات اللي بيبعتوها) كانت بتتقدّم
// **من غير أي توثيق** لأي حد يوصل للمنفذ.
//
// 📌 مرتبط بـB8: الرابط المتولّد تحت (`mediaUrl`) بيتبني على
// `localhost` — وجوّه دوكر دي معناها كونتينر فلاسك نفسه مش
// الجيتواي، فالسحب فاشل أصلاً. لما نصلّح B8، `bot_agents.py`
// (السطرين 664 و686) لازم يبعت `X-Gateway-Secret` مع
// `requests.get` وإلا هياخد 401 من الحارس ده.
app.use('/media', express.static(MEDIA_DIR));

// ─────────────────────────────────────────────────────────────
//  التحقق من شكل معرّف الحساب
// ─────────────────────────────────────────────────────────────
//
// ⚠️ `accountId` كان بيروح خام لـ`path.join(SESS_DIR, accountId)`.
// Express بيفك `%2F` في بارامترات المسار، يعني:
//     POST /accounts/..%2F..%2Fetc/start
// كان بيطلع بره مجلد الجلسات ويعمل مجلدات في أي مكان على الديسك.
//
// المعرّف جاي دايماً من `wa_accounts.id` وهو UUID (فلاسك بيتحقق
// من ده كمان في `wa_gateway_status`). فالتحقق هنا مش تقييد جديد —
// ده تثبيت للشكل المتوقع فعلاً، وبيقفل الـtraversal من جذره بدل
// ما ننضّف النص.
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

app.param('id', (req, res, next, id) => {
  if (!UUID_RE.test(id)) {
    logger.warn(`رُفض معرّف حساب غير صالح: ${JSON.stringify(id).slice(0, 80)}`);
    return res.status(400).json({ ok: false, error: 'invalid account id' });
  }
  next();
});

// ── helpers ──────────────────────────────────────────────────────────
async function flask(pathname, payload) {
  try {
    if (inboundOutbox && pathname === '/api/wa/gateway/inbound') {
      await inboundOutbox.enqueue(payload);
      return;
    }
    await axios.post(`${FLASK_URL}${pathname}`, payload, {
      headers: { 'X-Gateway-Secret': SECRET },
      timeout: 12000,
    });
  } catch (e) {
    logger.warn(`flask ${pathname} failed: ${e.message}`);
  }
}

function getRealMessage(message) {
  if (!message) return {};
  if (message.ephemeralMessage) {
    return getRealMessage(message.ephemeralMessage.message);
  }
  if (message.viewOnceMessage) {
    return getRealMessage(message.viewOnceMessage.message);
  }
  if (message.viewOnceMessageV2) {
    return getRealMessage(message.viewOnceMessageV2.message);
  }
  if (message.documentWithCaptionMessage) {
    return getRealMessage(message.documentWithCaptionMessage.message);
  }
  return message;
}

function extractText(m) {
  const msg = getRealMessage(m && m.message);
  return (
    msg.conversation ||
    (msg.extendedTextMessage && msg.extendedTextMessage.text) ||
    (msg.imageMessage && msg.imageMessage.caption) ||
    (msg.documentMessage && msg.documentMessage.caption) ||
    (msg.videoMessage && msg.videoMessage.caption) ||
    (msg.buttonsResponseMessage && msg.buttonsResponseMessage.selectedButtonId) ||
    (msg.listResponseMessage && msg.listResponseMessage.title) ||
    ''
  );
}

// ══════════════════════════════════════════════════════════════
//  الرسالة دي جاية من إعلان؟
// ══════════════════════════════════════════════════════════════
//
// حملات الشركة كلها Click-to-WhatsApp: العميل بيدوس الإعلان على
// فيسبوك/انستجرام فبيتفتحله واتساب وبيبعت. ٥٠٥ محادثة في ٣٠ يوم.
//
// واتساب بيرفق مع **أول رسالة** بس من العميل ده بيانات الإعلان
// في `contextInfo.externalAdReply`. الجيتواي مكانش بيقراها خالص،
// فالسيرفر مكانش عنده أي طريقة يفرّق بين اللي جاي من إعلان واللي
// لقى الرقم من صاحبه — وده بالظبط الفرق اللي بوت التأهيل محتاجه.
//
// ⚠️ الإشارة بتيجي **مرة واحدة**. لو مااتقريتش من أول رسالة،
// خلاص راحت — مفيش طريقة نسألها بعدين.
function adReferral(m) {
  const msg = getRealMessage(m && m.message);
  if (!msg) return null;
  // الـcontextInfo ممكن تكون تحت أي نوع رسالة
  const ctx =
    (msg.extendedTextMessage && msg.extendedTextMessage.contextInfo) ||
    (msg.imageMessage && msg.imageMessage.contextInfo) ||
    (msg.videoMessage && msg.videoMessage.contextInfo) ||
    (msg.conversationContextInfo) ||
    null;
  const ad = ctx && ctx.externalAdReply;
  if (!ad) return null;
  return {
    title: ad.title || '',
    body: ad.body || '',
    source_type: ad.sourceType || '',   // ad / post …
    source_id: ad.sourceId || '',       // معرّف الإعلان
    source_url: ad.sourceUrl || '',
  };
}

function messageType(m) {
  const msg = getRealMessage(m && m.message);
  if (msg.imageMessage) return 'image';
  if (msg.documentMessage) return 'document';
  if (msg.audioMessage) return 'audio';
  if (msg.videoMessage) return 'video';
  return 'text';
}

function mediaId(m) {
  const msg = getRealMessage(m && m.message);
  const node = msg.imageMessage || msg.documentMessage || msg.audioMessage || msg.videoMessage;
  return node ? m.key.id : null;
}

function contactName(contacts, jid) {
  const c = (contacts || []).find((x) => x.id === jid);
  return c ? c.name || c.notify || '' : '';
}

// ── per-account socket lifecycle ─────────────────────────────────────
// تسليم مكرر لنفس الرسالة (LID + رقم) — نفس الـid، أو نفس المرسل والنص خلال دقيقة.
// النص لازم ١٥ حرف على الأقل: «تمام» مرتين ورا بعض رسالتين حقيقيتين.
const DEDUPE_MS = 60 * 1000;
const recentKeys = new Map();
function seenRecently(msgId, textKey, text) {
  const now = Date.now();
  for (const [k, t] of recentKeys) {
    if (now - t > DEDUPE_MS) recentKeys.delete(k);
    else break; // الـMap مرتّبة بالإضافة — الباقي أحدث
  }
  const keys = [];
  if (msgId) keys.push("id:" + msgId);
  if ((text || "").trim().length >= 15) keys.push("tx:" + textKey);
  const dup = keys.some((k) => recentKeys.has(k));
  keys.forEach((k) => { recentKeys.delete(k); recentKeys.set(k, now); });
  return dup;
}

// ─── خريطة LID → رقم، محفوظة على الديسك ───
// ⚠️ كانت في الذاكرة بس، فأي إعادة تشغيل للبوابة (نشر، autoheal) كانت
// بتمسحها — والرسالة اللي تيجي بعدها بالـLID لوحده بتتحسب رقم تاني:
// البوت يعمل محادثة جديدة، ورد عمرو مايسكّتش المحادثة الصح.
// الملف جوّه مجلد الجلسات (volume) فبيعيش مع النشر.
const LID_FILE = path.join(SESS_DIR, 'lid-map.json');
const lidToPn = new Map();
try {
  Object.entries(JSON.parse(fs.readFileSync(LID_FILE, 'utf8'))).forEach(([k, v]) => lidToPn.set(k, v));
} catch (e) { /* أول تشغيل — مفيش ملف لسه */ }
let lidSaveTimer = null;
function rememberLid(lid, pn) {
  if (lidToPn.get(lid) === pn) return;
  lidToPn.set(lid, pn);
  if (lidSaveTimer) return;
  lidSaveTimer = setTimeout(() => {
    lidSaveTimer = null;
    try {
      fs.mkdirSync(SESS_DIR, { recursive: true });
      fs.writeFileSync(LID_FILE + '.tmp', JSON.stringify(Object.fromEntries(lidToPn)));
      fs.renameSync(LID_FILE + '.tmp', LID_FILE);
    } catch (e) { logger.warn('حفظ خريطة LID فشل: ' + e.message); }
  }, 2000);
}

async function startSession(accountId) {
  // الحارس التاني. `app.param` بيغطي المسارات، بس الدالة دي بتتنده
  // كمان من الاستئناف التلقائي عند الإقلاع (بيقرا أسماء المجلدات
  // من القرص). التحقق هنا بيغطي المدخلين، فمفيش طريق يوصل
  // لـpath.join من غير ما يعدّي عليه.
  if (!UUID_RE.test(accountId || '')) {
    throw new Error(`invalid account id: ${String(accountId).slice(0, 40)}`);
  }
  if (sessions[accountId] && sessions[accountId].status === 'connected') {
    return sessions[accountId];
  }
  const dir = path.join(SESS_DIR, accountId);
  fs.mkdirSync(dir, { recursive: true });
  const { state, saveCreds } = await useMultiFileAuthState(dir);
  const { version } = await fetchLatestBaileysVersion();

  const sock = makeWASocket({
    version,
    auth: state,
    logger,
    printQRInTerminal: false,
    syncFullHistory: SYNC_HISTORY,
    markOnlineOnConnect: false,
  });

  const sess = (sessions[accountId] = {
    sock,
    qr: null,
    status: 'connecting',
    phone: null,
    historySynced: false,
  });

  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', async (u) => {
    const { connection, lastDisconnect, qr } = u;
    if (qr) {
      sess.qr = await QRCode.toDataURL(qr);
      sess.status = 'qr';
      await flask('/api/wa/gateway/status', { account_id: accountId, status: 'qr' });
    }
    if (connection === 'open') {
      sess.status = 'connected';
      sess.qr = null;
      sess.phone = ((sock.user && sock.user.id) || '').split(':')[0].split('@')[0];
      await flask('/api/wa/gateway/status', {
        account_id: accountId,
        status: 'connected',
        phone: sess.phone,
      });
    }
    if (connection === 'close') {
      sess.status = 'disconnected';
      const code =
        lastDisconnect &&
        lastDisconnect.error &&
        lastDisconnect.error.output &&
        lastDisconnect.error.output.statusCode;
      await flask('/api/wa/gateway/status', { account_id: accountId, status: 'disconnected' });
      if (code !== DisconnectReason.loggedOut) {
        setTimeout(() => startSession(accountId).catch(() => {}), 3000); // auto-reconnect
      } else {
        delete sessions[accountId];
      }
    }
  });

  // First full-history sync → ship chats + numbers to Flask for analysis
  sock.ev.on('messaging-history.set', async ({ chats, contacts, messages }) => {
    if (!SYNC_HISTORY) return;
    if (sess.historySynced) return;
    sess.historySynced = true;
    const byJid = {};
    (messages || []).forEach((m) => {
      const jid = m.key && m.key.remoteJid;
      if (!jid) return;
      (byJid[jid] = byJid[jid] || []).push({
        direction: m.key.fromMe ? 'outbound' : 'inbound',
        body: extractText(m),
      });
    });
    const payloadChats = (chats || [])
      .filter((c) => c.id && c.id.endsWith('@s.whatsapp.net'))
      .slice(0, 200)
      .map((c) => ({
        jid: c.id,
        name: c.name || contactName(contacts, c.id),
        phone: c.id.split('@')[0],
        is_group: false,
        messages: (byJid[c.id] || []).slice(-15),
      }));
    if (payloadChats.length) {
      await flask('/api/wa/gateway/history', { account_id: accountId, chats: payloadChats });
    }
  });


  // Live messages — both directions
  //
  // كان بيتخطى `fromMe`، يعني رد الموظف مكانش بيتسجّل خالص وكان
  // عندك نص المحادثة بس. الاتجاه بيتبعت لفلاسك، **وفلاسك** هو اللي
  // بيقرر يخزّن ولا لأ حسب إن كان الرقم عميل مسجّل — عشان محادثات
  // الموظف الشخصية ماتتخزّنش. القرار مركزي هناك لأن الجيتواي
  // مايعرفش مين عميل ومين لأ.
  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify') return;
    for (const m of messages) {
      if (!m.message) continue;
      const fromMe = !!(m.key && m.key.fromMe);
      const direction = fromMe ? 'outbound' : 'inbound';
      const jid = (m.key && m.key.remoteJid) || '';

      // ══════════════════════════════════════════════════════
      //  ⚠️ الحاجات دي **مش محادثات عملاء**
      // ══════════════════════════════════════════════════════
      //
      // `status@broadcast` = حالات واتساب (الستوري) بتاعة كل
      // جهات الاتصال. واتساب بيسلّمها كأنها رسايل عادية، وهي
      // **مش جروب** فبتعدّي من كل الحراسات اللي بتفحص `is_group`.
      //
      // النتيجة اللي حصلت فعلاً: أول ما البوت اتفعّل، حد نشر
      // حالة، والبوت فتح **جلسة تأهيل باسم «status»** وحاول يبعت
      // الـ٦ أسئلة على الـbroadcast — يعني كان ممكن ينشرها
      // كحالة تشوفها كل جهات اتصال الشركة.
      //
      // والفلترة هنا (مش في فلاسك) عن قصد: أرخص مكان تتجاهل فيه
      // حاجة هو قبل ما تبعتها على الشبكة أصلاً.
      if (jid.endsWith('@broadcast') || jid.endsWith('@newsletter')) continue;

      const isGroup = jid.endsWith('@g.us');
      // ⚠️ واتساب بقى يبعت الشاتات الجديدة بـ**LID** بدل الرقم:
      // الـjid بيبقى `152909845147812@lid` — ده معرّف مستعار، مش رقم
      // تليفون. `jid.split('@')[0]` كان بيدّي المعرّف ده كأنه رقم،
      // فالليد اللي يتعمل من إعلان يبقى فيه رقم وهمي والمندوب
      // مايقدرش يكلّم حد. الرقم الحقيقي بييجي في `senderPn`.
      //
      // بنسيب `chat_jid` زي ما هو (بنبعت عليه)، وبنصلّح `from` بس
      // — ده اللي بيتطابق بجدول الليدز وبيتحفظ على الليد.
      const realJid =
        (m.key && (m.key.senderPn || m.key.participantPn || m.key.remoteJidAlt)) || '';
      // خريطة LID → رقم بنتعلّمها من أي رسالة جت فيها الاتنين، عشان
      // الرسالة اللي تيجي بالـLID لوحده ماتتحسبش رقم تاني.
      if (jid.endsWith('@lid') && realJid) rememberLid(jid, realJid);
      const resolvedJid = jid.endsWith('@lid') ? (realJid || lidToPn.get(jid) || jid) : jid;
      const fromNum = resolvedJid.split('@')[0];

      // ⚠️ واتساب ساعات بيسلّم **نفس الرسالة مرتين**: مرة على الـLID ومرة
      // على الرقم (اتشاف ١١ سبتمبر: نفس الرسالة من 78907357315277 و
      // 8617729920083 بفرق نص ثانية، والبوت رد مرتين بلغتين). فلاسك
      // مابيقدرش يكشفها — رسايل غير العملاء مابتتخزّنش. الجيتواي
      // عملية واحدة، فهو المكان الصح.
      if (!isGroup) {
        const _txt = extractText(m);
        if (seenRecently(m.key && m.key.id, direction + "|" + (m.pushName || "") + "|" + _txt, _txt)) continue;
      }
      
      let mediaUrl = null;
      const mtype = messageType(m);
      if (mtype !== 'text') {
        try {
          const { downloadMediaMessage } = require('@whiskeysockets/baileys');
          const buffer = await downloadMediaMessage(m, 'buffer', {}, { logger });
          if (buffer) {
            let ext = 'bin';
            if (mtype === 'audio') ext = 'ogg';
            else if (mtype === 'image') ext = 'jpeg';
            else if (mtype === 'document') ext = 'pdf';
            else if (mtype === 'video') ext = 'mp4';
            
            const filename = `${m.key.id}.${ext}`;
            const tempDir = MEDIA_DIR;
            if (!fs.existsSync(tempDir)) {
              fs.mkdirSync(tempDir, { recursive: true });
            }
            fs.writeFileSync(path.join(tempDir, filename), buffer);
            // ⚠️ كان `http://localhost:${PORT}/media/...`.
            //
            // جوّه دوكر `localhost` معناها **الكونتينر اللي بيقرا
            // الرابط** — يعني كونتينر فلاسك، مش الجيتواي. فالسحب
            // كان بيفشل دايماً، وبيفشل **في صمت**: `r.ok` تطلع
            // كاذبة → `data = None` → الدالة ترجّع نص فاضي. يعني
            // تفريغ الرسايل الصوتية وقراءة الـCV من مسار الـQR
            // ماشتغلوش ولا مرة، ومحدش عرف.
            //
            // بنبعت مسار **نسبي** بدل عنوان مطلق: الجيتواي مايعرفش
            // اسمه من بره، وفلاسك عارف (`WA_GATEWAY_URL`). اللي
            // عارف هو اللي يركّب العنوان.
            mediaUrl = `/media/${filename}`;
          }
        } catch (e) {
          logger.warn(`Failed to download media for msg ${m.key.id}: ${e.message}`);
        }
      }

      await flask('/api/wa/gateway/inbound', {
        account_id: accountId,
        chat_jid: jid,
        // `from` هو **الطرف التاني** في الحالتين — رقم العميل. في
        // الرسالة الصادرة الـremoteJid هو المستقبِل، وده اللي عايزينه
        // عشان نطابقه بجدول الليدز.
        from: fromNum,
        direction,
        name: m.pushName || '',
        body: extractText(m),
        type: mtype,
        media_id: mediaId(m),
        media_url: mediaUrl,
        is_group: isGroup,
        wa_msg_id: m.key && m.key.id,
        timestamp: Number(m.messageTimestamp) || null,
        // null في أغلب الرسايل — بتتملّى بس في أول رسالة من إعلان
        ad_referral: adReferral(m),
      });
    }
  });

  return sess;
}

// ── HTTP API (called by Flask) ───────────────────────────────────────
app.post('/accounts/:id/start', async (req, res) => {
  try {
    await startSession(req.params.id);
    res.json({ ok: true, status: sessions[req.params.id].status });
  } catch (e) {
    res.status(500).json({ ok: false, error: e.message });
  }
});

app.get('/accounts/:id/qr', (req, res) => {
  const s = sessions[req.params.id];
  if (!s) return res.json({ ok: true, status: 'not_started', qr: null });
  res.json({ ok: true, status: s.status, qr: s.qr, phone: s.phone });
});

app.get('/accounts/:id/status', (req, res) => {
  const s = sessions[req.params.id];
  res.json({ ok: true, status: s ? s.status : 'not_started', phone: s ? s.phone : null });
});

app.post('/accounts/:id/send', async (req, res) => {
  const s = sessions[req.params.id];
  if (!s || s.status !== 'connected') {
    return res.status(409).json({ ok: false, error: 'not_connected' });
  }
  try {
    const { to, text, media } = req.body || {};
    const jid = String(to).includes('@') ? to : `${String(to).replace(/\D/g, '')}@s.whatsapp.net`;
    let content;
    if (media && media.url) {
      content =
        media.type === 'image'
          ? { image: { url: media.url }, caption: media.caption || '' }
          : { document: { url: media.url }, fileName: media.filename || 'file', caption: media.caption || '' };
    } else {
      content = { text: text || '' };
    }
    const r = await s.sock.sendMessage(jid, content);
    res.json({ ok: true, message_id: r && r.key && r.key.id });
  } catch (e) {
    res.status(500).json({ ok: false, error: e.message });
  }
});

app.post('/accounts/:id/logout', async (req, res) => {
  const s = sessions[req.params.id];
  try {
    if (s && s.sock) await s.sock.logout();
  } catch (e) {
    /* ignore */
  }
  delete sessions[req.params.id];
  res.json({ ok: true });
});

// Auto-resume existing sessions on startup
if (fs.existsSync(SESS_DIR)) {
  try {
    const files = fs.readdirSync(SESS_DIR);
    for (const file of files) {
      const fullPath = path.join(SESS_DIR, file);
      if (fs.statSync(fullPath).isDirectory()) {
        logger.info(`Auto-resuming session: ${file}`);
        startSession(file).catch((e) => {
          logger.error(`Failed to auto-resume session ${file}: ${e.message}`);
        });
      }
    }
  } catch (err) {
    logger.error(`Error scanning sessions directory: ${err.message}`);
  }
}

app.listen(PORT, () => logger.info(`WA gateway listening on :${PORT}`));
