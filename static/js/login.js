(function () {
  "use strict";

  const scene = document.querySelector("[data-login-scene]");
  const lamp = document.querySelector("[data-lamp-switch]");
  if (!scene || !lamp) {
    return;
  }

  const username = scene.querySelector("input[name='username']");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function illuminate(options) {
    const shouldFocus = !options || options.focus !== false;
    scene.classList.add("is-lit");
    lamp.setAttribute("aria-pressed", "true");
    lamp.setAttribute("aria-label", "چراغ روشن است");

    if (shouldFocus && username) {
      window.setTimeout(
        function () {
          username.focus();
        },
        reducedMotion.matches ? 20 : 720,
      );
    }
  }

  lamp.addEventListener("click", function () {
    illuminate({ focus: true });
  });

  if (scene.classList.contains("is-lit")) {
    illuminate({ focus: false });
  }
})();
