document.addEventListener("DOMContentLoaded", function () {
  const payloadEl = document.getElementById("analyticsPayload");
  if (!payloadEl || typeof Chart === "undefined") return;

  const data = JSON.parse(payloadEl.textContent);
  function formatCurrency(value) {
    const num = Number(value ?? 0);
    const symbol = window.EXPENSEIQ_CURRENCY_SYMBOL || "₹";

    const formatted = Math.abs(num).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });

    return `${num < 0 ? "-" : ""}${symbol}${formatted}`;
}

  // 1. Period Spending & Income Chart
  const periodCtx = document.getElementById("periodSeriesChart");
  if (periodCtx) {
    window.ExpenseIQ.registerChart(new Chart(periodCtx, {
      type: "bar",
      data: {
        labels: data.period_series.labels,
        datasets: [
          {
            label: "Income",
            data: data.period_series.income,
            backgroundColor: "rgba(16, 185, 129, 0.85)",
            borderRadius: 6,
          },
          {
            label: "Expenses",
            data: data.period_series.expense,
            backgroundColor: "rgba(239, 68, 68, 0.85)",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.parsed.y)}`,
            },
          },
        },
        scales: {
          y: { beginAtZero: true, ticks: { callback: (v) => formatCurrency(v) } },
        },
      },
    }));
  }

  // 2. Current vs Previous Month Category Comparison
  const momCtx = document.getElementById("momCategoryChart");
  if (momCtx && data.category_comparison.length > 0) {
    const topCats = data.category_comparison.slice(0, 8);
    window.ExpenseIQ.registerChart(new Chart(momCtx, {
      type: "bar",
      data: {
        labels: topCats.map((c) => c.name),
        datasets: [
          {
            label: data.previous_month,
            data: topCats.map((c) => c.previous),
            backgroundColor: "rgba(148, 163, 184, 0.75)",
            borderRadius: 5,
          },
          {
            label: data.target_month,
            data: topCats.map((c) => c.current),
            backgroundColor: "rgba(79, 70, 229, 0.88)",
            borderRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.parsed.y)}`,
            },
          },
        },
        scales: {
          y: { beginAtZero: true, ticks: { callback: (v) => formatCurrency(v) } },
        },
      },
    }));
  }

  // 3. Weekday Spending Habits
  const wkCtx = document.getElementById("weekdayPatternChart");
  if (wkCtx) {
    window.ExpenseIQ.registerChart(new Chart(wkCtx, {
      type: "bar",
      data: {
        labels: data.weekday_pattern.labels,
        datasets: [
          {
            label: "90-Day Total Spend",
            data: data.weekday_pattern.totals,
            backgroundColor: "#0ea5e9",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `Spent: ${formatCurrency(ctx.parsed.y)}`,
            },
          },
        },
        scales: {
          y: { beginAtZero: true, ticks: { callback: (v) => formatCurrency(v) } },
        },
      },
    }));
  }

  // 4. Payment Methods Breakdown
  const pmCtx = document.getElementById("paymentMethodChart");
  if (pmCtx && data.payment_methods.length > 0) {
    const palette = ["#4f46e5", "#10b981", "#0ea5e9", "#f59e0b", "#ec4899", "#8b5cf6", "#64748b"];
    window.ExpenseIQ.registerChart(new Chart(pmCtx, {
      type: "doughnut",
      data: {
        labels: data.payment_methods.map((p) => p.method),
        datasets: [
          {
            data: data.payment_methods.map((p) => p.total),
            backgroundColor: palette.slice(0, data.payment_methods.length),
            borderWidth: 2,
            borderColor: "#ffffff",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: { position: "bottom" },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatCurrency(ctx.parsed)}`,
            },
          },
        },
      },
    }));
  }
});



