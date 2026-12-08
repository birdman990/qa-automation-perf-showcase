from __future__ import annotations

import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Generator
from urllib.parse import urlparse

import allure
import pytest
import requests

from tests.api.client import MallApiClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALLURE_RESULTS_DIR = PROJECT_ROOT / "reports" / "allure-results"


def _is_server_healthy(base_url: str) -> bool:
    try:
        resp = requests.get(f"{base_url}/api/health", timeout=1.5)
        return resp.status_code == 200
    except requests.RequestException:
        return False


@pytest.fixture(scope="session")
def base_url() -> str:
    """统一基础地址夹具（同时兼容 pytest-playwright / pytest-base-url）。"""
    return os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")


@pytest.fixture(scope="session", autouse=True)
def ensure_sut_server(base_url: str) -> Generator[None, None, None]:
    """如果本地或 CI 尚未启动被测电商服务，则自动拉起并在测试结束后优雅关闭。"""
    if _is_server_healthy(base_url):
        yield
        return

    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8000

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            host,
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    deadline = time.time() + 15.0
    while time.time() < deadline:
        if _is_server_healthy(base_url):
            break
        time.sleep(0.2)
    else:
        proc.terminate()
        raise RuntimeError(f"模拟电商服务启动超时: {base_url}")

    yield

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session", autouse=True)
def write_allure_environment(base_url: str) -> None:
    """向 Allure 结果目录写入环境元数据，使报告首页 Environment 面板完整美观。"""
    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    env_file = ALLURE_RESULTS_DIR / "environment.properties"
    lines = [
        f"SUT_Base_URL={base_url}",
        "Business_Scenario=E-Commerce (Login -> Cart -> Order -> Stock)",
        "API_Automation=pytest + requests + Allure",
        "UI_Automation=Playwright (Chromium Headless, POM)",
        "Load_Testing=Grafana k6 (Ramping VUs + SLA Thresholds)",
        f"Python_Version={platform.python_version()}",
        f"OS_Platform={platform.system()} {platform.release()}",
    ]
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(autouse=True)
def reset_sut_state(base_url: str, ensure_sut_server: None) -> None:
    """每条用例执行前重置库存与订单数据，保证用例 100% 独立可重复执行。"""
    resp = requests.post(f"{base_url}/api/admin/reset", timeout=3.0)
    resp.raise_for_status()


@pytest.fixture
def api_client(base_url: str) -> MallApiClient:
    """未登录态 API 客户端。"""
    return MallApiClient(base_url=base_url)


@pytest.fixture
def auth_client(base_url: str) -> MallApiClient:
    """已登录态 API 客户端 (默认买家 buyer01)。"""
    client = MallApiClient(base_url=base_url)
    client.login("buyer01", "Pass1234!")
    return client


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo) -> Generator[None, None, None]:
    """UI 用例失败时自动截取浏览器现场画面并挂载到 Allure 报告。"""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed and "page" in getattr(item, "funcargs", {}):
        page = item.funcargs["page"]
        try:
            png_bytes = page.screenshot(full_page=True)
            allure.attach(
                png_bytes,
                name="UI_Failure_Screenshot",
                attachment_type=allure.attachment_type.PNG,
            )
        except Exception:
            pass
