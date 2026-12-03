(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", () => {
    const student = document.getElementById("id_student");
    const month = document.getElementById("id_month");
    const year = document.getElementById("id_year");
    const amount = document.getElementById("id_amount");
    const box = document.querySelector("[data-student-fee-hint]");
    if (!student || !box) return;
    const fields = {
      original: box.querySelector("[data-student-base-fee]"),
      current: box.querySelector("[data-current-payment]"),
      paid: box.querySelector("[data-previous-paid]"),
      remaining: box.querySelector("[data-remaining]"),
      status: box.querySelector("[data-status]"),
    };
    let request = 0;
    const calculate = async () => {
      const current = ++request;
      const base = Number(
        student.options[student.selectedIndex]?.dataset.baseFee || 0,
      );
      box.hidden = !student.value;
      if (!student.value) return;
      fields.original.textContent = base.toLocaleString("fa-AF");
      fields.current.textContent = Number(amount?.value || 0).toLocaleString(
        "fa-AF",
      );
      if (!month?.value || !year?.value) {
        fields.paid.textContent = "—";
        fields.remaining.textContent = "—";
        fields.status.textContent = "—";
        return;
      }
      const url = new URL(box.dataset.balanceUrl, window.location.origin);
      url.search = new URLSearchParams({
        student: student.value,
        month: month.value,
        year: year.value,
      });
      try {
        const response = await fetch(url, {
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        const data = await response.json();
        if (current !== request) return;
        if (!response.ok) {
          fields.paid.textContent = "—";
          fields.remaining.textContent = "—";
          fields.status.textContent =
            typeof data.error === "string"
              ? data.error
              : "مانده نیاز به بررسی دارد";
          return;
        }
        const paid = Number(data.total_paid || 0);
        const remaining = Number(data.remaining || 0);
        const currentAmount = Number(amount?.value || 0);
        fields.original.textContent = Number(
          data.original_fee || base,
        ).toLocaleString("fa-AF");
        fields.paid.textContent = paid.toLocaleString("fa-AF");
        fields.remaining.textContent = Math.max(
          remaining - currentAmount,
          0,
        ).toLocaleString("fa-AF");
        fields.status.textContent =
          currentAmount >= remaining && currentAmount > 0
            ? "تکمیل"
            : paid + currentAmount > 0
              ? "قسمی"
              : "پرداخت‌نشده";
      } catch (_) {
        if (current === request) {
          fields.paid.textContent = "—";
          fields.remaining.textContent = "—";
          fields.status.textContent = "مانده در دسترس نیست";
        }
      }
    };
    [student, month, year, amount]
      .filter(Boolean)
      .forEach((field) => field.addEventListener("change", calculate));
    amount?.addEventListener("input", calculate);
    calculate();
  });
})();
