"""Extract dated performances, broadcasts and music releases from announcement text."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from build_calendar import CANCEL, DATE, JST, resolve

SHOW = re.compile(r"ツアー|コンサート|追加公演|公演(?:日|情報|概要)?|開演|ワンマンライブ|ライブ開催|\b(?:live|concert|tour)\b", re.I)
STREAM = re.compile(r"オンライン(?:コンサート|公演|ライヴ)|配信コンサート|ライブ映像配信|全編配信|プレミア公開|独占配信|限定配信|(?:NIGHT\s*OWLS|FC|会員)(?:限定)?\s*(?:ライブ)?配信|Instagram\s*Live|TikTok\s*Live|生配信|生放送|ライブ配信|配信ライブ|配信日時|配信番組|YouTube\s*Live|インスタライブ|オンラインライブ", re.I)
MUSIC = re.compile(r"新曲|楽曲|シングル|アルバム|音源|配信リリース|ミュージックビデオ|Music Video|MV|new single|digital single", re.I)
RELEASE = re.compile(r"発売|公開|リリース|配信|解禁|release", re.I)
OTHER = re.compile(r"チケット|視聴券|先着|先行|抽選|受付|物販|グッズ|受注|募集|締切|お便り|発送|アーカイブ|見逃し")
REL = re.compile(r"明後日|明日|本日|今日")
TIME = r"(?<!\d)(\d{1,2})(?::(\d{2})|時(?:(\d{1,2})分|半)?)(?!\d)"
CLOCK = re.compile(TIME)
OPEN_START = re.compile(r"(?:開場\s*[/・]\s*開演|OPEN\s*/\s*START)\s*[:：]?\s*" + TIME + r"\s*[/・]\s*(" + TIME + ")", re.I)
START = re.compile(r"(?:開演|START|配信開始)\s*[:：]?\s*(" + TIME + ")", re.I)
VENUE = re.compile(r"(?:会場|場所|Venue)\s*[:：]\s*(.+?)(?=\s+(?:開場|開演|OPEN|START)|$)", re.I)
LINK = re.compile(r"https?://[^\s<>「」『』【】（）]+")
WATCH = re.compile(r"視聴|配信(?:先|URL|ページ)|放送URL|watch", re.I)
OFFSET = {"本日": 0, "今日": 0, "明日": 1, "明後日": 2}


def category(line):
    if OTHER.search(line):
        return None
    if STREAM.search(line):
        return "直播"
    if MUSIC.search(line):
        return "音乐公开"
    if SHOW.search(line):
        return "演唱会"
    return None


def start_field(day, details):
    paired = OPEN_START.search(details)
    explicit = START.search(details)
    if paired or explicit:
        time = CLOCK.search(paired[4] if paired else explicit[1])
    else:
        # An opening time alone doesn't establish the performance start.
        time = None if re.search(r"開場|\bOPEN\b", details, re.I) else CLOCK.search(details)
    if time is None:
        return "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d")
    hour = int(time[1])
    minute = int(time[2] or time[3] or (30 if "半" in time[0] else 0))
    if minute >= 60 or hour > 24 or (hour == 24 and minute):
        return None
    dt = datetime.combine(day, datetime.min.time(), JST) + timedelta(hours=hour, minutes=minute)
    return "DTSTART:" + dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def watch_url(lines):
    candidates = []
    for index, line in enumerate(lines):
        for match in LINK.finditer(line):
            url = match[0].rstrip(".,。)、")
            host = urlsplit(url).hostname or ""
            label = line[:match.start()] or (lines[index-1] if index else "")
            if WATCH.search(label):
                return url
            if host in {"youtu.be", "youtube.com", "www.youtube.com", "live.nicovideo.jp", "abema.tv", "www.twitch.tv"}:
                candidates.append(url)
    return candidates[0] if len(set(candidates)) == 1 else ""


def clauses(text):
    return [part.strip() for part in re.split(r"[。\n]+|[、；;]\s*(?=チケット|視聴券|先着|先行受付|グッズ|新曲|生配信|公演日)", text) if part.strip()]


def announcements(text, posted):
    """Return calendar entries and the dated lines already handled here."""
    if CANCEL.search(text):
        return [], set()
    # Keep original URL casing and escaping. Normalize only text used for matching.
    raw = clauses(text)
    lines = [unicodedata.normalize("NFKC", LINK.sub("", s)).strip() for s in raw]
    context = None
    headings = {}
    found = []
    handled = set()
    for index, line in enumerate(lines):
        kind = category(line)
        if kind == "直播":
            if re.search(r"NIGHT\s*OWLS|FC限定|会員限定", text, re.I):
                kind = "会员直播"
            elif re.search(r"コンサート|公演|オンラインライ[ブヴ]|ライブ配信|配信ライブ|concert", text, re.I):
                kind = "线上演唱会"
        if OTHER.search(line):
            context = None
            continue
        if kind:
            context = kind
            headings[kind] = line
        dates = list(DATE.finditer(line))
        dates.extend(m for m in REL.finditer(line) if not DATE.match(line, m.end()))
        if not dates or not context:
            continue
        dates.sort(key=lambda m: m.start())
        for i, match in enumerate(dates):
            stop = dates[i+1].start() if i+1 < len(dates) else len(line)
            tail = line[match.end():stop]
            day = posted + timedelta(days=OFFSET[match[0]]) if match.re is REL else resolve(match, posted)[0]
            if day:
                found.append((index, context, day, tail, headings[context]))
    entries = []
    for n, (index, kind, day, tail, heading) in enumerate(found):
        end = found[n+1][0] if n+1 < len(found) else len(lines)
        details = [tail]
        for row in lines[index+1:end]:
            if OTHER.search(row) or category(row) not in (None, kind):
                break
            details.append(row)
        if kind == "音乐公开" and not RELEASE.search(" ".join([heading, lines[index], *details])):
            continue
        # Venue and curtain time may be listed after a ticket paragraph.
        scope = lines if kind == "演唱会" and sum(f[1] == kind for f in found) == 1 else details
        venue = next((m[1].strip() for s in scope if (m := VENUE.search(s))), "") if kind == "演唱会" else ""
        clock_text = " ".join(details)
        if kind == "演唱会" and not START.search(clock_text) and not OPEN_START.search(clock_text):
            extra = next((s for s in scope if not OTHER.search(s) and (START.search(s) or OPEN_START.search(s))), "")
            clock_text += " " + extra
        start = start_field(day, clock_text)
        if not start:
            continue
        url = watch_url(raw[index:end]) if kind in ("直播", "会员直播", "线上演唱会") else ""
        if kind in ("直播", "会员直播", "线上演唱会") and not url and len(found) == 1:
            url = watch_url(raw)
        title = lines[index] if heading == lines[index] else heading + "｜" + lines[index]
        entry = (kind, {"演唱会":"举办", "会员直播":"开播", "线上演唱会":"开播", "直播":"开播", "音乐公开":"公开"}[kind], start, title, venue, url)
        if entry not in entries:
            entries.append(entry)
        handled.add(index)
    return entries, {unicodedata.normalize("NFKC", raw[i]).strip() for i in handled}
