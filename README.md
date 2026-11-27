# 群组消息清理小助手 · Join / Leave Message Cleaner

<p>
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776ab">
  <img alt="Telethon" src="https://img.shields.io/badge/telethon-1.36%2B-2CA5E0">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Platform" src="https://img.shields.io/badge/platform-linux%20%7C%20macOS%20%7C%20windows-555">
</p>

**中文** · [English](README.en.md)

批量删除 Telegram 群里的「已加入群组 / 已退出群组」系统消息。按消息 ID 游标从新到旧翻历史，攒够一批就删一批，断点落盘，中断可续。

> **演示**：本项目是命令行工具，没有网页界面。效果见下方 `docs/images/demo.png`。

- 由 TG 困困开源 [@sad1881](https://t.me/sad1881) 困困承接各种业务 欢迎咨询

![群组消息清理小助手](docs/images/banner.png)

---

## 这是什么

群被引流号刷过之后，历史里会堆满「某某 已加入群组」这种系统消息：它们不是聊天内容，没法直接搜索，手动一条条删根本不现实。这个工具就是为这一件事写的：**只删进群 / 退群类系统消息，其余消息一条不碰**。

它走 Telegram 官方 MTProto 协议（Telethon 用户会话），用你自己的账号登录，扫指定群的历史，识别出四类系统动作后按 `message_id` 批量调用 `messages.deleteMessages`。删除动作由你的账号发起，所以**你的账号必须是该群管理员，并且拥有「删除消息」权限**。

边界说明：不做自动加群、不做群发、不做机器人托管，也不提供任何绕过平台限制的手段；它只是把你手动删一万条消息这件事，变成一条命令。

## 功能预览

![命令行演示](docs/images/demo.png)

> 上图为演示数据：先 `--dry-run` 看清要删多少条，确认后再 `--run` 真删，中途断了重新 `--run` 会从断点继续。

| 命令 | 作用 |
| --- | --- |
| `login.py --phone/--code/--password` | 分步登录，验证码与二级密码分开提交 |
| `login.py --info` | 打印账号、目标群、成员数、自己的管理员与删除权限 |
| `clean.py --dry-run` | 只扫描统计，报「可删 N 条」，不删任何东西 |
| `clean.py --run` | 真删，支持 `--limit` 试水与断点续传 |
| `clean.py --status` | 打印断点（cursor / scanned / matched / deleted / failed） |
| `clean.py --reset` | 清空断点，下次从最新一条重新扫 |

## 特性

- 🎯 **四类动作精准识别** —— 只匹配「被拉进群 / 通过链接进群 / 申请进群通过 / 退群或被踢」，普通消息、置顶、群名变更一概不动。
- 🔁 **游标翻页不跳条** —— 用 `offset_id` 从新到旧推进，删除不会让游标错位，边删边扫不漏消息。
- 💾 **断点续传** —— 每批删除后把 `cursor_id` 落盘，断电、断网、Ctrl+C 之后重跑 `--run` 接着删。
- 🚦 **限速与频控兜底** —— 默认 20 条/秒，遇到 `FloodWaitError` 自动休眠后重试，并把失败条数记进账。
- 🧪 **先看后删** —— `--dry-run` 报出确切数量，`--run --limit 5000` 可以先试一小段，确认没问题再放全量。
- 🧹 **删完能收尾** —— `login.py --logout` 注销会话并删除 `user.session`，不在服务器上留登录态。

## 工作原理

```text
iter_messages(offset_id=cursor)   从新到旧逐条扫描
        │
        ├─ action 命中四类之一 → matched += 1 → 攒进 batch_ids
        │
        └─ batch_ids 满 100 条 → deleteMessages(ids) → 限速 → 落盘 state.json
                                   │
                                   └─ cursor_id = 本批最后一个 id，继续往下翻
```

几个关键取舍：

- **按 ID 分批，不按条删**：MTProto 单次上限 100 个 ID，一次请求删 100 条，比逐条快两个数量级。
- **游标存在被删的那条上**：删除后 ID 消失，但 `offset_id` 只认数值，所以翻页不会因此跳过未扫描区间。
- **限速自己管**：客户端设 `flood_sleep_threshold = 0`，把 `FloodWait` 交给代码处理，休眠时间才能记进日志、断点才能及时落盘。
- **权限不足直接停**：遇到 `MessageDeleteForbiddenError` 立即以退出码 3 结束，而不是硬刷失败数。

## 目录结构

```text
tg-join-message-cleaner/
├── clean.py              # 扫描 + 批量删除 + 断点续传（主程序）
├── login.py              # 分步登录、群信息核对、注销会话
├── common.py             # 配置读取、日志、动作分类、断点存取
├── config.example.ini    # 配置模板，复制成 config.ini 后填写
├── requirements.txt      # 唯一依赖：telethon
├── docs/images/          # 宣传图与演示截图
├── CHANGELOG.md
├── LICENSE
└── README.md / README.en.md
```

运行时会在同目录生成 `config.ini`、`user.session`、`state.json`、`logs/`，这四个都已被 `.gitignore` 排除，**不要提交**。

## 快速开始

```bash
# 1. 取代码与依赖
git clone https://github.com/KunKun24/tg-join-message-cleaner.git
cd tg-join-message-cleaner
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 填写配置（api_id / api_hash 到 https://my.telegram.org 申请）
cp config.example.ini config.ini

# 3. 分步登录：先发验证码，再填验证码，有二级密码再补一步
python3 login.py --phone +8613800138000
python3 login.py --code 123456
python3 login.py --password 你的二级密码

# 4. 核对账号与权限（必须 我是管理员: True 且 可删消息: True）
python3 login.py --info

# 5. 先试运行，报出可删数量
python3 clean.py --dry-run

# 6. 确认后真删（可先加 --limit 5000 试水）
python3 clean.py --run
```

跑完 `clean.py` 之后想彻底断开这个账号：`python3 login.py --logout`。

## 配置

`config.ini`（从 `config.example.ini` 复制）：

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `telegram.api_id` | 是 | 到 [my.telegram.org](https://my.telegram.org) → API development tools 申请 |
| `telegram.api_hash` | 是 | 同上 |
| `telegram.phone` | 否 | 账号手机号，留空则由 `--phone` 传入 |
| `telegram.session` | 否 | 会话文件名，默认 `user.session` |
| `target.chat` | 是 | 目标群，支持 `https://t.me/xxx`、`@username`、数字 id |
| `clean.batch` | 否 | 每批删除条数，默认 100（MTProto 上限） |
| `clean.rate_per_sec` | 否 | 每秒最多删多少条，默认 20，不建议调高 |
| `clean.save_every` | 否 | 每扫描多少条落盘一次断点，默认 500 |

也可以用环境变量临时覆盖：`TG_API_ID`、`TG_API_HASH`、`TG_CHAT`。

## 限制与兼容

- **必须是管理员**：普通成员只能删自己的消息；要删别人的进群通知，账号需是管理员且被授予「删除消息」权限，`login.py --info` 会直接告出结果。
- **超级群 vs 普通群**：超级群（megagroup）对历史消息的删除没有时间限制；普通群受平台规则约束，较早的消息可能删不掉，会记进 `failed`。
- **批量删除有风控**：短时间大量删除可能触发限流甚至账号处置。默认 20 条/秒是实测较稳的速率，别为了快把它拉满。
- **Python 3.10+**：用到 `str | None` 这类 PEP 604 语法，3.10 之前跑不起来。
- **平台**：Linux / macOS / Windows 均可，纯标准库 + Telethon，无编译依赖。
- **只处理这四类动作**：`MessageActionChatAddUser`、`MessageActionChatJoinedByLink`、`MessageActionChatJoinedByRequest`、`MessageActionChatDeleteUser`。换头像、改群名、置顶通知等都不在范围内。

## 数据与隐私

- `config.ini`、`user.session`、`state.json`、`logs/` 全部只写在本地目录，不上传任何服务器。
- `user.session` 等同于账号登录态，泄露等于账号被接管；`.gitignore` 已排除，请勿提交或打包分享。
- 日志只记录 `cursor/scanned/matched/deleted/failed` 这类计数，不记录消息正文与成员信息。
- 清理完成可用 `login.py --logout` 注销会话并删除 session 文件。

## 版本与作者

- 版本 `1.0.0`，变更见 [CHANGELOG.md](CHANGELOG.md)
- 作者：困困 · GitHub [@KunKun24](https://github.com/KunKun24) · Telegram [@sad1881](https://t.me/sad1881)
- 许可：[MIT](LICENSE)
- 本项目使用 AIGC 辅助开发，已完成人工审阅与真实环境验证。
