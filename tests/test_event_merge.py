import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from event_merge import BLOCK, Event, reconcile
from update_aimer_calendar import JST, events

DAY = datetime(2026, 12, 19, tzinfo=JST)
STAMP = "20261220T000000Z"
EMPTY = "BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR\n"


def post(number, text):
    return events(str(number), text, DAY, f"https://fxtwitter.com/Aimer_and_staff/status/{number}",
                  "20261219T000000Z")


class MergeTests(unittest.TestCase):
    def merged(self, *posts):
        batch = "".join(posts)
        result = reconcile(EMPTY, STAMP, batch)
        self.assertEqual(result, reconcile(result, STAMP, batch))
        blocks = BLOCK.findall(result)
        fields = [Event(b).fields for b in blocks]
        self.assertEqual(len(fields), len({f["UID"] for f in fields}))
        return fields

    def test_upgrade_and_japan_date(self):
        day = post(1, "「東京の星」追加公演 1月23日")
        timed = post(2, "「東京の星」追加公演 1月23日 開演 00:30\n会場：東京国際フォーラム")
        event, = self.merged(day, timed)
        self.assertEqual(event["UID"], "1@fxtwitter.com")
        self.assertEqual(event["SEQUENCE"], "2")
        self.assertEqual(event["DTSTAMP"], STAMP)
        self.assertEqual(event["LOCATION"], "東京国際フォーラム")
        self.assertEqual(event["DTSTART"], "20270122T153000Z")
        self.assertNotIn("DTSTART;VALUE=DATE", event)
        reverse, = self.merged(timed, day)
        self.assertEqual(reverse["DTSTART"], event["DTSTART"])

    def test_member_radio_announcement_and_reminder(self):
        first = post(1, "#OWLS｜初生配信決定\n12月19日20:00〜\nNIGHT OWLSにてラジオ生配信")
        second = post(2, "#あうるず｜初生配信\n本日12月19日20:00〜\nNIGHT OWLSにてラジオ生配信\n視聴URL https://example.com/radio")
        event, = self.merged(first, second)
        self.assertEqual(event["URL"], "https://example.com/radio")
        self.assertEqual(event["UID"], "1@fxtwitter.com")

    def test_keep_distinct_shows(self):
        shows = [post(1, "「星」公演 1月23日 14:00"),
                 post(2, "「星」公演 1月23日 18:00"),
                 post(3, "「月」公演 1月23日 18:00"),
                 post(4, "「星」公演 1月24日 18:00")]
        self.assertEqual(len(self.merged(*shows)), 4)
        self.assertEqual(len(self.merged(post(5, "「星」昼公演 1月23日"),
                                         post(6, "「星」夜公演 1月23日"))), 2)
        self.assertEqual(len(self.merged(post(7, "「星」公演 1月23日\n会場：東京"),
                                         post(8, "「星」公演 1月23日\n会場：大阪"))), 2)

    def test_multiple_shows_in_one_post(self):
        self.assertEqual(len(self.merged(post(1, "「星」公演 1月23日\n「月」公演 1月23日"))), 2)

    def test_separate_phases(self):
        first = post(1, "「星」最速先行受付 12月19日12:00〜12月19日20:00")
        second = post(2, "「星」二次先行受付 12月19日12:00〜12月19日20:00")
        live = post(3, "「星」オンラインコンサート 12月19日20:00\nアーカイブ配信 12月19日20:00まで")
        self.assertEqual(len(self.merged(first, second, live)), 6)

    def test_keep_ticket_only(self):
        text = "1月23日(土)東京国際フォーラム公演\n「Aimer Premium Concert - hiss -」\n"
        reminder = post(1, text + "本日12:00よりNIGHT OWLS先着が受付開始となりました。")
        repeat = post(2, text + "12月19日12:00よりNIGHT OWLS先着が受付開始となります。")
        ticket, = self.merged(reminder, repeat)
        self.assertTrue(ticket["SUMMARY"].startswith("演唱会票务·开始"))

    def test_incidental_references(self):
        report = post(1, "1月23日の追加公演に向けてネタバレを避けたい方はご注意ください")
        merch = post(2, "※1月23日の追加公演でも会場販売を予定しております")
        self.assertFalse(self.merged(report, merch))

    def test_preserve_existing_uid_on_backfill(self):
        before = reconcile(EMPTY, STAMP, post(1, "「星」公演 1月23日"))
        batch = post(1, "「月」公演 1月24日\n「星」公演 1月23日")
        after = reconcile(before, STAMP, batch)
        self.assertEqual(after, reconcile(after, STAMP, batch))
        star, moon = [Event(b).fields for b in BLOCK.findall(after)]
        self.assertEqual(star["UID"], "1@fxtwitter.com")
        self.assertEqual(moon["UID"], "1-2@fxtwitter.com")
