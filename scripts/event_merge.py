"""Reconcile FxTwitter VEVENTs without changing an existing subscription UID."""
import re
import unicodedata
from collections import defaultdict
from datetime import datetime

from build_calendar import JST, fold

BLOCK = re.compile(r"^BEGIN:VEVENT\n.*?^END:VEVENT\n", re.M | re.S)
UID = re.compile(r"(\d+)(?:-\d+)?@fxtwitter\.com")
DATE = "DTSTART;VALUE=DATE"
SESSION = re.compile(r"昼公演|夜公演|午前公演|午後公演|第?[一二三四\d]+部|第[\d一二三四]+夜")
SALE = re.compile(r"最速(?:チケット)?先行|[一二三四\d]+次先行|リセール|トレード|チケプラtrade|一般発売|先着|独占先行")
NOISE = re.compile(r"本日|今日|明日|明後日|決定|お知らせ|詳細|開催|開演|より|配信開始|開場|まもなく|このあと|この後")
DATES = re.compile(r"(?:20\d\d[年/.-])?\d{1,2}[月/]\d{1,2}日?(?:\([月火水木金土日祝・]+\))?|\d{1,2}(?::\d\d|時(?:\d+分)?)")


def compact(text):
    return re.sub(r"[\W_]+", "", text)


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold()


def identifiers(title, body):
    """Prefer event-specific names to generic phrases like 'LIVE' or '受付'."""
    keys = set()
    names = re.findall(r"[「『]([^」』]+)[」』]", title)
    if not names:
        names = re.findall(r"[「『]([^」』]+)[」』]", body)
    for name in names:
        name = compact(name)
        if name and name not in ("nightowls", "aimer", "live", "チケット"):
            keys.add(("name", name))
    # A show suffix is often written as #Aimer_name in the reminders.
    for tag in re.findall(r"#aimer_([\w]+)|[-ー]\s*([a-z][a-z0-9]+)\s*[-ー]", body):
        keys.add(("series", tag[0] or tag[1]))
    for link in re.findall(r"https?://[^\s]+/news/detail/\d+", body):
        keys.add(("detail", link))
    label = compact(NOISE.sub("", DATES.sub("", re.sub(r"#(?:あうるず|owls)\b", "", title))))
    if len(label) >= 3 and label not in ("live", "aimer", "受付期間", "販売期間", "チケット", "生配信"):
        keys.add(("label", label))
    return keys


def incidental(title, body, timed):
    """Discard references to a show, not the sale or other event itself."""
    if re.search(r"会場販売|物販|ネタバレ|レポート|準備を進め|をベースに|振り返|ご来場ありがとう", title):
        return True
    if re.search(r"(?:本日|明日|今日)\s*\d{1,2}(?::\d\d|時)より$", title):
        if re.search(r"(?:本日|明日|今日)\s*\d{1,2}(?::\d\d|時)より[、\s]*(?:視聴)?(?:チケット|グッズ|受付|販売)", body):
            return True
    if timed or re.search(r"開場\s*/\s*開演|開演\s*[:\d]|公演決定|開催決定|出演決定|開催が決定", body):
        return False
    return bool(re.search(r"先着|先行受付|先行は|受付開始|グッズ|物販|ライブレポート", body)
                and re.search(r"公演$|の追加公演に", title))


class Event:
    def __init__(self, block):
        self.block = block
        lines = re.sub(r"\n[ \t]", "", block).splitlines()
        self.fields = f = dict(line.split(":", 1) for line in lines if ":" in line)
        match = UID.fullmatch(f.get("UID", ""))
        self.post = match[1] if match and "X-AIMER-PARSED" in f else None
        if not self.post:
            return
        self.time = f.get("DTSTART")
        day = (datetime.strptime(self.time, "%Y%m%dT%H%M%S%z").astimezone(JST).strftime("%Y%m%d")
               if self.time else f[DATE])
        kind, _, title = f["SUMMARY"].partition("｜")
        self.bucket = (day, kind)
        self.title = normalize(title)
        body = normalize(f["DESCRIPTION"].replace(r"\n", "\n"))
        self.ignore = kind == "演唱会·举办" and incidental(self.title, body, self.time)
        self.keys = identifiers(self.title, body)
        self.venue = compact(normalize(f.get("LOCATION", "")))
        self.session = SESSION.findall(self.title) or SESSION.findall(body)
        self.sale = ""
        if "票务" in kind:
            stage = SALE.search(self.title) or SALE.search(body)
            if stage:
                self.sale = re.sub(r"チケプラtrade|トレード", "リセール", stage[0].replace("チケット", ""))
        self.watch = f.get("URL", "") if "开播" in kind and "/status/" not in f.get("URL", "") else ""

    def matches(self, other):
        if self.time and other.time and self.time != other.time:
            return False
        if self.venue and other.venue and self.venue not in other.venue and other.venue not in self.venue:
            return False
        if self.session and other.session and self.session != other.session:
            return False
        if self.sale and other.sale and self.sale != other.sale:
            return False
        if self.post == other.post and self.title == other.title:
            return True
        shared = self.keys & other.keys

        for key in ("series", "name"):
            if any(k == key for k, _ in self.keys) and any(k == key for k, _ in other.keys):
                if not any(k == key for k, _ in shared):
                    return False
        return bool(shared or (self.watch and self.watch == other.watch))

    def enrich(self, other, stamp):
        """Fill missing details, retaining the original UID and never regressing to all-day."""
        fields = self.fields.copy()
        if not self.time and other.time:
            fields.pop(DATE)
            fields["DTSTART"] = other.time
            fields["SUMMARY"] = other.fields["SUMMARY"]
            fields["DESCRIPTION"] = other.fields["DESCRIPTION"]
            if not self.watch:
                fields["URL"] = other.fields["URL"]
        if len(other.venue) > len(self.venue):
            fields["LOCATION"] = other.fields["LOCATION"]
        if other.watch and not self.watch:
            fields["URL"] = other.watch
        if fields == self.fields:
            return self
        fields["SEQUENCE"] = str(int(fields.get("SEQUENCE", 0)) + 1)
        fields["DTSTAMP"] = stamp
        lines = [fold(k + ":" + v) for k, v in fields.items() if k not in ("BEGIN", "END")]
        return Event("BEGIN:VEVENT\n" + "\n".join(lines).replace("\r\n", "\n") + "\nEND:VEVENT\n")


def reconcile(content, stamp, additions=""):
    """Calendar order gives published UIDs priority over newly appended posts."""
    groups = defaultdict(list)
    kept = []
    # Backfills can assign a different ordinal to a post's events after a rule change.
    # Reserve every published UID, including those of discarded duplicates.
    used = set(re.findall(r"^UID:(.+)$", content, re.M))
    published = BLOCK.findall(content)
    for position, block in enumerate(published + BLOCK.findall(additions)):
        event = Event(block)
        if not event.post:
            kept.append(event)
            continue
        if event.ignore:
            continue
        indices = groups[event.bucket]
        matches = [i for i in indices if kept[i].matches(event)]
        if len(matches) > 1:
            exact = [i for i in matches if kept[i].time == event.time and kept[i].title == event.title]
            if exact:
                matches = exact
        if len(matches) == 1:
            index = matches[0]
            kept[index] = kept[index].enrich(event, stamp)
        else:
            # Never choose between several plausible shows on an ambiguous day.
            uid = event.fields["UID"]
            if uid in used and position >= len(published):
                n = 2
                while f"{event.post}-{n}@fxtwitter.com" in used:
                    n += 1
                uid = f"{event.post}-{n}@fxtwitter.com"
                event = Event(re.sub(r"^UID:.*$", "UID:" + uid, block, flags=re.M))
            used.add(uid)
            indices.append(len(kept))
            kept.append(event)
    header = BLOCK.sub("", content).removesuffix("END:VCALENDAR\n")
    return header + "".join(e.block for e in kept) + "END:VCALENDAR\n"
