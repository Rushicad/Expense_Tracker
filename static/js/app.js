window.ExpenseIQ = window.ExpenseIQ || {};

window.ExpenseIQ.formatMoney = function (value) {
  const sym = window.EXPENSEIQ_CURRENCY_SYMBOL || "$";
  const num = Number(value || 0);
  const absFormatted = Math.abs(num).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return num < 0 ? `-${sym}${absFormatted}` : `${sym}${absFormatted}`;
};

document.addEventListener("DOMContentLoaded", function () {
  // Mobile sidebar toggle
  const sidebar = document.getElementById("eqSidebar");
  const backdrop = document.getElementById("eqSidebarBackdrop");
  const toggleBtn = document.getElementById("eqSidebarToggle");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("show");
    if (backdrop) backdrop.classList.remove("show");
  }

  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", function () {
      sidebar.classList.toggle("show");
      if (backdrop) backdrop.classList.toggle("show");
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", closeSidebar);
  }

  // Dynamic category switcher inside Add/Edit Transaction modals
  document.querySelectorAll("[data-tx-modal]").forEach(function (modalEl) {
    const typeSelect = modalEl.querySelector("[data-tx-type]");
    const catSelect = modalEl.querySelector("[data-tx-category]");
    if (!typeSelect || !catSelect) return;

    function syncCategories(preferredId) {
      const activeType = typeSelect.value;
      let firstVisible = null;
      Array.from(catSelect.options).forEach(function (opt) {
        const optType = opt.getAttribute("data-type");
        if (!optType || optType === activeType) {
          opt.hidden = false;
          opt.disabled = false;
          if (!firstVisible) firstVisible = opt.value;
        } else {
          opt.hidden = true;
          opt.disabled = true;
        }
      });
      if (preferredId) {
        catSelect.value = preferredId;
      } else if (catSelect.selectedOptions[0] && catSelect.selectedOptions[0].disabled && firstVisible) {
        catSelect.value = firstVisible;
      }
    }

    typeSelect.addEventListener("change", function () {
      syncCategories(null);
    });
    modalEl._syncCategories = syncCategories;
    syncCategories(null);
  });

  // Quick Add Income/Expense shortcut triggers
  document.querySelectorAll("[data-quick-tx-type]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const targetType = btn.getAttribute("data-quick-tx-type");
      const modal = document.getElementById("addTransactionModal");
      if (!modal) return;
      const typeSelect = modal.querySelector("[data-tx-type]");
      if (typeSelect) {
        typeSelect.value = targetType;
        if (modal._syncCategories) modal._syncCategories(null);
      }
    });
  });

  // Edit Transaction Modal population via AJAX
  document.querySelectorAll("[data-edit-tx-url]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const url = btn.getAttribute("data-edit-tx-url");
      const modalEl = document.getElementById("editTransactionModal");
      if (!url || !modalEl) return;

      try {
        const resp = await fetch(url, { headers: { Accept: "application/json" } });
        if (!resp.ok) throw new Error("Unable to load transaction.");
        const data = await resp.json();

        modalEl.querySelector("#editTxId").value = data.id;
        const typeEl = modalEl.querySelector("#editTxType");
        typeEl.value = data.type;
        if (modalEl._syncCategories) modalEl._syncCategories(data.category_id);
        modalEl.querySelector("#editTxTitle").value = data.title;
        modalEl.querySelector("#editTxAmount").value = data.amount;
        modalEl.querySelector("#editTxPayment").value = data.payment_method;
        modalEl.querySelector("#editTxDate").value = data.date;
        modalEl.querySelector("#editTxDescription").value = data.description || "";
        modalEl.querySelector("#editTxTags").value = data.tags || "";
        modalEl.querySelector("#editTxFreq").value = data.recurring_frequency || "none";

        const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
        bsModal.show();
      } catch (err) {
        alert("Could not load transaction details. Please refresh and try again.");
      }
    });
  });

  // Select-all checkboxes on transactions table
  const selectAll = document.getElementById("selectAllTx");
  if (selectAll) {
    selectAll.addEventListener("change", function () {
      document.querySelectorAll(".tx-row-checkbox").forEach(function (cb) {
        cb.checked = selectAll.checked;
      });
    });
  }
});
