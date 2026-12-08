/**
 * 零外网依赖的 k6 终端摘要美化器 + 独立可视化 HTML 压测报告生成器
 * 解决国内网络无法拉取 raw.githubusercontent.com 远程 bundle.js 的痛点
 */

function num(val, digits = 2) {
  return typeof val === "number" && Number.isFinite(val) ? val.toFixed(digits) : "-";
}

function padEndDisplay(str, targetWidth) {
  let displayLen = 0;
  for (const ch of str) {
    displayLen += ch.codePointAt(0) > 0xff ? 2 : 1;
  }
  const spaces = Math.max(1, targetWidth - displayLen);
  return str + " ".repeat(spaces);
}

function getVal(data, metricName, key, digits = 2) {
  const m = data.metrics && data.metrics[metricName];
  if (!m || !m.values) return "-";
  return num(m.values[key], digits);
}

function collectThresholds(data) {
  const rows = [];
  const metrics = data.metrics || {};
  for (const [metricName, metricObj] of Object.entries(metrics)) {
    if (!metricObj || !metricObj.thresholds) continue;
    for (const [expr, result] of Object.entries(metricObj.thresholds)) {
      const passed = typeof result === "boolean" ? result : Boolean(result && result.ok);
      rows.push({ metricName, expr, passed });
    }
  }
  return rows;
}

export function formatTerminalSummary(data) {
  const totalReqs = (data.metrics.http_reqs && data.metrics.http_reqs.values.count) || 0;
  const rps = getVal(data, "http_reqs", "rate", 2);
  const failRate = (
    ((data.metrics.http_req_failed && data.metrics.http_req_failed.values.rate) || 0) * 100
  ).toFixed(2);
  const checksPasses = (data.metrics.checks && data.metrics.checks.values.passes) || 0;
  const checksFails = (data.metrics.checks && data.metrics.checks.values.fails) || 0;
  const checksTotal = checksPasses + checksFails;
  const checksRate = checksTotal > 0 ? ((checksPasses / checksTotal) * 100).toFixed(2) : "100.00";
  const maxVus = (data.metrics.vus_max && data.metrics.vus_max.values.max) || "-";

  const thresholds = collectThresholds(data);
  const allPassed = thresholds.every((t) => t.passed);

  const trendMetrics = [
    ["全局请求耗时 (http_req_duration)", "http_req_duration"],
    ["01-登录鉴权 (login_duration)", "login_duration"],
    ["02-商品浏览 (products_duration)", "products_duration"],
    ["03-加入购物车 (add_cart_duration)", "add_cart_duration"],
    ["04-提交订单 (checkout_duration)", "checkout_duration"],
  ];

  const lines = [
    "",
    "================================================================================",
    "  FlashMall 电商核心链路 k6 性能压测报告 (Login -> Browse -> Cart -> Order)",
    "================================================================================",
    `  压测结论 : ${allPassed ? "PASS (全部符合 SLA 性能基线)" : "FAIL (触发 SLA 阈值告警)"}`,
    `  峰值并发 : ${maxVus} VUs          总请求数 : ${totalReqs}`,
    `  平均吞吐 : ${rps} req/s       错误率   : ${failRate}%`,
    `  断言通过 : ${checksRate}% (${checksPasses}/${checksTotal})`,
    "--------------------------------------------------------------------------------",
    "  接口链路耗时分布 (单位: ms)",
    "  指标名称                                   Avg      Med      P90      P95      P99",
    "--------------------------------------------------------------------------------",
  ];

  for (const [label, key] of trendMetrics) {
    const padded = padEndDisplay(label, 38);
    const avg = getVal(data, key, "avg").padStart(8, " ");
    const med = getVal(data, key, "med").padStart(8, " ");
    const p90 = getVal(data, key, "p(90)").padStart(8, " ");
    const p95 = getVal(data, key, "p(95)").padStart(8, " ");
    const p99 = getVal(data, key, "p(99)").padStart(8, " ");
    lines.push(`  ${padded}${avg} ${med} ${p90} ${p95} ${p99}`);
  }

  lines.push("--------------------------------------------------------------------------------");
  lines.push("  SLA 阈值校验明细 (Thresholds):");
  for (const t of thresholds) {
    const icon = t.passed ? "✓ PASS" : "✗ FAIL";
    lines.push(`    [${icon}]  ${t.metricName}  -->  ${t.expr}`);
  }
  lines.push("================================================================================");
  lines.push("  可视化报告已导出: reports/k6-report.html | reports/k6-summary.json");
  lines.push("================================================================================");
  lines.push("");

  return lines.join("\n");
}

export function generateHtmlReport(data) {
  const totalReqs = (data.metrics.http_reqs && data.metrics.http_reqs.values.count) || 0;
  const rps = getVal(data, "http_reqs", "rate", 2);
  const failRateNum =
    ((data.metrics.http_req_failed && data.metrics.http_req_failed.values.rate) || 0) * 100;
  const p95Global = getVal(data, "http_req_duration", "p(95)");
  const p99Global = getVal(data, "http_req_duration", "p(99)");
  const maxVus = (data.metrics.vus_max && data.metrics.vus_max.values.max) || 0;

  const thresholds = collectThresholds(data);
  const allPassed = thresholds.every((t) => t.passed);

  const apiRows = [
    { name: "全局 HTTP 汇总 (http_req_duration)", key: "http_req_duration" },
    { name: "POST /api/auth/login (用户登录鉴权)", key: "login_duration" },
    { name: "GET /api/products (商品列表查询)", key: "products_duration" },
    { name: "POST /api/cart/items (商品加入购物车)", key: "add_cart_duration" },
    { name: "POST /api/orders (创建订单与扣减库存)", key: "checkout_duration" },
  ]
    .map(
      (item) => `
      <tr>
        <td><strong>${item.name}</strong></td>
        <td>${getVal(data, item.key, "avg")} ms</td>
        <td>${getVal(data, item.key, "med")} ms</td>
        <td>${getVal(data, item.key, "p(90)")} ms</td>
        <td class="highlight">${getVal(data, item.key, "p(95)")} ms</td>
        <td class="highlight">${getVal(data, item.key, "p(99)")} ms</td>
        <td>${getVal(data, item.key, "max")} ms</td>
      </tr>`
    )
    .join("");

  const thresholdHtml = thresholds
    .map(
      (t) => `
      <div class="thresh-item ${t.passed ? "pass" : "fail"}">
        <span><strong>${t.metricName}</strong> (${t.expr})</span>
        <span class="pill ${t.passed ? "pill-pass" : "pill-fail"}">${t.passed ? "PASS" : "FAIL"}</span>
      </div>`
    )
    .join("");

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>FlashMall k6 性能压测可视化报告</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 32px; }
    .container { max-width: 1080px; margin: 0 auto; }
    .header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1e293b; padding-bottom: 20px; margin-bottom: 28px; }
    .header h1 { font-size: 24px; margin: 0 0 6px 0; }
    .sub { color: #94a3b8; font-size: 13px; }
    .status-badge { padding: 8px 18px; border-radius: 999px; font-weight: 700; font-size: 14px; }
    .status-pass { background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid #059669; }
    .status-fail { background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid #dc2626; }
    .kpi-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 16px; margin-bottom: 28px; }
    .kpi-card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 18px; }
    .kpi-label { color: #94a3b8; font-size: 12px; margin-bottom: 8px; }
    .kpi-val { font-size: 24px; font-weight: 800; color: #38bdf8; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 22px; margin-bottom: 24px; }
    .card h2 { font-size: 17px; margin: 0 0 16px 0; color: #e2e8f0; }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { text-align: left; padding: 12px 10px; border-bottom: 1px solid #334155; }
    th { color: #94a3b8; font-weight: 600; font-size: 12px; text-transform: uppercase; }
    td.highlight { color: #fbbf24; font-weight: 700; }
    .thresh-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .thresh-item { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; border-radius: 8px; background: #0f172a; border: 1px solid #334155; font-size: 13px; }
    .pill { padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 11px; }
    .pill-pass { background: #065f46; color: #6ee7b7; }
    .pill-fail { background: #7f1d1d; color: #fca5a5; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1>⚡ FlashMall 电商交易核心链路 · k6 性能压测报告</h1>
        <div class="sub">测试链路：登录鉴权 → 商品浏览 → 加入购物车 → 创建订单扣库存 | 阶梯并发模型 (Ramping VUs)</div>
      </div>
      <div class="status-badge ${allPassed ? "status-pass" : "status-fail"}">
        ${allPassed ? "✓ SLA 基线全部达标 (PASSED)" : "✗ 存在 SLA 指标超限 (FAILED)"}
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">峰值并发 (Max VUs)</div><div class="kpi-val">${maxVus}</div></div>
      <div class="kpi-card"><div class="kpi-label">总请求数 (Requests)</div><div class="kpi-val">${totalReqs}</div></div>
      <div class="kpi-card"><div class="kpi-label">平均吞吐率 (RPS)</div><div class="kpi-val">${rps}/s</div></div>
      <div class="kpi-card"><div class="kpi-label">全局 P95 / P99 延迟</div><div class="kpi-val">${p95Global} / ${p99Global}ms</div></div>
      <div class="kpi-card"><div class="kpi-label">请求失败率 (Errors)</div><div class="kpi-val" style="color:${failRateNum < 1 ? "#34d399" : "#f87171"}">${failRateNum.toFixed(2)}%</div></div>
    </div>

    <div class="card">
      <h2>分接口响应时间统计表 (Response Time Percentiles)</h2>
      <table>
        <thead>
          <tr><th>业务接口 / 链路步骤</th><th>Avg (平均)</th><th>Med (P50)</th><th>P90</th><th>P95 (核心)</th><th>P99 (尖刺)</th><th>Max</th></tr>
        </thead>
        <tbody>${apiRows}</tbody>
      </table>
    </div>

    <div class="card">
      <h2>SLA 质量门禁断言结果 (Thresholds Gate)</h2>
      <div class="thresh-grid">${thresholdHtml}</div>
    </div>
  </div>
</body>
</html>`;
}
