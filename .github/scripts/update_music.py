#!/usr/bin/env python3
"""Fetch up to N tracks from a public/unlisted YouTube playlist RSS feed and update README.md."""

import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PLAYLIST_ID = os.environ.get("YOUTUBE_PLAYLIST_ID", "PLQl2X_LZ5OjU").strip()
MAX_TRACKS = int(os.environ.get("MAX_TRACKS", "8"))
CARD_WIDTH = os.environ.get("CARD_WIDTH", "200")
README_PATH = os.environ.get("README_PATH", "README.md")

START_MARKER = "<!-- BEGIN YOUTUBE-PLAYLIST -->"
END_MARKER = "<!-- END YOUTUBE-PLAYLIST -->"

ATOM_NS = "{http://www.w3.org/2005/Atom}"
YT_NS = "{http://www.youtube.com/xml/schemas/2015}"


def fetch_playlist_entries(playlist_id: str, limit: int) -> list[dict]:
    url = f"https://www.youtube.com/feeds/videos.xml?playlist_id={urllib.parse.quote(playlist_id)}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GrrRrra-Profile-README/1.0 (+https://github.com/GrrRrra)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            xml_bytes = resp.read()
    except urllib.error.HTTPError as exc:
        print(f"[ERROR] HTTP {exc.code} fetching playlist RSS for '{playlist_id}'.")
        print("[HINT] Make sure the playlist is Public or Unlisted and the playlist ID is complete.")
        return []
    except Exception as exc:
        print(f"[ERROR] Failed to fetch playlist RSS: {exc}")
        return []

    root = ET.fromstring(xml_bytes)
    entries = []
    for entry in root.findall(f"{ATOM_NS}entry")[:limit]:
        video_id_el = entry.find(f"{YT_NS}videoId")
        title_el = entry.find(f"{ATOM_NS}title")
        if video_id_el is None or not (video_id_el.text or "").strip():
            continue
        vid = video_id_el.text.strip()
        title = (title_el.text or "Untitled").strip() if title_el is not None else "Untitled"
        entries.append({"id": vid, "title": title})
    return entries


def render_cards(entries: list[dict]) -> str:
    lines = []
    for item in entries:
        vid = item["id"]
        title = item["title"]
        safe_alt = title.replace("[", "(").replace("]", ")")
        encoded_title = urllib.parse.quote_plus(title)
        card_url = (
            f"https://ytcards.demolab.com/?id={urllib.parse.quote(vid)}"
            f"&title={encoded_title}&lang=en&timestamp=0"
            f"&background_color=%230d1117&title_color=%23ffffff&stats_color=%23dedede"
            f"&max_title_lines=1&width={CARD_WIDTH}&border_radius=5"
        )
        watch_url = f"https://music.youtube.com/watch?v={urllib.parse.quote(vid)}"
        lines.append(f"[![{safe_alt}]({card_url})]({watch_url})")
    return "\n".join(lines)


def main() -> int:
    entries = fetch_playlist_entries(PLAYLIST_ID, MAX_TRACKS)
    if not entries:
        print(f"[INFO] No tracks fetched for playlist '{PLAYLIST_ID}'. Keeping existing README content.")
        return 0

    with open(README_PATH, "r", encoding="utf-8") as f:
        readme = f.read()

    pattern = re.compile(
        rf"({re.escape(START_MARKER)})(.*?)({re.escape(END_MARKER)})",
        flags=re.DOTALL,
    )
    if not pattern.search(readme):
        print(f"[ERROR] Markers {START_MARKER} / {END_MARKER} not found in {README_PATH}")
        return 1

    rendered = render_cards(entries)
    new_readme = pattern.sub(rf"\1\n{rendered}\n\3", readme, count=1)

    if new_readme != readme:
        with open(README_PATH, "w", encoding="utf-8") as f:
            f.write(new_readme)
        print(f"[OK] Updated {README_PATH} with {len(entries)} tracks from playlist {PLAYLIST_ID}.")
    else:
        print(f"[OK] README is already up to date ({len(entries)} tracks).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
