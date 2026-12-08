#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "==> [1/4] 检查 Python 虚拟环境与依赖..."
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip -q
pip install -r requirements.txt -q

echo "==> [2/4] 检查 Playwright Chromium 浏览器内核..."
python -m playwright install chromium

echo "==> [3/4] 执行 pytest 接口自动化 + Playwright UI 自动化..."
mkdir -p reports
pytest tests/ --browser chromium --clean-alluredir

if command -v allure >/dev/null 2>&1; then
  echo "==> 生成单文件 Allure HTML 可视化报告..."
  allure generate reports/allure-results -o reports/allure-report --clean --single-file
  echo "    Allure 报告路径: $ROOT_DIR/reports/allure-report/index.html"
else
  echo "    [提示] 本地未检测到 allure CLI (macOS 可执行: brew install allure)"
  echo "    原始结果已生成在 reports/allure-results，推送到 GitHub 后 CI 会自动打包 HTML 报告！"
fi

echo "==> [4/4] 执行 k6 核心交易链路阶梯压测..."
if command -v k6 >/dev/null 2>&1; then
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level warning &
  SUT_PID=$!
  trap 'kill $SUT_PID 2>/dev/null || true' EXIT
  sleep 2
  k6 run perf/ecommerce_load_test.js
  echo "    k6 HTML 报告路径: $ROOT_DIR/reports/k6-report.html"
else
  echo "    [提示] 本地未检测到 k6 (macOS 可执行: brew install k6)"
  echo "    推送到 GitHub 后 Actions CI 会自动执行 k6 并归档报告！"
fi

echo ""
echo "✅ 全流程执行完毕！"
