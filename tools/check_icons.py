"""图标自检：校验前端图标引用完整性 + 应用图标资源齐备。

用法（项目根目录）：
    python tools/check_icons.py
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
ICONS = STATIC / "icons"

REQUIRED_ASSETS = [
    "icon.svg",
    "favicon.ico",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-192.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
]

errors = []

html = (STATIC / "index.html").read_text("utf-8")
js = (STATIC / "app.js").read_text("utf-8")
css = (STATIC / "style.css").read_text("utf-8")

# 1. 内联 SVG 图标符号完整性
defined = set(re.findall(r'<symbol id="i-([a-z0-9-]+)"', html))
used = (
    set(re.findall(r"#i-([a-z0-9-]+)", html))
    | set(re.findall(r"#i-([a-z0-9-]+)", css))
    | set(re.findall(r"icon\('([a-z0-9-]+)'", js))
    | set(re.findall(r'icon\("([a-z0-9-]+)"', js))
)
missing = sorted(used - defined)
unused = sorted(defined - used)
if missing:
    errors.append(f"引用了未定义的图标符号: {missing}")
if unused:
    errors.append(f"定义了但未使用的图标符号: {unused}")
print(f"内联图标符号: 定义 {len(defined)} 个，全部被使用 ✅" if not missing and not unused
      else f"内联图标: 缺失 {missing}，未使用 {unused}")

# 2. 应用图标资源齐备
for name in REQUIRED_ASSETS:
    path = ICONS / name
    if not path.exists() or path.stat().st_size == 0:
        errors.append(f"缺少图标资源: {path.relative_to(ROOT)}")
    else:
        print(f"  {name:<26} {path.stat().st_size:>7} bytes")

# 3. manifest 引用一致
manifest_path = STATIC / "manifest.webmanifest"
if not manifest_path.exists():
    errors.append("缺少 manifest.webmanifest")
else:
    manifest = json.loads(manifest_path.read_text("utf-8"))
    for entry in manifest.get("icons", []):
        src = entry.get("src", "")
        target = ROOT.joinpath(*src.lstrip("/").split("/"))
        if not target.exists():
            errors.append(f"manifest 引用的图标不存在: {src}")
    for key in ("name", "short_name", "start_url", "display", "theme_color"):
        if not manifest.get(key):
            errors.append(f"manifest 缺少字段: {key}")
    print(f"manifest 图标 {len(manifest.get('icons', []))} 项，字段完整")

# 4. index.html 已挂载图标与清单
for token in ['rel="icon"', 'rel="apple-touch-icon"', 'rel="manifest"', "icons/icon.svg"]:
    if token not in html:
        errors.append(f"index.html 缺少 {token}")
print("index.html 已挂载 favicon / apple-touch-icon / manifest")

if errors:
    print("\nICON_CHECK_FAILED")
    for item in errors:
        print(" -", item)
    sys.exit(1)

print("\nICON_CHECK_PASSED")
