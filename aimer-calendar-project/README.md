# Aimer 官方活动自动订阅日历

GitHub Free 私有仓库 + RSSHub + GitHub Actions + Cloudflare Pages Direct Upload。默认目标：`@Aimer_and_staff`；每周一日本时间 20:00（UTC 11:00）执行。无 X 官方 API、无付费 AI API、无额外 Python 依赖。

## 先确认 RSSHub 是否可用

浏览器打开 https://rsshub.app/twitter/user/Aimer_and_staff 。正常应显示 RSS/XML，且条目链接指向 `x.com/Aimer_and_staff/status/...` 或 `twitter.com/Aimer_and_staff/status/...`。公共实例可能被限流、要求认证或返回旧数据；本项目尚未验证真实 Aimer RSS 可用性。如果打不开，需要换成可用的可信 RSSHub 实例。自建 RSSHub 的 X 路由可能需要登录认证；不应把 X 密码或 Cookie 提供给不可信的公共实例。

RSSHub 文档：https://docs.rsshub.app/routes/twitter

## 第 1 步：创建 GitHub 私有仓库

1. 打开 https://github.com/new ，Repository name 填 `aimer-calendar`，Visibility 选 **Private**，可先勾选 Add a README file，创建仓库。默认分支用 `main`。
2. 解压项目 ZIP，上传所有文件到仓库根目录（不要再套一层 `aimer-calendar` 文件夹）。必须上传隐藏目录 `.github`。GitHub 网页上传文件时某些设备会忽略隐藏目录，上传后检查 `.github/workflows/update.yml` 是否存在；如不存在，在仓库选择 Add file → Create new file，文件名输入 `.github/workflows/update.yml`，粘贴压缩包内该文件内容，提交到 main。其他 `scripts`、`data`、`site`、`tests` 文件夹也要保留完整目录结构。GitHub Desktop / Git 命令行同样可以上传。
3. Settings → Actions → General，确认允许 Actions；Workflow permissions 选择 Read and write permissions（如可选）并保存。工作流也显式声明 `contents: write`。

## 第 2 步：创建 Cloudflare Pages（Direct Upload）

1. 登录 https://dash.cloudflare.com/ ，进入 Workers & Pages。选择创建应用，选择 Pages，再选择 Direct Upload / Upload assets（上传静态资源）。界面可能调整；不要选 Git 连接。
2. Project name 填 `aimer-calendar` 或其他未被占用的名称。上传随项目交付的独立 `aimer-calendar-site.zip`（仅包含 `aimer.ics` 和 `_headers`）。也可上传项目内 `site` 文件夹的内容。不要上传完整项目 ZIP。
3. 首次部署后，记录 Cloudflare 实际项目名及正式域名，如 `https://aimer-calendar.pages.dev`。项目生产分支使用 `main`。若你看到不同生产分支，在 `.github/workflows/update.yml` 的最后一行把 `--branch=main` 改成实际生产分支，确保更新发布到正式域名而非预览域名。
4. 初始 ICS 为空，属于正常情况。只有 RSS 获取与解析成功后才会出现活动。

Cloudflare 官方说明：https://developers.cloudflare.com/pages/get-started/direct-upload/

## 第 3 步：创建 Cloudflare API Token

1. 在 Cloudflare 的账户 API Tokens 页面创建 Custom Token（自定义令牌），权限选 **Account → Cloudflare Pages → Edit**，账户资源范围只选择自己的 Cloudflare 账户；不要使用 Global API Key。记录生成的 Token（一般只显示一次）。
2. 在 Cloudflare Workers & Pages 页面或账户信息中找到 **Account ID**，复制它。无须绑定自有域名。
3. 回到 GitHub 私有仓库 → Settings → Secrets and variables → Actions → Secrets → New repository secret，分别创建：
   - `CLOUDFLARE_API_TOKEN`：刚创建的 Token
   - `CLOUDFLARE_ACCOUNT_ID`：Cloudflare Account ID
   - `RSSHUB_URL`：可选；仅在需要更换默认源时填可用的完整 HTTPS RSSHub 地址
4. 同一页面切换到 Variables，New repository variable：
   - `CLOUDFLARE_PROJECT_NAME`：Cloudflare Pages 的实际项目名（不是 URL）。

不要将 Token、Cookie、密钥发到聊天、提交到代码、填入 README 或公开文件中。账户令牌可撤销及重新创建。

Cloudflare 官方 CI 指南：https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/

## 第 4 步：第一次运行并核查

GitHub → Actions → Update Aimer calendar → Run workflow → main → Run workflow。

成功时，工作流先执行离线测试，再抓取 RSS、更新数据和 ICS、提交私有仓库，然后用 Wrangler 直接发布 `site/`。无需依赖 GitHub Pages 或 Git 提交触发 Cloudflare 构建。

- 查看 Fetch and generate 日志中的 RSS 条目、日历事件及待核对条数。
- 若抓取失败，旧的 ICS 与已部署的公开日历不会被清空。优先检查 `RSSHUB_URL`，而不是修改生成脚本。
- 若保存失败，检查仓库写权限和 main 分支规则。
- 若部署失败，检查 Token 权限、Account ID、项目名和生产分支。已经保存的事件不会因部署失败丢失；下次运行会重试部署。
- 成功后打开 `https://你的实际项目名.pages.dev/aimer.ics`，应获得 ICS。请核对每条活动与官方原帖一致，再订阅。

## 第 5 步：手机订阅

iPhone：设置 → App → 日历 → 日历账户 → 添加账户 → 其他 → 添加已订阅的日历（旧系统菜单路径可能不同）。服务器填 `https://你的实际项目名.pages.dev/aimer.ics`。也可在日历 App 的日历列表里添加订阅（如果系统提供该入口）。

Google 日历：在电脑网页端，其他日历旁的 + → 通过网址添加，填同一 HTTPS 地址，再在手机同步。各日历客户端的订阅刷新频率不同，不保证 Actions 完成后立即显示。不要选择一次性导入，否则后续不会同步。

## 识别与维护

- 演唱会、直播、商品发售、抽票开始和截止：使用日文关键词和明确日期；对能识别的抽票日期范围生成两个事件。
- 日期没有年份时，结合原帖日期推断并写入事件备注；未明确结束时间的定时事件不捏造时长，未知时间用全天事件。地点只从明确标注的「会場：」「場所：」等字段提取。保留原帖及文本中可见链接。
- 只接收官方账号帖子链接；不抓取图片、外部详情页或无法读取的转发内容。规则识别可能漏掉、误判、不能理解复杂日文，不能当作官方活动完整清单。
- 同一原帖、类别、日期及顺序产生稳定 UID；不同帖子重复公告可能生成重复事件。改期、取消和无法解析的含日期公告记录在私有 `data/review.json`，不会自动取消旧事件。请人工核对。
- `data/events.json` 是累积事件；`data/overrides.json` 用于人工修正。不要直接修改公开 ICS，因为每次运行会重新生成。修正后可手动 Run workflow。例：

```json
{
  "hide": ["需要隐藏的事件UID"],
  "edit": {
    "需要更正的事件UID": {"date": "2027-02-05", "time": "18:00", "location": "官方公布的会场"}
  },
  "add": []
}
```

`hide` 用于取消或去重；`edit` 用于修改旧事件；`add` 可以补充人工核实的事件，字段参照 `events.json`。改期时请保持旧 UID，避免订阅客户端生成新事件。人工添加的 UID 必须唯一。所有日历内容均公开，不要加入个人信息。

- 每周运行可能错过 RSS 短期保留的旧帖，尤其是高频发帖时期。GitHub 定时任务也可能延迟。若需要更高覆盖率，可以另行增加抓取频次。
- GitHub Free 私有仓库 Actions 和 Cloudflare Pages 免费层均存在额度限制；每周任务设计为低消耗，但不保证永远免费。

## 项目文件

```
.github/workflows/update.yml   定时抓取、测试、保存、直接部署
scripts/build_calendar.py     RSS 解析、活动提取、ICS 生成
 data/events.json               私有活动状态
 data/review.json               私有待核对记录
 data/overrides.json            私有人工修正
 site/aimer.ics                 唯一公开日历（初始为空）
 site/_headers                  ICS 类型及缓存配置
 tests/test_calendar.py         11 项离线测试
```

本项目仅发布 `site/`；不会发布私有仓库其他文件。真实 RSS 和你的 Cloudflare 账户部署必须由你首次运行验证。无需把 GitHub 仓库改成 Public。
