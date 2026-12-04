# 喵居 · 宠物管家

一个自托管的宠物（尤其猫咪）日常管理系统：宠物档案、猫粮食品库存、驱虫与用药、药品用品、日常护理、日历提醒与养宠开销统计，全部跑在自己的服务器上，数据由你掌控。

- 技术栈：FastAPI + SQLite（标准库 `sqlite3`）+ 原生 HTML/CSS/JS 单页前端
- 部署：Docker / Docker Compose 一键启动，数据落在 `./data` 卷
- 界面：响应式，手机与电脑均可用；桌面左侧导航，手机底部标签栏
- 零外部依赖：不联网也能完整使用；联网时可选启用商品查询与通知推送

---

## 一、快速开始

### 方式 A：Docker Compose（推荐）

```bash
# 在项目根目录执行
docker compose up -d --build
```

启动后访问：<http://localhost:8000>

修改端口：编辑 `docker-compose.yml` 中的 `8000:8000`，例如改成 `8080:8000` 后重新 `docker compose up -d`。

常用命令：

```bash
docker compose logs -f      # 查看日志
docker compose restart      # 重启
docker compose down         # 停止（数据保留在 ./data）
docker compose up -d --build  # 修改代码/内置商品库后重建
```

### 方式 B：本地直接运行

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

访问 <http://localhost:8000>，数据默认写入项目内 `data/` 目录（可用环境变量 `DATA_DIR` 覆盖）。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATA_DIR` | `/app/data`（容器）/ `./data`（本地） | 数据目录：数据库、上传图片、备份 |
| `TZ` | `Asia/Shanghai` | 时区，影响到期天数与提醒日期 |
| `SCHEDULER_INTERVAL` | `1800` | 后台巡检间隔（秒），负责自动备份与提醒推送 |
| `TRUST_PROXY` | `0` | 设为 `1` 时 Cookie 增加 `Secure` 标记，适用于 HTTPS 反代 |

### 账号与登录

首次打开页面会强制注册管理员账号：用户名 1~32 字符，密码至少 8 位。注册后所有业务接口都需要登录，未登录返回 401；在「设置 → 关于」可退出登录。密码以 PBKDF2 加盐哈希存储，会话使用 HMAC 签名的 HttpOnly Cookie，有效期 7 天。

---

## 二、功能一览

| 模块 | 能力 |
| --- | --- |
| 账号登录 | 首次强制注册管理员，密码加盐哈希，签名会话，退出登录 |
| 宠物档案 | 名称、物种、品种、性别、生日（自动算年龄）、体重、照片、备注；多只宠物独立建档 |
| 猫粮食品 | 品牌、名称、规格、条码、价格、购买日期/渠道、生产日期、保质期、到期日、开封日期与开封后限用天数、剩余数量、每日消耗、预计吃完时间、图片 |
| 商品查询 | 按品牌/名称/条码查询，自动填充品牌、名称、规格、参考价与图片；离线内置库优先，可选自定义 API，最后尝试 Open Food Facts |
| 驱虫用药 | 内驱/外驱/疫苗/就诊/检查/疾病/用药等；剂量、使用日期、自定义周期、下次建议日期、提前提醒天数、费用、附件 |
| 药品用品 | 药品、营养品、清洁用品、日用品；价格、生产日期、有效期、库存数量、库存预警值、备注 |
| 日常记录 | 洗澡（洗护产品）、梳毛、剪指甲、清洁耳朵、清理猫砂盆、体重、饮食、排便、精神状态、异常；可附照片 |
| 日历提醒 | 月历 + 事件时间线（购买、到期、驱虫、疫苗、用药、洗澡、日常、自定义提醒）；自定义提醒支持周期重复 |
| 通知推送 | Bark（iOS）、自定义 Webhook（POST JSON / GET）；命中的临期、库存、驱虫与自定义提醒会主动推送，同一提醒按档位去重不重复轰炸 |
| 统计 | 指定区间总开销、食品/用品/健康分项、日均、月度支出图、分类占比、品牌 TOP、体重趋势 |
| 数据管理 | SQLite 持久化、每日自动备份、手动快照、保留份数、全量 ZIP 导出/导入、JSON 数据导出/导入 |

状态标记：临期（可配置天数，默认 30 天）、已过期、库存不足、已用完、开封后限用、驱虫逾期/临近。

---

## 三、目录结构

```
喵居宠物管家/
├── app/                     # 后端
│   ├── main.py              # FastAPI 入口、静态资源、生命周期
│   ├── db.py                # SQLite 连接、建表、幂等迁移、默认设置
│   ├── schemas.py           # 请求 / 响应模型
│   ├── repo.py              # 行 → 响应字典的派生逻辑（临期、库存、下次日期）
│   ├── utils.py             # 日期与状态工具
│   ├── alerts.py            # 临期/库存/驱虫/提醒汇总
│   ├── notify.py            # Bark / Webhook 推送
│   ├── backup.py            # 快照、ZIP/JSON 导入导出
│   ├── lookup.py            # 商品信息查询链
│   ├── scheduler.py         # 后台巡检：自动备份 + 提醒推送
│   ├── api_pets.py          # 宠物接口
│   ├── api_inventory.py     # 食品、用品接口
│   ├── api_health.py        # 健康记录、日常记录接口
│   ├── api_plan.py          # 日历、提醒、统计接口
│   ├── api_system.py        # 设置、上传、查询、备份、健康检查
│   └── data/products.json   # 内置离线商品库
├── static/                  # 前端
│   ├── index.html           # 单页入口 + 23 个内联 SVG 图标符号
│   ├── style.css
│   ├── app.js
│   ├── manifest.webmanifest # PWA 清单
│   └── icons/               # 应用图标资源
│       ├── icon.svg                 # 矢量图标（侧边栏/移动端 logo）
│       ├── favicon.ico              # 16/32/48/64 多尺寸
│       ├── icon-192.png / icon-512.png
│       ├── icon-maskable-192.png / icon-maskable-512.png   # Android 自适应
│       └── apple-touch-icon.png     # iOS 180x180
├── tools/                   # 可选开发/自检脚本（不进入镜像）
│   ├── make_icons.py        # 重新生成图标资源
│   ├── check_icons.py       # 图标引用与资源齐备性自检
│   ├── e2e_smoke.py         # 后端端到端冒烟测试
│   └── frontend_smoke.js    # 前端逻辑冒烟测试
├── data/                    # 数据卷：petcare.db / uploads/ / backups/
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── requirements.txt
└── README.md
```

---

## 四、数据与备份

- 所有数据位于 `data/`：`petcare.db`（SQLite）、`uploads/`（上传图片）、`backups/`（快照）。容器重建不会丢失，只要保留 `./data`。
- **每日自动备份**：后台巡检时若距上次快照超过 23 小时，自动生成快照；超过保留份数的旧快照会被清理（默认 14 份，可在设置中调整）。
- **导出**：设置页可下载全量 ZIP（数据库 + 图片）或 JSON（纯数据）。
- **导入**：上传 ZIP 或 JSON 会覆盖当前全部数据，导入前建议先导出备份。

### 迁移到新机器

```bash
# 旧机器导出 ZIP 后，把 data/ 整个目录拷贝到新机器项目下，再启动即可
docker compose up -d
```

---

## 五、通知配置（Bark / Webhook）

进入「设置 → 提醒与通知」：

1. 打开「开启主动推送」。
2. 填写 **Bark 地址**：`https://api.day.app/你的Key`（填到 Key 为止）。
3. 或填写 **Webhook 地址**：选择 `POST JSON` 或 `GET`；推送内容为
   ```json
   { "title": "...", "body": "...", "source": "喵居宠物管家", "time": "2026-12-02 11:34:51" }
   ```
4. 设置提醒阈值：提前提醒天数（驱虫/疫苗）、临期预警天数、猫粮吃完预警天数。
5. 点击「发送测试通知 / 测试 Bark / 测试 Webhook」验证。

推送去重规则：同一条提醒按剩余天数档位（60/30/14/7/3/1/0 天）各推送一次，不会每天重复。

---

## 六、商品查询说明

查询优先级：**内置离线商品库 → 用户自定义 API → Open Food Facts**。

- 内置库位于 `app/data/products.json`，当前包含 14 条常见猫粮、罐头、零食与营养品示例。
- ⚠️ **演示条码并非真实商品条码**，按名称或品牌搜索才是主要命中方式。
- 自定义 API 在「设置 → 商品信息查询」配置，支持 `{code}`、`{name}` 占位符，返回 JSON 即可（字段名宽容匹配，如 brand/brands、name/product_name、image/image_url）。
- 内置库在镜像内，修改后需要重建容器才生效：
  ```bash
  docker compose up -d --build
  ```
- 想扩充商品：按同样格式往 `products.json` 的数组里追加条目（`brand`、`name`、`category`、`spec`、`barcode`、`price`、`shelf_life_days`、`aliases`）即可。

---

## 七、主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| GET | `/api/auth/status` | 认证状态 |
| POST | `/api/auth/register` | 首次注册管理员 |
| POST | `/api/auth/login` | 登录 |
| POST | `/api/auth/logout` | 登出 |
| GET/POST | `/api/pets` | 宠物列表 / 新建 |
| GET/PUT/DELETE | `/api/pets/{id}` | 详情 / 更新 / 删除（级联其记录） |
| GET/POST | `/api/foods` | 食品列表（支持 `pet_id/category/status/q`） / 新建 |
| POST | `/api/foods/{id}/open` | 记录开封 |
| POST | `/api/foods/{id}/consume` | 记录消耗 |
| GET/POST | `/api/supplies` | 用品列表 / 新建 |
| POST | `/api/supplies/{id}/adjust` | 库存增减 |
| GET/POST | `/api/health-records` | 健康记录列表 / 新建 |
| GET/POST | `/api/daily` | 日常记录列表 / 新建 |
| GET | `/api/events?start=&end=` | 日历事件聚合 |
| GET | `/api/alerts` | 待办与临期汇总 |
| GET | `/api/stats/summary` | 开销统计 |
| GET | `/api/stats/weight` | 体重趋势 |
| GET/POST | `/api/reminders` | 自定义提醒 |
| POST | `/api/reminders/{id}/test` | 测试推送 |
| GET | `/api/lookup?q=` | 商品查询 |
| POST | `/api/upload` | 图片上传（jpg/png/webp/gif，≤8MB） |
| GET/PUT | `/api/settings` | 设置读写 |
| POST | `/api/backup/snapshots` | 立即快照 |
| GET | `/api/backup/export?format=zip\|json` | 导出 |
| POST | `/api/backup/import` | 导入 |

交互式文档：启动后访问 <http://localhost:8000/docs>。

---

## 八、需求对照

| 需求 | 实现情况 |
| --- | --- |
| 宠物档案（名称/品种/性别/生日/体重/照片等） | ✅ 档案页 + 详情页，自动计算年龄，照片上传 |
| 食品品牌/规格/价格/购买时间/渠道/生产日期/保质期/过期时间 | ✅ 食品表单与卡片完整字段 |
| 按品牌或条码联网查询商品信息、图片、品牌资料并自动填充 | ✅ `GET /api/lookup`，离线库 + 自定义 API + Open Food Facts，前端「商品查询」一键预填 |
| 开封日期、剩余数量、预计消耗时间、追踪库存与成本 | ✅ 开封后按限用天数取更早到期日，按每日消耗估算吃完日期，统计页汇总花费 |
| 内驱/外驱品牌、剂量、使用日期、下次日期、备注 | ✅ 健康记录 |
| 自定义驱虫周期与提前提醒 | ✅ 周期字段自动推算下次日期，提前提醒天数可配置 |
| 疫苗/就诊/检查/疾病/用药等健康事件，完整时间线 | ✅ 8 种类型 + 时间线视图 |
| 药品/营养品/清洁/消耗品：品牌、价格、购买日期、生产日期、有效期、过期时间、库存、备注 | ✅ 用品模块 |
| 按到期时间排序，醒目标记临期/过期，库存不足提醒 | ✅ 列表按有效期排序 + 徽章 + 告警 |
| 洗澡（洗护产品/备注）、梳毛、剪指甲、清耳、铲屎等 | ✅ 日常记录快捷入口 |
| 体重变化、饮食、排便、精神状态、异常 | ✅ 日常记录类型 + 体重趋势图（同步宠物档案） |
| 日历与时间线视图集中展示各类事件 | ✅ 月历 + 当日事件弹层 + 健康/日常时间线 |
| 自定义提醒时间和周期 | ✅ 提醒规则（可重复） |
| 驱虫前提醒、过期前 30/60 天提醒、猫粮即将吃完提醒 | ✅ 阈值可配置，档位去重推送 |
| 接入 Bark、Webhook 通知渠道，主动推送待办与临期 | ✅ 通知设置 + 测试按钮 + 后台巡检 |
| 按时间范围查看消费与花费统计，统计每月开销 | ✅ 统计页区间切换、月度柱状图、分类与品牌 |
| 按品牌/类别/时间/宠物筛选查询历史 | ✅ 列表筛选、搜索与宠物关联 |
| 查看体重变化趋势及各项护理记录 | ✅ 体重折线图 + 时间线 |
| 多宠物独立建档管理 | ✅ 每个模块均可关联宠物 |
| 上传宠物照片、商品图片及附件 | ✅ 统一上传接口 |
| 简洁直观的响应式界面，手机与电脑兼容 | ✅ 桌面侧边栏 / 手机底部标签栏 |
| 数据持久化、定期自动备份与导入导出 | ✅ SQLite + 自动快照 + ZIP/JSON |
| Docker 部署 | ✅ Dockerfile + docker-compose.yml |

---

## 九、常见问题

**Q：修改了 `products.json` 没生效？**
内置库打包在镜像中，需要 `docker compose up -d --build` 重建容器。

**Q：收不到 Bark 推送？**
检查「开启主动推送」是否打开、地址是否填到 Key、点击「测试 Bark」是否成功。后台每 30 分钟巡检一次，命中提醒才推送。

**Q：临期判定天数想改？**
设置页「临期预警天数」，默认 30 天；猫粮吃完预警默认 7 天。

**Q：数据放在哪？如何完全掌控？**
全部在 `./data` 目录（数据库 + 图片 + 备份），直接拷贝即可迁移或离线保存；也可在设置页导出 ZIP。

**Q：端口被占用？**
修改 `docker-compose.yml` 的端口映射，例如 `8080:8000`。

---

## 十、图标与品牌资源

应用图标资源统一放在 static/icons/，已按主流平台备齐：

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| icon.svg | 矢量 | 浏览器标签页（现代浏览器）、侧边栏与移动端 logo |
| avicon.ico | 16 / 32 / 48 / 64 | 浏览器标签页、收藏夹（含老浏览器兜底） |
| icon-192.png / icon-512.png | 192 / 512 | PWA、Android 浏览器图标 |
| icon-maskable-192.png / icon-maskable-512.png | 192 / 512 | Android 自适应图标（内容在安全区内） |
| pple-touch-icon.png | 180 | iOS 添加到主屏幕 |

- static/manifest.webmanifest 已声明名称、主题色、启动路径与上述图标，支持「添加到主屏幕」后全屏使用。
- 页面 <head> 已挂载 avicon.ico、icon.svg、pple-touch-icon、manifest 以及 iOS/移动端 meta。
- 服务端提供 /favicon.ico 与 /manifest.webmanifest 两个根路径路由，兼容直接请求。

**想换成自己的图案？** 修改 	ools/make_icons.py 中的颜色与形状参数后重新生成：

`ash
python -m pip install pillow        # 仅生成图标需要
python tools/make_icons.py          # 覆盖输出到 static/icons/
docker compose up -d --build        # 重建容器生效
`

界面内使用的 23 个线性图标以 SVG sprite 形式内联在 index.html，无需额外请求；	ools/check_icons.py 会校验「引用不缺失、定义不冗余」。

---

## 十一、开发者自检脚本

`ash
python -m py_compile app/*.py                 # 后端语法自检
node --check static/app.js                    # 前端语法自检
python tools/check_icons.py                   # 图标引用 + 资源齐备性
node tools/frontend_smoke.js                  # 前端各视图/表单渲染冒烟
python tools/e2e_smoke.py                     # 后端端到端冒烟（独立临时数据目录）
`

e2e_smoke.py 使用独立临时 DATA_DIR 启动服务，不会污染正式 data/ 目录；覆盖宠物、食品临期与开封规则、用品库存、健康周期、日常体重、日历、统计、商品查询、上传、设置校验、备份导入导出与静态/图标资源。

---

## 十二、许可证

MIT
