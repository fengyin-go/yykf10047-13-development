# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 耗材批量领用 | `consumable-batch`（独立路由） | 按项目分配的批量领用申请、库存、项目台账 | 申请编号、耗材、按项目分项、逐轮回执 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 耗材批量领用（按项目分配）

逐条登记（`/api/consumable`）保留不变；一个申请覆盖多个项目各自数量的批量领用走
独立路由 `/api/consumable-batch`，领域逻辑在 `app/services/consumable_batch.py`、
`consumable_stock.py`、`project_ledger.py`，三者在同一条 `BEGIN IMMEDIATE`
跨模块事务（`store.edit_many`）内完成库存占用、回执落库与台账同步。

| 接口 | 说明 |
| --- | --- |
| `GET/POST /api/consumable-batch/stock` | 查询库存/可用量，耗材方补货或登记新耗材 |
| `POST /api/consumable-batch/applications` | 提交批量申请并立即办理；`申请编号` 为幂等键，重复提交只返回原回执、不二次扣减 |
| `GET /api/consumable-batch/applications` | 申请列表，可按耗材、申请编号、项目、状态过滤 |
| `GET /api/consumable-batch/applications/{id}` | 申请详情，含首轮及历次补发的全部回执 |
| `POST /api/consumable-batch/applications/{id}/reissue` | 对原申请的未发分项继续办理（补发），原回执保留并追加新一轮 |
| `GET /api/consumable-batch/projects?项目名称=` | 按项目查成功项（台账）、未发数量与未发原因 |
| `GET /api/consumable-batch/project-ledger` | 项目领用台账，耗材方发放结果按项目同步 |
| `POST /api/consumable-batch/project-ledger/sign` | 项目负责人按相同回执编号一次性签收同号回执的全部分项 |

规则要点：

- 可用量 = 库存数量 − 已发数量，库存只随成功发放增加占用；冲突申请下成功行合计
  始终不超过库存总量，同一份可用量不会被两个项目重复领走。
- 部分可办理时按分项顺序占用，未发数量与原因保留在原申请分项上，补货后可补发。
- 回执按轮次追加、永不覆盖；台账签收幂等，同一回执的签收人必须一致。
