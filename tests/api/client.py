from __future__ import annotations

import json
from typing import Any

import allure
import requests


class MallApiClient:
    """电商平台 RESTful API 测试客户端（自动将请求与响应挂载至 Allure 报告）。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.token: str | None = None

    def set_token(self, token: str | None) -> None:
        self.token = token
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        else:
            self.session.headers.pop("Authorization", None)

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = f"{self.base_url}{path}"
        with allure.step(f"API 请求: {method.upper()} {path}"):
            if "json" in kwargs and kwargs["json"] is not None:
                allure.attach(
                    json.dumps(kwargs["json"], ensure_ascii=False, indent=2),
                    name="Request Payload",
                    attachment_type=allure.attachment_type.JSON,
                )
            resp = self.session.request(method=method, url=url, timeout=5.0, **kwargs)
            try:
                body_str = json.dumps(resp.json(), ensure_ascii=False, indent=2)
                attach_type = allure.attachment_type.JSON
            except ValueError:
                body_str = resp.text
                attach_type = allure.attachment_type.TEXT

            allure.attach(
                f"HTTP {resp.status_code}\n\n{body_str}",
                name=f"Response ({resp.status_code})",
                attachment_type=attach_type,
            )
            return resp

    def login(self, username: str, password: str) -> requests.Response:
        resp = self._request(
            "POST",
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        if resp.status_code == 200:
            self.set_token(resp.json()["access_token"])
        return resp

    def list_products(self) -> requests.Response:
        return self._request("GET", "/api/products")

    def get_product(self, sku: str) -> requests.Response:
        return self._request("GET", f"/api/products/{sku}")

    def get_cart(self) -> requests.Response:
        return self._request("GET", "/api/cart")

    def add_to_cart(self, sku: str, quantity: int = 1) -> requests.Response:
        return self._request(
            "POST",
            "/api/cart/items",
            json={"sku": sku, "quantity": quantity},
        )

    def clear_cart(self) -> requests.Response:
        return self._request("DELETE", "/api/cart")

    def create_order(
        self,
        address: str = "上海市浦东新区张江高科软件园 88 号",
        payment_method: str = "alipay",
    ) -> requests.Response:
        return self._request(
            "POST",
            "/api/orders",
            json={"address": address, "payment_method": payment_method},
        )

    def get_order(self, order_id: str) -> requests.Response:
        return self._request("GET", f"/api/orders/{order_id}")
