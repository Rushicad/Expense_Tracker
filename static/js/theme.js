/* ============================================================================
   ExpenseIQ Theme Manager + Chart.js Live Palette Synchronization
   ============================================================================ */
(function () {
  window.ExpenseIQ = window.ExpenseIQ || {};
  const STORAGE_KEY = "expenseiq_theme";
  const registeredCharts = [];

  function normalizeTheme(t) {
    return String(t || "").toLowerCase() === "dark" ? "dark" : "light";
  }

  function getCookie(name) {
    const parts = ("; " + document.cookie).split("; " + name + "=");
    if (parts.length === 2) return decodeURIComponent(parts.pop().split(";").shift());
    return "";
  }

  function getCurrentTheme() {
    return normalizeTheme(document.documentElement.getAttribute("data-theme") || localStorage.getItem(STORAGE_KEY));
  }

  function getChartColors(theme) {
    if (theme === "dark") {
      return {
        textColor: "#cbd5e1",
        gridColor: "rgba(148, 163, 184, 0.14)",
        borderColor: "#111827",
      };
    }
    return {
      textColor: "#475569",
      gridColor: "rgba(148, 163, 184, 0.22)",
      borderColor: "#ffffff",
    };
  }

  function applyChartTheme(chart, theme, updateChart) {
    if (!chart || !chart.options) return;
    const palette = getChartColors(theme);

    if (chart.options.plugins && chart.options.plugins.legend && chart.options.plugins.legend.labels) {
      chart.options.plugins.legend.labels.color = palette.textColor;
    }
    if (chart.options.scales) {
      Object.keys(chart.options.scales).forEach(function (axisKey) {
        const axis = chart.options.scales[axisKey];
        if (!axis) return;
        axis.ticks = axis.ticks || {};
        axis.ticks.color = palette.textColor;
        axis.grid = axis.grid || {};
        axis.grid.color = palette.gridColor;
      });
    }
    if (chart.config && (chart.config.type === "doughnut" || chart.config.type === "pie")) {
      (chart.data.datasets || []).forEach(function (ds) {
        ds.borderColor = palette.borderColor;
      });
    }
    if (updateChart) chart.update("none");
  }

  function updateToggleButtons(theme) {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      const sunChip = btn.querySelector(".eq-theme-chip-sun");
      const moonChip = btn.querySelector(".eq-theme-chip-moon");
      const label = btn.querySelector("[data-theme-label]");
      if (theme === "dark") {
        if (sunChip) sunChip.classList.remove("active");
        if (moonChip) moonChip.classList.add("active");
        if (label) label.textContent = "Dark";
        btn.setAttribute("title", "Dark Mode active — click for Light Mode");
        btn.setAttribute("aria-label", "Switch to Light Mode");
      } else {
        if (sunChip) sunChip.classList.add("active");
        if (moonChip) moonChip.classList.remove("active");
        if (label) label.textContent = "Light";
        btn.setAttribute("title", "Light Mode active — click for Dark Mode");
        btn.setAttribute("aria-label", "Switch to Dark Mode");
      }
    });
  }

  function applyTheme(theme, persistServer) {
    const clean = normalizeTheme(theme);
    document.documentElement.setAttribute("data-theme", clean);
    document.documentElement.setAttribute("data-bs-theme", clean);
    try {
      localStorage.setItem(STORAGE_KEY, clean);
    } catch (e) {}

    updateToggleButtons(clean);
    registeredCharts.forEach(function (chart) {
      applyChartTheme(chart, clean, true);
    });

    if (persistServer) {
      const endpoint = window.EXPENSEIQ_THEME_URL || "/accounts/theme/";
      fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
          "X-Requested-With": "XMLHttpRequest",
        },
        body: JSON.stringify({ theme: clean }),
      }).catch(function () {});
    }
  }

  window.ExpenseIQ.registerChart = function (chart) {
    if (!chart) return chart;
    registeredCharts.push(chart);
    applyChartTheme(chart, getCurrentTheme(), false);
    return chart;
  };

  window.ExpenseIQ.applyTheme = applyTheme;
  window.ExpenseIQ.getTheme = getCurrentTheme;

  document.addEventListener("DOMContentLoaded", function () {
    const initial = getCurrentTheme();
    updateToggleButtons(initial);
    registeredCharts.forEach(function (c) {
      applyChartTheme(c, initial, false);
    });

    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const nextTheme = getCurrentTheme() === "dark" ? "light" : "dark";
        applyTheme(nextTheme, true);
      });
    });
  });
})();

