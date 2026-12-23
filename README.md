# DarkIntel

Check an intelligence report one claim at a time. Drop in a text PDF or enter a claim by hand. DarkIntel shows **what the report says, the result and why**. Double-click a claim for its source and what to check next.

[Windows installer](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-windows-x64-setup.exe) · [Linux for Intel/AMD](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-amd64.deb) · [Linux for DGX Spark / ARM64](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-arm64.deb) · [Portable builds and checksums](https://github.com/NotanExpert2/DarkIntel/releases/latest)

![DarkIntel results for the fictional library exercise](packaging/overview.png)

## Your first review

1. Choose **Try the fictional demo**. Select **Wrong** to see why a stated sum of six fails when the two rows add up to five. Select **Show all** to see why those events still need original records.
2. Open a local text PDF or choose **New review**. For PDFs, pick the document type and check each suggestion against the original. Enter other claims by hand. Use **Original request** for values the requester supplied. Pick a local time zone before adding events. The [input guide](INPUTS.md) walks through each field.
3. Choose **Save and open** to create a private review file. No JSON editing is required. Select a result to filter, search the table or double-click a row for its source. **Timeline** and **Source details** show the supporting checks.
4. Optionally open **Check public records → Use available checks**. Review destinations and values before confirming. The PDF stays on your computer. The **Archive demo** lets you try a public query with a fictional example.
5. Choose **Export PDF**. The new folder includes **Summary.pdf**, a detailed HTML report, JSON, a manifest and the available source responses. Keep the folder private and save the displayed digest separately.

| Result | Meaning |
| --- | --- |
| **Supported** | Evidence agrees with the specific claim, such as a recorded server address in an archived response. |
| **Unsupported** | The available records do not back the claim. A repeated input or an absent match cannot establish that a claim is false. |
| **Wrong** | The complete entered rows contradict their stated sum, or a reviewer documents a direct contradiction for the same fact and period. |
| **Unclear** | A check is pending, incomplete, unsuccessful or conflicting, or the timing cannot be established. |

Reviewer assessments require a citation, an explanation and confirmation of scope. They are labeled separately. A matching public record cannot establish who held a device, visited a website or was physically present.

**PDF limits** — Import suggests fields and some single-line event rows from selectable text. Review the source excerpt and fill in any missing claims. Scans and screenshots need manual entry. The app does not automatically interpret the full narrative. See the [input guide](INPUTS.md) for size limits and examples.

## Windows desktop app

[**Download Windows installer (.exe)**](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-windows-x64-setup.exe) · [**Portable ZIP**](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-windows-x64-portable.zip) · [Build status](https://github.com/NotanExpert2/DarkIntel/actions/workflows/linux.yml)

For 64-bit Windows 10 or 11 on an Intel or AMD PC, download the **windows-x64-setup.exe** installer. Run it under your own Windows account, then launch **DarkIntel** from Start. The installer does not request administrator privileges.

For a portable copy, download **windows-x64-portable.zip**, select **Extract All** and open **DarkIntel.exe**. Keep the entire extracted folder together. Python, Qt and time zone data are included. The portable app still saves its review database under your Windows profile.

The Windows binaries are unsigned. Follow your organization's software policy. You can compare the result of `Get-FileHash .\DarkIntel-0.7.0-windows-x64-setup.exe -Algorithm SHA256` with [SHA256SUMS](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/SHA256SUMS) on the release page.

## Linux desktop app

[**Download DarkIntel for Linux**](https://github.com/NotanExpert2/DarkIntel/releases/latest) · [Check the build](https://github.com/NotanExpert2/DarkIntel/actions/workflows/linux.yml)

| Computer | Installer for Ubuntu | Portable archive |
| --- | --- | --- |
| NVIDIA DGX Spark or another ARM64 desktop | [linux-arm64.deb](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-arm64.deb) | [linux-arm64.tar.gz](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-arm64.tar.gz) |
| Intel or AMD 64-bit PC | [linux-amd64.deb](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-amd64.deb) | [linux-amd64.tar.gz](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/DarkIntel-0.7.0-linux-amd64.tar.gz) |

Choose the installer for your computer, or use the portable archive if you prefer to run without installing. The packages target Ubuntu 22.04 and newer. The desktop bundles Python and Qt. You do not need a Python environment, an account or a GPU. The GitHub source ZIP is for development.

1. Open the downloaded **.deb** in your software installer, select **Install**, then open **DarkIntel** from Applications. Alternatively, extract the entire **.tar.gz** and open the **DarkIntel** executable inside the extracted folder. Keep `_internal` beside it. The portable version needs standard Linux desktop libraries, including `libxcb-shape0`. The Ubuntu installer declares these dependencies for you.
2. Launch DarkIntel, then follow [Your first review](#your-first-review).

### Installation from a terminal

If your file manager has no software installer, open a terminal in the download folder. For example, on an ARM64 Ubuntu machine with the 0.7.0 installer, run the following commands.

```sh
sudo apt install ./DarkIntel-0.7.0-linux-arm64.deb
darkintel-desktop
```

For Intel or AMD change `arm64` to `amd64`. To check a download, compare its `sha256sum` with the entry in [SHA256SUMS](https://github.com/NotanExpert2/DarkIntel/releases/download/v0.7.0/SHA256SUMS). Remove the installed app with `sudo apt remove darkintel-desktop`. This leaves your private review files in place.

## Try the demo

The command-line interface is also available. On Windows run `.\DarkIntelCLI.exe` from the app folder in PowerShell. Use `darkintel-desktop --cli` in place of `python3 -m darkintel` with your own JSON paths, or follow the source checkout instructions below.

Run the source version from a Linux terminal with Git, Python 3.10 or newer, and system time zone data. No Python packages, accounts or API keys are required. After the download, the demo runs offline. The command line exports HTML and JSON. Use the desktop for PDF import and export.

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

`verify` checks the JSON, regenerated HTML, manifest, desktop PDF when present and raw response files. Without a separately saved digest, it checks internal consistency only. `--reanalyze` needs an export from a source run and the unchanged input file. It rechecks source findings offline. These checks cannot establish whether the source was accurate or complete.

By default, `report` uses the latest completed run for the exact input file. To combine runs, add `--run 1,2` using your own run IDs. Each source comes from the latest selected run that queried it.

## Keep reviews private

The terminal, local database, PDF, HTML, JSON and raw responses may contain sensitive values. Files are **not encrypted** by DarkIntel. Keep them in protected storage. Windows stores reviews in `%LOCALAPPDATA%\darkintel-review`. Removing the program leaves these files in place. On Linux the default database directory is `~/.local/share/darkintel-review` unless `XDG_DATA_HOME` is set. To choose a private directory, put `--data /path/to/private-directory` before the subcommand and reuse it for subsequent commands.

**Use fictional examples only in public issues and pull requests.** Never upload a report, working input, database, screenshot of real results, or response bundle. To report a bug, include your Python version, DarkIntel version and a minimal invented example.

## Build the desktop from source

On Windows x64, use PowerShell 7, Inno Setup 6 and a fresh Python 3.13 environment. Run these commands in the repository root. Select a new output location for confidential reviews and avoid shared folders.

```powershell
python -m pip install "setuptools==80.9.0" "pyinstaller==6.16.0" "PySide6-Essentials==6.8.0.2" "pypdf==7.4.2" "tzdata==2026.6"
python -m unittest discover -s tests -v
./packaging/build-windows.ps1
```

The Windows build produces an installer and a portable ZIP in `dist`. Use Linux on the target processor with Python 3.10–3.12, a virtual environment, the Qt desktop system libraries and Debian packaging tools. The [release workflow](.github/workflows/linux.yml) lists the exact Ubuntu build steps. From the repository root run the following commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'setuptools==80.9.0' 'pyinstaller==6.16.0' 'PySide6-Essentials==6.8.0.2' 'pypdf==7.4.2'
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
