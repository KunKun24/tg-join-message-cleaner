#!/usr/bin/env python3
"""分步登录 + 群信息核对。

用法（每一步都是独立命令，靠 .login_state.json 串起来）：

  python3 login.py --phone +8613800138000     # 发验证码
  python3 login.py --code 123456              # 提交验证码（如需二级密码会提示）
  python3 login.py --password 你的二级密码     # 提交二级密码，完成登录
  python3 login.py --info                     # 核对目标群与自己的权限
  python3 login.py --logout                   # 清理：注销该会话并删除 session
"""
from __future__ import annotations

import argparse
import asyncio
import os

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from common import (LOGIN_STATE_PATH, load_config, load_login_state,
                    save_login_state, setup_logging)

log = setup_logging("login")


def build_client(cfg) -> TelegramClient:
    client = TelegramClient(cfg.session, cfg.api_id, cfg.api_hash)
    client.flood_sleep_threshold = 0
    return client


async def do_phone(cfg, phone: str) -> None:
    client = build_client(cfg)
    await client.connect()
    try:
        sent = await client.send_code_request(phone)
    finally:
        await client.disconnect()
    save_login_state({"phone": phone, "phone_code_hash": sent.phone_code_hash})
    print(f"验证码已发送到 {phone} 对应的 Telegram 客户端 / 短信。")
    print("下一步：python3 login.py --code <验证码>")


async def do_code(cfg, code: str) -> int:
    st = load_login_state()
    phone = st.get("phone")
    if not phone:
        print("没有待登录的手机号，请先执行 --phone")
        return 1
    client = build_client(cfg)
    await client.connect()
    try:
        await client.sign_in(phone=phone, code=code.strip(),
                             phone_code_hash=st.get("phone_code_hash"))
    except SessionPasswordNeededError:
        print("该账号开启了二级验证。下一步：python3 login.py --password <二级密码>")
        return 2
    except Exception as exc:
        print(f"验证码登录失败：{type(exc).__name__}: {exc}")
        return 1
    finally:
        await client.disconnect()
    _after_login(cfg)
    return 0


async def do_password(cfg, password: str) -> int:
    client = build_client(cfg)
    await client.connect()
    try:
        await client.sign_in(password=password)
    except Exception as exc:
        print(f"二级密码登录失败：{type(exc).__name__}: {exc}")
        return 1
    finally:
        await client.disconnect()
    _after_login(cfg)
    return 0


def _after_login(cfg) -> None:
    os.chmod(cfg.session, 0o600)
    try:
        LOGIN_STATE_PATH.unlink()
    except OSError:
        pass
    print("登录成功，会话已保存。下一步：python3 login.py --info")


async def do_info(cfg) -> int:
    client = build_client(cfg)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("会话未登录或已失效，请重新走 --phone / --code 流程")
            return 1
        me = await client.get_me()
        print(f"登录账号：{me.first_name or ''} @{me.username or '-'} (id={me.id})")
        entity = await client.get_entity(cfg.chat)
        title = getattr(entity, "title", None) or getattr(entity, "username", "?")
        print(f"目标群：{title}")
        print(f"  数字 id : {entity.id}")
        print(f"  类型    : {'超级群' if getattr(entity, 'megagroup', False) else ('普通群' if getattr(entity, 'title', None) else '?')}")
        print(f"  成员数  : {getattr(entity, 'participants_count', '未知')}")
        try:
            perm = await client.get_permissions(entity, "me")
            print(f"  我是管理员: {perm.is_admin}")
            print(f"  可删消息  : {bool(getattr(perm, 'delete_messages', False)) or perm.is_admin}")
            print(f"  is_creator: {perm.is_creator}")
            if not (perm.is_admin or perm.is_creator):
                print("⚠ 非管理员：超级群里只能删自己的消息，清理会大面积失败")
        except Exception as exc:
            print(f"  权限查询失败：{type(exc).__name__}: {exc}")
        return 0
    finally:
        await client.disconnect()


async def do_logout(cfg) -> int:
    client = build_client(cfg)
    await client.connect()
    try:
        if await client.is_user_authorized():
            await client.log_out()
            print("已注销该会话（Telegram 设备列表里也会消失）")
        else:
            print("会话本来就未登录")
    finally:
        await client.disconnect()
    for p in (cfg.session, cfg.session + "-journal"):
        try:
            os.remove(p)
            print(f"已删除 {p}")
        except OSError:
            pass
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="分步登录 Telegram 账号")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--phone", help="手机号，如 +8613800138000")
    g.add_argument("--code", help="Telegram 收到的验证码")
    g.add_argument("--password", help="两步验证密码")
    g.add_argument("--info", action="store_true", help="查看账号与目标群信息")
    g.add_argument("--logout", action="store_true", help="注销并删除 session")
    args = ap.parse_args()

    cfg = load_config()
    if args.phone:
        asyncio.run(do_phone(cfg, args.phone.strip()))
        return 0
    if args.code:
        return asyncio.run(do_code(cfg, args.code))
    if args.password:
        return asyncio.run(do_password(cfg, args.password))
    if args.info:
        return asyncio.run(do_info(cfg))
    if args.logout:
        return asyncio.run(do_logout(cfg))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
