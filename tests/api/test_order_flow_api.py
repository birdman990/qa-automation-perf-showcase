from __future__ import annotations

import allure
import pytest

from tests.api.client import MallApiClient


@allure.epic("FlashMall 电商核心系统")
@allure.feature("接口自动化 - 选品加购与订单库存闭环")
@pytest.mark.api
class TestOrderFlowApi:
    @allure.story("核心交易主链路闭环")
    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("登录 -> 浏览商品 -> 多SKU加购 -> 下单扣减库存 -> 清空购物车全链路")
    @pytest.mark.smoke
    def test_full_purchase_closed_loop(self, auth_client: MallApiClient) -> None:
        with allure.step("1. 查询商品初始库存与单价"):
            p1 = auth_client.get_product("SKU-1001").json()
            p2 = auth_client.get_product("SKU-1002").json()
            initial_stock_1 = p1["stock"]
            initial_stock_2 = p2["stock"]

        with allure.step("2. 将 2 件机械键盘 + 1 台 4K 显示器加入购物车"):
            r1 = auth_client.add_to_cart("SKU-1001", quantity=2)
            assert r1.status_code == 200
            r2 = auth_client.add_to_cart("SKU-1002", quantity=1)
            assert r2.status_code == 200
            cart = r2.json()
            expected_total = round(p1["price"] * 2 + p2["price"] * 1, 2)
            assert cart["total_quantity"] == 3
            assert cart["total_amount"] == expected_total

        with allure.step("3. 提交订单并校验金额与支付状态"):
            order_resp = auth_client.create_order(
                address="深圳市南山区科技园科苑路 15 号",
                payment_method="wechat_pay",
            )
            assert order_resp.status_code == 201
            order = order_resp.json()
            assert order["order_id"].startswith("ORD-")
            assert order["status"] == "PAID"
            assert order["total_amount"] == expected_total

        with allure.step("4. 校验订单可查询、购物车已清空、库存精准扣减"):
            detail_resp = auth_client.get_order(order["order_id"])
            assert detail_resp.status_code == 200
            assert len(detail_resp.json()["items"]) == 2

            empty_cart = auth_client.get_cart().json()
            assert empty_cart["total_quantity"] == 0

            after_stock_1 = auth_client.get_product("SKU-1001").json()["stock"]
            after_stock_2 = auth_client.get_product("SKU-1002").json()["stock"]
            assert after_stock_1 == initial_stock_1 - 2
            assert after_stock_2 == initial_stock_2 - 1

    @allure.story("库存防超卖与业务边界拦截")
    @allure.severity(allure.severity_level.CRITICAL)
    @allure.title("双买家争抢限量库存商品 (库存=3)：首单扣减后次单触发防超卖拦截")
    def test_prevent_overselling_between_two_buyers(self, base_url: str) -> None:
        buyer_a = MallApiClient(base_url)
        buyer_a.login("buyer01", "Pass1234!")

        buyer_b = MallApiClient(base_url)
        buyer_b.login("vip_user", "Pass1234!")

        with allure.step("1. 两位买家同时将限量商品 SKU-1003 (总库存=3) 各加购 2 件"):
            assert buyer_a.add_to_cart("SKU-1003", quantity=2).status_code == 200
            assert buyer_b.add_to_cart("SKU-1003", quantity=2).status_code == 200

        with allure.step("2. 买家 A 率先提交订单，成功扣减 2 件库存，剩余库存变为 1"):
            order_a = buyer_a.create_order()
            assert order_a.status_code == 201

        with allure.step("3. 买家 B 随后提交订单（需 2 件 > 剩余 1 件），触发防超卖拦截"):
            order_b = buyer_b.create_order()
            assert order_b.status_code == 400
            assert "Insufficient stock" in order_b.json()["detail"]

        with allure.step("4. 校验最终库存恒为 1，绝不出现负库存超卖"):
            final_stock = buyer_a.get_product("SKU-1003").json()["stock"]
            assert final_stock == 1

    @allure.story("异常业务场景校验")
    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("空购物车直接提交订单应返回 400 拦截")
    def test_checkout_with_empty_cart_rejected(self, auth_client: MallApiClient) -> None:
        resp = auth_client.create_order()
        assert resp.status_code == 400
        assert resp.json()["detail"] == "Cart is empty"

    @allure.story("异常业务场景校验")
    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("加购不存在的 SKU 或非法负数数量应被正确拦截")
    def test_add_invalid_sku_or_quantity(self, auth_client: MallApiClient) -> None:
        not_found = auth_client.add_to_cart("SKU-NOT-EXIST", quantity=1)
        assert not_found.status_code == 404

        invalid_qty = auth_client.add_to_cart("SKU-1001", quantity=0)
        assert invalid_qty.status_code == 422
