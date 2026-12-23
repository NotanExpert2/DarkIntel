# Your first review

You can start with a single claim. Have the returned report handy. The original request helps separate information the requester supplied from information the reviewer can check independently.

**Try the fictional demo** to see an example. The report states a total of six hits. Its complete rows show three and two. Only the sum is wrong. The two event claims still need original records.

## 1. Open a report or enter a claim

- **Text PDF** — Drop one unlocked PDF into the window. Choose **Vendor report** or **Original request**. Select a suggestion to see its source excerpt. Check only the entries you want to keep. Click **Continue to review**.
- **Scans, screenshots or missing fields** — Choose **New review** for a blank form. Under **Report claims**, click **Add claim**. For a sentence, choose **Other claim**. For a field, select its type. Add the page or section.
- **Existing review** — Open your saved review file. If you open another PDF, choose whether to add it to a copy of this review. Use **Edit review** to add entries by hand. Each save needs a new filename.

PDF suggestions can include email addresses, common US phone formats, device addresses, IPv4 addresses, web homepages and some single-line event rows. DarkIntel does not read images or automatically associate fields with people. Review the original pages for omissions, repeated rows and misread columns. Dates with slashes use month/day/year. Split files larger than 32 MB, 120 pages or 800 suggestions.

## 2. Check the four tabs

1. **Review details** — Give the review a title. For times, select the report's local zone, such as Europe/London. Enter the incident time and requested time ranges if available. Use 2025-07-18 14:30 or 07/18/2025 2:30 PM. Around a clock change use an explicit offset such as 2025-10-26T01:15:00+01:00. If the zone is unknown, leave timed rows out and document the uncertainty as a separate claim.
2. **Original request** — Enter what was already supplied, including relevant attachments. You can save this first, then open the returned PDF. If the request is missing, leave this blank. You cannot tell which fields the vendor learned independently.
3. **Report claims** — Enter each statement separately, including repetitions. Reuse short labels such as P1 to link fields. Keep an infrastructure claim separate from any claim about who used it. Enter the site and reported server IP together to check that pairing. Use a separate claim for a person's visit.
4. **Events** — Copy each row once. Include the date, local time, minutes on either side, reported total and page. Check which fields share the row. Never split a shared count equally. Enter a stated sum only when the report explicitly adds these rows. Confirm completeness only after checking every row. A unique-event count is a different quantity.

Select **Save and open**. Choose a new file in a private folder. The app saves the review as JSON for you.

## 3. Read the results

Select a label to filter. Double-click a row to see the source, page and next step. Choose **Edit review at this entry** to return to the relevant tab. Double-click the entry to change it.

- **Supported** — Evidence agrees with this precise claim.
- **Unsupported** — The available records do not back the claim. This includes a repeated input with no independent support.
- **Wrong** — A complete sum disagrees with the stated total, or a reviewer cites a record directly contradicting this claim.
- **Unclear** — A check is pending, failed, incomplete or conflicting, or the record cannot establish the stated time.

Under **Independent evidence**, you can record your assessment of an original source. Cite the record, explain what it shows and confirm it covers the same fact and time. DarkIntel labels this as reviewer evidence. The software cannot authenticate that source for you.

## 4. Optional public records

Choose **Check public records → Use available checks**. Read the outgoing requests. Only confirm if you have permission to disclose each value. Services may log your IP and query. The PDF stays local.

- **Wayback Machine** checks a public homepage. The incident and event years limit the search when available.
- **Common Crawl** checks a homepage in a specific collection. Enter the collection for the relevant period and the reported server IP. The IP comparison runs locally.
- **IP registration** checks a public IP and optional registered organization. Current assignments can change.
- **Hardware prefixes** downloads a public manufacturer list for local comparison. It cannot locate a router.

Allow eligible public IPs and homepages in the lookup preview during import or when editing an entry. A matching original input or explicit denial blocks that query. Avoid personal identifiers in hostnames. After editing, run the desired checks again for the new file.

## 5. Export and verify

Choose **Export PDF**, select a private parent folder and click **Open PDF**. Keep the full export folder, the unchanged input and the manifest digest. Save the digest separately. Use **Verify export** to check for changes. Review files and exports are not encrypted by DarkIntel.

To verify a claimed connection, seek the original source record for each hit, the client and access point identifiers, timestamp and offset, precision, connection outcome and basis for each profile or location link. A crawler capture cannot establish a person's visit.

## Optional file format

The form writes supplied fields to `inputs.identifiers`, report fields to `claims.identifiers` and event rows to `claims.events`. Older saved reviews can also include `claims.markers`, `claims.devices` and `claims.frequented`. The examples contain only invented training data.
