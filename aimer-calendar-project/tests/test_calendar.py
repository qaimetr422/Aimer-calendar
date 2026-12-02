import unittest
from datetime import date
from scripts.build_calendar import extract, render, feed_items, resolve, DATE

class CalendarTests(unittest.TestCase):
    def item(self,text):
        return {'source':'https://x.com/Aimer_and_staff/status/123','posted':date(2026,12,1),'text':text,'links':['https://example.com/detail']}
    def test_ticket_range(self):
        ev, reason=extract(self.item('チケット先行受付期間：2026年12月5日 12:00〜12月15日 23:59'))
        self.assertEqual([(e['category'],e['date'],e['time']) for e in ev],[('抽票开始','2026-12-05','12:00'),('抽票截止','2026-12-15','23:59')])
        self.assertIsNone(reason)
    def test_concert_and_location(self):
        ev,_=extract(self.item('公演日：2027年2月5日 18:00\n会場：東京ガーデンシアター'))
        self.assertEqual(ev[0]['location'],'東京ガーデンシアター')
        self.assertIn(b'DTSTART:20270205T090000Z',render({ev[0]['uid']:ev[0]}))
    def test_all_day(self):
        ev,_=extract(self.item('新商品発売：12月20日'))
        self.assertEqual(ev[0]['date'],'2026-12-20')
        ics=render({ev[0]['uid']:ev[0]})
        self.assertIn(b'DTEND;VALUE=DATE:20261221',ics)
        self.assertTrue(all(len(line)<=75 for line in ics.split(b'\r\n')))
    def test_cancel(self):
        ev,reason=extract(self.item('12月20日公演中止のお知らせ'))
        self.assertFalse(ev); self.assertIn('人工',reason)
    def test_no_date(self):
        self.assertFalse(extract(self.item('ライブ開催決定！'))[0])
    def test_no_url_date(self):
        self.assertFalse(extract(self.item('ライブ詳細 https://example.com/12/20'))[0])
    def test_feed(self):
        xml=b'<rss version="2.0"><channel><item><link>https://x.com/Aimer_and_staff/status/123</link><description><![CDATA[<p>LIVE 12/20</p><a href="https://example.com">info</a>]]></description><pubDate>Tue, 01 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>'
        entries=feed_items(xml)
        self.assertEqual(entries[0]['posted'],date(2026,12,1))
        self.assertEqual(extract(entries[0])[0][0]['date'],'2026-12-20')
    def test_wrong_account(self):
        with self.assertRaises(ValueError): feed_items(b'<rss><channel><item><link>https://x.com/another/status/123</link></item></channel></rss>')
    def test_invalid_feed(self):
        with self.assertRaises(ValueError): feed_items(b'<html>error</html>')
    def test_year_rollover(self):
        ev,_=extract(self.item('商品発売：1月5日'))
        self.assertEqual(ev[0]['date'],'2027-01-05')
    def test_no_inferred_duration(self):
        ev,_=extract(self.item('生配信：12月20日 20:00'))
        self.assertNotIn(b'DTEND',render({ev[0]['uid']:ev[0]}))

if __name__=='__main__': unittest.main()
