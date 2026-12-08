from __future__ import annotations

import asyncio
import logging
import os
import random
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("flashmall")

# PERF_MODE:
#   - "optimized"  (默认): 索引查询 + 细粒度原子扣减库存，毫秒级响应，CI 100% 绿标通过
#   - "bottleneck" (演练): 模拟大促高并发下的“连接池排队 + 未建索引慢 SQL”，用于产出调优前后对比报告
PERF_MODE = os.getenv("PERF_MODE", "optimized").lower()
TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "index.html"

app = FastAPI(
    title="FlashMall E-Commerce Mock SUT",
    description="用于接口自动化 (pytest)、UI 自动化 (Playwright) 与性能压测 (k6) 的全栈电商靶场服务",
    version="1.0.0",
)

_state_lock = threading.Lock()
_active_db_queries = 0

USERS: dict[str, dict[str, str]] = {}
TOKENS: dict[str, str] = {}
PRODUCTS: dict[str, dict[str, Any]] = {}
CARTS: dict[str, dict[str, int]] = {}
ORDERS: dict[str, dict[str, Any]] = {}


def _reset_store() -> None:
    """重置内存数据库状态，确保自动化用例与压测脚本具备确定性初始数据。"""
    global USERS, TOKENS, PRODUCTS, CARTS, ORDERS
    with _state_lock:
        USERS = {
            "buyer01": {"password": "Pass1234!", "role": "customer"},
            "vip_user": {"password": "Pass1234!", "role": "vip"},
        }
        # 预置 500 个压测隔离账号 (vu_1 ~ vu_500)，避免多并发 VU 共用同一购物车互相清空
        for i in range(1, 501):
            USERS[f"vu_{i}"] = {"password": "Pass1234!", "role": "loadtest"}

        TOKENS = {}
        PRODUCTS = {
            "SKU-1001": {
                "sku": "SKU-1001",
                "name": "客制化机械键盘 Pro",
                "price": 399.00,
                "stock": 100000,
                "tag": "爆款秒杀",
            },
            "SKU-1002": {
                "sku": "SKU-1002",
                "name": "27寸 4K 电竞显示器",
                "price": 1899.00,
                "stock": 5000,
                "tag": "旗舰新品",
            },
            "SKU-1003": {
                "sku": "SKU-1003",
                "name": "无线主动降噪耳机",
                "price": 699.00,
                "stock": 3,
                "tag": "限量防超卖",
            },
        }
        CARTS = {}
        ORDERS = {}


_reset_store()


# ------------------------- Pydantic Schemas ------------------------- #
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, description="登录用户名")
    password: str = Field(..., min_length=1, description="登录密码")


class CartItemRequest(BaseModel):
    sku: str = Field(..., min_length=1, description="商品 SKU 编码")
    quantity: int = Field(1, ge=1, le=999, description="加购数量 (>=1)")


class CreateOrderRequest(BaseModel):
    address: str = Field(
        default="上海市浦东新区张江高科软件园 88 号",
        min_length=2,
        description="收货地址",
    )
    payment_method: str = Field(default="alipay", description="支付方式")


# ------------------------- Auth & Bottleneck Helpers ------------------------- #
def get_current_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    token = authorization.removeprefix("Bearer ").strip()
    username = TOKENS.get(token)
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    return username


async def _maybe_simulate_bottleneck(username: str, operation: str) -> None:
    """当 PERF_MODE=bottleneck 时，模拟高并发连接池耗尽与未建索引慢查询。"""
    global _active_db_queries
    if PERF_MODE != "bottleneck":
        return

    _active_db_queries += 1
    active_snapshot = _active_db_queries
    try:
        base_scan_sec = random.uniform(0.14, 0.22)
        queue_wait_sec = max(0, active_snapshot - 8) * 0.045
        total_delay = base_scan_sec + queue_wait_sec
        await asyncio.sleep(total_delay)

        if active_snapshot >= 8:
            logger.warning(
                "[DBPool-Saturation] pool_active=%d/10 queue_wait=%dms | "
                "SlowSQL(%s): SELECT * FROM t_order WHERE buyer_id='%s' "
                "ORDER BY created_at DESC (type=ALL, rows=184920, cost=%dms)",
                min(active_snapshot, 10),
                int(queue_wait_sec * 1000),
                operation,
                username,
                int(total_delay * 1000),
            )
        if active_snapshot > 26 and random.random() < 0.08:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection pool timeout after 1000ms",
            )
    finally:
        _active_db_queries -= 1


def _build_cart_View(username: str) -> dict[str, Any]:
    user_cart = CARTS.get(username, {})
    items: list[dict[str, Any]] = []
    total_amount = 0.0
    total_quantity = 0
    for sku, qty in user_cart.items():
        product = PRODUCTS.get(sku)
        if not product:
            continue
        subtotal = round(product["price"] * qty, 2)
        total_amount = round(total_amount + subtotal, 2)
        total_quantity += qty
        items.append(
            {
                "sku": sku,
                "name": product["name"],
                "price": product["price"],
                "quantity": qty,
                "subtotal": subtotal,
            }
        )
    return {
        "username": username,
        "items": items,
        "total_amount": total_amount,
        "total_quantity": total_quantity,
    }


# ------------------------- Routes ------------------------- #
@app.get("/", response_class=HTMLResponse)
async def index_page() -> HTMLResponse:
    return HTMLResponse(content=TEMPLATE_PATH.read_text(encoding="utf-8"))


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "flashmall-mock-sut",
        "perf_mode": PERF_MODE,
    }


@app.post("/api/admin/reset")
async def admin_reset() -> dict[str, str]:
    _reset_store()
    return {"message": "State reset successfully"}


@app.post("/api/auth/login")
async def login(payload: LoginRequest) -> dict[str, Any]:
    user_record = USERS.get(payload.username)
    if not user_record or user_record["password"] != payload.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = f"tok_{payload.username}_{uuid.uuid4().hex[:16]}"
    with _state_lock:
        TOKENS[token] = payload.username
    return {
        "access_token": token,
        "token_type": "Bearer",
        "user": {
            "username": payload.username,
            "role": user_record["role"],
        },
    }


@app.get("/api/products")
async def list_products() -> dict[str, list[dict[str, Any]]]:
    with _state_lock:
        items = [dict(p) for p in PRODUCTS.values()]
    return {"items": items}


@app.get("/api/products/{sku}")
async def get_product(sku: str) -> dict[str, Any]:
    with _state_lock:
        product = PRODUCTS.get(sku)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product {sku} not found",
            )
        return dict(product)


@app.get("/api/cart")
async def get_cart(username: str = Depends(get_current_user)) -> dict[str, Any]:
    with _state_lock:
        return _build_cart_View(username)


@app.post("/api/cart/items")
async def add_to_cart(
    payload: CartItemRequest,
    username: str = Depends(get_current_user),
) -> dict[str, Any]:
    await _maybe_simulate_bottleneck(username, "add_to_cart")

    with _state_lock:
        product = PRODUCTS.get(payload.sku)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product {payload.sku} not found",
            )
        user_cart = CARTS.setdefault(username, {})
        new_qty = user_cart.get(payload.sku, 0) + payload.quantity
        if new_qty > product["stock"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock for {payload.sku}",
            )
        user_cart[payload.sku] = new_qty
        return _build_cart_View(username)


@app.delete("/api/cart")
async def clear_cart(username: str = Depends(get_current_user)) -> dict[str, Any]:
    with _state_lock:
        CARTS[username] = {}
        return _build_cart_View(username)


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: CreateOrderRequest,
    username: str = Depends(get_current_user),
) -> dict[str, Any]:
    await _maybe_simulate_bottleneck(username, "create_order")

    with _state_lock:
        user_cart = CARTS.get(username, {})
        if not user_cart:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cart is empty",
            )

        # 原子校验所有商品库存（防止高并发超卖）
        for sku, qty in user_cart.items():
            product = PRODUCTS.get(sku)
            if not product:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Product {sku} not found",
                )
            if product["stock"] < qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient stock for {sku}",
                )

        # 扣减库存并生成订单明细
        order_items: list[dict[str, Any]] = []
        total_amount = 0.0
        for sku, qty in user_cart.items():
            product = PRODUCTS[sku]
            product["stock"] -= qty
            subtotal = round(product["price"] * qty, 2)
            total_amount = round(total_amount + subtotal, 2)
            order_items.append(
                {
                    "sku": sku,
                    "name": product["name"],
                    "price": product["price"],
                    "quantity": qty,
                    "subtotal": subtotal,
                }
            )

        CARTS[username] = {}
        now_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        order_id = f"ORD-{now_str}-{uuid.uuid4().hex[:8].upper()}"
        order_data = {
            "order_id": order_id,
            "username": username,
            "status": "PAID",
            "payment_method": payload.payment_method,
            "address": payload.address,
            "items": order_items,
            "total_amount": total_amount,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        ORDERS[order_id] = order_data
        return order_data


@app.get("/api/orders/{order_id}")
async def get_order(
    order_id: str,
    username: str = Depends(get_current_user),
) -> dict[str, Any]:
    with _state_lock:
        order = ORDERS.get(order_id)
        if not order or order["username"] != username:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order {order_id} not found",
            )
        return dict(order)


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=False)
