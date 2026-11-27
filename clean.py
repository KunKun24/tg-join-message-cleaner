#!/usr/bin/env python3
"""进群 / 退群 历史系统消息清理。

  python3 clean.py --dry-run            # 只扫描统计，不删
  python3 clean.py --run                # 真的删（支持断点续传）
  python3 clean.py --run --limit 5000   # 先拿 5000 条试水
  python3 clean.py --status             # 看断点进度
  python3 clean.py --reset              # 清空断点（重新从最新开始扫）
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time

from telethon import TelegramClient
from telethon.errors import FloodWaitError, MessageDeleteForbiddenError

from common import (STATE_PATH, action_kind, load_config, load_state,
                    save_state, setup_logging)

log = setup_logging("clean")


def build_client(cfg) -> TelegramClient:
    client = TelegramClient(cfg.session, cfg.api_id, cfg.api_hash)
    client.flood_sleep_threshold = 0  # 自己处理 FloodWait，便于记账与落盘
    return client


def fmt_state(st: dict) -> str:
    return (f"cursor={st.get('cursor_id', 0)} scanned={st.get('scanned', 0)} "
            f"matched={st.get('matched', 0)} deleted={st.get('deleted', 0)} "
            f"failed={st.get('failed', 0)}")


async def flush(client, entity, ids: list[int], st: dict, cfg) -> None:
    """删除一批，处理 FloodWait 与无权限。"""
    t0 = time.time()
    try:
        await client.delete_messages(entity, ids)
        st["deleted"] += len(ids)
    except FloodWaitError as exc:
        wait = int(exc.seconds) + 5
        log.warning("触发 FloodWait，休眠 %ss（已跳过本批，稍后重试）", wait)
        save_state(st)
        await asyncio.sleep(wait)
        try:
            await client.delete_messages(entity, ids)
            st["deleted"] += len(ids)
        except Exception as exc2:
            st["failed"] += len(ids)
            log.error("重试仍然失败：%s: %s", type(exc2).__name__, exc2)
    except MessageDeleteForbiddenError as exc:
        st["failed"] += len(ids)
        log.error("无删除权限（%s）。该账号在该群必须是管理员且勾选「删除消息」", exc)
        raise SystemExit(3)
    except Exception as exc:
        st["failed"] += len(ids)
        log.error("本批删除异常：%s: %s", type(exc).__name__, exc)

    # 限速：按删掉的条数控制速率
    cost = time.time() - t0
    target = len(ids) / max(cfg.rate_per_sec, 1e-6)
    if target > cost:
        await asyncio.sleep(target - cost)


async def work(cfg, dry_run: bool, limit: int | None) -> int:
    client = build_client(cfg)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            log.error("未登录，先跑 login.py 流程")
            return 1
        entity = await client.get_entity(cfg.chat)
        title = getattr(entity, "title", "?")
        log.info("目标群：%s (id=%s)", title, entity.id)

        st = load_state()
        if str(st.get("chat_id")) != str(entity.id):
            st = {"chat_id": entity.id, "cursor_id": 0, "scanned": 0,
                  "matched": 0, "deleted": 0, "failed": 0}
            save_state(st)

        if dry_run:
            log.info("DRY-RUN：只统计不删除")

        cursor = int(st.get("cursor_id") or 0)
        log.info("开始扫描，起点 cursor=%s", cursor)

        batch_ids: list[int] = []
        seen_since_save = 0
        t_start = time.time()
        processed_in_run = 0

        async for msg in client.iter_messages(entity, offset_id=cursor, limit=None):
            processed_in_run += 1
            st["scanned"] += 1
            seen_since_save += 1

            kind = action_kind(msg.action)
            if kind:
                st["matched"] += 1
                if not dry_run:
                    batch_ids.append(msg.id)

            # 游标推进：按 id 从新到旧，最小值即最新处理位置
            st["cursor_id"] = msg.id

            if not dry_run and len(batch_ids) >= cfg.batch:
                await flush(client, entity, batch_ids, st, cfg)
                st["cursor_id"] = batch_ids[-1]
                batch_ids.clear()
                save_state(st)
                seen_since_save = 0
                log.info("进度 %s", fmt_state(st))

            if seen_since_save >= cfg.save_every:
                save_state(st)
                seen_since_save = 0

            if limit and processed_in_run >= limit:
                log.info("达到 --limit %s，停止", limit)
                break

        if batch_ids:
            await flush(client, entity, batch_ids, st, cfg)
            st["cursor_id"] = batch_ids[-1]
            batch_ids.clear()

        st["dry_run"] = dry_run
        st["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_state(st)

        cost = time.time() - t_start
        log.info("结束：%s", fmt_state(st))
        log.info("本次耗时 %.1f 秒，扫描 %d 条，平均 %.0f 条/秒",
                 cost, processed_in_run, processed_in_run / max(cost, 1e-6))
        if dry_run:
            log.info("DRY-RUN 结果：可删 %d 条（进群+退群系统消息）", st["matched"])
        else:
            log.info("已删 %d 条，失败 %d 条", st["deleted"], st["failed"])
        return 0
    finally:
        await client.disconnect()


def main() -> int:
    ap = argparse.ArgumentParser(description="清理群里的进群/退群系统消息")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--run", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--reset", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="本次最多扫描多少条")
    args = ap.parse_args()

    if args.status:
        st = load_state()
        print(json.dumps(st, ensure_ascii=False, indent=2) if st else "还没有断点记录")
        return 0
    if args.reset:
        if STATE_PATH.exists():
            STATE_PATH.unlink()
        print("断点已清空")
        return 0

    cfg = load_config()
    try:
        return asyncio.run(work(cfg, dry_run=args.dry_run, limit=args.limit))
    except KeyboardInterrupt:
        print("\n已中断，断点保存在 state.json，下次 --run 会接着跑")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
