(function () {
  "use strict";

  const shell = document.querySelector("[data-app-shell]");
  if (!shell) {
    return;
  }

  const storageKey = "school-mis-sidebar-collapsed";
  const desktopToggle = shell.querySelector("[data-sidebar-collapse]");
  const mobileOpen = shell.querySelector("[data-sidebar-open]");
  const closeButtons = shell.querySelectorAll("[data-sidebar-close]");
  const mobileBreakpoint = window.matchMedia("(max-width: 991.98px)");

  function setDesktopCollapsed(collapsed) {
    shell.classList.toggle("sidebar-collapsed", collapsed);
    if (desktopToggle) {
      desktopToggle.setAttribute("aria-expanded", String(!collapsed));
      desktopToggle.setAttribute(
        "aria-label",
        collapsed ? "باز کردن منوی کناری" : "جمع کردن منوی کناری",
      );
    }
  }

  function setMobileOpen(open) {
    document.body.classList.toggle("sidebar-open", open);
    if (mobileOpen) {
      mobileOpen.setAttribute("aria-expanded", String(open));
    }
  }

  try {
    setDesktopCollapsed(localStorage.getItem(storageKey) === "true");
  } catch (error) {
    setDesktopCollapsed(false);
  }

  if (desktopToggle) {
    desktopToggle.addEventListener("click", function () {
      const collapsed = !shell.classList.contains("sidebar-collapsed");
      setDesktopCollapsed(collapsed);
      try {
        localStorage.setItem(storageKey, String(collapsed));
      } catch (error) {
        // The layout still works when private browsing blocks local storage.
      }
    });
  }

  if (mobileOpen) {
    mobileOpen.addEventListener("click", function () {
      setMobileOpen(true);
    });
  }

  closeButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      setMobileOpen(false);
    });
  });

  document.addEventListener("keydown", function (event) {
    if (
      event.key === "Escape" &&
      document.body.classList.contains("sidebar-open")
    ) {
      setMobileOpen(false);
      if (mobileOpen) {
        mobileOpen.focus();
      }
    }
  });

  mobileBreakpoint.addEventListener("change", function () {
    setMobileOpen(false);
  });
})();
