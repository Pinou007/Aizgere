(function () {
  const THEME_KEY = "aizgere_theme";
  const LANG_KEY = "aizgere_lang";
  let I18N = {};

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
    const btn = document.getElementById("theme-toggle");
    if (btn) btn.textContent = theme === "dark" ? "☀ Light" : "🌙 Dark";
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

  const savedTheme = localStorage.getItem(THEME_KEY) ||
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  applyTheme(savedTheme);

  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme");
      applyTheme(cur === "dark" ? "light" : "dark");
    });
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
