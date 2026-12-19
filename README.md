# Aimer 活动订阅日历

订阅一次，就能在日历里查看 Aimer 的演唱会、NIGHT OWLS 会员直播、开票时间和回放期限。日历通过 [FxTwitter](https://api.fxtwitter.com/2/profile/Aimer_and_staff/statuses) 读取 [@Aimer_and_staff](https://x.com/Aimer_and_staff) 的公开公告，从日文正文提取日程。

## 订阅日历

在日历应用里选择「添加订阅日历」或「通过网址添加」，粘贴下面的完整地址并保存。

```text
https://raw.githubusercontent.com/qaimetr422/Aimer-calendar/main/site/aimer.ics
```

**已经订阅过这个地址的用户无需重新订阅。** 定时更新和手动更新都发布到同一个地址。日历应用会按自己的刷新周期同步。直接下载并导入 ICS 文件只能获得当时的日程。

[查看日历文件](site/aimer.ics) · [查看日历更新记录](https://github.com/qaimetr422/Aimer-calendar/commits/main/site/aimer.ics) · [查看工作流状态](https://github.com/qaimetr422/Aimer-calendar/actions/workflows/main.yml)

## 日历里有什么

| 类别 | 可识别的日程 |
| --- | --- |
| 演唱会与音乐节 | 正式公演、追加公演、音乐节出演时间和场地 |
| 演唱会票务 | 会员优先抽选、先到先得（先着）、一般发售、官方转售的开始和截止时间 |
| 直播与线上演唱会 | NIGHT OWLS 会员限定直播、线上演唱会、YouTube Live 等公开直播，能识别观看链接时会一并附上 |
| 直播票务与回放 | 观看券发售、购票截止、回放开放和截止时间 |
| 其他活动 | 周边预售、音乐作品公开、听众来信及投稿征集 |

### 时间和场次

- **时间按日本当地时间解读。** 例如东京公演在日本时间 17:30 开演，使用北京时间的日历会显示 16:30。只公布日期时，先显示为全天事件。
- **相对日期以发帖当天为准。** 「本日」「明日」「明後日」分别指日本当地发帖日、次日和后天。补抓旧帖时也沿用原帖日期。
- **同一活动的预告和提醒会尝试合并。** 程序先按日本当地日期、活动类型和动作分组，再核对活动名、专属标签、详情页或观看链接。后续公告补充开演时间、地点或观看链接时，会沿用原日程的标识。
- **同一天可以有多条日程。** 午场和晚场、不同售票阶段、开票和截止、直播和回放分别保留。信息不足以判断是否同场时，也可能保留多条记录。

> 日历只读取官方账号的公开文字。仅出现在图片、外部网页或会员专区的信息可能遗漏。遇到取消、延期等公告时，程序会跳过相关帖子，已有日程可能仍然保留。购票、出行前请核对官方最新公告。

## 更新与补抓

**北京时间每月单数日 00:13** 计划自动运行，例如每月 1 日、3 日、5 日。实际启动时间可能受 GitHub Actions 排队影响。

有仓库运行权限的用户也可以[手动更新](https://github.com/qaimetr422/Aimer-calendar/actions/workflows/main.yml)。点击 **Run workflow**，选择 `main` 分支，填写 `pages` 后运行。

| `pages` | 用途 |
| --- | --- |
| `0`（默认） | 增量更新，只处理新帖 |
| `1` 至 `50` | 从最新一页开始重新解析指定页数，适合补抓漏掉的公告。实际范围取决于 FxTwitter 能返回的历史记录 |

两种方式都使用相同的去重规则。**工作流成功但没有新提交**，表示生成的文件与仓库中的版本相同。若抓取失败，原订阅文件仍可使用。

### 遇到 FxTwitter 404 怎么办

先在工作流日志里查看失败的是首页（`first page`）还是后续页（`next page`）。如果手动运行连续失败，可以稍后再试。自动和手动运行的重试间隔不同。

| 触发方式 | 单页请求发生 404、429、服务器错误或超时时 |
| --- | --- |
| 定时运行 | 每次等待 2 分钟，最多重试 4 次，剩余时间不足时提前停止 |
| 手动运行 | 分别等待 2 秒、4 秒，最多重试 2 次 |

抓取脚本限时 9 分钟，整个任务限时 10 分钟。首页请求遇到 404 后，程序还会去掉 `count=20` 参数重试。

## 维护与测试

| 文件 | 用途 |
| --- | --- |
| [site/aimer.ics](site/aimer.ics) | 订阅文件，保存日程和增量抓取记录 |
| [main.yml](.github/workflows/main.yml) | 定时运行、手动补抓和提交日历 |
| [update_aimer_calendar.py](scripts/update_aimer_calendar.py) | 获取推文、解析票务与期限、写入 ICS |
| [announcement_events.py](scripts/announcement_events.py) | 识别演唱会、直播、音乐公开、场地及观看链接 |
| [event_merge.py](scripts/event_merge.py) | 跨推文匹配活动、补充信息和去重 |
| [build_calendar.py](scripts/build_calendar.py) | 共用日期及 ICS 工具，另含独立的 RSS 生成入口 |

在仓库根目录使用 Python 3.9 或以上版本，无需安装第三方 Python 包。

```sh
# 运行离线测试
python3 -m unittest discover -s tests

# 联网更新本地 site/aimer.ics
python3 scripts/update_aimer_calendar.py
```

日常更新只使用 FxTwitter。单独运行 `scripts/build_calendar.py` 会从 RSS 和 `data/` 重新生成同一路径的日历，请留意本地文件变化。
