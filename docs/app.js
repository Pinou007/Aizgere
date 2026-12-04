(function () {
  const THEME_KEY = "aizgere_theme_mode";
  const LANG_KEY = "aizgere_lang";
  let I18N = {};

  function resolveTheme(mode) {
    if (mode === "light" || mode === "dark") return mode;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(mode) {
    const resolved = resolveTheme(mode);
    document.documentElement.setAttribute("data-theme", resolved);
    localStorage.setItem(THEME_KEY, mode);
    const sel = document.getElementById("theme-select");
    if (sel && sel.value !== mode) sel.value = mode;
  }

  function detectLang(supported) {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && supported.includes(saved)) return saved;
    const nav = (navigator.language || "en").split("-")[0].toLowerCase();
    return supported.includes(nav) ? nav : "en";
  }

  function applyLang(code) {
    const dict = I18N[code] || I18N["en"] || {};
    localStorage.setItem(LANG_KEY, code);
    document.documentElement.lang = code;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
  }

  const savedMode = localStorage.getItem(THEME_KEY) || "system";
  applyTheme(savedMode);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if ((localStorage.getItem(THEME_KEY) || "system") === "system") applyTheme("system");
  });

  const themeSel = document.getElementById("theme-select");
  if (themeSel) {
    themeSel.value = savedMode;
    themeSel.addEventListener("change", (e) => applyTheme(e.target.value));
  }

  fetch("i18n.json")
    .then((r) => r.json())
    .then((data) => {
      I18N = data;
      const sel = document.getElementById("lang-select");
      const codes = Object.keys(I18N);
      if (sel) {
        codes.forEach((c) => {
          const opt = document.createElement("option");
          opt.value = c;
          opt.textContent = I18N[c]._native || c.toUpperCase();
          sel.appendChild(opt);
        });
        const active = detectLang(codes);
        sel.value = active;
        applyLang(active);
        sel.addEventListener("change", (e) => applyLang(e.target.value));
      }
    })
    .catch(() => {});
})();
