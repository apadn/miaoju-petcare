"""端到端冒烟测试：用独立临时 DATA_DIR 启动服务，覆盖核心业务链路。

用法（项目根目录）：
    python tools/e2e_smoke.py

不会污染项目 data/ 目录；任一步失败立即抛出并以非 0 退出。
"""
import http.cookiejar
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = "127.0.0.1"
PORT = 8791
BASE = f"http://{HOST}:{PORT}"
JAR = http.cookiejar.CookieJar()
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(JAR))


def request(method, path, payload=None):
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=15) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw.decode()) if raw else None
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw.decode())
        except Exception:
            return exc.code, raw.decode("utf-8", "replace")


def upload(path, filename, content, field="file"):
    boundary = "----miaoju-test-boundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        BASE + path, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with OPENER.open(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def wait_ready(timeout=40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            code, _ = request("GET", "/api/health")
            if code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def run():
    tmp = tempfile.mkdtemp(prefix="petcare_e2e_")
    env = dict(os.environ, DATA_DIR=tmp, PYTHONIOENCODING="utf-8", SCHEDULER_INTERVAL="3600")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        assert wait_ready(), "服务未就绪"
        print("READY")

        code, body = request("GET", "/api/health")
        assert code == 200 and body["status"] == "ok", (code, body)
        assert body["version"] == "1.1.1", body

        # 认证：未登录禁止访问业务接口
        code, body = request("GET", "/api/pets")
        assert code == 401, (code, body)
        code, status = request("GET", "/api/auth/status")
        assert code == 200 and status == {"initialized": False, "authenticated": False, "username": None}, status

        # 首个用户注册，重复注册被拒绝
        code, account = request("POST", "/api/auth/register", {"username": "奶糖妈", "password": "petcare-2026"})
        assert code == 200 and account["username"] == "奶糖妈", (code, account)
        code, status = request("GET", "/api/auth/status")
        assert code == 200 and status["initialized"] and status["authenticated"], status
        code, resp = request("POST", "/api/auth/register", {"username": "别人", "password": "petcare-2026"})
        assert code == 403, (code, resp)
        print("AUTH_REGISTER_OK")

        # 设置接口不泄露签名密钥
        code, settings = request("GET", "/api/settings")
        assert code == 200 and "auth_secret" not in settings, settings
        print("AUTH_SECRET_HIDDEN_OK")

        # 宠物
        code, cat = request("POST", "/api/pets", {
            "name": "奶糖", "species": "猫", "breed": "英短蓝猫", "gender": "母",
            "birthday": "2023-05-01", "weight": 4.2, "note": "怕生",
        })
        assert code == 200, (code, cat)
        pet_id = cat["id"]
        assert cat["age_text"], cat
        print("PET_OK", cat["age_text"])

        code, dog = request("POST", "/api/pets", {"name": "豆包", "species": "狗", "breed": "柯基"})
        assert code == 200, (code, dog)

        code, resp = request("POST", "/api/pets", {"name": "", "species": "猫"})
        assert code == 400, (code, resp)

        # 食品：生产日期 + 保质期自动推算
        code, food = request("POST", "/api/foods", {
            "pet_id": pet_id, "category": "主粮", "brand": "渴望", "name": "六种鱼",
            "spec": "1.8kg", "barcode": "6900000000011", "price": 398,
            "purchase_date": date.today().isoformat(), "channel": "京东",
            "production_date": "2026-11-01", "shelf_life_days": 90,
            "quantity": 1800, "unit": "g", "daily_consumption": 60,
        })
        assert code == 200, (code, food)
        assert food["expiry_date"] == "2027-01-30", food["expiry_date"]
        assert food["est_days_left"] == 30, food["est_days_left"]
        food_id = food["id"]
        print("FOOD_EXPIRY_OK", food["expiry_date"], food["est_days_left"])

        code, opened = request("POST", f"/api/foods/{food_id}/open", {
            "opened_date": date.today().isoformat(), "days_after_open": 30,
        })
        assert code == 200, (code, opened)
        expected_eff = (date.today() + timedelta(days=30)).isoformat()
        assert opened["effective_expiry"] == expected_eff, opened["effective_expiry"]
        assert opened["days_left"] == 30, opened["days_left"]
        print("FOOD_OPEN_RULE_OK", opened["effective_expiry"])

        code, consumed = request("POST", f"/api/foods/{food_id}/consume", {"amount": 600})
        assert code == 200 and abs(consumed["quantity"] - 1200) < 1e-6, consumed
        assert consumed["est_days_left"] == 20, consumed["est_days_left"]

        # 用品
        code, supply = request("POST", "/api/supplies", {
            "pet_id": pet_id, "category": "药品", "brand": "大宠爱", "name": "体外驱虫滴剂",
            "spec": "0.5ml x 3", "price": 150, "purchase_date": date.today().isoformat(),
            "production_date": "2026-06-01", "expiry_date": "2027-06-01",
            "quantity": 2, "unit": "支", "low_stock": 3,
        })
        assert code == 200, (code, supply)
        assert supply["stock_status"] == "low", supply["stock_status"]
        supply_id = supply["id"]

        code, adjusted = request("POST", f"/api/supplies/{supply_id}/adjust", {"delta": 2})
        assert code == 200 and adjusted["quantity"] == 4, adjusted
        assert adjusted["stock_status"] == "ok", adjusted["stock_status"]
        print("SUPPLY_STOCK_OK")

        # 健康：周期自动推算
        code, record = request("POST", "/api/health-records", {
            "pet_id": pet_id, "type": "deworm_internal", "brand": "拜耳",
            "product_name": "拜宠清", "dosage": "半粒",
            "date": (date.today() - timedelta(days=15)).isoformat(),
            "cycle_days": 30, "remind_days": 7, "cost": 80,
        })
        assert code == 200, (code, record)
        expected_next = (date.today() + timedelta(days=15)).isoformat()
        assert record["computed_next_date"] == expected_next, record["computed_next_date"]
        assert record["days_until_next"] == 15, record["days_until_next"]
        assert record["due_status"] == "ok", record["due_status"]
        print("HEALTH_CYCLE_OK", record["computed_next_date"])

        code, resp = request("POST", "/api/health-records", {
            "pet_id": pet_id, "type": "visit",
            "date": (date.today() + timedelta(days=1)).isoformat(),
        })
        assert code == 400, (code, resp)

        # 日常体重同步宠物档案
        code, log = request("POST", "/api/daily", {
            "pet_id": pet_id, "type": "weight", "date": date.today().isoformat(),
            "value": 4.35, "status": "正常", "detail": "早晚各称一次",
        })
        assert code == 200, (code, log)
        code, pet = request("GET", f"/api/pets/{pet_id}")
        assert abs(pet["weight"] - 4.35) < 1e-6, pet["weight"]

        code, bath = request("POST", "/api/daily", {
            "pet_id": pet_id, "type": "bath", "date": date.today().isoformat(),
            "product": "某品牌沐浴露", "status": "正常",
        })
        assert code == 200 and bath["title"] == "洗澡", bath

        # 日历事件
        start = date.today().replace(day=1).isoformat()
        end = (date.today().replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        code, events = request("GET", f"/api/events?start={start}&end={end.isoformat()}")
        assert code == 200 and isinstance(events, list) and events, events
        kinds = {item["kind"] for item in events}
        assert "daily_bath" in kinds and "health_next" in kinds, kinds
        print("EVENTS_OK", len(events))

        # 提醒与告警
        code, reminder = request("POST", "/api/reminders", {
            "pet_id": pet_id, "title": "买猫砂", "type": "custom",
            "remind_at": (date.today() + timedelta(days=3)).isoformat(), "repeat_days": 30,
        })
        assert code == 200, (code, reminder)
        code, alerts = request("GET", "/api/alerts")
        assert code == 200 and any(item["category"] == "reminder" for item in alerts), alerts[:3]
        print("ALERTS_OK", len(alerts))

        # 统计
        stats_start = (date.today() - timedelta(days=60)).isoformat()
        code, stats = request("GET", f"/api/stats/summary?start={stats_start}&end={end.isoformat()}")
        assert code == 200, (code, stats)
        assert abs(stats["food_spend"] - 398) < 1e-6, stats["food_spend"]
        assert abs(stats["supply_spend"] - 150) < 1e-6, stats["supply_spend"]
        assert abs(stats["health_spend"] - 80) < 1e-6, stats["health_spend"]
        assert abs(stats["total_spend"] - 628) < 1e-6, stats["total_spend"]
        assert stats["monthly"] and any(row["total"] > 0 for row in stats["monthly"]), stats["monthly"]
        print("STATS_OK", stats["total_spend"])

        code, weight = request("GET", f"/api/stats/weight?pet_id={pet_id}")
        assert code == 200 and len(weight["points"]) == 1, weight

        # 商品查询
        code, lookup = request("GET", "/api/lookup?q=%E6%B8%B4%E6%9C%9B")
        assert code == 200 and lookup["found"] and lookup["source"] == "offline", lookup
        assert lookup["item"]["spec"] == "1.8kg", lookup["item"]
        code, lookup2 = request("GET", "/api/lookup?q=6900000000080")
        assert code == 200 and lookup2["found"] and lookup2["item"]["category"] == "罐头", lookup2
        print("LOOKUP_OK")

        # 上传
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
        code, up = upload("/api/upload", "test.png", png)
        assert code == 200 and up["url"].startswith("/uploads/"), (code, up)
        code, raw = request("GET", up["url"])
        assert code == 200, code
        print("UPLOAD_OK", up["url"])

        # 设置
        code, settings = request("PUT", "/api/settings", {
            "notify_enabled": "1", "bark_url": "https://api.day.app/test",
            "expiry_warn_days": "20", "remind_advance_days": "10",
        })
        assert code == 200 and settings["expiry_warn_days"] == "20", settings
        code, resp = request("PUT", "/api/settings", {"bark_url": "ftp://bad"})
        assert code == 400, (code, resp)

        # 备份
        code, snap = request("POST", "/api/backup/snapshots")
        assert code == 200 and snap["name"].endswith(".db"), snap
        code, snaps = request("GET", "/api/backup/snapshots")
        assert code == 200 and snaps, snaps

        code, export = request("GET", "/api/backup/export?format=zip")
        assert code == 200 and isinstance(export, bytes) and export[:2] == b"PK", (code, type(export))
        code, export_json = request("GET", "/api/backup/export?format=json")
        assert code == 200 and export_json["tables"]["pets"], export_json

        code, result = upload("/api/backup/import", "backup.zip", export)
        assert code == 200 and result["ok"], (code, result)
        code, pets = request("GET", "/api/pets")
        assert code == 200 and len(pets) == 2, pets
        print("BACKUP_OK", snap["name"])

        # 删除宠物级联
        code, deleted = request("DELETE", f"/api/pets/{pet_id}")
        assert code == 200, (code, deleted)
        code, foods = request("GET", "/api/foods")
        assert code == 200 and foods == [], foods

        # 登出后业务接口不可访问，重新登录恢复
        code, resp = request("POST", "/api/auth/logout")
        assert code == 200, (code, resp)
        code, status = request("GET", "/api/auth/status")
        assert code == 200 and status["initialized"] and not status["authenticated"], status
        code, resp = request("GET", "/api/pets")
        assert code == 401, (code, resp)
        code, resp = request("POST", "/api/auth/login", {"username": "奶糖妈", "password": "wrong-pass"})
        assert code == 401, (code, resp)
        code, resp = request("POST", "/api/auth/login", {"username": "奶糖妈", "password": "petcare-2026"})
        assert code == 200, (code, resp)
        print("AUTH_LOGIN_OK")

        # 静态资源与图标资源
        for path in ["/", "/static/style.css", "/static/app.js",
                     "/static/icons/icon.svg", "/static/icons/favicon.ico",
                     "/static/icons/icon-192.png", "/static/icons/icon-512.png",
                     "/static/icons/apple-touch-icon.png", "/static/icons/icon-maskable-512.png",
                     "/static/manifest.webmanifest", "/favicon.ico", "/manifest.webmanifest"]:
            code, _ = request("GET", path)
            assert code == 200, (path, code)
        print("STATIC_AND_ICONS_OK")

        print("ALL_E2E_PASSED")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    run()
