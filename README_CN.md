# 迷你券商说明

## 项目概览
- 技术栈：FastAPI + SQLAlchemy + Pydantic + SQLite（可切换 PostgreSQL）。
- 功能：下单与撮合、风险校验、账户与持仓、对账、API 文档、测试覆盖。
- 目录：`minibroker/`（API、服务、模型、CRUD、工具）、`tests/`、`alembic/`、`scripts/`。

## 快速开始
```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
uvicorn main:app --reload
```
打开 http://127.0.0.1:8000/docs 查看 API 文档。

## 运行测试
```bash
pytest
```
测试基于内存 SQLite 与 FastAPI TestClient。

## Docker 运行
```bash
docker-compose up --build
```
可通过环境变量 `DATABASE_URL` 指定数据库（默认 `sqlite:///./minibroker.db`）。

## 迁移（Alembic）
```bash
alembic upgrade head
```
自动读取 `DATABASE_URL`，默认迁移到本地 SQLite。

## 示例数据
```bash
python scripts/seed_demo_data.py
```
会创建示例账户（buyer-1 / seller-1）及基础风控规则。

## 配置
可复制 `.env.example` 为 `.env`，主要变量：
- `DATABASE_URL`：数据库连接串，默认 SQLite。
- `ENVIRONMENT`：环境标识（development/production）。

## 关键模块
- API 路由：`minibroker/api/routes/`（trade/account/risk）。
- 服务层：`minibroker/core/services/`（撮合、交易、风控、对账）。
- SQLAlchemy 模型：`minibroker/database/models.py`；CRUD：`minibroker/database/crud/`。
- Pydantic 模型：`minibroker/core/models/`。
- 日志配置：`minibroker/utils/logger.py`。

```markdown
迷你券商“交易+风控+对账”系统

* 下单接口（买/卖、限价/市价）
* 撮合/成交（简单撮合即可）
* 账户与持仓（现金、股票、冻结金额）
* 风控规则（最大持仓、最大下单量、日内亏损限制等）
* 日终对账（生成交易流水、资金流水、持仓快照；校验一致性）
* 输出：API文档 + 单元测试 + 简短技术设计文档

技术栈建议：

* Python + FastAPI（接口）
* SQLite/PostgreSQL（存储）
* Docker（加分项，但可后置）

> 看见“风控+对账+流水”会立刻知道理解金融系统，而不是只会写CRUD。
```