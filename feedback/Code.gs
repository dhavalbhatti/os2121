// Deploy privately owned source as a web app. Configure the destination in Script Properties.
function doPost(e) {
  const answer = (body) => ContentService.createTextOutput(JSON.stringify(body))
    .setMimeType(ContentService.MimeType.JSON);
  const source = e && e.postData && e.postData.contents;
  if (!source || source.length > 28000) return answer({received:false});
  let report;
  try { report = JSON.parse(source); } catch (_) { return answer({received:false}); }
  if (!report || typeof report.id !== 'string' || !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(report.id)
      || !['Bug report','Suggestion'].includes(report.kind) || typeof report.message !== 'string'
      || report.message.length < 3 || report.message.length > 5000
      || typeof report.version !== 'string' || !/^[0-9][0-9A-Za-z.+~-]{0,30}$/.test(report.version)) return answer({received:false});
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(2500)) return answer({received:false});
  try {
    const props = PropertiesService.getScriptProperties();
    const dest = props.getProperty('OS2121_INBOX');
    if (!dest) return answer({received:false});
    const now = Date.now();
    // Persist receipts for seven days. Each entry is its own bounded property.
    const key = 'receipt.' + report.id;
    if (props.getProperty(key)) return answer({received:true,id:report.id});
    const state = props.getProperties();
    const since = now - 3600000;
    let recent = 0;
    for (const [name, stamp] of Object.entries(state)) {
      if (!name.startsWith('receipt.')) continue;
      if (Number(stamp) >= since) recent++;
      if (Number(stamp) < now - 7 * 86400000) props.deleteProperty(name);
    }
    if (recent >= 20 || MailApp.getRemainingDailyQuota() < 1) return answer({received:false});
    MailApp.sendEmail({to:dest, subject:'[OS2121] ' + report.kind + ' · ' + report.version,
        body:report.message + '\n\nOS2121 ' + report.version + '\nReport ID ' + report.id});
    props.setProperty(key, String(now));
    return answer({received:true,id:report.id});
  } finally { lock.releaseLock(); }
}
