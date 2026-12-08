from __future__ import annotations

import allure
from playwright.sync_api import Locator, Page, expect


class ShopPage:
    """FlashMall 商城页面对象 (Page Object Model)."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")

        # 登录区定位器
        self.username_input: Locator = page.get_by_test_id("username-input")
        self.password_input: Locator = page.get_by_test_id("password-input")
        self.login_submit: Locator = page.get_by_test_id("login-submit")
        self.login_error: Locator = page.get_by_test_id("login-error")

        # 顶部栏与购物车定位器
        self.current_user: Locator = page.get_by_test_id("current-user")
        self.logout_btn: Locator = page.get_by_test_id("logout-btn")
        self.cart_count: Locator = page.get_by_test_id("cart-count")
        self.cart_total: Locator = page.get_by_test_id("cart-total")
        self.address_input: Locator = page.get_by_test_id("address-input")
        self.checkout_btn: Locator = page.get_by_test_id("checkout-btn")

        # 下单结果定位器
        self.order_success_banner: Locator = page.get_by_test_id("order-success-banner")
        self.order_id: Locator = page.get_by_test_id("order-id")
        self.order_amount: Locator = page.get_by_test_id("order-amount")

    @allure.step("打开 FlashMall 商城首页")
    def open(self) -> None:
        self.page.goto(f"{self.base_url}/")
        expect(self.username_input).to_be_visible()

    @allure.step("执行用户登录: {username}")
    def login(self, username: str, password: str) -> None:
        self.username_input.fill(username)
        self.password_input.fill(password)
        self.login_submit.click()

    @allure.step("添加商品 {sku} 到购物车并等待数量更新为 {expected_total_qty}")
    def add_product_to_cart(self, sku: str, expected_total_qty: int) -> None:
        add_btn = self.page.get_by_test_id(f"add-to-cart-{sku}")
        expect(add_btn).to_be_visible()
        add_btn.click()
        expect(self.cart_count).to_have_text(str(expected_total_qty))

    @allure.step("填写收货地址并点击立即下单结算")
    def submit_order(self, address: str) -> None:
        self.address_input.fill(address)
        expect(self.checkout_btn).to_be_enabled()
        self.checkout_btn.click()
        expect(self.order_success_banner).to_be_visible()

    def attach_screenshot(self, name: str) -> None:
        png = self.page.screenshot(full_page=True)
        allure.attach(png, name=name, attachment_type=allure.attachment_type.PNG)
