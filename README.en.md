# Join / Leave Message Cleaner · 群组消息清理小助手

<p>
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776ab">
  <img alt="Telethon" src="https://img.shields.io/badge/telethon-1.36%2B-2CA5E0">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Platform" src="https://img.shields.io/badge/platform-linux%20%7C%20macOS%20%7C%20windows-555">
</p>

[中文](README.md) · **English**

Bulk-delete the "X joined the group" / "X left the group" service messages that pile up in a Telegram group. It walks history from newest to oldest by message ID, deletes in batches of 100, persists a cursor, and resumes after an interruption.

> **Demo**: this is a command-line tool, there is no web UI. See `docs/images/demo.png` below.

- Open sourced by 困困 · [@sad1881](https://t.me/sad1881) — available for custom work, feel free to reach out.

![Join / Leave Message Cleaner](docs/images/banner.png)

---

## What it is

Once a group has been flooded by growth campaigns, its history fills with "joined the group" service messages. They are not conversation, cannot be found by searching, and deleting them by hand is not realistic. This tool does exactly one thing: **delete join/leave service messages and nothing else**.

It speaks the official MTProto protocol (via a Telethon user session) using your own account, scans the target group's history, recognises four service actions, and deletes their `message_id`s in batches through `messages.deleteMessages`. Deletion is performed by your account, so **your account must be an administrator of that group with the "Delete messages" right**.

Out of scope: auto-joining, mass messaging, bot hosting, and anything that circumvents platform limits. It just turns "manually deleting ten thousand messages" into one command.

## Preview

![CLI demo](docs/images/demo.png)

> Demo data. Run `--dry-run` first to see how many messages qualify, then `--run` for the real thing; if it is interrupted, `--run` again resumes from the cursor.

| Command | Purpose |
| --- | --- |
| `login.py --phone/--code/--password` | Step-by-step login; code and 2FA password submitted separately |
| `login.py --info` | Print the account, target group, member count, and your admin/delete rights |
| `clean.py --dry-run` | Scan and count only — reports "N deletable", deletes nothing |
| `clean.py --run` | Actually delete; supports `--limit` and resume |
| `clean.py --status` | Print the cursor (cursor / scanned / matched / deleted / failed) |
| `clean.py --reset` | Drop the cursor and rescan from the newest message |

## Features

- 🎯 **Four actions, nothing else** — matches "user added", "joined via link", "joined by request", "left or kicked". Normal messages, pins and title changes are untouched.
- 🔁 **Cursor paging without gaps** — advances with `offset_id` from newest to oldest, so deletions never shift the cursor and skip a range.
- 💾 **Resumable** — writes `cursor_id` after each batch; after a power cut, network drop or Ctrl+C, `--run` continues where it stopped.
- 🚦 **Rate limit handling** — 20 messages/second by default; `FloodWaitError` triggers a sleep, a retry, and is recorded in the counters.
- 🧪 **Look before you delete** — `--dry-run` gives an exact count; `--run --limit 5000` lets you try a slice before the full run.
- 🧹 **Clean exit** — `login.py --logout` logs the session out and removes `user.session`, leaving no login state on the server.

## How it works

```text
iter_messages(offset_id=cursor)   scan newest → oldest
        │
        ├─ action matches one of four kinds → matched += 1 → append to batch_ids
        │
        └─ batch_ids reaches 100 → deleteMessages(ids) → rate-limit sleep → save state.json
                                     │
                                     └─ cursor_id = last id of the batch, keep going
```

A few deliberate trade-offs:

- **Delete by ID in batches**: one MTProto call takes up to 100 ids, two orders of magnitude faster than deleting one by one.
- **The cursor points at a deleted id**: the id disappears, but `offset_id` only needs a number, so paging never skips unscanned ranges.
- **Rate limiting is ours**: the client sets `flood_sleep_threshold = 0` so `FloodWait` is handled in code, which means the sleep is logged and the cursor is saved in time.
- **Fail fast on permission errors**: `MessageDeleteForbiddenError` exits with code 3 instead of silently inflating the failure count.

## Project layout

```text
tg-join-message-cleaner/
├── clean.py              # scan + batched delete + resume (main program)
├── login.py              # step-by-step login, group check, logout
├── common.py             # config, logging, action classification, cursor storage
├── config.example.ini    # template; copy to config.ini
├── requirements.txt      # single dependency: telethon
├── docs/images/          # promo images and demo screenshot
├── CHANGELOG.md
├── LICENSE
└── README.md / README.en.md
```

Running it creates `config.ini`, `user.session`, `state.json` and `logs/` next to the scripts. All four are excluded by `.gitignore` — **never commit them**.

## Quick start

```bash
# 1. Code and dependencies
git clone https://github.com/KunKun24/tg-join-message-cleaner.git
cd tg-join-message-cleaner
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Configuration (get api_id / api_hash at https://my.telegram.org)
cp config.example.ini config.ini

# 3. Step-by-step login
python3 login.py --phone +15551234567
python3 login.py --code 123456
python3 login.py --password your-2fa-password

# 4. Verify account and rights (both must be True)
python3 login.py --info

# 5. Dry run: how many messages qualify?
python3 clean.py --dry-run

# 6. Delete for real (add --limit 5000 first if you want a trial slice)
python3 clean.py --run
```

To remove the login state afterwards: `python3 login.py --logout`.

## Configuration

`config.ini` (copied from `config.example.ini`):

| Key | Required | Description |
| --- | --- | --- |
| `telegram.api_id` | yes | From [my.telegram.org](https://my.telegram.org) → API development tools |
| `telegram.api_hash` | yes | Same page |
| `telegram.phone` | no | Account phone; can be passed with `--phone` instead |
| `telegram.session` | no | Session file name, default `user.session` |
| `target.chat` | yes | Target group: `https://t.me/xxx`, `@username`, or numeric id |
| `clean.batch` | no | Ids per delete call, default 100 (MTProto limit) |
| `clean.rate_per_sec` | no | Max deletions per second, default 20 — raising it is not advised |
| `clean.save_every` | no | Save the cursor every N scanned messages, default 500 |

Environment overrides: `TG_API_ID`, `TG_API_HASH`, `TG_CHAT`.

## Limits and compatibility

- **Admin required**: a regular member can only delete their own messages. To delete other people's join notices the account must be an administrator with the "Delete messages" right; `login.py --info` tells you straight away.
- **Supergroups vs basic groups**: supergroups have no time limit on deleting history; basic groups are subject to platform rules, so older messages may refuse to delete and are counted as `failed`.
- **Bulk deletion is rate limited**: hammering the API can trigger flood waits or account action. The default of 20 per second is a measured safe pace — do not max it out.
- **Python 3.10+**: uses PEP 604 syntax such as `str | None`.
- **Platforms**: Linux, macOS and Windows. Standard library plus Telethon, no compiled dependencies.
- **Only these four actions**: `MessageActionChatAddUser`, `MessageActionChatJoinedByLink`, `MessageActionChatJoinedByRequest`, `MessageActionChatDeleteUser`. Avatar changes, title changes and pin notices are out of scope.

## Data and privacy

- `config.ini`, `user.session`, `state.json` and `logs/` stay on the local disk. Nothing is uploaded anywhere.
- `user.session` is equivalent to a logged-in session — leaking it hands over the account. It is in `.gitignore`; do not commit or share it.
- Logs only contain counters (`cursor/scanned/matched/deleted/failed`), never message bodies or member data.
- When you are done, `login.py --logout` logs out and deletes the session file.

## Version and author

- Version `1.0.0` — see [CHANGELOG.md](CHANGELOG.md)
- Author: 困困 · GitHub [@KunKun24](https://github.com/KunKun24) · Telegram [@sad1881](https://t.me/sad1881)
- License: [MIT](LICENSE)
- Developed with AIGC assistance, reviewed and verified in a real environment.
