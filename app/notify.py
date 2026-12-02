"""通知渠道：Bark（iOS 推送）与自定义 Webhook。所有异常静默收集，不抛出。"""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime


def _http(url: str, method: str = "GET", body: bytes = None, headers: dict = None) -> tuple:
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=8) as resp:
            text = resp.read().decode("utf-8", "replace")
            return True, f"HTTP {resp.status} {text[:120]}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code} {exc.read()[:120].decode('utf-8', 'replace')}"
    except Exception as exc:  # 网络异常、超时等
        return False, str(exc)[:160]


def send_bark(base_url: str, title: str, body: str) -> tuple:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return False, "未配置 Bark 地址"
    url = f"{base}/{urllib.parse.quote(title)}/{urllib.parse.quote(body)}"
    return _http(url, "GET")


def send_webhook(url: str, method: str, title: str, body: str) -> tuple:
    target = (url or "").strip()
    if not target:
        return False, "未配置 Webhook 地址"
    payload = {
        "title": title,
        "body": body,
        "source": "喵居宠物管家",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if method.upper() == "GET":
        query = urllib.parse.urlencode(payload)
        joiner = "&" if "?" in target else "?"
        return _http(f"{target}{joiner}{query}", "GET")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return _http(target, "POST", data, {"Content-Type": "application/json; charset=utf-8"})


def dispatch(settings: dict, title: str, body: str, channel: str = "default") -> list:
    """按渠道发送，返回 [{channel, ok, message}]。channel=default 时发往所有已配置渠道。"""
    results = []
    targets = []
    if channel in ("default", "bark"):
        targets.append("bark")
    if channel in ("default", "webhook"):
        targets.append("webhook")

    for target in targets:
        if target == "bark":
            ok, message = send_bark(settings.get("bark_url", ""), title, body)
        else:
            ok, message = send_webhook(
                settings.get("webhook_url", ""),
                settings.get("webhook_method", "POST"),
                title,
                body,
            )
        # 未配置的渠道不记录为失败噪音
        if not ok and "未配置" in message:
            continue
        results.append({"channel": target, "ok": ok, "message": message})
    if not results:
        results.append({"channel": channel, "ok": False, "message": "没有可用的通知渠道，请先在设置中配置 Bark 或 Webhook"})
    return results
