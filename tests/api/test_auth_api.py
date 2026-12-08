from __future__ import annotations

import allure
import pytest

from tests.api.client import MallApiClient


@allure.epic("FlashMall 电商核心系统")
@allure.feature("接口自动化 - 用户认证与权限鉴权")
@pytest.mark.api
class TestAuthApi:
    @allure.story("正向登录签发 Bearer Token")
    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("使用合法买家账号登录成功并返回有效 Token")
    @pytest.mark.smoke
    def test_login_success(self, api_client: MallApiClient) -> None:
        resp = api_client.login("buyer01", "Pass1234!")
        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "Bearer"
        assert body["access_token"].startswith("tok_buyer01_")
        assert body["user"]["username"] == "buyer01"

    @allure.story("异常登录凭证拦截")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.parametrize(
        "username,password,scene",
        [
            ("buyer01", "WrongPassword!", "密码错误"),
            ("non_existent_user", "Pass1234!", "账号不存在"),
        ],
    )
    def test_login_invalid_credentials(
        self,
        api_client: MallApiClient,
        username: str,
        password: str,
        scene: str,
    ) -> None:
        allure.dynamic.title(f"登录失败拦截校验 - {scene} ({username})")
        resp = api_client.login(username, password)
        assert resp.status_code == 401
        assert "Invalid username or password" in resp.json()["detail"]

    @allure.story("受保护接口未授权访问拦截")
    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("未携带 Token 访问购物车与下单接口应返回 401")
    def test_unauthorized_access_blocked(self, api_client: MallApiClient) -> None:
        cart_resp = api_client.get_cart()
        assert cart_resp.status_code == 401

        order_resp = api_client.create_order()
        assert order_resp.status_code == 401

    @allure.story("伪造或过期 Token 访问拦截")
    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("携带非法伪造 Bearer Token 访问受保护接口应返回 401")
    def test_forged_token_rejected(self, api_client: MallApiClient) -> None:
        api_client.set_token("tok_forged_invalid_999999")
        resp = api_client.add_to_cart("SKU-1001", quantity=1)
        assert resp.status_code == 401
