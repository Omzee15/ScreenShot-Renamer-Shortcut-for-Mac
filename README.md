# Screenshot Renamer for Mac

Watches your macOS screenshots folder and automatically renames each new
screenshot to a short, descriptive filename using Google Gemini vision —
e.g. `Screenshot 2026-06-18 at 2.39.59 AM.png` becomes
`safari-anthropic-docs-page--20260618-021818.png`. Optionally keeps a copy
of every renamed screenshot in a backup folder.

Runs in the background as a macOS LaunchAgent, starting automatically at login.

## How it works

1. [`screenshot_renamer.py`](screenshot_renamer.py) watches `~/Desktop` (via
   `watchdog`) for new files matching the macOS screenshot name pattern.
2. Each new screenshot is sent to Gemini (`gemini-2.5-flash`), which returns a
   3–6 word description.
3. The description is slugified and the file is renamed to
   `description--YYYYMMDD-HHMMSS.png`.
4. If `SCREENSHOT_BACKUP_DIR` is set, a copy is also placed in that folder.

## Setup

1. Get a Gemini API key: https://aistudio.google.com/app/apikey
2. Copy `.env.example` to `.env` and fill in your key (and optional backup folder):
   ```
   cp .env.example .env
   ```
3. Install and start the background service:
   ```
   bash setup.sh YOUR_GEMINI_API_KEY
   ```

The installer copies the script to `~/.screenshot-renamer/`, installs Python
dependencies (`watchdog`, `google-generativeai`, `python-dotenv`), and loads a
LaunchAgent that runs at login.

## Configuration (`.env`)

| Variable | Description |
| --- | --- |
| `GEMINI_API_KEY` | Your Google Gemini API key (required). |
| `SCREENSHOT_BACKUP_DIR` | Folder to copy every renamed screenshot into. Leave empty to disable. |
| `SCREENSHOT_RENAMER_LOG` | Override the log file path (optional). |

## macOS notes

- **Full Disk Access**: the Python interpreter running the service needs Full
  Disk Access (System Settings → Privacy & Security → Full Disk Access) to read
  files on the Desktop.
- **iCloud**: if your Desktop is synced to iCloud with "Optimise Mac Storage",
  files can be evicted to the cloud and become unreadable. Keep screenshots in a
  local-only folder, or disable iCloud Desktop sync.

## Logs

The service logs to `screenshot_renamer.log` in the project folder. Tail it with:

```
tail -f screenshot_renamer.log
```

## Stopping the service

```
launchctl unload ~/Library/LaunchAgents/com.user.screenshot-renamer.plist
```
