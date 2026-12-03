document.addEventListener("DOMContentLoaded", () => {
  const teacher = document.getElementById("id_teacher");
  const employee = document.getElementById("id_employee");
  const month = document.getElementById("id_month");
  const year = document.getElementById("id_year");
  const amount = document.getElementById("id_amount");
  const summary = document.querySelector("[data-salary-summary]");
  if (!summary) return;
  let sequence = 0;
  const update = async () => {
    const id = ++sequence;
    const kind = teacher?.value ? "teacher" : employee?.value ? "employee" : "";
    const select = kind === "teacher" ? teacher : employee;
    summary.hidden = !kind;
    if (!kind) return;
    const match =
      select.options[select.selectedIndex]?.text.match(/—\s*([\d,.]+)/);
    summary.querySelector("[data-original]").textContent = match?.[1] || "۰";
    summary.querySelector("[data-current]").textContent = Number(
      amount?.value || 0,
    ).toLocaleString("fa-AF");
    if (!month?.value || !year?.value) {
      summary.querySelector("[data-paid]").textContent = "—";
      summary.querySelector("[data-remaining]").textContent = "—";
      summary.querySelector("[data-status]").textContent = "—";
      return;
    }
    const url = new URL(summary.dataset.balanceUrl, location.origin);
    url.search = new URLSearchParams({
      kind,
      payee: select.value,
      month: month.value,
      year: year.value,
    });
    try {
      const response = await fetch(url);
      const data = await response.json();
      if (id !== sequence) return;
      if (!response.ok) {
        summary.querySelector("[data-original]").textContent = "نامشخص";
        summary.querySelector("[data-paid]").textContent = "—";
        summary.querySelector("[data-remaining]").textContent = "—";
        summary.querySelector("[data-status]").textContent =
          typeof data.error === "string"
            ? data.error
            : "مانده نیاز به بررسی دارد";
        return;
      }
      const current = Number(amount?.value || 0);
      summary.querySelector("[data-original]").textContent = Number(
        data.original,
      ).toLocaleString("fa-AF");
      summary.querySelector("[data-paid]").textContent = Number(
        data.paid,
      ).toLocaleString("fa-AF");
      summary.querySelector("[data-remaining]").textContent = Math.max(
        Number(data.remaining) - current,
        0,
      ).toLocaleString("fa-AF");
      summary.querySelector("[data-status]").textContent =
        current >= Number(data.remaining) && current > 0
          ? "تکمیل"
          : Number(data.paid) + current > 0
            ? "قسمی"
            : "پرداخت‌نشده";
    } catch (_) {
      if (id === sequence) {
        summary.querySelector("[data-original]").textContent = "نامشخص";
        summary.querySelector("[data-paid]").textContent = "—";
        summary.querySelector("[data-remaining]").textContent = "—";
        summary.querySelector("[data-status]").textContent =
          "مانده در دسترس نیست";
      }
    }
  };
  [teacher, employee, month, year, amount].filter(Boolean).forEach((field) => {
    field.addEventListener("change", update);
    field.addEventListener("input", update);
  });
  update();
});
