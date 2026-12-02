#!/usr/bin/env python3
"""Append recent @Aimer_and_staff posts to the existing iCalendar feed."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROJECT = Path(__file__).resolve().parents[1]
CALENDAR = PROJECT / "site" / "aimer.ics"
if not CALENDAR.is_file():
    CALENDAR = PROJECT / "aimer.ics"
TIMELINE = "https://api.fxtwitter.com/2/profile/Aimer_and_staff/statuses"
UID_SUFFIX = "@fxtwitter.com"
UTC_FORMAT = "%Y%m%dT%H%M%SZ"


def fetch_page(cursor):
    params = {"count": 20}
    if cursor:
        params["cursor"] = cursor
    request = Request(
        f"{TIMELINE}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": "AimerCalendar/1.0"},
    )

    for attempt in range(3):
            try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except (URLError, TimeoutError) as error:
            if attempt == 2 or (
                isinstance(error, HTTPError) and error.code < 500 and error.code != 429
            ):
                raise
            sleep(2 ** attempt)


def fetch_new_posts(existing_ids):
    posts = {}
    cursor = None
    seen_cursors = set()

    while True:
        page = fetch_page(cursor)
        if page.get("code") != 200 or not isinstance(page.get("results"), list):
            raise ValueError("Unexpected FxTwitter timeline response")

        page_ids = []
        for post in page["results"]:
            post_id = post["id"]
            if not re.fullmatch(r"[0-9]+", post_id):
                raise ValueError("Invalid FxTwitter post ID")
            page_ids.append(post_id)
            if post_id not in existing_ids:
                posts.setdefault(post_id, post)

        next_cursor = page["cursor"]["bottom"]
        # A pinned item can appear first even if the rest of the page is new.
        timeline_ids = page_ids if cursor else page_ids[1:]
        if not existing_ids or not next_cursor or not page_ids:
            return posts.values()
        if existing_ids.intersection(timeline_ids):
            return posts.values()
        if next_cursor in seen_cursors:
            raise ValueError("FxTwitter returned a repeated cursor")
        seen_cursors.add(next_cursor)
        cursor = next_cursor


def escape_text(value):
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value)
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold_line(line):
    # iCalendar folds at 75 octets, including the space on continuation lines.
    parts = []
    part = bytearray()
    for character in line:
        encoded = character.encode("utf-8")
        if len(part) + len(encoded) > 75:
            parts.append(bytes(part))
            part = bytearray(b" ")
        part.extend(encoded)
    parts.append(bytes(part))
    return b"\r\n".join(parts)


def event_lines(post, stamp):
    published = datetime.fromtimestamp(post["created_timestamp"], timezone.utc)
    handle = post["author"]["screen_name"]
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle):
        raise ValueError("Invalid FxTwitter post author")
    url = f"https://fxtwitter.com/{handle}/status/{post['id']}"
    description = post["text"].strip()
    details = f"{description}\n\n{url}" if description else url
    first_line = next(iter(description.splitlines()), "")
    summary = first_line[:79] + "…" if len(first_line) > 80 else first_line
    return [
        "BEGIN:VEVENT",
        f"UID:{post['id']}{UID_SUFFIX}",
        f"DTSTAMP:{stamp}",
        f"DTSTART:{published.strftime(UTC_FORMAT)}",
        f"SUMMARY:{escape_text(summary or 'Aimer & staff')}",
        f"DESCRIPTION:{escape_text(details)}",
        f"URL:{url}",
        "TRANSP:TRANSPARENT",
        "END:VEVENT",
    ]


def main():
    calendar = CALENDAR.read_bytes().decode("utf-8")
    lines = calendar.replace("\r\n", "\n").removesuffix("\n").split("\n")
    if len(lines) < 2 or lines[0] != "BEGIN:VCALENDAR" or lines[-1] != "END:VCALENDAR":
        raise ValueError("Expected a VCALENDAR in aimer.ics")
    existing_ids = set(re.findall(r"^UID:([0-9]+)" + re.escape(UID_SUFFIX) + r"\r?$", calendar, re.M))
    posts = sorted(fetch_new_posts(existing_ids), key=lambda post: (post["created_timestamp"], post["id"]))
    if not posts:
        print("No new posts.")
        return

    stamp = datetime.now(timezone.utc).strftime(UTC_FORMAT)
    new_lines = [fold_line(line) for post in posts for line in event_lines(post, stamp)]
    original_lines = [line.encode("utf-8") for line in lines[:-1]]
    updated = b"\r\n".join(original_lines + new_lines + [b"END:VCALENDAR", b""])
    temporary = CALENDAR.with_suffix(".ics.tmp")
    temporary.write_bytes(updated)
    temporary.replace(CALENDAR)
    print(f"Added {len(posts)} posts to aimer.ics.")


if __name__ == "__main__":
    main()
