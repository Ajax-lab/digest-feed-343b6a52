#!/usr/bin/env python3
"""Regenerate feed.xml from episodes.json and config.json."""

from __future__ import annotations

import json
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent


def load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def attr(value: str) -> str:
    return escape(value, {'"': "&quot;"})


def format_duration(seconds: float) -> str:
    total = int(round(float(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_pubdate(value: str) -> datetime:
    return datetime.fromisoformat(value)


def generate(root: Path = ROOT) -> Path:
    config = load_json(root / "config.json")
    episodes = load_json(root / "episodes.json")
    site = config["site_url"].rstrip("/")
    feed_url = f"{site}/feed.xml"
    cover_url = f"{site}/{config.get('cover', 'cover.jpg')}"
    explicit = "false" if not config.get("explicit") else "true"
    block = "Yes" if config.get("block", True) else "No"

    episodes = sorted(episodes, key=lambda e: parse_pubdate(e["pubDate"]), reverse=True)

    items = []
    for ep in episodes:
        pub_rfc = format_datetime(parse_pubdate(ep["pubDate"]))
        url = f"{site}/episodes/{ep['filename']}"
        desc = ep.get("description") or ""
        title = ep["title"]
        guid = ep.get("guid") or ep["filename"]
        duration = format_duration(ep["duration_seconds"])
        length = int(ep["bytes"])
        items.append(
            "\n".join(
                [
                    "    <item>",
                    f"      <title>{escape(title)}</title>",
                    f"      <description>{escape(desc)}</description>",
                    f"      <itunes:title>{escape(title)}</itunes:title>",
                    f"      <itunes:summary>{escape(desc)}</itunes:summary>",
                    f"      <pubDate>{escape(pub_rfc)}</pubDate>",
                    f'      <guid isPermaLink="false">{escape(guid)}</guid>',
                    f'      <enclosure url="{attr(url)}" length="{length}" type="audio/mpeg"/>',
                    f"      <itunes:duration>{duration}</itunes:duration>",
                    f"      <itunes:explicit>{explicit}</itunes:explicit>",
                    "    </item>",
                ]
            )
        )

    # Stable lastBuildDate so re-running publish is idempotent.
    if episodes:
        last_build = format_datetime(parse_pubdate(episodes[0]["pubDate"]))
    else:
        last_build = "Thu, 01 Jan 1970 00:00:00 +0000"

    channel_desc = config.get("description") or ""
    item_block = ("\n".join(items) + "\n") if items else ""
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
     xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(config['title'])}</title>
    <link>{escape(site)}/</link>
    <description>{escape(channel_desc)}</description>
    <language>{escape(config.get('language', 'en-gb'))}</language>
    <lastBuildDate>{escape(last_build)}</lastBuildDate>
    <atom:link href="{attr(feed_url)}" rel="self" type="application/rss+xml"/>
    <itunes:author>{escape(config['author'])}</itunes:author>
    <itunes:summary>{escape(channel_desc)}</itunes:summary>
    <itunes:explicit>{explicit}</itunes:explicit>
    <itunes:category text="{attr(config.get('category', 'News'))}"/>
    <itunes:block>{block}</itunes:block>
    <itunes:image href="{attr(cover_url)}"/>
    <image>
      <url>{escape(cover_url)}</url>
      <title>{escape(config['title'])}</title>
      <link>{escape(site)}/</link>
    </image>
{item_block}  </channel>
</rss>
"""
    out = root / "feed.xml"
    out.write_text(xml, encoding="utf-8")
    return out


if __name__ == "__main__":
    path = generate()
    print(f"Wrote {path}")
