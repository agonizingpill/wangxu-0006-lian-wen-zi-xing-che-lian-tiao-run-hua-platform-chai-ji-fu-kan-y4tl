# 链纹 · 自行车链条润滑台拆机复勘

衡川修车合作社用两台测试架抽检润滑批次。夹具重装后，操作员须用本台、本版夹具的已知正常样本校准。链纹用空转张紧力和启停力矩识别异常跑次，保留拆机观察，并由一名独立复核员封存可疑润滑批次的量测和复勘记录。

此前组员抄录台架档位、手工找旧样本、用袋签记录拆机经过。换夹具后沿用旧参考谱、整批参考只覆盖一个良品批次、封袋后找不到证物编号，都会让复勘无法确认。标样更新时若只按新谱自查、不拿未参与拟合的留验良品比过旧谱，换谱会悄悄抬高误报，复核就无法确认。输入来自台架读数和合格参考批，输出给检修负责人的封存包保存台架版本、所用谱号和复勘记录。

## 启动与访问

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18425/health
```

网关在 `127.0.0.1:18425`，API 直接地址为 `127.0.0.1:19425`，数据库监听 `127.0.0.1:17925`。网关提供真实 JSON 响应和 `/openapi.json`。FastAPI 和 worker 访问 PostgreSQL，worker 读取持久化作业并向 Redis 报告心跳。

| 账号 | 演示密码 | 业务操作 |
|---|---|---|
| `admin` | `admin-wangxu-demo` | 登记、修改夹具版次、冻结参考谱、确认独立封存、查审计 |
| `operator` | `operator-wangxu-demo` | 登记参考批空转读数、提交跑次、留拆机观察 |
| `viewer` | `viewer-wangxu-demo` | 查询台架、参考集、实时状态和封存档案 |

```sh
curl -fsS http://127.0.0.1:18425/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"operator-wangxu-demo"}'
```

业务请求使用登录返回的 `access_token`，以 `Authorization: Bearer <access_token>` 提交。

## 工作台操作

1. 08:10，管理员登记 `BENCH-T4` 的 `CLAMP-850` 夹具，设置转速 65 RPM，张紧力范围 70–115 N。
2. 08:20，操作员将 `CLEAN-1`、`CLEAN-2` 两个确认合格的润滑参考批录入，记录静起、稳态与波动的力矩读数。
3. 08:45，管理员冻结 48 张参考谱。校准不够两批、24 条及四种张紧读数时无法冻结。
4. 09:15，操作员登记 `OIL-521` 的一张观测，稳态 0.32 N·m、波动 0.044 N·m。任务进程算出正边界距离，留普通跑次。
5. 09:30，同批另一张观测稳态达到 1.2 N·m、波动为 0.42 N·m，模型将其转拆机复勘。南间 `BENCH-T7` 仍缺冻结标样，不能引用北间参考谱自行评分。
6. 09:55，操作员记下左侧划线和 130 μm 轴承游隙，档案将量测原因归入轴承游隙。
7. 10:10，班长核对后封进 `SEAL-521`，向检修交付批号、作业结果和拆机见证。换上新版夹具后，旧跑次仍显示当时版次。
8. 换夹具或补标样时，操作员可把两份候选谱一并提交。管理员先用同一组留验良品批次把候选在谱和在用谱各跑一遍，逐批误报率都未升高才允许换；失败时候选停留，旧谱继续在用。

| 业务模块 | HTTP 接口 |
|---|---|
| 台架档案 | `GET/POST /benches`、`GET /benches/{code}`、`POST /benches/{code}/revisions` |
| 参考谱 | `GET/POST /benches/{code}/revisions/{revision}/references`、`POST /benches/{code}/revisions/{revision}/freeze` |
| 谱版本与留验 | `GET/POST /benches/{code}/revisions/{revision}/profiles`、`GET/POST .../holdout`、`GET .../profiles/{profile_no}`、`POST .../profiles/{profile_no}/validate`、`POST .../profiles/{profile_no}/activate` |
| 空转力矩 | `GET/POST /runs`、`GET /runs/{code}`、`GET /jobs/{job_id}` |
| 复勘登记 | `POST /runs/{code}/teardown`、`POST /runs/{code}/seal`、`GET /runs/{code}/case` |

## 模型与状态

同版次的冻结参考谱按记录号排序。特征向量使用张紧力、稳态力矩、相对稳态的启动力矩增加量和波动除以稳态力矩。用样本中位数和四分位距做稳健缩放，再拟合 RBF 核的一类 SVM，参数 `nu=0.1`、`gamma=scale`。边界距离小于零转人工拆机；距离和参考谱 SHA-256 与原跑次关联。不同润滑批次的真实分布需要单独校准，启动数据为固定种子 60213 生成的 48 条模拟正常样本、种子 73119 生成的 16 条留验样本及一台等待校准的台架。

参考谱按谱号版本化：每个夹具版次只有一个在用谱（`active`），其余为候选谱（`candidate`）或已退役（`retired`）。留验良品批次单独登记，不参与任何一方拟合，也不能与候选谱批次重叠。验证时用同一组留验良品批次分别对候选谱和在用谱打分，逐批比较误报数；任一批候选谱误报高于在用谱即判不合格，每批都不升才通过。换谱前会核对验证所对照的在用谱和当时的留验集；验过后若在用谱已换，须对新谱重验。换谱失败保留旧版，已换谱也不影响现有跑次。

跑次受理时记录当时的谱号并排队；判分按受理时的谱，换谱后排队中的跑次仍按旧谱判分，结果中的 `profile_no`、`profile_digest` 标明所用谱。跑次阶段 `Phase` 为 `queued`、`routine`、`tear_down`、`reviewed`、`sealed`。复勘原因 `Cause` 依轴承游隙、滚道干涩、划痕或来源未证实分组。枚举在 `backend/domain/bench_policy.py` 定义，在 `backend/migrations/030_torque_runs.sql` 和 `040_teardown_records.sql` 约束。操作者必须先交拆机记录，班长才能使用不同账号封存。

## 工程布局

| 路径 | 内容 |
|---|---|
| `backend/domain/` | 夹具、参考谱、力矩运行、模型、拆机档案 |
| `backend/migrations/` | PostgreSQL 迁移及关联约束 |
| `backend/core/` | JWT、审计、请求标识、异常处理、任务队列与健康检查 |
| `backend/scripts/seed_demo.py` | 可重放种子、数据内容指纹 |
| `docker-compose.yml` 和 `gateway/` | 五服务部署及 HTTP 转发 |

技术栈为 Python 3.11、FastAPI、scikit-learn、PostgreSQL、Redis、Nginx。环境配置包含 `JWT_SECRET`、`DB_PASSWORD`、`SEED_DEMO` 和三组端口。独立 Python 开发时在 `backend/` 安装 `requirements.txt`，设置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID`、`JWT_SECRET`，并启动 `uvicorn main:app` 和 `python -m core.queue_worker`。清理容器运行 `docker compose down`，许可见 [LICENSE](LICENSE)。
