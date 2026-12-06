(function () {
  const THEME_KEY = "aizgere_theme_mode";
  const LANG_KEY = "aizgere_lang";
  const MODES = ["system", "dark", "light"];
  const MODE_LABELS = { system: "System", dark: "Dark", light: "Light" };
  let I18N = window.AIZGERE_I18N || {};

  function resolveTheme(mode) {
    if (mode === "light" || mode === "dark") return mode;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function swapThemeImages(resolved) {
    document.querySelectorAll("img[data-dark-src][data-light-src]").forEach((img) => {
      img.src = resolved === "light" ? img.getAttribute("data-light-src") : img.getAttribute("data-dark-src");
    });
  }

  function applyTheme(mode) {
    const m = MODES.includes(mode) ? mode : "system";
    const resolved = resolveTheme(m);
    document.documentElement.setAttribute("data-theme", resolved);
    localStorage.setItem(THEME_KEY, m);
    swapThemeImages(resolved);
    const lbl = document.getElementById("theme-label");
    if (lbl) lbl.textContent = MODE_LABELS[m];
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

  // Single clickable Theme cycler button: System -> Dark -> Light -> System
  const themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const cur = localStorage.getItem(THEME_KEY) || "system";
      const next = MODES[(MODES.indexOf(cur) + 1) % MODES.length];
      applyTheme(next);
    });
  }

  // Mobile hamburger toggle
  const burger = document.getElementById("burger-btn");
  const nav = document.getElementById("main-nav");
  if (burger && nav) {
    burger.addEventListener("click", () => nav.classList.toggle("open"));
  }

  // Populate 44 languages from embedded window.AIZGERE_I18N (works on file:// & https://)
  function initLanguages(data) {
    I18N = data || {};
    const sel = document.getElementById("lang-select");
    const codes = Object.keys(I18N);
    if (sel && codes.length) {
      sel.innerHTML = "";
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
  }
  if (Object.keys(I18N).length) {
    initLanguages(I18N);
  } else {
    fetch("i18n.json").then((r) => r.json()).then(initLanguages).catch(() => {});
  }

  // OS selector on download.html
  const osBtns = document.querySelectorAll(".os-btn[data-os]");
  if (osBtns.length) {
    const showOs = (os) => {
      osBtns.forEach((b) => b.classList.toggle("active", b.getAttribute("data-os") === os));
      document.querySelectorAll(".os-panel").forEach((p) => {
        p.style.display = p.getAttribute("data-os-panel") === os ? "block" : "none";
      });
    };
    osBtns.forEach((b) => b.addEventListener("click", () => showOs(b.getAttribute("data-os"))));
    const ua = navigator.userAgent.toLowerCase();
    showOs(ua.includes("mac") ? "mac" : ua.includes("linux") ? "linux" : "win");
  }

  // Confetti on thanks.html
  const canvas = document.getElementById("confetti-canvas");
  if (canvas) {
    const ctx = canvas.getContext("2d");
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const colors = ["#F97316", "#FB923C", "#FDBA74", "#10B981", "#38BDF8"];
    const pieces = Array.from({ length: 90 }, () => ({
      x: Math.random() * canvas.width,
      y: Math.random() * -canvas.height,
      w: 7 + Math.random() * 6,
      h: 4 + Math.random() * 5,
      vy: 2.2 + Math.random() * 3.5,
      vx: (Math.random() - 0.5) * 2.2,
      rot: Math.random() * Math.PI * 2,
      c: colors[Math.floor(Math.random() * colors.length)],
    }));
    let frames = 0;
    const tick = () => {
      frames++;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      pieces.forEach((p) => {
        p.x += p.vx;
        p.y += p.vy;
        p.rot += 0.06;
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.c;
        ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
        ctx.restore();
      });
      if (frames < 220) requestAnimationFrame(tick);
      else ctx.clearRect(0, 0, canvas.width, canvas.height);
    };
    requestAnimationFrame(tick);
  }
})();
