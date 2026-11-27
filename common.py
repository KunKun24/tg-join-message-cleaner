"""公共部分：配置读取、日志、动作分类、断点存取。"""
from __future__ import annotations

import configparser
import json
import logging
import os
from pathlib import Path
from types import SimpleNamespace

from telethon import types

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.ini"
STATE_PATH = BASE / "state.json"
LOGIN_STATE_PATH = BASE / ".login_state.json"
LOG_DIR = BASE / "logs"

# 只认这四类系统消息，其它动作一概不碰
JOIN_ACTIONS = (
    types.MessageActionChatAddUser,          # 被拉进群
    types.MessageActionChatJoinedByLink,     # 通过链接进群
    types.MessageActionChatJoinedByRequest,  # 申请进群通过
)
LEAVE_ACTIONS = (
    types.MessageActionChatDeleteUser,       # 退群 / 被踢
)
TARGET_ACTIONS = JOIN_ACTIONS + LEAVE_ACTIONS


def load_config() -> SimpleNamespace:
    if not CONFIG_PATH.exists():
        raise SystemExit(f"缺少配置文件：{CONFIG_PATH}")
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH, encoding="utf-8")

    cfg = SimpleNamespace(
        api_id=int(cp.get("telegram", "api_id")),
        api_hash=cp.get("telegram", "api_hash").strip(),
        phone=(cp.get("telegram", "phone") or "").strip(),
        session=str(BASE / cp.get("telegram", "session").strip()),
        chat=cp.get("target", "chat").strip(),
        batch=int(cp.get("clean", "batch", fallback=100)),
        rate_per_sec=float(cp.get("clean", "rate_per_sec", fallback=20)),
        save_every=int(cp.get("clean", "save_every", fallback=500)),
    )
    # 环境变量可覆盖凭据，方便日后换成自己的 api_id
    cfg.api_id = int(os.environ.get("TG_API_ID", cfg.api_id))
    cfg.api_hash = os.environ.get("TG_API_HASH", cfg.api_hash)
    cfg.chat = os.environ.get("TG_CHAT", cfg.chat)
    return cfg


def setup_logging(tag: str) -> logging.Logger:
    LOG_DIR.mkdir(exist_ok=True)
    logger = logging.getLogger(tag)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(LOG_DIR / f"{tag}.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def action_kind(action) -> str | None:
    """返回 join / leave，非目标动作返回 None。"""
    if isinstance(action, JOIN_ACTIONS):
        return "join"
    if isinstance(action, LEAVE_ACTIONS):
        return "leave"
    return None


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def load_login_state() -> dict:
    if LOGIN_STATE_PATH.exists():
        try:
            return json.loads(LOGIN_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_login_state(data: dict) -> None:
    LOGIN_STATE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(LOGIN_STATE_PATH, 0o600)
    except OSError:
        pass
