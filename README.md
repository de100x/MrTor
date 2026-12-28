# MrTor

[![Release](https://img.shields.io/github/v/release/de100x/MrTor)](https://github.com/de100x/MrTor/releases/latest)
[![License](https://img.shields.io/github/license/de100x/MrTor)](LICENSE)
[![Stars](https://img.shields.io/github/stars/de100x/MrTor)](https://github.com/de100x/MrTor/stargazers)
[![Windows tests](https://github.com/de100x/MrTor/actions/workflows/tests.yml/badge.svg)](https://github.com/de100x/MrTor/actions/workflows/tests.yml)

MrTor is a portable BitTorrent client for Windows that lets you move unfinished downloads with their progress, priorities and manual pauses.

**[Download Windows x64 Portable](https://github.com/de100x/MrTor/releases/latest)** · [Русская инструкция](README.ru.md) · [Report a problem](https://github.com/de100x/MrTor/issues/new)

![MrTor on Windows showing a download at 33% before and after a folder move, then at 78% while the second torrent stays paused](docs/media/mrtor-move.gif)

**Before the move → reopened offline → peer reconnected.** In this local Windows test, MrTor restored 33% before the test peer reconnected. The transfer then reached 78% and finished with a byte-for-byte match. The audio job stayed paused. [Static screenshot](docs/media/mrtor.png)

## What's new in 1.0.4

When a local torrent file or a tracked RSS entry changes, MrTor highlights the torrent in amber. Right-click it to review added, removed and resized files. Confirm the update to recheck the existing data and download only the pieces that still need to be fetched. Removed files stay on disk.

You can also open a source page from torrent metadata, see the estimated time remaining, rearrange columns, set daily and monthly traffic quotas, inspect connection status and enable Microsoft Defender scans on Windows. [Release notes and download](https://github.com/de100x/MrTor/releases/tag/v1.0.4)

## Quick start on Windows 10 or 11

1. Download the release asset ending in **Windows-x64-Portable.zip**. Extract the entire folder somewhere writable.
2. Open **MrTor.exe**. The first launch uses Russian. Choose **Настройки → Общие → Язык интерфейса** to switch to English.
3. Choose **Add .torrent** or **Magnet link**. Keep the default Downloads folder to make the data portable.

## Move MrTor to another PC

Quit with **Ctrl+Q** and wait for MrTor to close. Copy the entire portable folder, including **Data**, **Downloads** and **_internal**. Open MrTor.exe in the new location. Keep the original client closed while testing the copy.

Folders outside the portable directory retain absolute paths. If a drive letter changes, make the original path available before resuming. The demo above uses two folders on one Windows machine.

## Choose a workflow

| Starting point | What to do in MrTor |
| --- | --- |
| A portable MrTor folder | Copy the whole folder to bring the profile and internal downloads together. |
| qBittorrent | Close qBittorrent. In **Import and export**, select its profile or BT_backup folder with matching .torrent and .fastresume files. Check paths, categories and tags. |
| Transmission | Close Transmission and select the profile containing resume and torrents. Check paths, groups and file timestamps. |

Imported torrents start paused. MrTor can reuse compatible resume data. Changed or incomplete data may require verification. [Migration details in Russian](README.ru.md#миграция-из-других-клиентов)

## Control downloads on your local network

In **Settings**, enable the Web UI and set a password. Open http://127.0.0.1:9091/ on the same PC. For another device, bind to the PC’s LAN address and allow the device’s IP. Use a trusted network because HTTP Basic credentials travel without encryption. [Supported RPC methods and examples](docs/web-api.md)

## More features

- Preview video from the Files tab during a sequential download.
- Set ratio or seeding time goals, create private torrents and filter peers.
- Organize downloads with RSS rules, categories, tags and completion templates.
- Search Torznab sources or run trusted Python search plugins with qBittorrent Nova support.

## Updates

Choose **Check for updates** in the Windows portable build. Before installing, MrTor verifies the ZIP size and SHA-256, saves torrent state and backs up the database in the profile’s Backups folder. [Release history](https://github.com/de100x/MrTor/releases)

### Verify a portable ZIP in PowerShell

Download the Windows portable ZIP and `MrTor-update.json` from the same [GitHub release](https://github.com/de100x/MrTor/releases). Before extracting the ZIP, adjust both paths below and run the whole block in PowerShell.

```powershell
$zip = '.\MrTor downloads\MrTor-1.0.4-Windows-x64-Portable.zip'
$json = '.\MrTor downloads\MrTor-update.json'
try {
    $meta = Get-Content -LiteralPath $json -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $size = (Get-Item -LiteralPath $zip -ErrorAction Stop).Length
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
    if (($meta.size -is [int] -or $meta.size -is [long]) -and $size -eq $meta.size -and
        $meta.sha256 -is [string] -and $hash -eq $meta.sha256) {
        'ZIP size and SHA-256 both match.'
    } else {
        'Verification failed. Check the size and SHA-256.'
    }
} catch {
    'Verification failed. Check the files and JSON format.'
}
```

If either value differs or verification fails, **do not extract or run the ZIP contents**. Download both files again from the same official release.

## Run from source

Use Python 3.12 x64 from the project root. On Windows, run these commands in PowerShell.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -q
.venv\Scripts\python.exe -m mrtor
```

On Linux x86-64, use a graphical session with Qt platform libraries available.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m mrtor
```

For a Windows portable build, install requirements-build.txt in the virtual environment and run `python tools/build_portable.py`. Publish the ZIP and MrTor-update.json from the same build together.

## Roadmap and feedback

New to the project? [Pick a good first issue](https://github.com/de100x/MrTor/contribute) to help with documentation or tests.

Current testing priorities include moving downloads across physical PCs, importing profiles from different client versions and checking incoming connections on public IPv4 and CGNAT networks. [Architecture and test notes](docs/architecture.md)

[Share a test result](https://github.com/de100x/MrTor/issues/new) with your OS, MrTor version, steps and expected result. Please omit private tracker URLs, profile files and IP addresses.

## Contributors

Thanks to [@Beehtrix](https://github.com/Beehtrix) for [testing archive size limits and SHA-256 validation in the portable updater](https://github.com/de100x/MrTor/pull/5).

## License and links

MrTor is distributed under the [MIT license](LICENSE). [Third-party notices](portable/THIRD-PARTY.txt) · [Telegram](https://t.me/MrTor_channel)
