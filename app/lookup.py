"""商品信息查询：内置离线库 → 用户自定义 API → Open Food Facts 兜底。

任何一层异常都不冒泡，最终返回 found=false，由前端手动录入。
"""

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

PRODUCTS_FILE = Path(__file__).parent / "data" / "products.json"

ALIASES = {
    "brand": ["brand", "brand_name", "brands", "manufacturer", "vendor", "品牌"],
    "name": ["name", "product_name", "title", "goods_name", "商品名称", "名称"],
    "spec": ["spec", "specification", "weight", "size", "net_content", "规格"],
    "barcode": ["barcode", "code", "ean", "upc", "条码"],
    "image": ["image", "image_url", "img", "picture", "photo", "图片"],
    "price": ["price", "sale_price", "current_price", "价格"],
    "shelf_life_days": ["shelf_life_days", "shelf_life", "expiry_days", "保质期"],
    "category": ["category", "type", "分类"],
}


def _load_products() -> list:
    try:
        data = json.loads(PRODUCTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _norm(text) -> str:
    return re.sub(r"\s+", "", str(text or "").lower())


def _haystack(item: dict) -> str:
    parts = [item.get("brand", ""), item.get("name", ""), item.get("spec", "")] + list(item.get("aliases", []))
    return _norm(" ".join(str(part) for part in parts))


def _search_offline(query: str) -> list:
    products = _load_products()
    raw = str(query or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not raw:
        return []

    if digits and len(digits) >= 6:
        exact = [p for p in products if digits in re.sub(r"\D", "", str(p.get("barcode", "")))]
        if exact:
            return exact[:5]

    tokens = [token for token in re.split(r"[\s,，]+", raw.lower()) if token]
    scored = []
    for item in products:
        hay = _haystack(item)
        if all(_norm(token) in hay for token in tokens):
            score = 2 if _norm(raw) in hay else 1
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored][:5]


def _pick(data: dict, field: str, default=""):
    for key in ALIASES[field]:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return default


def _query_remote(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "MiaojuPetCare/1.0"})
    with urllib.request.urlopen(request, timeout=6) as resp:
        payload = json.loads(resp.read().decode("utf-8", "replace"))
    if not isinstance(payload, dict):
        return {}
    # 兼容 {data:{...}} / {result:{...}} / 直接产品对象
    for wrapper in ("data", "result", "product", "item"):
        nested = payload.get(wrapper)
        if isinstance(nested, dict):
            payload = nested
            break
    return payload


def _looks_like_product(data: dict) -> bool:
    return bool(_pick(data, "name"))


def _custom_api(template: str, query: str) -> dict:
    if not template:
        return {}
    encoded = urllib.parse.quote(query)
    url = template.replace("{code}", encoded).replace("{name}", encoded)
    if "{code}" not in template and "{name}" not in template:
        url = template.rstrip("/") + "/" + encoded
    data = _query_remote(url)
    if not _looks_like_product(data):
        return {}
    return {
        "brand": str(_pick(data, "brand")),
        "name": str(_pick(data, "name")),
        "spec": str(_pick(data, "spec")),
        "barcode": str(_pick(data, "barcode", query)),
        "image": str(_pick(data, "image")),
        "price": _pick(data, "price", None),
        "shelf_life_days": _pick(data, "shelf_life_days", None),
        "category": str(_pick(data, "category", "主粮")),
        "source": "custom_api",
    }


def _openfoodfacts(query: str) -> dict:
    digits = re.sub(r"\D", "", query or "")
    if not (8 <= len(digits) <= 14):
        return {}
    url = f"https://world.openfoodfacts.org/api/v2/product/{digits}.json?fields=product_name,brands,quantity,image_url,categories"
    data = _query_remote(url)
    product = data.get("product") if isinstance(data.get("product"), dict) else {}
    if not product or not product.get("product_name"):
        return {}
    return {
        "brand": str(product.get("brands", "")),
        "name": str(product.get("product_name", "")),
        "spec": str(product.get("quantity", "")),
        "barcode": digits,
        "image": str(product.get("image_url", "")),
        "price": None,
        "shelf_life_days": None,
        "category": "其他",
        "source": "openfoodfacts",
    }


def lookup(query: str, settings: dict) -> dict:
    query = str(query or "").strip()
    if not query:
        return {"found": False, "source": "", "item": None, "candidates": []}

    candidates = [dict(item, source="offline") for item in _search_offline(query)]
    if candidates:
        return {"found": True, "source": "offline", "item": candidates[0], "candidates": candidates}

    try:
        remote = _custom_api(settings.get("lookup_api", ""), query)
    except Exception:
        remote = {}
    if remote:
        return {"found": True, "source": "custom_api", "item": remote, "candidates": [remote]}

    try:
        off = _openfoodfacts(query)
    except Exception:
        off = {}
    if off:
        return {"found": True, "source": "openfoodfacts", "item": off, "candidates": [off]}

    return {"found": False, "source": "", "item": None, "candidates": []}
