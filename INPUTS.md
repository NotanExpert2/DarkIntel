# What to enter

Start with the original request, including attachments or later information supplied to the vendor, and the complete returned report. In **Library demo** choose **Edit copy**, replace the invented entries and save a new JSON file in a private folder. **New review** opens a blank template. Transcribe only the fields you need. PDF and image import are unavailable.

## 1. Original request

- **Time and scope** — Enter the stated time zone in `case.timezone`, the event date and time in `case.incident_time` if known, and each requested interval in `case.asks` with its own `start` and `end`. Preserve the original precision. Use a zone like `Europe/London` and ISO times like `2023-06-14T11:05:00+01:00`. Do not guess a missing time or zone.
- **Information already known** — Put each supplied identifier in `inputs.identifiers`. Use `type`, `value`, an optional `person` and a `where` citation. Define profile IDs such as `P1` in `people` and reuse them consistently. Aliases, email addresses, phone numbers, MAC addresses and other identifiers can be compared locally.
- **If the request is missing** — Leave `inputs.identifiers` empty and document that limitation. You can still check report consistency. You cannot tell which fields the vendor learned independently.

## 2. Returned report

- **Report details** — Use `case.report.created` for the report date. Enter each reported field in `claims.identifiers`, including fields repeated from the request. Record the report page or table under `where`. Keep a changed phone, alias or device as its own entry. A different value alone does not prove a mistake.
- **Equipment** — If available, enter the reported router or access point in `claims.devices` with `mac`, `vendor`, `ssid`, `active` and `where`. Keep the client device and access point distinct.
- **Event table** — Copy each row once to `claims.events`. Enter its center `time`, stated tolerance in `plus_minus_min`, reported total in `hits`, original `where` and all listed identifiers in `profile`. For one shared total, keep the profiles together. Never split a total equally or repeat it for each profile. Avoid duplicating a row that appears in overlapping screenshots.

For example, this single fictional row reports three hits within twelve minutes of 11:05. Declare profile K in `people` first.

```json
{
  "time": "2023-06-14T11:05:00+01:00",
  "plus_minus_min": 12,
  "hits": 3,
  "where": "Activity A",
  "profile": [{"type": "alias", "value": "paperplane", "person": "K"}]
}
```

## 3. Optional public records

Use **Archive demo** to see an example. In `claims.markers`, enter only public infrastructure you can disclose. Set `search` to `true` only for a URL or IP that may be sent to a public service. Review the preview and confirm the request.

- **Wayback** — Enter a homepage with its scheme and use the dates above to select years. A capture shows what a crawler saw.
- **Common Crawl** — Add a `collection` ID from the relevant period and the vendor's `reported_ip` to that URL claim. The IP comparison runs locally. A matching server is insufficient to identify a visitor.
- **IP registration** — Enter a public IP and optional `network_holder` to compare the current registry label. A current assignment alone cannot establish historical ownership.
- **Hardware prefix** — A MAC or six-digit hexadecimal `oui` lets the app check a public manufacturer assignment locally. This cannot locate a router.

A matching original input or an explicit denial blocks sending that URL or IP. Keep personal identifiers out of hostnames. No name, home address, credentials or private report upload is required for these checks.

## 4. What would independently verify an event?

Ask for an original record for each reported hit with its source, client identifier, access point identifier, timestamp and UTC offset, precision, and connection outcome. Ask how the vendor linked the device to the account, the access point to the location at that time, and how it counted retries or shared totals. Compare these with independent contemporaneous records where available.

DarkIntel cannot reconstruct these missing records or determine who was physically present from public references. Review raw records separately. Keep an unsupported claim open. A missing public match alone cannot establish that a claim was false.
