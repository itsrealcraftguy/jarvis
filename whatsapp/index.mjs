// Jarvis-WhatsApp: verknuepftes Geraet (Baileys). Nur lokal (127.0.0.1:8082), Token-Pflicht. Sendet NUR auf Anfrage des Core (der vorher das "Ja" vom Boss hat).
import makeWASocket, { useMultiFileAuthState, DisconnectReason, Browsers, downloadMediaMessage, fetchLatestWaWebVersion } from "@whiskeysockets/baileys";
import pino from "pino"; import http from "node:http"; import fs from "node:fs";
const DIR = process.env.WA_DIR || "/var/lib/jarvis/whatsapp-auth", CF = DIR + "/contacts.json", TOKEN = process.env.INTERNAL_TOKEN || "";
const PORT = +(process.env.WA_PORT || 8082), MODE = process.env.WA_MODE || "user";            // "bot" = Jarvis' eigenes Konto: hoert nur auf den Boss
const OWNER = (() => { let d = (process.env.OWNER_MOBILE || "").split(",")[0].replace(/[^\d]/g, ""); if (d.startsWith("00")) d = d.slice(2); else if (d.startsWith("0")) d = "49" + d.slice(1); return d })();
const SENT = new Set();
let waVer = null, waVerT = 0;
let sock = null, connected = false, lastQR = null, pairCode = null, me = null, restarting = false;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let contacts = {}; try { contacts = JSON.parse(fs.readFileSync(CF, "utf8")) } catch {}
const saveContacts = () => { try { fs.writeFileSync(CF, JSON.stringify(contacts), { mode: 0o600 }) } catch {} };
function upsert(list) { for (const c of list || []) { if (!c.id) continue; const o = contacts[c.id] || {}; contacts[c.id] = { ...o, name: c.name || o.name, notify: c.notify || o.notify, verified: c.verifiedName || o.verified, phone: c.phoneNumber || o.phone } } saveContacts() }
async function start() {
  const { state, saveCreds } = await useMultiFileAuthState(DIR);
  // WhatsApp lehnt veraltete Web-Versionen ab (Fehler 405) -> aktuelle Version holen, hoechstens alle 6 h, sonst letzte bekannte
  if (!waVer || Date.now() - waVerT > 6 * 3600e3) { try { const r = await fetchLatestWaWebVersion({ timeout: 10000 }); if (r?.version) { waVer = r.version; waVerT = Date.now(); console.log("WhatsApp-Web-Version", waVer.join(".")) } } catch (e) { console.log("Versionsabfrage fehlgeschlagen", String(e).slice(0, 80)) } }
  lastQR = null; sock = makeWASocket({ auth: state, ...(waVer ? { version: waVer } : {}), browser: Browsers.macOS("Chrome"), qrTimeout: 180000, logger: pino({ level: "warn" }), markOnlineOnConnect: false, syncFullHistory: false });
  sock.ev.on("creds.update", saveCreds);
  sock.ev.on("contacts.upsert", upsert); sock.ev.on("contacts.update", upsert);
  sock.ev.on("messaging-history.set", ({ contacts: cs }) => upsert(cs));
  if (MODE === "bot") {
    sock.ev.on("messages.upsert", async ({ messages, type }) => { if (type !== "notify") { for (const m of messages) if (m.key?.fromMe) mineAdd(m); return } for (const m of messages) { try { await onIncoming(m) } catch (e) { console.error("eingang", e?.message) } } });
    sock.ev.on("call", async (calls) => { for (const c of calls) { if (c.status !== "offer") continue; try { await sock.rejectCall(c.id, c.from) } catch {}
      if (await isOwner([c.from, c.callerPn])) { const r = await sock.sendMessage(c.from, { text: "Anrufe über WhatsApp kann ich leider nicht annehmen, Boss. Ruf mich ganz normal auf meiner Telefonnummer an, da bin ich sofort dran." }); SENT.add(r?.key?.id) } } });
  }
  if (MODE === "user") {
    sock.ev.on("messages.upsert", async ({ messages, type }) => { if (type !== "notify") return; for (const m of messages) { try { await inboxAdd(m) } catch (e) { console.error("inbox", e?.message) } } });
    sock.ev.on("chats.update", (ups) => { for (const u of ups) if (u.unreadCount === 0) INBOX.forEach(x => { if (x.chat === u.id) x.read = true }) });
  }
  sock.ev.on("connection.update", (u) => {
    if (u.qr) lastQR = u.qr;
    if (u.connection === "open") { connected = true; lastQR = null; pairCode = null; me = sock.user?.id; console.log("WhatsApp verbunden als", me) }
    if (u.connection === "close") { connected = false; const code = u.lastDisconnect?.error?.output?.statusCode;
      console.log("WhatsApp getrennt", code); if (code === 405) waVerT = 0; if (code === DisconnectReason.loggedOut) { console.log("abgemeldet - neu koppeln noetig"); fs.rmSync(DIR, { recursive: true, force: true }); fs.mkdirSync(DIR, { mode: 0o700 }) }
      if (!restarting) setTimeout(start, 4000) }
  });
}
// ---- Posteingang (nur Konto des Boss): Nachrichten von anderen, nur im Arbeitsspeicher, fuer "wer hat mir geschrieben?"
const INBOX = [], GROUPS = {}, VOICE = [];
async function groupName(jid) { if (GROUPS[jid]) return GROUPS[jid]; try { GROUPS[jid] = (await sock.groupMetadata(jid)).subject || "Gruppe" } catch { GROUPS[jid] = "Gruppe" } return GROUPS[jid] }
// ---- Eigene Nachrichten des Boss (vom Handy gesendet), nur Arbeitsspeicher 3 Tage: "hat er Max schon selbst gratuliert?"
const MINE = [];
function mineAdd(m) {
  const jid = m.key.remoteJid; if (!jid || jid.endsWith("@broadcast") || jid.endsWith("@newsletter") || SENT.has(m.key.id)) return;
  const msg = m.message?.ephemeralMessage?.message || m.message; if (!msg) return;
  const text = msg.conversation || msg.extendedTextMessage?.text || msg.imageMessage?.caption || msg.videoMessage?.caption || (msg.stickerMessage ? "[Sticker]" : msg.audioMessage ? "[Sprachnachricht]" : "");
  if (!text) return;
  MINE.push({ chat: jid, name: contacts[jid]?.name || contacts[jid]?.notify || "", text: text.slice(0, 200), ts: Number(m.messageTimestamp) || Math.floor(Date.now() / 1000) });
  const cut = Date.now() / 1000 - 3 * 86400; while (MINE.length && (MINE[0].ts < cut || MINE.length > 500)) MINE.shift()
}
async function inboxAdd(m) {
  const jid = m.key.remoteJid; if (!jid || jid === "status@broadcast" || jid.endsWith("@newsletter") || jid.endsWith("@broadcast")) return;
  if (m.key.fromMe) { INBOX.forEach(x => { if (x.chat === jid) x.read = true }); mineAdd(m); return }     // Boss hat geantwortet -> gelesen
  if (!m.message) return;
  const msg = m.message.ephemeralMessage?.message || m.message;
  const text = msg.conversation || msg.extendedTextMessage?.text || msg.imageMessage?.caption || msg.videoMessage?.caption || "";
  const kind = msg.imageMessage ? "Bild" : msg.videoMessage ? "Video" : msg.audioMessage ? "Sprachnachricht" : msg.stickerMessage ? "Sticker" : msg.documentMessage ? "Datei" : msg.locationMessage ? "Standort" : null;
  if (!text && !kind) return;
  const grp = jid.endsWith("@g.us"), from = grp ? (m.key.participant || "") : jid;
  const item = { chat: jid, group: grp ? await groupName(jid) : null, from, name: contacts[from]?.name || m.pushName || contacts[from]?.notify || "Unbekannt",
               text: text.slice(0, 400), kind, ts: Number(m.messageTimestamp) || Math.floor(Date.now() / 1000), read: false };
  INBOX.push(item);
  if (msg.audioMessage) {                                                            // Sprachnachricht: kurz im Speicher halten (48 h, max 25) fuer "was hat X gesagt?"
    try { const buf = await downloadMediaMessage(m, "buffer", {}, { reuploadRequest: sock.updateMediaMessage });
      VOICE.push({ id: m.key.id, chat: jid, group: item.group, name: item.name, ts: item.ts, sec: Number(msg.audioMessage.seconds || 0), b64: buf.toString("base64") });
      const cut = Date.now() / 1000 - 48 * 3600; while (VOICE.length && (VOICE[0].ts < cut || VOICE.length > 25)) VOICE.shift() } catch (e) { console.error("sprachnachricht", e?.message) } }
  if (text) fetch("http://127.0.0.1:8080/api/wa/inbox_event", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + TOKEN }, body: JSON.stringify(item) }).catch(() => {});
  if (INBOX.length > 300) INBOX.splice(0, INBOX.length - 300)
}
async function isOwner(ids) {
  for (const id of ids.filter(Boolean)) {
    if (id.endsWith("@s.whatsapp.net") && id.split("@")[0].split(":")[0] === OWNER) return true;
    if (id.endsWith("@lid")) { try { const pn = await sock.signalRepository?.lidMapping?.getPNForLID?.(id); if (pn && String(pn).split("@")[0].split(":")[0] === OWNER) return true } catch {} }
  }
  return false
}
async function onIncoming(m) {
  if (!m.message || m.key.fromMe || SENT.has(m.key.id)) return;
  const jid = m.key.remoteJid; if (jid.endsWith("@g.us") || jid === "status@broadcast") return;
  if (!(await isOwner([jid, m.key.remoteJidAlt, m.key.senderPn, m.key.participant, m.key.participantAlt]))) { console.log("ignoriert: fremder Absender"); return }
  const msg = m.message.ephemeralMessage?.message || m.message;
  const text = msg.conversation || msg.extendedTextMessage?.text || msg.imageMessage?.caption || msg.videoMessage?.caption || msg.documentMessage?.caption || "";
  const reply_to = (msg.extendedTextMessage || msg.audioMessage || msg.imageMessage ||
    msg.videoMessage || msg.documentMessage || msg.stickerMessage)?.contextInfo?.stanzaId || null;
  let audio_b64 = null; if (msg.audioMessage) { const buf = await downloadMediaMessage(m, "buffer", {}, { reuploadRequest: sock.updateMediaMessage }); audio_b64 = buf.toString("base64") }
  let media_b64 = null, media_kind = null;                                       // Bilder/Sticker/GIFs/Videos -> Jarvis kann sie sehen
  const mm = msg.imageMessage ? ["image", msg.imageMessage] : msg.stickerMessage ? ["sticker", msg.stickerMessage] : msg.videoMessage ? [msg.videoMessage.gifPlayback ? "gif" : "video", msg.videoMessage]
    : (msg.documentMessage && /^image\//.test(msg.documentMessage.mimetype || "")) ? ["image", msg.documentMessage] : null;
  if (mm && Number(mm[1].fileLength || 0) < 25e6) { try { const buf = await downloadMediaMessage(m, "buffer", {}, { reuploadRequest: sock.updateMediaMessage }); media_b64 = buf.toString("base64"); media_kind = mm[0] } catch (e) { console.error("medien", e?.message) } }
  if (!text && !audio_b64 && !media_b64) return;
  try { await sock.readMessages([m.key]) } catch {}
  try { await sock.sendPresenceUpdate(audio_b64 ? "recording" : "composing", jid) } catch {}
  fetch("http://127.0.0.1:8080/api/wa/incoming", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + TOKEN }, body: JSON.stringify({ jid, text, audio_b64, media_b64, media_kind, reply_to }) }).catch(e => console.error("core", e?.message));
}
function norm(s) { return (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "") }
function findContacts(q) { const n = norm(q), dg = String(q).replace(/\D/g, ""); return Object.entries(contacts).map(([id, c]) => ({ id, ...c })).filter(c => [c.name, c.notify, c.verified].some(x => x && norm(x).includes(n)) || (dg.length >= 6 && (c.id + " " + (c.phone || "")).replace(/\D/g, "").includes(dg))).slice(0, 8) }   // auch per Nummer
function digitsJid(s) { let d = String(s).replace(/[^\d+]/g, ""); if (d.startsWith("+")) d = d.slice(1); else if (d.startsWith("00")) d = d.slice(2); else if (d.startsWith("0")) d = "49" + d.slice(1); return d.length >= 8 ? d + "@s.whatsapp.net" : null }
async function resolve(to) { if (/@(s\.whatsapp\.net|lid|g\.us)$/.test(to)) return to; const j = digitsJid(to); if (j && /\d{8,}/.test(to)) { const r = await sock.onWhatsApp(j.split("@")[0]); return r?.[0]?.exists ? r[0].jid : null } let m = findContacts(to); const n = norm(to);
  const exact = m.filter(c => [c.name, c.notify].some(x => x && norm(x) === n)); if (exact.length) m = exact;
  const people = m.filter(c => !c.id.endsWith("@g.us")); if (people.length) m = people;
  return m.length === 1 ? m[0].id : (m.length ? { ambiguous: m } : null) }
const body = (req) => new Promise((ok) => { let b = ""; req.on("data", (d) => (b += d)); req.on("end", () => { try { ok(JSON.parse(b || "{}")) } catch { ok({}) } }) });
http.createServer(async (req, res) => {
  const send = (c, o) => { res.writeHead(c, { "Content-Type": "application/json" }); res.end(JSON.stringify(o)) };
  if ((req.headers.authorization || "") !== "Bearer " + TOKEN || !TOKEN) return send(401, { error: "auth" });
  const url = new URL(req.url, "http://x");
  try {
    if (url.pathname === "/status") return send(200, { connected, registered: !!sock?.authState?.creds?.registered, me, contacts: Object.keys(contacts).length, pairing: !!pairCode, qr: !!lastQR });
    if (url.pathname === "/pair" && req.method === "POST") {
      const { phone } = await body(req); const d = (digitsJid(phone) || "").split("@")[0]; if (!d) return send(400, { error: "nummer" });
      if (connected) return send(200, { connected: true });
      // frische Sitzung: alte, halb gekoppelte Daten weg (Kontakte bleiben), neu verbinden, auf Bereitschaft warten, dann Code holen
      restarting = true; try { sock?.end?.(undefined) } catch {}
      for (const f of fs.readdirSync(DIR)) if (f !== "contacts.json") fs.rmSync(DIR + "/" + f, { recursive: true, force: true });
      await sleep(800); restarting = false; await start();
      for (let i = 0; i < 60 && !lastQR; i++) await sleep(250);
      await sleep(1500); pairCode = await sock.requestPairingCode(d); console.log("Kopplungscode erzeugt"); return send(200, { code: pairCode })
    }
    if (url.pathname === "/status_post" && req.method === "POST") {     // WhatsApp-Status (Story) - nur Jarvis-Konto, nur fuer den Boss sichtbar
      if (MODE !== "bot") return send(403, { error: "nur Jarvis-Konto" });
      if (!connected) return send(503, { error: "nicht verbunden" });
      const { text } = await body(req); if (!text) return send(400, { error: "text" });
      const viewers = [OWNER + "@s.whatsapp.net"];
      const r = await sock.sendMessage("status@broadcast", { text }, { statusJidList: viewers, backgroundColor: "#0b1a2b", font: 3, broadcast: true }); SENT.add(r?.key?.id); console.log("Status gepostet"); return send(200, { ok: true })
    }
    if (url.pathname === "/profile_pic_get") {                          // eigenes Profilbild (nur Jarvis-Konto)
      if (MODE !== "bot") return send(403, { error: "nur Jarvis-Konto" });
      try { const u = await sock.profilePictureUrl(sock.user.id, "image"); const r = await fetch(u); return send(200, { image_b64: Buffer.from(await r.arrayBuffer()).toString("base64") }) }
      catch (e) { return send(404, { error: "kein Profilbild" }) }
    }
    if (url.pathname === "/profile_pic" && req.method === "POST") {
      if (MODE !== "bot") return send(403, { error: "nur Jarvis-Konto" });
      if (!connected) return send(503, { error: "nicht verbunden" });
      const { image_b64 } = await body(req); if (!image_b64) return send(400, { error: "bild" });
      await sock.updateProfilePicture(sock.user.id, Buffer.from(image_b64, "base64")); console.log("Profilbild gesetzt"); return send(200, { ok: true })
    }
    if (url.pathname === "/inbox") { const all = url.searchParams.get("all") === "1", since = Date.now() / 1000 - 48 * 3600; return send(200, INBOX.filter(x => x.ts > since && (all || !x.read))) }
    if (url.pathname === "/voice_notes") return send(200, VOICE.map(({ b64, ...v }) => v))
    if (url.pathname === "/voice_note") { const v = VOICE.find(x => x.id === url.searchParams.get("id")); return v ? send(200, v) : send(404, { error: "weg" }) }
    if (url.pathname === "/mine") { const since = Number(url.searchParams.get("since") || 0); return send(200, MINE.filter(x => x.ts >= since)) }
    if (url.pathname === "/qr") return send(200, { qr: lastQR });
    if (url.pathname === "/contacts") return send(200, findContacts(url.searchParams.get("q") || ""));
    if (url.pathname === "/send" && req.method === "POST") {
      if (!connected) return send(503, { error: "nicht verbunden" });
      const { to, text, audio_b64, seconds, waveform, image_b64, caption, doc_b64, file_name, mimetype } = await body(req); if (!to || !(text || audio_b64 || image_b64 || doc_b64)) return send(400, { error: "to/text" });
      const jid = await resolve(to); if (!jid) return send(404, { error: "kontakt nicht gefunden" }); if (jid.ambiguous) return send(409, { error: "mehrdeutig", options: jid.ambiguous });
      if (doc_b64) { const rd = await sock.sendMessage(jid, { document: Buffer.from(doc_b64, "base64"), fileName: file_name || "datei.txt", mimetype: mimetype || "text/plain" }); SENT.add(rd?.key?.id); return send(200, { ok: true }) }
      if (image_b64) { const ri = await sock.sendMessage(jid, { image: Buffer.from(image_b64, "base64"), caption: caption || undefined }); SENT.add(ri?.key?.id); console.log("Bild gesendet an " + jid); return send(200, { ok: true }) }
      if (audio_b64) {
        // wie Knopf gedrueckt halten: erst "nimmt Audio auf ...", dann Sprachnachricht (ptt) mit Wellenform
        try { await sock.presenceSubscribe(jid) } catch {}
        await sock.sendPresenceUpdate("recording", jid); await sleep(Math.min(7000, Math.max(1500, (seconds || 3) * 600))); await sock.sendPresenceUpdate("paused", jid);
        const r1 = await sock.sendMessage(jid, { audio: Buffer.from(audio_b64, "base64"), mimetype: "audio/ogg; codecs=opus", ptt: true, seconds: Math.round(seconds || 0), waveform: waveform ? new Uint8Array(waveform) : undefined }); SENT.add(r1?.key?.id);
        console.log("Sprachnachricht an", jid); return send(200, { ok: true, jid })
      }
      if (MODE === "bot") { try { await sock.sendPresenceUpdate("composing", jid); await sleep(Math.min(1500, 300 + text.length * 8)); await sock.sendPresenceUpdate("paused", jid) } catch {} }
      const r2 = await sock.sendMessage(jid, { text }); SENT.add(r2?.key?.id); console.log("gesendet an", jid); return send(200, { ok: true, jid, message_id: r2?.key?.id })
    }
    send(404, { error: "?" });
  } catch (e) { console.error(e); send(500, { error: String(e.message || e).slice(0, 200) }) }
}).listen(PORT, "127.0.0.1");
start();
