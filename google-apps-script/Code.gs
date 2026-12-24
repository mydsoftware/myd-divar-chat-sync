/**
 * MYD Divar Chat Sync — atomic Google Sheets ingestion gateway.
 * Deploy as Web App. Store SYNC_TOKEN in Script Properties.
 * Execute as spreadsheet owner; restrict deployment access as tightly as possible.
 */
const SHEETS = {
  Chats: ["chat_id", "ad_id", "contact_name", "last_message_at", "metadata_json", "updated_at"],
  Messages: ["message_key", "chat_id", "message_id", "ad_id", "sender_id", "sender_name", "direction", "text", "timestamp", "attachment", "identity_quality", "first_seen_at"],
  Ads: ["ad_id", "chat_id", "metadata_json", "updated_at"],
  Contacts: ["contact_key", "chat_id", "contact_name", "metadata_json", "updated_at"],
  SyncLog: ["run_id", "source", "started_at", "finished_at", "chats_received", "messages_received", "messages_inserted", "status"]
};

function doPost(e) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(25000)) return json_({ok:false, error:"gateway_busy"});
  try {
    const token = PropertiesService.getScriptProperties().getProperty("SYNC_TOKEN");
    const auth = (e && e.parameter && e.parameter.token) || bearer_(e);
    if (!token || !constantTimeEqual_(token, auth)) return json_({ok:false, error:"unauthorized"});

    const body = JSON.parse((e.postData && e.postData.contents) || "{}");
    if (body.schema_version !== 1 || !body.run_id || !body.source) {
      return json_({ok:false, error:"invalid_payload"});
    }
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    if (!ss) return json_({ok:false, error:"spreadsheet_not_bound"});

    Object.keys(SHEETS).forEach(name => ensureSheet_(ss, name, SHEETS[name]));
    const messageSheet = ss.getSheetByName("Messages");
    const existing = new Set();
    const last = messageSheet.getLastRow();
    if (last > 1) {
      messageSheet.getRange(2, 1, last - 1, 1).getValues().forEach(row => existing.add(String(row[0])));
    }

    const now = new Date().toISOString();
    const incoming = Array.isArray(body.messages) ? body.messages : [];
    const rows = [];
    incoming.forEach(m => {
      if (!m || !m.message_key || !m.chat_id || !m.timestamp) return;
      const key = String(m.message_key);
      if (existing.has(key)) return;
      existing.add(key);
      rows.push([key, m.chat_id, m.message_id || "", m.ad_id || "", m.sender_id || "",
        m.sender_name || "", m.direction || "", m.text || "", m.timestamp,
        m.attachment || "", m.identity_quality || "native", now]);
    });
    if (rows.length) {
      messageSheet.getRange(messageSheet.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
      SpreadsheetApp.flush();
    }

    upsertChats_(ss.getSheetByName("Chats"), body.chats || [], now);
    const log = ss.getSheetByName("SyncLog");
    log.appendRow([body.run_id, body.source, body.started_at || "", now,
      (body.chats || []).length, incoming.length, rows.length, "success"]);
    return json_({ok:true, run_id:body.run_id, messages_received:incoming.length, messages_inserted:rows.length});
  } catch (err) {
    return json_({ok:false, error:String(err && err.message || err)});
  } finally {
    lock.releaseLock();
  }
}

function ensureSheet_(ss, name, headers) {
  let sh = ss.getSheetByName(name);
  if (!sh) sh = ss.insertSheet(name);
  if (sh.getLastRow() === 0) sh.getRange(1, 1, 1, headers.length).setValues([headers]);
}

function upsertChats_(sheet, chats, now) {
  if (!chats.length) return;
  const last = sheet.getLastRow();
  const ids = new Map();
  if (last > 1) sheet.getRange(2, 1, last - 1, 1).getValues().forEach((r, i) => ids.set(String(r[0]), i + 2));
  chats.forEach(c => {
    if (!c || !c.chat_id) return;
    const row = [c.chat_id, c.ad_id || "", c.contact_name || "", c.last_message_at || "",
      JSON.stringify(c.metadata || {}), now];
    const existingRow = ids.get(String(c.chat_id));
    if (existingRow) sheet.getRange(existingRow, 1, 1, row.length).setValues([row]);
    else {
      sheet.appendRow(row);
      ids.set(String(c.chat_id), sheet.getLastRow());
    }
  });
}

function bearer_(e) {
  // Apps Script Web Apps do not consistently expose arbitrary Authorization headers.
  // Use ?token=... only over HTTPS; consider a dedicated proxy if URL leakage is unacceptable.
  return (e && e.parameter && e.parameter.token) || "";
}
function constantTimeEqual_(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
