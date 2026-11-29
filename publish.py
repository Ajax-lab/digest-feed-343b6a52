#!/usr/bin/env python3
"""Add or update an episode, prune items older than 7 days, regenerate the feed."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from generate_feed import generate

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("Europe/London")
KEEP_DAYS = 7  # inclusive calendar days, Europe/London


def slugify(title: str) -> str:
    s = title.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s[:80] or "episode"


def parse_date(value: str | None) -> datetime:
    if not value:
        return datetime.now(TZ).replace(microsecond=0)
    value = value.strip()
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ).replace(microsecond=0)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            if fmt == "%Y-%m-%d":
                # default to 07:00 local for a date-only digest
                dt = dt.replace(hour=7, minute=0, second=0)
            return dt.replace(tzinfo=TZ)
        except ValueError:
            continue
    raise SystemExit(f"Could not parse date: {value!r}")


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def load_episodes() -> list[dict]:
    path = ROOT / "episodes.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("episodes.json must be a JSON array")
    return data


def save_episodes(episodes: list[dict]) -> None:
    episodes = sorted(episodes, key=lambda e: e["pubDate"], reverse=True)
    text = json.dumps(episodes, indent=2, ensure_ascii=False) + "\n"
    (ROOT / "episodes.json").write_text(text, encoding="utf-8")


def cutoff_date(now: datetime) -> datetime:
    # Keep episodes whose local calendar date is within the last KEEP_DAYS days
    # inclusive of today. On 29 Nov, keep 23–29; drop 22 Nov and earlier.
    today = now.astimezone(TZ).date()
    earliest = today - timedelta(days=KEEP_DAYS - 1)
    return datetime(earliest.year, earliest.month, earliest.day, tzinfo=TZ)


def prune(episodes: list[dict], now: datetime) -> tuple[list[dict], list[str]]:
    cut = cutoff_date(now)
    kept = []
    removed = []
    for ep in episodes:
        pub = datetime.fromisoformat(ep["pubDate"])
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=TZ)
        if pub < cut:
            removed.append(ep["filename"])
        else:
            kept.append(ep)
    episodes_dir = ROOT / "episodes"
    for name in removed:
        path = episodes_dir / name
        if path.exists():
            path.unlink()
            print(f"Pruned {path}", file=sys.stderr)
    # Also remove orphan MP3s not in the kept manifest
    kept_names = {e["filename"] for e in kept}
    if episodes_dir.is_dir():
        for path in episodes_dir.glob("*.mp3"):
            if path.name not in kept_names:
                path.unlink()
                if path.name not in removed:
                    removed.append(path.name)
                print(f"Removed orphan {path}", file=sys.stderr)
    return kept, removed


def publish(mp3: Path, title: str, description: str, date_str: str | None) -> bool:
    if not mp3.is_file():
        raise SystemExit(f"MP3 not found: {mp3}")
    pub = parse_date(date_str)
    slug = slugify(title)
    filename = f"{pub.strftime('%Y-%m-%d')}-{slug}.mp3"
    dest = ROOT / "episodes" / filename
    dest.parent.mkdir(parents=True, exist_ok=True)

    shutil.copy2(mp3, dest)
    size = dest.stat().st_size
    duration = ffprobe_duration(dest)
    guid = "newsman-" + hashlib.sha1(filename.encode("utf-8")).hexdigest()[:16]
    # Stable guid based on filename so re-runs stay idempotent
    record = {
        "filename": filename,
        "title": title,
        "description": description,
        "pubDate": pub.isoformat(),
        "bytes": size,
        "duration_seconds": round(duration, 3),
        "guid": guid,
    }

    episodes = load_episodes()
    # Replace existing episode with the same filename (idempotent update)
    episodes = [e for e in episodes if e.get("filename") != filename]
    episodes.append(record)
    episodes, _ = prune(episodes, datetime.now(TZ))
    # If we just published something older than the window, still keep it? No —
    # a newly added old episode should also be pruned. Unusual, but consistent.
    # However the just-added episode should remain if its pubDate is in window.
    save_episodes(episodes)
    generate(ROOT)
    print(f"Published {filename} ({size} bytes, {duration:.3f}s)")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Publish an MP3 to the Newsman Daily Digest podcast feed."
    )
    parser.add_argument("mp3", help="Path to the MP3 file")
    parser.add_argument("title", help="Episode title")
    parser.add_argument("description", help="Short episode description")
    parser.add_argument(
        "date",
        nargs="?",
        default=None,
        help="Optional pub date (YYYY-MM-DD, 'YYYY-MM-DD HH:MM', or ISO 8601). Defaults to now, Europe/London.",
    )
    args = parser.parse_args(argv)
    publish(Path(args.mp3).expanduser().resolve(), args.title, args.description, args.date)
    return 0


if __name__ == "__main__":
    sys.exit(main())
