"""后台巡检：自动备份 + 临期/驱虫/自定义提醒主动推送。"""

import asyncio
import logging
import os

from .alerts import build_alerts
from .backup import create_snapshot, last_snapshot_age_hours, prune
from .db import get_db, read_settings
from .notify import dispatch
from .utils import add_days, now_str, today_str

logger = logging.getLogger("petcare.scheduler")
INTERVAL = max(60, int(os.environ.get("SCHEDULER_INTERVAL", "1800")))


def run_once() -> dict:
    stats = {"sent": 0, "skipped": 0, "backup": ""}
    sent_reminders = set()
    with get_db() as conn:
        settings = read_settings(conn)

        if settings.get("auto_backup") == "1" and last_snapshot_age_hours() >= 23:
            try:
                snapshot = create_snapshot("auto")
                prune(int(settings.get("backup_keep") or 14))
                stats["backup"] = snapshot["name"]
            except Exception:
                logger.exception("自动备份失败")

        alerts = build_alerts(conn, settings)
        if settings.get("notify_enabled") != "1":
            return stats

        for alert in alerts:
            if alert["level"] not in ("danger", "warn"):
                continue
            key = alert["dedupe_key"]
            if conn.execute("SELECT 1 FROM notifications WHERE dedupe_key=?", (key,)).fetchone():
                stats["skipped"] += 1
                continue
            results = dispatch(settings, alert["title"], alert["detail"])
            if any(item["ok"] for item in results):
                conn.execute(
                    "INSERT OR IGNORE INTO notifications(dedupe_key, title, body, channel, status, created_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (
                        key,
                        alert["title"],
                        alert["detail"],
                        ",".join(item["channel"] for item in results if item["ok"]),
                        "ok",
                        now_str(),
                    ),
                )
                stats["sent"] += 1
                if alert["category"] == "reminder" and alert["ref_id"]:
                    sent_reminders.add(alert["ref_id"])
                    conn.execute(
                        "UPDATE reminders SET last_sent=? WHERE id=?", (now_str(), alert["ref_id"])
                    )
            if stats["sent"] >= 20:
                break

        # 重复提醒：成功推送后滚动到下一次
        for reminder_id in sent_reminders:
            row = conn.execute("SELECT * FROM reminders WHERE id=?", (reminder_id,)).fetchone()
            if not row or not row["repeat_days"] or row["repeat_days"] <= 0 or not row["remind_at"]:
                continue
            next_date = add_days(row["remind_at"], int(row["repeat_days"]))
            guard = 0
            while next_date and next_date <= today_str() and guard < 1000:
                next_date = add_days(next_date, int(row["repeat_days"]))
                guard += 1
            conn.execute("UPDATE reminders SET remind_at=? WHERE id=?", (next_date, reminder_id))

    return stats


async def scheduler_loop() -> None:
    await asyncio.sleep(10)
    while True:
        try:
            result = await asyncio.to_thread(run_once)
            if result.get("sent") or result.get("backup"):
                logger.info("巡检完成：%s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("后台巡检异常")
        await asyncio.sleep(INTERVAL)
