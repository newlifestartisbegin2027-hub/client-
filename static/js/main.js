document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }

  function showToast(message, isError = false) {
    const existing = document.querySelector(".toast-banner");
    if (existing) existing.remove();

    const toast = document.createElement("div");
    toast.className = `toast-banner${isError ? " toast-error" : ""}`;
    toast.setAttribute("role", "status");
    toast.textContent = message;
    document.body.appendChild(toast);

    setTimeout(() => {
      toast.remove();
    }, 3200);
  }

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  // Inline lead status updates on Admin Dashboard
  const statusSelects = document.querySelectorAll(".inline-status-select");
  statusSelects.forEach((select) => {
    select.dataset.prevValue = select.value;
    select.addEventListener("change", async (e) => {
      const el = e.target;
      const submissionId = el.dataset.submissionId;
      const newStatus = el.value;

      el.disabled = true;
      try {
        const res = await fetch(`/admin/submission/${submissionId}/status`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ status: newStatus }),
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          el.dataset.prevValue = newStatus;
          el.className = `inline-status-select status-${newStatus
            .toLowerCase()
            .replace(/\s+/g, "-")}`;
          showToast(`Status updated to "${newStatus}"`);
        } else {
          el.value = el.dataset.prevValue;
          showToast(data.error || "Could not update status.", true);
        }
      } catch (err) {
        el.value = el.dataset.prevValue;
        showToast("Network error while updating status.", true);
      } finally {
        el.disabled = false;
      }
    });
  });
});
