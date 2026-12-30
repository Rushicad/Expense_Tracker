/* ExpenseIQ dashboard charts and period controls. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const payloadEl = document.getElementById("dashboardAnalyticsData");
    if (!payloadEl || !window.Chart) return;

    let data;
    try {
      data = JSON.parse(payloadEl.textContent || "{}");
    } catch (error) {
      console.error("ExpenseIQ: dashboard analytics payload is invalid.", error);
      return;
    }

    const money = (value) => {
      const amount = Number(value ?? 0);
      const symbol = window.EXPENSEIQ_CURRENCY_SYMBOL || "₹";
      return `${amount < 0 ? "-" : ""}${symbol}${Math.abs(amount).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    };

    const register = (chart) => {
      if (window.ExpenseIQ && typeof window.ExpenseIQ.registerChart === "function") {
        window.ExpenseIQ.registerChart(chart);
      }
      return chart;
    };

    const commonLegend = {
      labels: { usePointStyle: true, pointStyle: "circle", padding: 16, boxWidth: 8 },
    };

    // Main cashflow trend.
    const trendCanvas = document.getElementById("cashflowTrendChart");
    let trendChart = null;
    if (trendCanvas && data.trend) {
      try {
        trendChart = register(new Chart(trendCanvas.getContext("2d"), {
          type: "bar",
          data: {
            labels: data.trend.labels || [],
            datasets: [
              { label: "Income", data: data.trend.income || [], backgroundColor: "rgba(16,185,129,.82)", borderRadius: 7, maxBarThickness: 34 },
              { label: "Expenses", data: data.trend.expense || [], backgroundColor: "rgba(239,68,68,.82)", borderRadius: 7, maxBarThickness: 34 },
              { label: "Net Savings", type: "line", data: data.trend.savings || [], borderColor: "#818cf8", backgroundColor: "rgba(129,140,248,.12)", tension: .35, borderWidth: 2.5, pointRadius: 3, pointHoverRadius: 5 },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
              legend: { position: "top", ...commonLegend },
              tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${money(ctx.parsed.y)}` } },
            },
            scales: {
              x: { grid: { display: false } },
              y: { beginAtZero: true, ticks: { callback: (value) => money(value) } },
            },
          },
        }));
      } catch (error) {
        console.error("ExpenseIQ: cashflow chart could not be created.", error);
      }
    }

    // Category doughnut. Keep this independent so one chart cannot block the others.
    const categoryCanvas = document.getElementById("dashboardCategoryChart");
    const categories = Array.isArray(data.highest_categories) ? data.highest_categories.filter((item) => Number(item.current) > 0).slice(0, 7) : [];
    if (categoryCanvas && categories.length) {
      try {
        register(new Chart(categoryCanvas.getContext("2d"), {
          type: "doughnut",
          data: {
            labels: categories.map((item) => item.name || "Other"),
            datasets: [{
              data: categories.map((item) => Number(item.current) || 0),
              backgroundColor: categories.map((item, index) => item.color || ["#6366f1", "#10b981", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#64748b"][index % 7]),
              borderWidth: 3,
              borderColor: getComputedStyle(document.documentElement).getPropertyValue("--eq-surface").trim() || "#ffffff",
              hoverOffset: 7,
              spacing: 2,
            }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",
            plugins: {
              legend: { position: "bottom", labels: { ...commonLegend.labels, padding: 12 } },
              tooltip: { callbacks: { label: (ctx) => {
                const item = categories[ctx.dataIndex] || {};
                return `${item.name || "Other"}: ${money(item.current)} (${Number(item.share_pct || 0).toFixed(1)}%)`;
              } } },
            },
          },
        }));
      } catch (error) {
        console.error("ExpenseIQ: category chart could not be created.", error);
      }
    }

    // Cumulative spending against the planned budget pace.
    const burnCanvas = document.getElementById("dashboardBurnChart");
    if (burnCanvas && data.burn_rate) {
      try {
        const burn = data.burn_rate;
        const burnDatasets = [{
          label: "Cumulative Spend",
          data: burn.cumulative_spend || [],
          borderColor: "#f87171",
          backgroundColor: "rgba(248,113,113,.13)",
          fill: true,
          tension: .3,
          borderWidth: 2.5,
          pointRadius: 0,
          pointHoverRadius: 4,
        }];
        if (Number(burn.monthly_budget) > 0) {
          burnDatasets.push({
            label: "Target Budget Pace",
            data: burn.budget_pace || [],
            borderColor: "#818cf8",
            borderDash: [6, 5],
            fill: false,
            tension: .15,
            borderWidth: 2,
            pointRadius: 0,
          });
        }
        register(new Chart(burnCanvas.getContext("2d"), {
          type: "line",
          data: { labels: burn.labels || [], datasets: burnDatasets },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
              legend: { position: "top", ...commonLegend },
              tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${money(ctx.parsed.y)}` } },
            },
            scales: {
              x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } },
              y: { beginAtZero: true, ticks: { callback: (value) => money(value) } },
            },
          },
        }));
      } catch (error) {
        console.error("ExpenseIQ: burn-rate chart could not be created.", error);
      }
    }

    // Daily / weekly / monthly / yearly switcher.
    document.querySelectorAll("[data-dash-period]").forEach((button) => {
      button.addEventListener("click", async () => {
        if (!trendChart) return;
        const period = button.getAttribute("data-dash-period");
        const buttons = Array.from(document.querySelectorAll("[data-dash-period]"));
        buttons.forEach((item) => {
          const active = item === button;
          item.classList.toggle("active", active);
          item.setAttribute("aria-pressed", String(active));
        });
        button.disabled = true;
        try {
          const response = await fetch(`/api/analytics/?period=${encodeURIComponent(period)}`, {
            headers: { "X-Requested-With": "XMLHttpRequest" },
            credentials: "same-origin",
          });
          if (!response.ok) throw new Error(`Analytics request failed (${response.status})`);
          const fresh = await response.json();
          const series = fresh.period_series || {};
          trendChart.data.labels = series.labels || [];
          trendChart.data.datasets[0].data = series.income || [];
          trendChart.data.datasets[1].data = series.expense || [];
          trendChart.data.datasets[2].data = (series.income || []).map((income, index) =>
            Number((Number(income || 0) - Number((series.expense || [])[index] || 0)).toFixed(2))
          );
          trendChart.update();
        } catch (error) {
          console.error("ExpenseIQ: unable to update cashflow period.", error);
        } finally {
          button.disabled = false;
        }
      });
    });
  });
})();
