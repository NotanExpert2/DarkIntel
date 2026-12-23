# DarkIntel

**Which claims in a digital intelligence report can you independently reproduce?**

DarkIntel helps reviewers compare a report with the original request, check whether the timeline adds up, and look for independent public records. It produces a local HTML report and a machine-readable record of each check. A second reviewer can re-run the source parsers on the saved responses offline.

Use it to ask a precise question about a field, a timestamp or a source. A matching network record alone cannot establish who held a device, accessed a site or visited a location.

[Windows](#windows-desktop-app) · [Linux](#linux-desktop-app) · [Input guide](INPUTS.md) · [Try the demo](#try-the-demo) · [Review a report](#review-a-report) · [Check public records](#check-public-records) · [Verify an export](#verify-an-export)

## Windows desktop app

[**Download Windows installer (.exe)**](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-windows-x64-setup.exe) · [**Portable ZIP**](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-windows-x64-portable.zip) · [Build status](https://github.com/NotanExpert2/DarkIntel/actions/workflows/linux.yml)

For 64-bit Windows 10 or 11 on an Intel or AMD PC, download the **windows-x64-setup.exe** installer. Run it under your own Windows account, then launch **DarkIntel** from Start. The installer does not request administrator privileges.

For a portable copy, download **windows-x64-portable.zip**, select **Extract All** and open **DarkIntel.exe**. Keep the entire extracted folder together. Python, Qt and time zone data are included. The portable app still saves its review database under your Windows profile.

The Windows binaries are unsigned. Follow your organization's software policy. You can compare the result of `Get-FileHash .\DarkIntel-0.6.1-windows-x64-setup.exe -Algorithm SHA256` with [SHA256SUMS](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/SHA256SUMS) on the release page.

Open **Input guide** in the sidebar to see [which records to transcribe](INPUTS.md). Use **Library demo → Edit copy** to save a private working file. Use the **Archive demo** for optional public checks. Your selections require confirmation before transmission.

## Linux desktop app

[**Download DarkIntel for Linux**](https://github.com/NotanExpert2/DarkIntel/releases/latest) · [Check the build](https://github.com/NotanExpert2/DarkIntel/actions/workflows/linux.yml)

| Computer | Installer for Ubuntu | Portable archive |
| --- | --- | --- |
| NVIDIA DGX Spark or another ARM64 desktop | [linux-arm64.deb](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-linux-arm64.deb) | [linux-arm64.tar.gz](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-linux-arm64.tar.gz) |
| Intel or AMD 64-bit PC | [linux-amd64.deb](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-linux-amd64.deb) | [linux-amd64.tar.gz](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/DarkIntel-0.6.1-linux-amd64.tar.gz) |

Choose the installer for your computer, or use the portable archive if you prefer to run without installing. The packages target Ubuntu 22.04 and newer. The desktop bundles Python and Qt. You do not need a Python environment, an account or a GPU. The GitHub source ZIP is for development.

1. Open the downloaded **.deb** in your software installer, select **Install**, then open **DarkIntel** from Applications. Alternatively, extract the entire **.tar.gz** and open the **DarkIntel** executable inside the extracted folder. Keep `_internal` beside it. The portable version needs standard Linux desktop libraries, including `libxcb-shape0`. The Ubuntu installer declares these dependencies for you.
2. Start with the fictional **Library demo**. Review the findings, compare the windows on the timeline, and select **Export report**. Save the displayed digest separately.
3. Use **Edit copy** to adapt an example, **New review** to start with a blank JSON template, or **Open JSON** to load an existing transcription. PDF and image import are not supported.
4. To try optional online checks, choose **Archive demo → Public records**. Select a source, inspect the request URLs, then choose **Review and send**. Nothing is submitted until you confirm. The latest completed run for this exact input appears in your export.
5. **Verify export** checks a saved folder. To replay its source findings, load the original JSON first.

![DarkIntel desktop showing the fictional library exercise](packaging/overview.png)

### Installation from a terminal

If your file manager has no software installer, open a terminal in the download folder. For example, on an ARM64 Ubuntu machine with the 0.6.1 installer, run the following commands.

```sh
sudo apt install ./DarkIntel-0.6.1-linux-arm64.deb
darkintel-desktop
```

For Intel or AMD change `arm64` to `amd64`. To check a download, compare its `sha256sum` with the entry in [SHA256SUMS](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.6.1/SHA256SUMS). Remove the installed app with `sudo apt remove darkintel-desktop`. This leaves your private review files in place.

## Try the demo

The command-line interface is also available. On Windows run `.\DarkIntelCLI.exe` from the app folder in PowerShell. Use `darkintel-desktop --cli` in place of `python3 -m darkintel` with your own JSON paths, or follow the source checkout instructions below.

Run the source version from a Linux terminal with Git, Python 3.10 or newer, and system time zone data. No Python packages, accounts or API keys are required. After the download, the demo runs offline.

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

In the CLI, only **`run`** makes network requests. **`plan`** previews them locally. The [public archive exercise](examples/public.json) checks an example homepage against a deliberately fictional server IP. It illustrates how to run the comparison without submitting any personal identifiers.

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

The terminal, local database, HTML, JSON and raw responses may contain sensitive values. Files are **not encrypted** by DarkIntel. Keep them in protected storage. Windows stores reviews in `%LOCALAPPDATA%\darkintel-review`. Removing the program leaves these files in place. On Linux the default database directory is `~/.local/share/darkintel-review` unless `XDG_DATA_HOME` is set. To choose a private directory, put `--data /path/to/private-directory` before the subcommand and reuse it for subsequent commands.

**Use fictional examples only in public issues and pull requests.** Never upload a report, working input, database, screenshot of real results, or response bundle. To report a bug, include your Python version, DarkIntel version and a minimal invented example.

## Build the desktop from source

On Windows x64, use PowerShell 7, Inno Setup 6 and a fresh Python 3.13 environment. Run these commands in the repository root. Select a new output location for confidential reviews and avoid shared folders.

```powershell
python -m pip install "setuptools==80.9.0" "pyinstaller==6.16.0" "PySide6-Essentials==6.8.0.2" "tzdata==2026.6"
python -m unittest discover -s tests -v
./packaging/build-windows.ps1
```

The Windows build produces an installer and a portable ZIP in `dist`. Use Linux on the target processor with Python 3.10–3.12, a virtual environment, the Qt desktop system libraries and Debian packaging tools. The [release workflow](.github/workflows/linux.yml) lists the exact Ubuntu build steps. From the repository root run the following commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'setuptools==80.9.0' 'pyinstaller==6.16.0' 'PySide6-Essentials==6.8.0.2'
python -m darkintel.desktop --self-test
python -m darkintel.desktop
bash packaging/build-linux.sh
```

The build creates a portable archive and Debian installer under `dist/`. Bundles include the two fictional examples and dynamically linked Qt libraries. See [third-party notices](packaging/NOTICE.txt). Desktop tests run when the optional Qt dependencies are installed.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

Tests use synthetic responses and run offline. They cover consent, clock changes, request boundaries, registry matching, archive records, combined reviews, replay and tamper detection.
