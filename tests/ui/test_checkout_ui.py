from __future__ import annotations

import re

import allure
import pytest
from playwright.sync_api import Page, expect

from tests.ui.pages.shop_page import ShopPage


@allure.epic("FlashMall 电商核心系统")
@allure.feature("Web UI 自动化 - Playwright E2E 核心交易链路")
@pytest.mark.ui
class TestCheckoutUi:
    @allure.story("端到端下单全流程 (POM)")
    @allure.severity(allure.severity_level.BLOCKER)
    @allure.title("UI E2E: 打开商城 -> 登录 -> 选品加购 -> 提交订单 -> 校验订单号与截图取证")
    @pytest.mark.smoke
    def test_ui_e2e_login_add_to_cart_and_checkout(
        self,
        page: Page,
        base_url: str,
    ) -> None:
        shop = ShopPage(page, base_url)
        shop.open()

        shop.login("buyer01", "Pass1234!")
        expect(shop.current_user).to_have_text("buyer01")

        # 依次加购机械键盘 (¥399) + 4K 显示器 (¥1899) = ¥2298.00
        shop.add_product_to_cart("SKU-1001", expected_total_qty=1)
        shop.add_product_to_cart("SKU-1002", expected_total_qty=2)
        expect(shop.cart_total).to_have_text("¥2298.00")

        shop.submit_order(address="杭州市滨江区网商路 699 号")

        expect(shop.order_id).to_have_text(re.compile(r"^ORD-\d{8}-[A-F0-9]{8}$"))
        expect(shop.order_amount).to_have_text("¥2298.00")
        expect(shop.cart_count).to_have_text("0")

        # 主动挂载下单成功高清截图至 Allure 报告（方便作品集直接截图展示）
        shop.attach_screenshot("E2E_Checkout_Success_Proof")

    @allure.story("前端登录异常交互提示")
    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("UI 异常流: 输入错误密码时页面展示红色错误告警框")
    def test_ui_login_wrong_password_shows_alert(
        self,
        page: Page,
        base_url: str,
    ) -> None:
        shop = ShopPage(page, base_url)
        shop.open()
        shop.login("buyer01", "InvalidPass999")

        expect(shop.login_error).to_be_visible()
        expect(shop.login_error).to_contain_text("Invalid username or password")
        shop.attach_screenshot("UI_Login_Error_Alert")

    @allure.story("会话退出状态重置")
    @allure.severity(allure.severity_level.NORMAL)
    @allure.title("UI 状态流: 登录后点击退出登录应回到登录卡片视图")
    def test_ui_logout_returns_to_login_form(
        self,
        page: Page,
        base_url: str,
    ) -> None:
        shop = ShopPage(page, base_url)
        shop.open()
        shop.login("buyer01", "Pass1234!")
        expect(shop.current_user).to_have_text("buyer01")

        shop.logout_btn.click()
        expect(shop.username_input).to_be_visible()
