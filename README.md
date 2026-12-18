# Aimer 活动订阅日历

把 Aimer 官方 X 账号 [@Aimer_and_staff](https://x.com/Aimer_and_staff) 公告里的抽票、周边销售、音乐公开和投稿征集日期，整理成可持续订阅的日历。日程由程序根据日文正文提取，每条附有原帖链接，便于核对。

## 订阅日历

复制下面的地址，在日历应用里选择「添加订阅日历」或「通过网址添加」。已经订阅此地址的用户会随客户端刷新收到更新。

```text
https://raw.githubusercontent.com/qaimetr422/Aimer-calendar/main/site/aimer.ics
```

## 时间怎么读

- **有明确时刻**的公告使用日本时间。例如「お便り受付は、本日23:59まで」会记为发帖当天日本时间 23:59 截止，在北京时间的日历里显示为当天 22:59。
- **只有日期**的公告记为全天事件。能识别起止日期的受付公告可以生成开始、截止两条日程。
- 「本日」「明日」「明後日」以原帖在日本的发布日期为基准。规则只读取正文，图片里的日期可能遗漏。遇到取消或延期关键词会跳过该帖，已有日程仍需对照官方公告核实。

## 自动更新

北京时间每月单数日 00:13 计划运行。FxTwitter 临时错误或首屏为空时，定时任务每次失败后等待 2 分钟，最多重试 4 次。抓取脚本限时 9 分钟，整个任务限时 10 分钟。

仅通过 FxTwitter 获取官方账号公告，识别先着票务、NIGHT OWLS 会员直播、线上演唱会、直播票务和回放期限。升级后首次自动重读最近 5 页（受接口可用范围限制）。在 Actions → Update Aimer calendar → Run workflow 中可指定 pages 为 1 至 50 重新解析历史推文，0 为正常增量更新。保留已有事件，按推文、类型、动作和时间去重。


脚本通过 FxTwitter 读取账号时间线。没有历史记录时请求最近一页（20 条）；之后根据已记录的帖子 ID 翻页，补抓新帖。历史日程会保留。脚本将结果写回同一个 ICS 文件，工作流仅在文件有变化时提交。订阅端的刷新时间取决于日历应用。

## 仓库维护

| 路径 | 用途 |
| --- | --- |
| `.github/workflows/main.yml` | 定时和手动更新，提交有变化的日历 |
| `scripts/update_aimer_calendar.py` | 抓取 FxTwitter、解析公告、更新 ICS |
| `site/aimer.ics` | 当前订阅文件，内含历史日程和增量抓取记录 |
| `site/_headers` | 将 site 目录部署到支持此配置的静态托管服务时使用 |
| `scripts/build_calendar.py` | 共用的日期和 ICS 函数，以及可独立运行的 RSS 生成工具 |
| `data/`、`tests/` | RSS 工具的事件、人工修正、待核对记录和离线测试 |

在仓库根目录使用 Python 3.9 或以上版本，无需安装第三方 Python 包：

```sh
python3 -m unittest discover -s tests
python3 scripts/update_aimer_calendar.py
```

第一条运行离线测试，第二条联网更新本地订阅文件。线上流程直接发布仓库中的 ICS。RSS 工具另有独立入口，可通过 `python3 scripts/build_calendar.py --fixture 文件.xml` 试读本地 RSS；直接运行该工具会使用 RSS 和 `data/` 数据重新生成同一路径的日历。
