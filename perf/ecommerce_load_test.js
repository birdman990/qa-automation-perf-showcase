import http from "k6/http";
import { check, group, sleep } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";
import { formatTerminalSummary, generateHtmlReport } from "./lib/summary_reporter.js";

const BASE_URL = (__ENV.BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const PROFILE = (__ENV.PROFILE || "standard").toLowerCase();

// 自定义核心业务链路性能指标 (第二个参数 true 表示时间单位 ms)
const loginDuration = new Trend("login_duration", true);
const productsDuration = new Trend("products_duration", true);
const addCartDuration = new Trend("add_cart_duration", true);
const checkoutDuration = new Trend("checkout_duration", true);
const orderSuccessRate = new Rate("order_success_rate");
const ordersCreatedTotal = new Counter("orders_created_total");

// 支持本地标准阶梯压测 (45s, 峰值 50 VUs) 与 CI 快速基准回归 (24s, 峰值 40 VUs)
const stages =
  PROFILE === "ci"
    ? [
        { duration: "4s", target: 10 },  // 预热爬坡
        { duration: "10s", target: 25 }, // 常规负载
        { duration: "6s", target: 40 },  // 峰值冲刺
        { duration: "4s", target: 0 },   // 流量回落
      ]
    : [
        { duration: "5s", target: 10 },  // 阶段1: 预热启动
        { duration: "15s", target: 30 }, // 阶段2: 日常大促稳态并发
        { duration: "15s", target: 50 }, // 阶段3: 秒杀峰值高压冲刺
        { duration: "10s", target: 0 },  // 阶段4: 冷却回收观测
      ];

export const options = {
  scenarios: {
    ecommerce_core_flow: {
      executor: "ramping-vus",
      startVUs: 0,
      stages,
      gracefulRampDown: "5s",
    },
  },
  // 显式开启 p(90), p(95), p(99) 统计分位值
  summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  thresholds: {
    http_req_failed: ["rate<0.01"],                   // 全局 HTTP 错误率 < 1%
    http_req_duration: ["p(95)<500", "p(99)<1000"],   // 全局 P95 < 500ms, P99 < 1000ms
    login_duration: ["p(95)<300"],                    // 登录接口 P95 < 300ms
    add_cart_duration: ["p(95)<400"],                 // 加购接口 P95 < 400ms
    checkout_duration: ["p(95)<500"],                 // 下单接口 P95 < 500ms
    order_success_rate: ["rate>0.99"],                // 下单业务成功率 > 99%
  },
};

export function setup() {
  // 压测开始前重置库存，确保 100,000 件爆款库存充足且无历史脏数据
  const resetRes = http.post(`${BASE_URL}/api/admin/reset`, null, {
    tags: { name: "AdminReset" },
  });
  check(resetRes, {
    "setup: 初始库存状态重置成功": (r) => r.status === 200,
  });
  return { baseUrl: BASE_URL };
}

export default function (data) {
  // 每个虚拟用户绑定独立买家账号 (vu_1 ~ vu_500)，避免并发清空同一购物车
  const vuAccountIndex = ((__VU - 1) % 500) + 1;
  const username = `vu_${vuAccountIndex}`;
  const jsonHeaders = { "Content-Type": "application/json" };

  let token = "";

  group("01_用户登录鉴权", () => {
    const res = http.post(
      `${data.baseUrl}/api/auth/login`,
      JSON.stringify({ username, password: "Pass1234!" }),
      { headers: jsonHeaders, tags: { name: "POST /api/auth/login" } }
    );
    loginDuration.add(res.timings.duration);

    const ok = check(res, {
      "login status is 200": (r) => r.status === 200,
      "login has access_token": (r) => Boolean(r.json("access_token")),
    });
    if (ok) {
      token = res.json("access_token");
    }
  });

  if (!token) {
    orderSuccessRate.add(false);
    sleep(0.3);
    return;
  }

  const authHeaders = {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };

  group("02_浏览商品列表", () => {
    const res = http.get(`${data.baseUrl}/api/products`, {
      headers: authHeaders,
      tags: { name: "GET /api/products" },
    });
    productsDuration.add(res.timings.duration);
    check(res, {
      "products status is 200": (r) => r.status === 200,
    });
  });

  group("03_商品加入购物车", () => {
    const res = http.post(
      `${data.baseUrl}/api/cart/items`,
      JSON.stringify({ sku: "SKU-1001", quantity: 1 }),
      { headers: authHeaders, tags: { name: "POST /api/cart/items" } }
    );
    addCartDuration.add(res.timings.duration);
    check(res, {
      "add_cart status is 200": (r) => r.status === 200,
    });
  });

  group("04_提交订单扣减库存", () => {
    const res = http.post(
      `${data.baseUrl}/api/orders`,
      JSON.stringify({
        address: "上海市浦东新区张江高科压测中心 88 号",
        payment_method: "alipay",
      }),
      { headers: authHeaders, tags: { name: "POST /api/orders" } }
    );
    checkoutDuration.add(res.timings.duration);

    const orderOk = check(res, {
      "order status is 201": (r) => r.status === 201,
      "order_id generated": (r) => String(r.json("order_id") || "").startsWith("ORD-"),
    });
    orderSuccessRate.add(orderOk);
    if (orderOk) {
      ordersCreatedTotal.add(1);
    }
  });

  sleep(0.3);
}

export function handleSummary(data) {
  return {
    stdout: formatTerminalSummary(data),
    "reports/k6-summary.json": JSON.stringify(data, null, 2),
    "reports/k6-report.html": generateHtmlReport(data),
  };
}
