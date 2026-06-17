#!/usr/bin/env python3
"""
screenshot_renamer.py
Watches for new macOS screenshots and renames them using Google Gemini vision.

Requirements:
    pip install watchdog google-generativeai

Usage:
    export GEMINI_API_KEY="AIza..."
    python3 screenshot_renamer.py
"""

import os
import re
import sys
import time
import shutil
import logging
from pathlib import Path
from datetime import datetime

import google.generativeai as genai
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Load GEMINI_API_KEY (and any other vars) from a .env file next to this script,
# falling back to the current working directory. Real OS env vars take priority.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
    load_dotenv()  # also pick up a .env in the cwd, if present
except ImportError:
    pass  # python-dotenv not installed; rely on the OS environment

# ── Config ────────────────────────────────────────────────────────────────────
WATCH_DIR = Path.home() / "Desktop"          # Change if your screenshots go elsewhere
SCREENSHOT_PATTERN = re.compile(
    # Matches both 24-hour ("14.39.59") and 12-hour ("2.39.59 AM") clock formats,
    # with a single- or double-digit hour, since the format depends on the Mac's locale.
    r"^Screenshot \d{4}-\d{2}-\d{2} at \d{1,2}\.\d{2}\.\d{2}.*\.(png|jpg)$",
    re.IGNORECASE,
)
MAX_FILENAME_LENGTH = 60                     # chars, not counting extension
SETTLE_DELAY = 1.0                           # seconds to wait before reading the file
# Optional: keep a copy of every renamed screenshot in this folder. Set
# SCREENSHOT_BACKUP_DIR in the .env (empty/unset disables backup copies).
_backup = os.environ.get("SCREENSHOT_BACKUP_DIR", "").strip()
BACKUP_DIR = Path(_backup).expanduser() if _backup else None
# Keep the log in the project folder for easy debugging; fall back to next to the
# running script if that folder is gone. Override with SCREENSHOT_RENAMER_LOG.
PROJECT_DIR = Path("/Users/pikachu/Desktop/pika/Screenshort_renamer")
_default_log = (PROJECT_DIR if PROJECT_DIR.is_dir() else Path(__file__).resolve().parent)
LOG_FILE = Path(os.environ.get("SCREENSHOT_RENAMER_LOG", _default_log / "screenshot_renamer.log"))
# ─────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


def slugify(text: str, max_len: int = MAX_FILENAME_LENGTH) -> str:
    """Turn arbitrary text into a clean, filesystem-safe filename stem."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)      # strip punctuation
    text = re.sub(r"[\s_-]+", "-", text)      # collapse whitespace / dashes
    text = text.strip("-")
    return text[:max_len].rstrip("-")


def describe_image(image_path: Path) -> str:
    """Send the image to Gemini and get a short descriptive filename."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY environment variable is not set.")

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.5-flash")   # fast + cheap vision model

    image_part = {
        "mime_type": "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg",
        "data": image_path.read_bytes(),
    }

    prompt = (
        "Describe this screenshot in 3-6 words that would make a good filename. "
        "Be specific about the app or content shown. "
        "Reply with ONLY the description, nothing else. "
        "Examples: 'xcode swift error build fail', 'safari anthropic docs page', "
        "'figma login screen design', 'terminal git commit history'."
    )

    response = model.generate_content([prompt, image_part])
    return response.text.strip()


def ensure_local(src: Path, timeout: float = 20.0) -> bool:
    """Make sure the file's bytes are on disk, not evicted to iCloud.

    With iCloud "Optimise Mac Storage", a Desktop file can become a dataless
    placeholder: it still appears in listings but reading it fails. Ask iCloud to
    download it (`brctl download`) and wait until it's actually readable.
    Returns True once the bytes are local, False if it never materializes.
    """
    deadline = time.time() + timeout
    requested = False
    while time.time() < deadline:
        try:
            with src.open("rb") as f:
                f.read(1)          # force a real read of the first byte
            return True            # bytes are local
        except FileNotFoundError:
            # Could be a true delete, or an evicted placeholder. If even the
            # directory entry is gone, give up; otherwise try to download it.
            if not src.parent.joinpath(src.name).exists() and not requested:
                pass  # fall through to brctl attempt below
        except OSError:
            pass  # not-yet-downloaded / busy; retry after a download request

        if not requested:
            try:
                import subprocess
                subprocess.run(["brctl", "download", str(src)],
                               capture_output=True, timeout=10)
            except Exception:
                pass
            requested = True
        time.sleep(0.5)
    return False


def rename_screenshot(src: Path) -> None:
    """Analyze and rename a single screenshot file."""
    log.info(f"New screenshot detected: {src.name}")

    # Wait for the file to finish writing
    time.sleep(SETTLE_DELAY)

    # Materialize the file if iCloud has evicted it to the cloud.
    if not ensure_local(src):
        log.warning(f"File not readable (iCloud-evicted or gone), skipping: {src}")
        return

    try:
        description = describe_image(src)
        log.info(f"Gemini says: '{description}'")
    except Exception as e:
        log.error(f"Gemini API error: {e}")
        return

    slug = slugify(description)
    if not slug:
        log.warning("Got empty slug, skipping rename.")
        return

    # Add a timestamp suffix to keep filenames unique
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    new_name = f"{slug}--{timestamp}{src.suffix}"
    dest = src.parent / new_name

    # Avoid collisions
    counter = 1
    while dest.exists():
        new_name = f"{slug}--{timestamp}-{counter}{src.suffix}"
        dest = src.parent / new_name
        counter += 1

    try:
        src.rename(dest)
        log.info(f"Renamed → {dest.name}")
    except OSError as e:
        log.error(f"Could not rename file: {e}")
        return

    # Optionally keep a copy of the renamed screenshot in the backup folder.
    if BACKUP_DIR is not None:
        try:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            backup = BACKUP_DIR / dest.name
            shutil.copy2(dest, backup)
            log.info(f"Backed up copy → {backup}")
        except OSError as e:
            log.error(f"Could not copy backup to {BACKUP_DIR}: {e}")


class ScreenshotHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory:
            return
        path = Path(event.src_path)
        if SCREENSHOT_PATTERN.match(path.name):
            rename_screenshot(path)

    def on_moved(self, event):
        # macOS sometimes writes to a temp name, then moves to the final name
        if event.is_directory:
            return
        path = Path(event.dest_path)
        if SCREENSHOT_PATTERN.match(path.name):
            rename_screenshot(path)


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        print("ERROR: GEMINI_API_KEY is not set.")
        print("  export GEMINI_API_KEY='AIza...'")
        print("  Get a key at: https://aistudio.google.com/app/apikey")
        sys.exit(1)

    watch_dir = WATCH_DIR.expanduser().resolve()
    if not watch_dir.is_dir():
        print(f"ERROR: Watch directory does not exist: {watch_dir}")
        sys.exit(1)

    log.info(f"Watching {watch_dir} for new screenshots…")

    observer = Observer()
    observer.schedule(ScreenshotHandler(), str(watch_dir), recursive=False)
    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Stopping.")
    finally:
        observer.stop()
        observer.join()


if __name__ == "__main__":
    main()
