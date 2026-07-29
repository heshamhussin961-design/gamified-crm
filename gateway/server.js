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

const logger = pino({ level: process.env.LOG_LEVEL || 'warn' });
const sessions = {}; // accountId -> { sock, qr, status, phone, historySynced }

const app = express();
app.use(express.json({ limit: '8mb' }));
app.use('/media', express.static(path.join(__dirname, 'temp_media')));

// Health check is public; everything else requires the shared secret.
app.get('/health', (req, res) => res.json({ ok: true, accounts: Object.keys(sessions).length }));
app.use((req, res, next) => {
  if (SECRET && req.headers['x-gateway-secret'] !== SECRET) {
    return res.status(401).json({ ok: false, error: 'unauthorized' });
  }
  next();
});

// ── helpers ──────────────────────────────────────────────────────────
async function flask(pathname, payload) {
  try {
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
async function startSession(accountId) {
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
    syncFullHistory: true,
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
      const isGroup = jid.endsWith('@g.us');
      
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
            const tempDir = path.join(__dirname, 'temp_media');
            if (!fs.existsSync(tempDir)) {
              fs.mkdirSync(tempDir, { recursive: true });
            }
            fs.writeFileSync(path.join(tempDir, filename), buffer);
            mediaUrl = `http://localhost:${PORT}/media/${filename}`;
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
        from: jid.split('@')[0],
        direction,
        name: m.pushName || '',
        body: extractText(m),
        type: mtype,
        media_id: mediaId(m),
        media_url: mediaUrl,
        is_group: isGroup,
        wa_msg_id: m.key && m.key.id,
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
