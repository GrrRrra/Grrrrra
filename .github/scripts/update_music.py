#!/usr/bin/env python3
"""Fetch top 8 tracks from ListenBrainz for a user and update README.md."""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone

USERNAME = os.environ.get("LISTENBRAINZ_USER", "jeong_yeonjun")
MAX_TRACKS = int(os.environ.get("MAX_TRACKS", "8"))
README_PATH = os.environ.get("README_PATH", "README.md")

START_MARKER = "<!-- BEGIN LISTENBRAINZ-MUSIC -->"
END_MARKER = "<!-- END LISTENBRAINZ-MUSIC -->"


def fetch_json(url: str) -> dict | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GrrRrra-Profile-README/1.0 (+https://github.com/GrrRrra)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status == 204:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"[INFO] HTTP {exc.code} for {url}")
        return None
    except Exception as exc:
        print(f"[WARN] Failed to fetch {url}: {exc}")
        return None


def make_ytm_url(track: str, artist: str, origin_url: str | None = None) -> str:
    if origin_url and (
        "youtube.com/" in origin_url or "youtu.be/" in origin_url or "music.youtube.com/" in origin_url
    ):
        return origin_url
    query = urllib.parse.quote_plus(f"{artist} {track}".strip())
    return f"https://music.youtube.com/search?q={query}"


def escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("[", "\\[").replace("]", "\\]").strip()


def get_top_tracks_from_stats(username: str, time_range: str, limit: int) -> list[dict]:
    url = (
        f"https://api.listenbrainz.org/1/stats/user/"
        f"{urllib.parse.quote(username)}/recordings?range={time_range}&count={limit}"
    )
    data = fetch_json(url)
    if not data:
        return []
    recordings = data.get("payload", {}).get("recordings", [])
    results = []
    for rec in recordings[:limit]:
        track = (rec.get("track_name") or "").strip()
        artist = (rec.get("artist_name") or "").strip()
        count = rec.get("listen_count", 0)
        if track:
            results.append(
                {
                    "track": track,
                    "artist": artist or "Unknown Artist",
                    "plays": count,
                    "url": make_ytm_url(track, artist),
                }
            )
    return results


def get_top_tracks_from_recent_listens(username: str, limit: int) -> list[dict]:
    url = (
        f"https://api.listenbrainz.org/1/user/"
        f"{urllib.parse.quote(username)}/listens?count=100"
    )
    data = fetch_json(url)
    if not data:
        return []
    listens = data.get("payload", {}).get("listens", [])
    if not listens:
        return []

    counts: Counter[tuple[str, str]] = Counter()
    origin_urls: dict[tuple[str, str], str] = {}
    first_seen_order: dict[tuple[str, str], int] = {}

    for idx, item in enumerate(listens):
        meta = item.get("track_metadata", {})
        track = (meta.get("track_name") or "").strip()
        artist = (meta.get("artist_name") or "").strip() or "Unknown Artist"
        if not track:
            continue
        key = (track, artist)
        counts[key] += 1
        if key not in first_seen_order:
            first_seen_order[key] = idx
        origin = (meta.get("additional_info") or {}).get("origin_url")
        if origin and key not in origin_urls:
            origin_urls[key] = origin

    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], first_seen_order[kv[0]]))
    results = []
    for (track, artist), play_count in ranked[:limit]:
        results.append(
            {
                "track": track,
                "artist": artist,
                "plays": play_count,
                "url": make_ytm_url(track, artist, origin_urls.get((track, artist))),
            }
        )
    return results


def render_markdown(tracks: list[dict], source_label: str) -> str:
    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "| # | Track | Artist | Plays |",
        "| :---: | :--- | :--- | :---: |",
    ]
    for i, item in enumerate(tracks, start=1):
        track_md = f"[{escape_md(item['track'])}]({item['url']})"
        artist_md = escape_md(item["artist"])
        plays_md = f"`{item['plays']}`"
        lines.append(f"| **{i}** | {track_md} | {artist_md} | {plays_md} |")

    lines.append("")
    lines.append(
        f"<sub>📊 Source: {source_label} via "
        f"[ListenBrainz (@{USERNAME})](https://listenbrainz.org/user/{USERNAME}) "
        f"· Last updated: {updated_utc}</sub>"
    )
    return "\n".join(lines)


def main() -> int:
    source_label = "Monthly Top Tracks"
    tracks = get_top_tracks_from_stats(USERNAME, "month", MAX_TRACKS)

    if not tracks:
        source_label = "All-Time Top Tracks"
        tracks = get_top_tracks_from_stats(USERNAME, "all_time", MAX_TRACKS)

    if not tracks:
        source_label = "Recent Top Tracks"
        tracks = get_top_tracks_from_recent_listens(USERNAME, MAX_TRACKS)

    if not tracks:
        print(f"[INFO] No listens found yet for '{USERNAME}'. Keeping existing README content.")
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

    rendered = render_markdown(tracks, source_label)
    new_readme = pattern.sub(rf"\1\n{rendered}\n\3", readme, count=1)

    if new_readme != readme:
        with open(README_PATH, "w", encoding="utf-8") as f:
            f.write(new_readme)
        print(f"[OK] Updated {README_PATH} with {len(tracks)} tracks ({source_label}).")
    else:
        print("[OK] No changes needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
