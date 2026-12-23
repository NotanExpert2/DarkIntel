# DarkIntel

**Which claims in a digital intelligence report can you independently reproduce?**

DarkIntel helps reviewers compare a report with the original request, check whether the timeline adds up, and look for independent public records. It produces a local HTML report and a machine-readable record of each check. A second reviewer can re-run the source parsers on the saved responses offline.

Use it to ask a precise question about a field, a timestamp or a source. A matching network record alone cannot establish who held a device, accessed a site or visited a location.

[Try the demo](#try-the-demo) · [Review a report](#review-a-report) · [Check public records](#check-public-records) · [Verify an export](#verify-an-export)

## Try the demo

Run from a Linux terminal with Git, Python 3.10 or newer, and system time zone data. No Python packages, accounts or API keys are required. After the download, the demo runs offline.

```sh
git clone https://github.com/NotanExpert2/DarkIntel.git
cd DarkIntel
python3 -m darkintel check examples/demo.json
python3 -m darkintel report examples/demo.json -o out/demo
python3 -m darkintel verify out/demo
```

Open **`out/demo/report.html`** in your browser. On a Linux desktop you can use `xdg-open out/demo/report.html`. Each export needs a new directory to preserve earlier results.

### What to look for

In the [fictional library exercise](examples/demo.json), a reviewer requests activity from 10:00 to 11:30 local time. The report gives two estimated times and five reported hits.

| Observation | What to ask |
| --- | --- |
| The requester supplied the alias. It also matches the email username. | Which independent source connects either field to the profile? |
| The first window runs from 10:53 to 11:17 and the second from 11:13 to 11:33. | Do any of the five hits appear in both windows? |
| The second window ends three minutes after the requested cutoff. | What were the actual timestamps? Did any hit fall outside the request? |

The overlap alone does **not** show double counting. The export retains the reported totals and lists the original records needed to resolve each question.

## Review a report

1. Make a working copy of the demo **outside the repository**. Transcribe the fields you want to test into JSON. DarkIntel does not read PDFs or images.
2. Put the original request in `inputs.identifiers` and the vendor's statements in `claims.identifiers`, `claims.markers` and `claims.events`. Use `where` for the source page or section. Use short profile labels when names are unnecessary.
3. Set `case.timezone` to an IANA time zone. Enter time windows in `case.asks`. Use ISO timestamps with explicit offsets around daylight saving changes. Each event can include `time`, `plus_minus_min`, `hits`, and a `profile` array of identifiers.
4. Run `check` first. Review the transcription and the original report side by side. Use `report` at any point to export the local findings.

Identifier types include `alias`, `account_id`, `email`, `phone`, `name`, `address`, `dob`, `url`, `ip`, `mac` and `oui`. Store values as strings. Use the same `person` ID across rows that refer to the same profile and declare each ID in `people`. Matching fields can come from the same underlying record.

## Check public records

Only **`run`** makes network requests. **`plan`** previews them locally. The [public archive exercise](examples/public.json) checks an example homepage against a deliberately fictional server IP. It illustrates how to run the comparison without submitting any personal identifiers.

```sh
python3 -m darkintel plan examples/public.json --probes archive,crawl -v
```

Read the destinations and query parameters before proceeding. If you want to contact the listed services, run the following commands and type `yes` at the prompt.

```sh
python3 -m darkintel run examples/public.json --probes archive,crawl
python3 -m darkintel report examples/public.json -o out/public
```

| Source | What leaves the computer | What a result can support |
| --- | --- | --- |
| `archive` | Homepage and applicable UTC year range to the Wayback index, with up to 10 pages | Whether the returned index lists a successful capture for that URL |
| `crawl` | Homepage and collection ID to Common Crawl, then up to four archived record requests | Server IP, response status and time observed by a crawler. The comparison IP stays local. |
| `ipreg` | A public IP to RDAP and possibly a regional registry | Current registered range and holder, when available. Use `network_holder` for label comparison. |
| `bssid` | A fixed request for the IEEE MA-L list. Prefix matching runs locally. | A prefix assignment, when available. Use `vendor` for label comparison. This does not locate an access point. |

- The default source is `bssid` and it needs a MAC or OUI claim. Select other sources with `--probes`.
- An IP or URL requires `"search": true` on the claim. A matching input or an explicit `"search": false` blocks submission of that normalized identifier. Only HTTP(S) homepages are eligible. Paths, credentials, query strings and fragments are excluded from online checks.
- For `archive`, the incident and event timestamps determine the years. Without dates the query has no year filter. For `crawl`, set `collection` to a specific [Common Crawl index](https://index.commoncrawl.org/). Add `reported_ip` to compare a server address locally.
- Services can log your IP, query and request time. Use only public infrastructure identifiers you are authorized to submit. Do not put sensitive data in hostnames. The program connects directly to the listed providers and never requests the reported homepage itself.
- A missing match applies only to the records returned. An error or incomplete response leaves the question open. A run with incomplete coverage exits with code 2 and retains its responses for review.

## Verify an export

Keep the original input and the printed manifest SHA-256 digest separately from the export. Use the same DarkIntel version to regenerate the report. Replace the placeholder below with your saved digest.

```sh
python3 -m darkintel verify out/public --sha256 YOUR_SAVED_DIGEST --reanalyze --case examples/public.json
```

`verify` checks the JSON, regenerated HTML, manifest and raw response files. Without a separately saved digest, it checks internal consistency only. `--reanalyze` needs an export from a source run and the unchanged input file. It rechecks source findings offline. These checks cannot establish whether the source was accurate or complete.

By default, `report` uses the latest completed run for the exact input file. To combine runs, add `--run 1,2` using your own run IDs. Each source comes from the latest selected run that queried it.

## Keep reviews private

The terminal, local database, HTML, JSON and raw responses may contain sensitive values. Files are **not encrypted** by DarkIntel. Keep them in protected storage. The default database directory is `~/.local/share/darkintel-review` unless `XDG_DATA_HOME` is set. To choose a private directory, put `--data /path/to/private-directory` before the subcommand and reuse it for subsequent commands.

**Use fictional examples only in public issues and pull requests.** Never upload a report, working input, database, screenshot of real results, or response bundle. To report a bug, include your Python version, DarkIntel version and a minimal invented example.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

Tests use synthetic responses and run offline. They cover consent, clock changes, request boundaries, registry matching, archive records, combined reviews, replay and tamper detection.
