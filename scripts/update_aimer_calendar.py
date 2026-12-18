#!/usr/bin/env python3
from announcement_events import announcements
"""Append recent @Aimer_and_staff posts to the existing iCalendar feed."""

import os
import json
import re
import unicodedata
from build_calendar import DATE, JST, URL, CANCEL, resolve, fold, esc
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import sleep, monotonic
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


def fetch_page(cursor, deadline=None):
    params = {"count": 20}
    if cursor:
        params["cursor"] = cursor
    page = "next page" if cursor else "first page"
    headers = {"Accept": "application/json", "User-Agent": "AimerCalendar/1.0"}
    attempts = 5 if deadline is not None else 3
    for attempt in range(attempts):
        query = urlencode(params)
        request = Request(f"{TIMELINE}?{query}" if query else TIMELINE, headers=headers)
        try:
            with urlopen(request, timeout=30) as response:
                data = json.load(response)
                if deadline is not None and (not isinstance(data, dict) or data.get("code") != 200
                        or not isinstance(data.get("results"), list) or (not cursor and not data["results"])):
                    raise ValueError("Invalid or empty FxTwitter response")
                return data
        except (URLError, OSError, ValueError) as error:
            if isinstance(error, HTTPError):
                if error.code not in (404, 429) and error.code < 500:
                    raise
                if error.code == 404:
                    # The endpoint also accepts its default page size. Keep the cursor.
                    params.pop("count", None)
            delay = 120 if deadline is not None else 2 ** (attempt + 1)
            if attempt + 1 == attempts or (deadline is not None and monotonic() + delay + 30 >= deadline):
                raise RuntimeError(f"FxTwitter {page} failed after {attempt + 1} attempts: {error}") from error
            print(f"FxTwitter {page}: {error}. Retrying in {delay}s...", flush=True)
            sleep(delay)


def fetch_new_posts(existing_ids, pages=0):
    deadline = monotonic() + 535 if os.getenv("GITHUB_EVENT_NAME") == "schedule" else None
    posts = {}
    cursor = None
    seen_cursors = set()

    latest_ids = []
    while True:
        page = fetch_page(cursor, deadline)
        if page.get("code") != 200 or not isinstance(page.get("results"), list):
            raise ValueError("Unexpected FxTwitter timeline response")

        page_ids = []
        for post in page["results"]:
            post_id = post["id"]
            if not re.fullmatch(r"[0-9]+", post_id):
                raise ValueError("Invalid FxTwitter post ID")
            page_ids.append(post_id)
            if pages or post_id not in existing_ids:
                posts.setdefault(post_id, post)

        if cursor is None:
            latest_ids = page_ids
        next_cursor = page["cursor"]["bottom"]
        # A pinned item can appear first even if the rest of the page is new.
        timeline_ids = page_ids if cursor else page_ids[1:]
        if not next_cursor or not page_ids or (pages and len(seen_cursors)+1 >= pages):
            return posts.values(), latest_ids
        if not pages and (not existing_ids or existing_ids.intersection(timeline_ids)):
            return posts.values(), latest_ids
        if next_cursor in seen_cursors:
            raise ValueError("FxTwitter returned a repeated cursor")
        seen_cursors.add(next_cursor)
        cursor = next_cursor


CATEGORIES = {
    "投稿征集": r"お便り|おたより|メッセージ募集",
    "直播票务": r"視聴チケット|配信チケット|視聴券|オンラインチケット",
    "直播回放": r"アーカイブ|見逃し",
    "演唱会票务": r"先着|会員受付|追加販売|チケット|先行受付|先行抽選|最速先行|プレオーダー|一般発売",
    "周边销售": r"グッズ|MERCH|受注販売|物販",
    "音乐公开": r"新曲|楽曲|シングル|アルバム|音源|Music Video|ミュージックビデオ|\bMV\b|配信リリース",
}
ACTION = re.compile(r"先着|アーカイブ|見逃し|視聴券|チケット|受付|応募|申込|募集|先行|抽選|締切|締め切|販売|発売|受注|予約|公開|リリース|配信|解禁|期間|まで")
END = re.compile(r"まで|締[め]?切|終了|〆切")
RELATIVE = re.compile(r"明後日|明日|本日|今日")
OFFSETS = {"本日": 0, "今日": 0, "明日": 1, "明後日": 2}
CLOCK = re.compile(r"\s*(?:\([月火水木金土日祝曜・]+\))?\s*(?:の)?\s*(\d{1,2})(?::(\d{2})|時(?:(\d{1,2})分|半)?)")
ANCHOR = "X-AIMER-TIMELINE-IDS:"
BLOCK = re.compile(r"^BEGIN:VEVENT\n.*?^END:VEVENT\n", re.M | re.S)


def schedule(text, posted):
    text = URL.sub("", unicodedata.normalize("NFKC", text))
    if CANCEL.search(text):
        return []
    categories = [cat for cat, pattern in CATEGORIES.items() if re.search(pattern, text, re.I)]
    if not categories:
        return []
    entries = {}
    previous = ""
    active = categories[0]
    for line in re.split(r"[。\n]+", text):
        line = line.strip()
        if not line:
            continue
        context = previous
        previous = line
        active = next((c for c in categories if re.search(CATEGORIES[c], line, re.I)), active)
        dates = list(DATE.finditer(line))
        # 「明日11月14日」 names one date. Prefer the explicit date.
        for m in RELATIVE.finditer(line):
            if not DATE.match(line, m.end()):
                dates.append(m)
        dates.sort(key=lambda m: m.start())
        if not dates:
            continue
        scope = line
        if not ACTION.search(line) and dates[0].start() <= 1:
            scope = context + " " + line
        if not ACTION.search(scope) or re.search(r"発送|休演|掲載いただ", line):
            continue
        cat = active
        for i, match in enumerate(dates):
            if match.re is RELATIVE:
                day = posted + timedelta(days=OFFSETS[match[0]])
            else:
                day, _ = resolve(match, posted)
            if day is None:
                continue
            tail = line[match.end():dates[i+1].start() if i+1 < len(dates) else len(line)]
            clock = CLOCK.match(tail)
            if re.match(r"\s*(?:\([^)]*\))?\s*(?:開催|の追加公演|東京国際フォーラム)", tail):
                continue
            role = "公开" if cat == "音乐公开" else "开始"
            if (i == len(dates)-1 and END.search(tail)) or (len(dates) == 1 and END.search(line[:match.start()])):
                role = "截止"
            if i and re.search(r"[~〜～]|から|より", line[dates[i-1].end():match.start()]):
                role = "截止"
            when = "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d")
            if clock:
                hour = int(clock[1])
                minute = int(clock[2] or clock[3] or (30 if "半" in clock[0] else 0))
                if hour > 24 or minute >= 60 or (hour == 24 and minute):
                    continue
                dt = datetime.combine(day, datetime.min.time(), JST) + timedelta(hours=hour, minutes=minute)
                when = "DTSTART:" + dt.astimezone(timezone.utc).strftime(UTC_FORMAT)
            key = (cat, role, day, when)
            entries[key] = line
    timed = {key[:3] for key in entries if key[3].startswith("DTSTART:")}
    return [(cat, role, when, line) for (cat, role, day, when), line in entries.items()
            if when.startswith("DTSTART:") or (cat, role, day) not in timed]


def events(post_id, text, published, url, stamp):
    posted = published.astimezone(JST).date()
    additions, handled = announcements(text, posted)

    # 已被新规则识别的日期行交给新规则，其余行仍走原有的票务、周边和征集规则。
    remaining = "\n".join(
        line for line in re.split(r"[。\n]+", text)
        if unicodedata.normalize("NFKC", line).strip() not in handled
    )
    records = [
        (category, role, start, title, "", "")
        for category, role, start, title in schedule(remaining, posted)
    ]
    records.extend(additions)

    lines = []
    for index, (category, role, start, title, venue, watch) in enumerate(records):
        key = post_id if index == 0 else f"{post_id}-{index + 1}"
        description = f"{text}\n\n原帖：{url}" if watch else text
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{key}{UID_SUFFIX}",
            "X-AIMER-PARSED:1",
            f"DTSTAMP:{stamp}",
            "SEQUENCE:1",
            start,
            "SUMMARY:" + esc(f"{category}·{role}｜{title[:95]}"),
            "DESCRIPTION:" + esc(description),
        ])
        if venue:
            lines.append("LOCATION:" + esc(venue))
        lines.extend(["URL:" + (watch or url), "TRANSP:TRANSPARENT", "END:VEVENT"])

    return "".join(fold(line) + "\n" for line in lines).replace("\r\n", "\n")

def unescape(value):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1].lower() == "n" else m[1], value)


def main():
    original = CALENDAR.read_text(encoding="utf-8")
    if not original.startswith("BEGIN:VCALENDAR\n") or not original.endswith("END:VCALENDAR\n"):
        raise ValueError("Invalid calendar")
    stamp = datetime.now(timezone.utc).strftime(UTC_FORMAT)
    known = set()
    unfolded = re.sub(r"\n[ \t]", "", original)
    anchor = re.search("^" + ANCHOR + "(.*)$", unfolded, re.M)
    if anchor:
        known.update(anchor[1].split(","))
    def migrate(match):
        block = match[0]
        fields = dict(line.split(":", 1) for line in re.sub(r"\n[ \t]", "", block).splitlines() if ":" in line)
        uid = re.fullmatch(r"(\d+)(?:-\d+)?@fxtwitter\.com", fields.get("UID", ""))
        if not uid:
            return block
        known.add(uid[1])
        if "X-AIMER-PARSED" in fields:
            return block
        url = fields["URL"]
        text = unescape(fields["DESCRIPTION"]).removesuffix("\n\n" + url)
        published = datetime.strptime(fields["DTSTART"], UTC_FORMAT).replace(tzinfo=timezone.utc)
        return events(uid[1], text, published, url, stamp)

    content = BLOCK.sub(migrate, original)
    # Revisit recent pages once after the parser upgrade, or on manual request.
    marker_v2 = "X-AIMER-RULES:2\n"
    pages = int(os.getenv("BACKFILL_PAGES") or 0)
    if marker_v2 not in content:
        pages = max(pages, 5)
    posts, ids = fetch_new_posts(known, min(50, max(0, pages)))
    if not ids:
        raise ValueError("Empty FxTwitter timeline")
    if marker_v2 not in content:
        content = content.replace("BEGIN:VCALENDAR\n", "BEGIN:VCALENDAR\n" + marker_v2, 1)
    existing = {}
    for block in BLOCK.findall(content):
        uid = re.search(r"^UID:(\d+)(?:-\d+)?@fxtwitter\.com$", block, re.M)
        if uid:
            existing.setdefault(uid[1], []).append(block)
    addition = ""
    for post in posts:
        handle = post["author"]["screen_name"]
        if handle.lower() != "aimer_and_staff":
            continue
        url = f"https://fxtwitter.com/{handle}/status/{post['id']}"
        published = datetime.fromtimestamp(post["created_timestamp"], timezone.utc)
        fresh = events(post["id"], post["text"], published, url, stamp)
        old = existing.get(post["id"], [])
        for block in BLOCK.findall(fresh):
            def identity(event):
                return (re.search(r"^DTSTART.*$", event, re.M)[0],
                        re.search(r"^SUMMARY:([^｜\n]+)", event, re.M)[1])
            if any(identity(block) == identity(prev) for prev in old):
                continue
            index = 1
            while True:
                key = post["id"] + (f"-{index}" if index > 1 else "")
                if not any(f"UID:{key}{UID_SUFFIX}\n" in prev for prev in old):
                    break
                index += 1
            block = re.sub(r"^UID:.*$", f"UID:{key}{UID_SUFFIX}", block, flags=re.M)
            old.append(block)
            addition += block
    content = re.sub("^" + ANCHOR + r"[^\n]*\n(?:[ \t][^\n]*\n)*", "", content, flags=re.M)
    marker = fold(ANCHOR + ",".join(ids or (anchor[1].split(",") if anchor else []))).replace("\r\n", "\n")
    content = content.replace("BEGIN:VCALENDAR\n", "BEGIN:VCALENDAR\n" + marker + "\n", 1)
    content = content.removesuffix("END:VCALENDAR\n") + addition + "END:VCALENDAR\n"
    if content != original:
        temp = CALENDAR.with_suffix(".ics.tmp")
        temp.write_bytes(content.replace("\n", "\r\n").encode())
        temp.replace(CALENDAR)
    print(f"Calendar contains {content.count('BEGIN:VEVENT')} events.")


if __name__ == "__main__":
    main()
