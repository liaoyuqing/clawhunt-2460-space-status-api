# 会员空间平台 · 房态、出租率与到期租约查询接口

销 售工作台的后端接口：房态查询、出租率汇总、到期租约清单、会员经理续约提醒。

* Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 / Redis 7
* 业务表统一含 `id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`（软删除）
* 本单不含金额字段；若后续工单涉及价格，金额一律以「分」存整数

## 一、运行与测试

```bash
pip install -r requirements.txt
```

### 裸跑（无需数据库、无需 Redis，必须 EXIT 0）

```bash
pytest -q
```

未设置任何环境变量时，测试自动使用临时 SQLite 与进程内缓存，所以不连 PostgreSQL / Redis 也能跑通；
设置 `DATABASE_URL` / `REDIS_URL` 后，同一批测试改跑真实 PostgreSQL 16 与 Redis 7，断言不变。

### 连真实中间件

```bash
# PowerShell
$env:DATABASE_URL = "postgresql+psycopg://<user>:<password>@<host>:5432/<db>"
$env:REDIS_URL    = "redis://:<password>@<host>:6379/5"
python -m alembic upgrade head
pytest -q
```

数据库连接串与口令只从环境变量读取，绝不写入仓库或交付正文。

### 证据脚本

```bash
python scripts/verify_ac.py       # 四条 AC 端到端，末行 RESULT: PASS ac=4
python scripts/export_openapi.py  # 导出 docs/openapi.json
```

## 二、接口清单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/sales/space-status` | 房态：每个空间单元的坐标、类型、工位数、状态 |
| GET | `/api/sales/space-status/summary` | 出租率汇总：可租/在租/待起租/预留/空置/30 天内到期，含分子分母 |
| GET | `/api/sales/leases/expiring` | 到期租约清单（within_days=7/15/30）|
| POST | `/api/sales/leases/{lease_id}/remind-member-manager` | 提醒会员经理，同租约 3 天内限 1 次，超出 429 |

### GET /api/sales/space-status

| 参数 | 位置 | 必填 | 说明 |
| --- | --- | --- | --- |
| site_id | query | 否 | 缺省取当前身份所属站点 |
| building | query | 否 | 建筑筛选 |
| floor | query | 否 | 楼层筛选 |
| date | query | 否 | 默认今天；可查未来 180 天内，超过今天+180 天或早于今天返回 422 `DATE_OUT_OF_WINDOW` |

响应按楼层分组，每个单元字段：`unit_id`、`building`、`floor`、`code`、`product_type`、`seat_count`、
`coordinate_x`、`coordinate_y`、`status`（rented/pending_start/reserved/vacant）、`enterprise_name`、
`reservation_label`、`lead_enterprise_name`、`reserver_name`、`reservation_expires_at`。
另有顶层 `as_of_cache`（hit/miss）用于证明缓存命中与否，`viewer_role` 回显身份角色。

### GET /api/sales/space-status/summary

按楼层与产品类型分组，返回 `total_rentable_seats`、`rented_seats`、`pending_start_seats`、`reserved_seats`、
`vacant_seats`、`expiring_within_30d_seats`，以及两个比率对象 `occupancy_rate` 与 `contracted_rate`——
每个比率都给出 `numerator`、`denominator`、`rate`（在租率 = 在租工位 / 可租工位；签约率 = (在租+待起租) / 可租工位）。
`totals` 为全站合计，`by_floor_and_product` 为分组明细。

### GET /api/sales/leases/expiring

`within_days` 只接受 7 / 15 / 30，其它值 422 `INVALID_WINDOW`。每条返回企业名、单元（`unit_code`/`building`/`floor`）、
`seat_count`、`end_date`、`days_remaining`、`contract_no`、`original_consultant`、`handover_manager`。

### POST /api/sales/leases/{lease_id}/remind-member-manager

同租约 3 天内第 2 次提醒返回 429 `REMINDER_TOO_FREQUENT`；成功返回 `reminded_at`、`next_allowed_at`、`member_manager`。

## 三、OpenAPI

`docs/openapi.json` 由 `scripts/export_openapi.py` 从运行中的应用导出，含上述四个路径（另有 `/healthz`）。

## 四、可见性规则

`app/services/visibility.py` 单独承载可见性规则，`app/services/space_status.py` 的 `render()` 在读取缓存后套用：

* 招商角色均可查询房态；
* 已租单元向顾问显示企业名；
* 他人预留的单元对顾问只显示「他人预留」，`lead_enterprise_name` 与 `reserver_name` 均为 null；
* 主管及以上（supervisor/manager/admin）可见完整预留信息（线索企业名 + 预留人）。

身份解析集中在 `app/services/actors.py` 的 `get_actor` 依赖（当前为 IAM 桩，读取请求头；后续接入 S2-IAM 只需替换此函数）。

## 五、缓存与失效

* Redis 缓存房态快照，TTL 60 秒（`SPACE_STATUS_CACHE_TTL`），键按 `space-status:{org}:{site}:{building}:{floor}:{date}` 划分；
* 缓存的是**与身份无关的原始快照**（单元 + 租约 + 预留事实），可见性过滤在读取之后进行——因此一份缓存不可能把某身份看不到的字段泄露给另一身份；
* 租约、预留发生变化时调用 `cache.invalidate_site(org, site)` 主动删除该站点所有房态缓存，下一次查询立即重算（`app/services/reservations.py`）；
* 未配置 `REDIS_URL` 时退化为进程内字典，TTL 语义一致，保证裸跑可用。

## 六、失败长相对照表

| 场景 | 期望 | 实际处理 |
| --- | --- | --- |
| date 超过今天+180 天 | 422 | 抛 `DateOutOfWindow`，`code=DATE_OUT_OF_WINDOW`；恰好 180 天仍 200 |
| date 早于今天 | 422 | 同上拦截 |
| 顾问看他人预留 | 不含企业名/预留人 | 只回 `reservation_label=他人预留`，其余为 null |
| 主管看他人预留 | 完整 | 回企业名与预留人 |
| 新增预留后查询 | 立即反映 | 写预留即失效整站缓存，下次为 miss 并返回新状态 |
| 同租约 3 天内第 2 次提醒 | 429 | `code=REMINDER_TOO_FREQUENT`；3 天外再次提醒成功 |
| within_days 非 7/15/30 | 422 | `code=INVALID_WINDOW` |
| 提醒不存在的租约 | 404 | `code=LEASE_NOT_FOUND` |
| 无 DB / 无 Redis 裸跑 | 不报错 | SQLite + 进程内缓存，EXIT 0 |

## 七、目录结构

```text
app/           配置、模型、schema、缓存、服务与路由
migrations/    Alembic 迁移（0001_space_status）
tests/         pytest（含四条 AC 覆盖）
scripts/       verify_ac.py / export_openapi.py（离线可跑）
docs/          openapi.json 与检查说明
evidence/      裸跑、PG16+Redis、迁移与脚本的真实输出
```

## 八、对接点

* 身份/权限：`app/services/actors.py::get_actor` 是 S2-IAM 的替换点；
* 租约与预留写入由本单之外的工单负责，它们调用 `app/services/reservations.py` 的 `create_reservation` / `create_lease` 即可自动失效缓存；
* 本单四个接口的读模型已就绪，可直接被工作台前端消费。
