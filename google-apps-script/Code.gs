/**
 * MYD Divar Chat Sync — atomic Google Sheets ingestion gateway.
 * Bind this script to the target spreadsheet.
 * Store SYNC_TOKEN in Script Properties; deploy as a Web App.
 */
const SHEETS = {
  Chats: ["chat_id", "ad_id", "contact_name", "last_message_at", "metadata_json", "updated_at"],
  Messages: ["message_key", "chat_id", "message_id", "ad_id", "sender_id", "sender_name", "direction", "text", "timestamp", "attachment", "identity_quality", "first_seen_at", "display_time", "timestamp_quality"],
  Ads: ["ad_id", "chat_id", "metadata_json", "updated_at"],
  Contacts: ["contact_key", "chat_id", "contact_name", "metadata_json", "updated_at"],
  SyncLog: ["run_id", "source", "started_at", "finished_at", "chats_received", "messages_received", "messages_inserted", "status"]
};

function doPost(e) {
  let body;
  try {
    body = JSON.parse((e && e.postData && e.postData.contents) || "{}");
  } catch (_) {
    return json_({ok:false, error:"invalid_json"});
  }
  const expected = PropertiesService.getScriptProperties().getProperty("SYNC_TOKEN");
  if (!expected || !constantTimeEqual_(expected, String(body.auth_token || ""))) {
    return json_({ok:false, error:"unauthorized"});
  }
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(25000)) return json_({ok:false, error:"gateway_busy"});
  try {
    if (body.schema_version !== 1 || !body.run_id || !body.source) {
      return json_({ok:false, error:"invalid_payload"});
    }
    const spreadsheetId = PropertiesService.getScriptProperties().getProperty("SPREADSHEET_ID");
    if (!spreadsheetId) return json_({ok:false, error:"spreadsheet_id_not_configured"});
    const ss = SpreadsheetApp.openById(spreadsheetId);
    Object.keys(SHEETS).forEach(name => ensureSheet_(ss, name, SHEETS[name]));

    const messageSheet = ss.getSheetByName("Messages");
    const existing = new Set();
    const last = messageSheet.getLastRow();
    if (last > 1) {
      messageSheet.getRange(2, 1, last - 1, 1).getValues()
        .forEach(row => existing.add(String(row[0])));
    }

    const now = new Date().toISOString();
    const incoming = Array.isArray(body.messages) ? body.messages : [];
    const headers = messageSheet.getRange(1, 1, 1, messageSheet.getLastColumn())
      .getValues()[0].map(value => String(value));
    const rows = [];
    for (let i = 0; i < incoming.length; i++) {
      const m = incoming[i];
      if (!m || !m.message_key || !m.chat_id || !m.timestamp) {
        return json_({ok:false, error:"invalid_message", index:i});
      }
      const key = String(m.message_key);
      if (existing.has(key)) continue;
      existing.add(key);
      const values = {
        message_key:key, chat_id:m.chat_id, message_id:m.message_id || "",
        ad_id:m.ad_id || "", sender_id:m.sender_id || "", sender_name:m.sender_name || "",
        direction:m.direction || "", text:m.text || "", timestamp:m.timestamp,
        attachment:m.attachment || "", identity_quality:m.identity_quality || "native",
        first_seen_at:now, display_time:m.display_time || "",
        timestamp_quality:m.timestamp_quality || "unknown"
      };
      rows.push(headers.map(header =>
        Object.prototype.hasOwnProperty.call(values, header) ? values[header] : ""
      ));
    }
    if (rows.length) {
      messageSheet.getRange(messageSheet.getLastRow() + 1, 1, rows.length, headers.length)
        .setValues(rows);
      SpreadsheetApp.flush();
    }
    upsertChats_(ss.getSheetByName("Chats"), body.chats || [], now);
    ss.getSheetByName("SyncLog").appendRow([body.run_id, body.source, body.started_at || "", now,
      (body.chats || []).length, incoming.length, rows.length, "success"]);
    return json_({ok:true, run_id:body.run_id, messages_received:incoming.length, messages_inserted:rows.length});
  } catch (err) {
    return json_({ok:false, error:String(err && err.message || err)});
  } finally {
    lock.releaseLock();
  }
}

/** Append newly introduced headers without moving existing columns or data. */
function ensureSheet_(ss, name, headers) {
  let sh = ss.getSheetByName(name);
  if (!sh) sh = ss.insertSheet(name);
  const lastColumn = sh.getLastColumn();
  if (sh.getLastRow() === 0 || lastColumn === 0) {
    sh.getRange(1, 1, 1, headers.length).setValues([headers]);
    return;
  }
  const current = sh.getRange(1, 1, 1, lastColumn).getValues()[0].map(value => String(value));
  headers.forEach(header => {
    if (current.indexOf(header) === -1) {
      current.push(header);
      sh.getRange(1, current.length).setValue(header);
    }
  });
}

function upsertChats_(sheet, chats, now) {
  if (!chats.length) return;
  const last = sheet.getLastRow();
  const ids = new Map();
  if (last > 1) sheet.getRange(2, 1, last - 1, 1).getValues()
    .forEach((r, i) => ids.set(String(r[0]), i + 2));
  chats.forEach(c => {
    if (!c || !c.chat_id) return;
    const existingRow = ids.get(String(c.chat_id));
    const previous = existingRow
      ? sheet.getRange(existingRow, 1, 1, SHEETS.Chats.length).getValues()[0]
      : ["", "", "", "", "{}", ""];
    const metadata = c.metadata && Object.keys(c.metadata).length
      ? JSON.stringify(c.metadata) : (previous[4] || "{}");
    const row = [c.chat_id, c.ad_id || previous[1], c.contact_name || previous[2],
      c.last_message_at || previous[3], metadata, now];
    if (existingRow) sheet.getRange(existingRow, 1, 1, row.length).setValues([row]);
    else {
      sheet.appendRow(row);
      ids.set(String(c.chat_id), sheet.getLastRow());
    }
  });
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
