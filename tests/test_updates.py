import sys
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import update_aimer_calendar as app

POST = "1月23日(土)東京国際フォーラム公演\n「Aimer Premium Concert 2026」\n本日12:00よりNIGHT OWLS先着が受付開始となりました。"
DAY = datetime(2026, 12, 19, tzinfo=app.JST)


class UpdateTests(unittest.TestCase):
    def render(self, text):
        return app.events("123", text, DAY, "https://example.com", "20261219T000000Z")

    def test_first_come(self):
        result = self.render(POST)
        self.assertIn("演唱会票务·开始", result)
        self.assertIn("20261219T030000Z", result)
        self.assertNotIn("20270123T030000Z", result)

    def test_members(self):
        result = self.render("NIGHT OWLS限定生配信 本日20:00\n視聴URL https://example.org/watch")
        self.assertIn("会员直播·开播", result)
        self.assertIn("URL:https://example.org/watch", result)

    def test_stream(self):
        self.assertIn("直播·开播", self.render("TikTok LIVE 明日21時"))
        self.assertNotIn("开播", self.render("新曲配信リリース 本日12時"))

    def test_ranges(self):
        result = self.render("オンラインコンサート 12月25日19:00\n配信チケット販売 12月19日12:00〜12月20日23:59\nアーカイブ配信 12月26日〜12月30日まで")
        for part in ["线上演唱会·开播", "直播票务·开始", "直播票务·截止", "直播回放·开始", "直播回放·截止", "20261220T145900Z"]:
            self.assertIn(part, result)
        self.assertEqual(result.count("BEGIN:VEVENT"), 5)

    def test_retries(self):
        with patch.object(app, "urlopen", side_effect=URLError("offline")), patch.object(app, "sleep") as sleep:
            with self.assertRaises(RuntimeError):
                app.fetch_page(None, app.monotonic() + 535)
            self.assertEqual([c.args for c in sleep.call_args_list], [(120,)] * 4)

    def test_backfill(self):
        post = dict(id="123", text=POST, created_timestamp=DAY.timestamp(), author=dict(screen_name="Aimer_and_staff"))
        page = dict(code=200, results=[post], cursor=dict(bottom=None))
        with TemporaryDirectory() as tmp, patch.object(app, "CALENDAR", Path(tmp)/"test.ics"), patch.object(app, "fetch_page", return_value=page), patch.dict(app.os.environ, BACKFILL_PAGES="5"):
            app.CALENDAR.write_text("BEGIN:VCALENDAR\nX-AIMER-TIMELINE-IDS:123\nEND:VCALENDAR\n")
            app.main()
            saved = app.CALENDAR.read_bytes()
            self.assertIn("演唱会票务".encode(), saved)
            app.main()
            self.assertEqual(saved, app.CALENDAR.read_bytes())
