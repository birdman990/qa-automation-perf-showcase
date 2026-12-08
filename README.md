# ⚡ E-Commerce QA Automation & Performance Engineering Showcase

[![QA Automation & Perf CI](https://github.com/birdman990/qa-automation-perf-showcase/actions/workflows/ci.yml/badge.svg)](https://github.com/birdman990/qa-automation-perf-showcase/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Pytest](https://img.shields.io/badge/API_Testing-pytest-0A9EDC?logo=pytest&logoColor=white)
![Playwright](https://img.shields.io/badge/UI_Automation-Playwright-2EAD33?logo=playwright&logoColor=white)
![k6](https://img.shields.io/badge/Load_Testing-Grafana_k6-7D64FF?logo=k6&logoColor=white)
![Allure](https://img.shields.io/badge/Report-Allure_Single_File-FF6C37)

一套面向**电商核心交易链路（登录鉴权 → 商品浏览 → 购物车加购 → 订单创建与库存防超卖）**的企业级质量保障工程样板仓库。开箱自带全栈电商靶场服务（SUT），一站式打通 **接口自动化 + Web UI 自动化 + 高并发性能压测 + GitHub Actions CI 质量门禁**。

---

## 🏗️ 工程架构全景

```mermaid
flowchart LR
    subgraph CI["GitHub Actions 持续集成门禁"]
        T1["pytest 接口自动化"]
        T2["Playwright UI 自动化 (POM)"]
        T3["Grafana k6 阶梯性能压测"]
    end

    subgraph SUT["FlashMall 本地全栈电商靶场 (FastAPI)"]
        API["RESTful 交易接口\n/auth /products /cart /orders"]
        WEB["Web 商城前端页面\n登录 / 选品 / 购物车 / 结算"]
        STOCK["原子库存锁 & 慢SQL演练开关\nPERF_MODE=optimized | bottleneck"]
    end

    subgraph REP["可视化交付产物"]
        R1["Allure 单文件可视化报告\n(含接口报文 & UI 截图取证)"]
        R2["k6 压测终端摘要 & HTML 看板\n(RPS / P95 / P99 / SLA 断言)"]
        R3["3页脱敏压测调优报告 PDF 样板"]
    end

    T1 --> API
    T2 --> WEB
    T3 --> API
    API --> STOCK
    WEB --> API
    T1 & T2 --> R1
    T3 --> R2
    R2 --> R3
```

---

## ✨ 核心能力亮点

1. **接口自动化 (`tests/api/`)**：基于 `pytest + requests + Allure` 构建，封装统一客户端自动采集请求/响应 JSON 报文挂载至 Allure 报告；覆盖正向交易闭环、未授权/伪造 Token 拦截、参数边界校验及**双买家并发抢购限量商品防超卖校验**。
2. **Web UI 自动化 (`tests/ui/`)**：基于 `pytest-playwright` 与 **Page Object Model (POM)** 页面对象设计模式，全链路采用 `data-testid` 稳定定位与自动等待断言（零 `sleep` 硬等待），下单完成与异常报错自动全屏截图归档至 Allure。
3. **k6 阶梯性能压测 (`perf/`)**：采用 `Ramping VUs` 四阶段并发爬坡模型（预热 → 稳态 → 峰值冲刺 → 回落），为 500 个虚拟买家隔离独立测试账号，内置分接口 `P90/P95/P99` 统计与 SLA 门禁断言（`P95 < 500ms`、`错误率 < 1%`），**零外网依赖一键直出终端报表与可视化 HTML 报告**。
4. **性能瓶颈复现与调优对比 (`PERF_MODE`)**：被测服务内置 `PERF_MODE=bottleneck`（模拟连接池饱和排队 + 未建索引慢 SQL 全表扫描）与 `PERF_MODE=optimized`（索引优化 + 原子扣减）双模式，方便一键跑出真实的**调优前后对比曲线与慢查询日志**。
5. **GitHub Actions CI 流水线 (`.github/workflows/ci.yml`)**：每次 `git push` 自动拉起电商服务、执行 API + Chromium 无头 UI 测试、编译单文件版 Allure 报告、运行 k6 压测并将全部可视化报告打包至 Actions Artifacts。

---

## 📂 目录结构

```text
qa-automation-perf-showcase/
├── .github/workflows/
│   └── ci.yml                          # GitHub Actions 全栈自动化 + 压测 CI 流水线
├── app/
│   ├── main.py                         # FastAPI 模拟电商后端 (含库存锁与瓶颈演练模式)
│   └── templates/index.html            # 电商前端页面 (登录 / 选品加购 / 订单结算)
├── tests/
│   ├── conftest.py                     # 全局夹具: 自动启停服务、库存重置、失败自动截图
│   ├── api/                            # 接口自动化层
│   │   ├── client.py                   # API 客户端封装 (自动挂载请求响应至 Allure)
│   │   ├── test_auth_api.py            # 登录鉴权正反例
│   │   └── test_order_flow_api.py      # 交易闭环、空车拦截与限量库存防超卖用例
│   └── ui/                             # UI 自动化层 (Playwright)
│       ├── pages/shop_page.py          # POM 页面对象层封装
│       └── test_checkout_ui.py         # E2E 登录-加购-下单全链路及异常交互用例
├── perf/
│   ├── ecommerce_load_test.js          # k6 四阶段并发阶梯压测脚本
│   └── lib/summary_reporter.js         # 离线终端汇总表 + HTML 可视化报告生成器
├── docs/
│   └── perf_report_3page_template.html # 3 页脱敏压测交付报告样板 (浏览器直接导出 PDF)
├── scripts/
│   └── run_all.sh                      # 本地一键执行全套测试与压测脚本
├── pytest.ini
└── requirements.txt
```

---

## 🚀 本地快速运行指南

### 1. 安装依赖与浏览器内核

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
```

### 2. 运行接口自动化 + Playwright UI 自动化

无需手动先起后端服务，`conftest.py` 会自动检测并在后台拉起模拟电商服务：

```bash
# 同时运行 API + UI 全量自动化用例
pytest tests/ --browser chromium --clean-alluredir

# 若想有头模式肉眼观看浏览器自动登录下单过程：
pytest tests/ui/ --browser chromium --headed --slowmo 400
```

生成并查看单文件版 Allure 报告（macOS 可通过 `brew install allure` 安装 CLI）：

```bash
allure generate reports/allure-results -o reports/allure-report --clean --single-file
open reports/allure-report/index.html
```

### 3. 运行 k6 性能压测（含“优化前 vs 优化后”对比演练）

macOS 可通过 `brew install k6` 安装 k6。

**场景 A：标准优化态压测（SLA 100% 达标通过）**

```bash
# 终端 1：启动默认优化态电商服务
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 2：执行 45 秒阶梯并发压测 (0 -> 10 -> 30 -> 50 -> 0 VUs)
k6 run perf/ecommerce_load_test.js
open reports/k6-report.html
```

**场景 B：模拟慢 SQL 与连接池打满瓶颈态（用于截取排障日志与调优前劣质基线）**

```bash
# 终端 1：开启瓶颈演练模式（高并发下自动打印 DBPool 排队与 SlowSQL 日志）
PERF_MODE=bottleneck python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 2：再次运行 k6 观测 P95 飙升与 SLA 阈值拦截告警
k6 run perf/ecommerce_load_test.js
```

### 4. 导出 3 页脱敏压测样板 PDF 报告

用 Chrome 直接打开 `docs/perf_report_3page_template.html`，点击右上角 **「导出为 3 页高清 PDF」**（打印设置勾选“背景图形”），即可获得包含**并发阶梯表、P95/P99 对比曲线、慢 SQL 根因取证与调优对比总表**的标准 3 页 A4 PDF 报告。
