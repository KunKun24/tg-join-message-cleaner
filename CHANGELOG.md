# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.0.0] - 2026-11-28

### Added

- `login.py`：分步登录（手机号发码 → 验证码 → 二级密码），会话落盘为 `user.session`。
- `login.py --info`：打印账号、目标群、成员数，以及当前账号在该群的 `is_admin` / `delete_messages` / `is_creator`。
- `login.py --logout`：注销会话并删除 `user.session`。
- `clean.py --dry-run`：只扫描统计，报出可删条数，不执行任何删除。
- `clean.py --run`：按 `offset_id` 游标从新到旧扫描，每 100 个 `message_id` 批量删除，支持 `--limit`。
- 断点续传：每批删除后原子写入 `state.json`（`cursor_id` / `scanned` / `matched` / `deleted` / `failed`）。
- 限速与频控：默认 20 条/秒，`FloodWaitError` 自动休眠后重试一次并计入日志。
- 权限兜底：`MessageDeleteForbiddenError` 立即以退出码 3 终止。
- `common.py`：配置读取（含 `TG_API_ID` / `TG_API_HASH` / `TG_CHAT` 环境变量覆盖）、双写日志、四类服务动作分类。
- `config.example.ini` 与 `requirements.txt`，`.gitignore` 排除 `config.ini`、`*.session`、`state.json`、`logs/`。

### Notes

- 仅处理四类服务动作：`MessageActionChatAddUser`、`MessageActionChatJoinedByLink`、`MessageActionChatJoinedByRequest`、`MessageActionChatDeleteUser`。
- 需要账号为该群管理员并具备「删除消息」权限，否则无法删除他人产生的系统消息。
