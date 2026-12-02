"""RSSHub -> private state -> public iCalendar. Standard library only."""
import argparse
import hashlib
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
JST = ZoneInfo('Asia/Tokyo')
DEFAULT_URL = 'https://rsshub.app/twitter/user/Aimer_and_staff'
STATE = ROOT / 'data/events.json'
OUTPUT = ROOT / 'site/aimer.ics'
DATE = re.compile(r'(?<![\d/])(?:(?P<year>20\d{2})\s*[年/.-]\s*)?(?P<month>\d{1,2})\s*(?:月|/)(?P<day>\d{1,2})\s*(?:日)?(?!\d)')
CLOCK = re.compile(r'^\s*(?:[（(][月火水木金土日祝曜日・ ]+[)）])?\s*(?:開演\s*|開始\s*|START\s*)?(\d{1,2})[:：](\d{2})(?!\d)', re.I)
TICKET = re.compile(r'抽選|先行受付|チケット|応募|申込|申し込み|エントリー')
START = re.compile(r'受付開始|応募開始|申込開始|受付期間|応募期間|申込期間|エントリー開始|受付スタート|先行受付')
END = re.compile(r'締め切り|締切り?|受付終了|応募終了|申込終了|まで|〆切|締切')
RULES = [('商品发售', r'発売|販売開始|受注開始|予約開始|リリース'), ('直播', r'生配信|ライブ配信|配信ライブ|生放送|YouTube\s*Live'), ('演唱会', r'公演日|公演日時|開催日|開催日時|公演|コンサート|ツアー|LIVE|ライブ')]
RANGE = re.compile(r'[~〜～−–—]|から')
URL = re.compile(r'https?://[^\s<>"）)]+')
POST = re.compile(r'https?://(?:www\.)?(?:x\.com|twitter\.com)/Aimer_and_staff/status/(\d+)', re.I)
LOCATION = re.compile(r'(?:会場|場所|Venue)\s*[:：]\s*([^\n。]{2,100})', re.I)
CANCEL = re.compile(r'中止|延期|日程変更|開催見送り|公演変更')

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links = [], []
    def handle_starttag(self, tag, attrs):
        if tag in ('br','p','div','li'): self.parts.append('\n')
        if tag == 'a':
            h = dict(attrs).get('href', '')
            if h.startswith(('https://','http://')): self.links.append(h)
    def handle_endtag(self, tag):
        if tag in ('p','div','li'): self.parts.append('\n')
    def handle_data(self, text): self.parts.append(text)

def plain(html):
    p = Plain(); p.feed(html or '')
    return unicodedata.normalize('NFKC', ''.join(p.parts)).strip(), p.links

def localname(tag): return tag.rsplit('}',1)[-1]

def parse_time(value):
    if not value: return None
    try: d = parsedate_to_datetime(value)
    except (ValueError, TypeError):
        try: d = datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError: return None
    return d.astimezone(JST).date() if d.tzinfo else None

def feed_items(raw):
    root = ET.fromstring(raw)
    if localname(root.tag) not in ('rss','feed','RDF'): raise ValueError('不是 RSS/Atom XML')
    items = []
    for entry in root.iter():
        if localname(entry.tag) not in ('item','entry'): continue
        fields = {}
        for child in entry:
            name = localname(child.tag)
            value = ''.join(child.itertext()).strip()
            if name == 'link' and child.attrib.get('href'):
                if child.attrib.get('rel','alternate') != 'alternate': continue
                value = child.attrib['href']
            if value: fields.setdefault(name, value)
        link = fields.get('link','')
        found = POST.search(link) or POST.search(fields.get('guid','')) or POST.search(fields.get('id',''))
        if not found: continue
        # Only items linked to the chosen official account are accepted.
        source = 'https://x.com/Aimer_and_staff/status/' + found.group(1)
        title, tl = plain(fields.get('title',''))
        body, bl = plain(fields.get('encoded') or fields.get('content') or fields.get('description') or fields.get('summary',''))
        text = body if body else title
        if title and title not in text and not DATE.search(text): text = title + '\n' + text
        items.append(dict(source=source, text=text, links=list(dict.fromkeys(tl+bl+URL.findall(text))), posted=parse_time(fields.get('pubDate') or fields.get('published') or fields.get('updated') or fields.get('date'))))
    if not items: raise ValueError('RSS 中没有可验证为 Aimer 官方账号的条目；保留旧日历')
    return items

def get_feed(url):
    if urlparse(url).scheme != 'https': raise ValueError('RSSHUB_URL 必须为 HTTPS')
    req = Request(url, headers={'User-Agent':'AimerCalendar/1.0','Accept':'application/rss+xml, application/atom+xml, application/xml, text/xml'})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as response:
                raw = response.read(5_000_001)
                if len(raw)>5_000_000: raise ValueError('RSS 太大')
                return feed_items(raw)
        except Exception as e:
            if attempt == 2: raise RuntimeError('RSS 获取或验证失败（'+type(e).__name__+'）；旧日历保留') from None
            import time; time.sleep(2**attempt)

def resolve(m, posted, inherited=None):
    year = int(m['year']) if m['year'] else inherited
    inferred = not bool(m['year']) and inherited is None
    if year is None:
        if posted is None: return None, False
        year = posted.year
    try: day = date(year, int(m['month']), int(m['day']))
    except ValueError: return None, False
    # Infer only within a bounded upcoming window relative to original post, not run date.
    if inferred and day < posted - timedelta(days=7):
        try: day = day.replace(year=year+1)
        except ValueError: return None, False
    if inferred and not (-7 <= (day-posted).days <= 300): return None, False
    return day, inferred

def make_event(item, cat, day, clock, inferred, line, pos):
    loc = LOCATION.search(item['text'])
    location = loc.group(1).strip() if loc else ''
    # Only clearly labelled location. Avoid imposing a fabricated duration.
    urls = [u.rstrip('。.,') for u in item['links'] if urlparse(u).scheme in ('http','https')][:8]
    description = item['text'][:3500]+'\n官方原帖：'+item['source']
    if urls: description += '\n原帖内链接：'+'\n'.join(urls)
    if inferred: description += '\n年份根据原帖发布时间推断，请核实。'
    title = 'Aimer｜'+cat+'｜'+re.sub(r'\s+',' ',line).strip()[:95]
    identity = f"{item['source']}|{cat}|{day}|{pos}"
    uid = hashlib.sha256(identity.encode()).hexdigest()[:32]+'@aimer-calendar'
    return dict(uid=uid, title=title, category=cat, date=day.isoformat(), time=clock, location=location, url=item['source'], description=description)

def extract(item):
    text = item['text']
    # Announcements of changes are queued for manual review, never silently invent replacements.
    if CANCEL.search(text): return [], '疑似取消、延期或改期，需人工核对'
    events = []
    context = ''
    for line in re.split(r'[\n。]+',text):
        line = line.strip()
        if not line: continue
        # Strip URLs before matching date patterns (URL path dates are not event dates).
        line = URL.sub('',line)
        matches = list(DATE.finditer(line))
        if not matches:
            if START.search(line) or TICKET.search(line) or any(re.search(p,line,re.I) for _,p in RULES): context=line
            continue
        scope = line if TICKET.search(line) or START.search(line) or any(re.search(p,line,re.I) for _,p in RULES) else context+' '+line
        ticket = bool(TICKET.search(scope) or START.search(scope))
        is_range = len(matches)==2 and RANGE.search(line[matches[0].end():matches[1].start()])
        if ticket:
            if is_range: categories=['抽票开始','抽票截止']
            elif len(matches)==1 and END.search(scope): categories=['抽票截止']
            elif len(matches)==1 and START.search(scope): categories=['抽票开始']
            else: continue
        else:
            cats=[c for c,p in RULES if re.search(p,scope,re.I)]
            if len(cats)!=1 or is_range: continue
            categories=[cats[0]]*len(matches)
        last_year=None
        for i,(m,cat) in enumerate(zip(matches,categories)):
            day,inferred=resolve(m,item['posted'],last_year if is_range else None)
            if not day: continue
            if i==0: last_year=day.year
            if is_range and i==1 and not m['year'] and events and day.isoformat()<events[-1]['date']:
                try: day=day.replace(year=day.year+1)
                except ValueError: continue
                inferred=True
            tail=line[m.end():matches[i+1].start() if i+1<len(matches) else len(line)]
            tm=CLOCK.match(tail); clock=None
            if tm and int(tm[1])<24 and int(tm[2])<60: clock=f'{int(tm[1]):02}:{int(tm[2]):02}'
            events.append(make_event(item,cat,day,clock,inferred,line,len(events)))
        context=''
    return events, None if events else '未识别到明确且可分类的活动日期'

def esc(s): return str(s).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
def fold(line):
    chunks=[]; buf=''
    for char in line:
        if len((buf+char).encode())>75: chunks.append(buf); buf=' '
        buf+=char
    chunks.append(buf); return '\r\n'.join(chunks)

def render(events):
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Aimer Calendar//ZH//EN','CALSCALE:GREGORIAN','X-WR-CALNAME:Aimer 官方活动','X-WR-TIMEZONE:Asia/Tokyo']
    for e in sorted(events.values(),key=lambda x:(x['date'],x.get('time') or '',x['uid'])):
        day=date.fromisoformat(e['date']); stamp=e.get('stamp','19700101T000000Z')
        lines += ['BEGIN:VEVENT','UID:'+e['uid'],'DTSTAMP:'+stamp,'SUMMARY:'+esc(e['title'])]
        if e.get('time'):
            dt=datetime.fromisoformat(e['date']+'T'+e['time']).replace(tzinfo=JST).astimezone(timezone.utc)
            lines += ['DTSTART:'+dt.strftime('%Y%m%dT%H%M%SZ')]
        else: lines += ['DTSTART;VALUE=DATE:'+day.strftime('%Y%m%d'),'DTEND;VALUE=DATE:'+(day+timedelta(days=1)).strftime('%Y%m%d')]
        lines += ['DESCRIPTION:'+esc(e.get('description','')),'CATEGORIES:'+esc(e.get('category',''))]
        if e.get('location'): lines += ['LOCATION:'+esc(e['location'])]
        if e.get('url'): lines += ['URL:'+e['url'].replace('\n','').replace('\r','')]
        lines += ['END:VEVENT']
    lines+=['END:VCALENDAR']; return ('\r\n'.join(map(fold,lines))+'\r\n').encode()

def write_json(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--fixture',type=Path,help='本地测试 RSS；不写入项目文件'); args=ap.parse_args()
    items=feed_items(args.fixture.read_bytes()) if args.fixture else get_feed(os.getenv('RSSHUB_URL') or DEFAULT_URL)
    old=json.loads(STATE.read_text(encoding='utf-8')); events=dict(old)
    review=json.loads((ROOT/'data/review.json').read_text(encoding='utf-8'))
    overrides=json.loads((ROOT/'data/overrides.json').read_text(encoding='utf-8'))
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    for item in items:
        found, reason=extract(item)
        for e in found:
            key=e['uid']; previous=events.get(key,{})
            e['stamp']=previous.get('stamp',stamp) if {k:v for k,v in previous.items() if k!='stamp'}==e else stamp
            events[key]=e
        if reason and (CANCEL.search(item['text']) or DATE.search(item['text'])):
            review[item['source']]={'reason':reason,'text':item['text'][:3500]}
        else: review.pop(item['source'],None)
    published={k:v for k,v in events.items() if k not in overrides.get('hide',[])}
    for k,v in overrides.get('edit',{}).items():
        if k in published: published[k]={**published[k],**v,'uid':k}
    for e in overrides.get('add',[]): published[e['uid']]=e
    data=render(published)
    if args.fixture:
        print(f'测试模式：{len(items)} 条官方 RSS，{len(published)} 个事件；未写入文件'); return
    write_json(STATE,events); write_json(ROOT/'data/review.json',review); OUTPUT.write_bytes(data)
    print(f'RSS {len(items)} 条；日历 {len(published)} 个事件；待核对 {len(review)} 条')

if __name__=='__main__': main()
