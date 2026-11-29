(function () {
  "use strict";

  const student = document.getElementById("id_student");
  const total = document.getElementById("id_total_fee");
  const note = document.getElementById("id_note");
  const hint = document.querySelector("[data-student-fee-hint]");
  const value = document.querySelector("[data-student-base-fee]");

  if (!student || !total) {
    return;
  }

  function baseFee() {
    const option = student.options[student.selectedIndex];
    return option && option.dataset.baseFee ? Number(option.dataset.baseFee) : null;
  }

  function update(resetTotal) {
    const base = baseFee();
    if (hint) {
      hint.hidden = base === null;
    }
    if (value && base !== null) {
      value.textContent = base.toLocaleString("fa-AF");
    }
    if (resetTotal && base !== null) {
      total.value = String(base);
    }
    if (note) {
      const needsNote = base !== null && Number(total.value || 0) > base;
      note.required = needsNote;
      note.setAttribute("aria-required", String(needsNote));
    }
  }

  student.addEventListener("change", function () {
    update(true);
  });
  total.addEventListener("input", function () {
    update(false);
  });
  update(false);
})();
