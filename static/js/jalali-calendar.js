(function () {
  "use strict";

  const inputs = Array.from(document.querySelectorAll("input[data-jalali]"));
  if (!inputs.length) return;

  const months = [
    "حمل",
    "ثور",
    "جوزا",
    "سرطان",
    "اسد",
    "سنبله",
    "میزان",
    "عقرب",
    "قوس",
    "جدی",
    "دلو",
    "حوت",
  ];
  const weekdays = ["ش", "ی", "د", "س", "چ", "پ", "ج"];
  const breaks = [
    -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097,
    2192, 2262, 2324, 2394, 2456, 3178,
  ];
  const persianDigits = "۰۱۲۳۴۵۶۷۸۹";
  let activeInput = null;
  let viewYear = 0;
  let viewMonth = 0;

  function div(a, b) {
    return Math.trunc(a / b);
  }
  function mod(a, b) {
    return a - Math.trunc(a / b) * b;
  }
  function toLatin(value) {
    return String(value)
      .replace(/[۰-۹]/g, function (digit) {
        return persianDigits.indexOf(digit);
      })
      .replace(/[٠-٩]/g, function (digit) {
        return "٠١٢٣٤٥٦٧٨٩".indexOf(digit);
      });
  }
  function toPersian(value) {
    return String(value).replace(/[0-9]/g, function (digit) {
      return persianDigits[Number(digit)];
    });
  }
  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function jalCal(jy) {
    let gy = jy + 621;
    let leapJ = -14;
    let jp = breaks[0];
    let jump = 0;
    let jm;
    if (jy < jp || jy >= breaks[breaks.length - 1])
      throw new Error("Jalali year out of range");
    for (let i = 1; i < breaks.length; i += 1) {
      jm = breaks[i];
      jump = jm - jp;
      if (jy < jm) break;
      leapJ += div(jump, 33) * 8 + div(mod(jump, 33), 4);
      jp = jm;
    }
    let n = jy - jp;
    leapJ += div(n, 33) * 8 + div(mod(n, 33) + 3, 4);
    if (mod(jump, 33) === 4 && jump - n === 4) leapJ += 1;
    const leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150;
    const march = 20 + leapJ - leapG;
    if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33;
    let leap = mod(mod(n + 1, 33) - 1, 4);
    if (leap === -1) leap = 4;
    return { leap: leap, gy: gy, march: march };
  }

  function g2d(gy, gm, gd) {
    let day =
      div((gy + div(gm - 8, 6) + 100100) * 1461, 4) +
      div(153 * mod(gm + 9, 12) + 2, 5) +
      gd -
      34840408;
    day = day - div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) + 752;
    return day;
  }

  function j2d(jy, jm, jd) {
    const calendar = jalCal(jy);
    return (
      g2d(calendar.gy, 3, calendar.march) +
      (jm - 1) * 31 -
      div(jm, 7) * (jm - 7) +
      jd -
      1
    );
  }

  function monthLength(year, month) {
    if (month <= 6) return 31;
    if (month <= 11) return 30;
    return jalCal(year).leap === 0 ? 30 : 29;
  }

  function parseDate(value) {
    const match = toLatin(value || "").match(
      /(\d{4})[/-](\d{1,2})[/-](\d{1,2})/,
    );
    if (!match) return null;
    return {
      year: Number(match[1]),
      month: Number(match[2]),
      day: Number(match[3]),
    };
  }

  const picker = document.createElement("div");
  picker.className = "jalali-picker";
  picker.hidden = true;
  picker.setAttribute("role", "dialog");
  picker.setAttribute("aria-label", "انتخاب تاریخ هجری شمسی");
  picker.innerHTML = [
    '<div class="jalali-picker-head">',
    '<button type="button" data-jalali-next aria-label="ماه بعد">‹</button>',
    "<strong data-jalali-title></strong>",
    '<button type="button" data-jalali-prev aria-label="ماه قبل">›</button>',
    "</div>",
    '<div class="jalali-weekdays" aria-hidden="true">' +
      weekdays
        .map(function (day) {
          return "<span>" + day + "</span>";
        })
        .join("") +
      "</div>",
    '<div class="jalali-days" data-jalali-days></div>',
    '<div class="jalali-picker-foot"><button type="button" data-jalali-today-button>امروز</button><button type="button" data-jalali-close>بستن</button></div>',
  ].join("");
  document.body.appendChild(picker);

  const title = picker.querySelector("[data-jalali-title]");
  const days = picker.querySelector("[data-jalali-days]");

  function selectedDate() {
    return activeInput ? parseDate(activeInput.value) : null;
  }
  function todayDate() {
    return activeInput ? parseDate(activeInput.dataset.jalaliToday) : null;
  }

  function render() {
    title.textContent = months[viewMonth - 1] + " " + toPersian(viewYear);
    days.replaceChildren();
    const first = mod(j2d(viewYear, viewMonth, 1) + 2, 7);
    const selected = selectedDate();
    const today = todayDate();
    for (let index = 0; index < first; index += 1) {
      const spacer = document.createElement("span");
      spacer.className = "jalali-day-spacer";
      days.appendChild(spacer);
    }
    for (let day = 1; day <= monthLength(viewYear, viewMonth); day += 1) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = toPersian(day);
      button.dataset.day = day;
      if (
        selected &&
        selected.year === viewYear &&
        selected.month === viewMonth &&
        selected.day === day
      ) {
        button.classList.add("is-selected");
        button.setAttribute("aria-current", "date");
      }
      if (
        today &&
        today.year === viewYear &&
        today.month === viewMonth &&
        today.day === day
      ) {
        button.classList.add("is-today");
      }
      days.appendChild(button);
    }
  }

  function positionPicker() {
    if (!activeInput) return;
    const rect = activeInput.getBoundingClientRect();
    const width = Math.min(320, window.innerWidth - 20);
    picker.style.width = width + "px";
    const left = Math.max(
      10,
      Math.min(window.innerWidth - width - 10, rect.right - width),
    );
    const below = rect.bottom + 8;
    const top =
      below + 360 < window.innerHeight ? below : Math.max(10, rect.top - 350);
    picker.style.left = left + "px";
    picker.style.top = top + "px";
  }

  function openPicker(input) {
    activeInput = input;
    const chosen =
      parseDate(input.value) || parseDate(input.dataset.jalaliToday);
    viewYear = chosen.year;
    viewMonth = chosen.month;
    render();
    picker.hidden = false;
    input.parentElement.classList.add("jalali-picker-open");
    input.nextElementSibling &&
      input.nextElementSibling.setAttribute("aria-expanded", "true");
    positionPicker();
  }

  function closePicker(focusInput) {
    if (!activeInput) return;
    const input = activeInput;
    input.parentElement.classList.remove("jalali-picker-open");
    const button = input.nextElementSibling;
    if (button && button.matches("[data-jalali-toggle]"))
      button.setAttribute("aria-expanded", "false");
    picker.hidden = true;
    activeInput = null;
    if (focusInput) input.focus();
  }

  function choose(day) {
    const datePart = toPersian(
      viewYear + "/" + pad(viewMonth) + "/" + pad(day),
    );
    let value = datePart;
    if (activeInput.dataset.jalali === "datetime") {
      const time = toLatin(activeInput.value).match(
        /\s(\d{1,2}:\d{2}(?::\d{2})?)/,
      );
      value += " " + toPersian(time ? time[1] : "00:00");
    }
    activeInput.value = value;
    activeInput.dispatchEvent(new Event("change", { bubbles: true }));
    closePicker(true);
  }

  inputs.forEach(function (input) {
    const wrapper = document.createElement("div");
    wrapper.className = "jalali-input-wrap";
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "jalali-toggle";
    toggle.dataset.jalaliToggle = "";
    toggle.setAttribute("aria-label", "باز کردن تقویم هجری شمسی");
    toggle.setAttribute("aria-haspopup", "dialog");
    toggle.setAttribute("aria-expanded", "false");
    toggle.innerHTML = '<span aria-hidden="true">▦</span>';
    wrapper.appendChild(toggle);
    toggle.addEventListener("click", function () {
      openPicker(input);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" && event.altKey) {
        event.preventDefault();
        openPicker(input);
      }
    });
  });

  picker
    .querySelector("[data-jalali-prev]")
    .addEventListener("click", function () {
      viewMonth -= 1;
      if (viewMonth < 1) {
        viewMonth = 12;
        viewYear -= 1;
      }
      render();
    });
  picker
    .querySelector("[data-jalali-next]")
    .addEventListener("click", function () {
      viewMonth += 1;
      if (viewMonth > 12) {
        viewMonth = 1;
        viewYear += 1;
      }
      render();
    });
  picker
    .querySelector("[data-jalali-close]")
    .addEventListener("click", function () {
      closePicker(true);
    });
  picker
    .querySelector("[data-jalali-today-button]")
    .addEventListener("click", function () {
      const today = todayDate();
      viewYear = today.year;
      viewMonth = today.month;
      choose(today.day);
    });
  days.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-day]");
    if (button) choose(Number(button.dataset.day));
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && activeInput) closePicker(true);
  });
  document.addEventListener("pointerdown", function (event) {
    if (
      activeInput &&
      !picker.contains(event.target) &&
      event.target !== activeInput &&
      !event.target.closest("[data-jalali-toggle]")
    ) {
      closePicker(false);
    }
  });
  window.addEventListener("resize", positionPicker);
  window.addEventListener("scroll", positionPicker, true);
})();
