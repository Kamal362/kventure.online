(function () {
  const THEME_KEY = "kv_theme";
  const SECTION_KEY = "kv_sections_v1";
  const RAIL_KEY = "kv_sidebar_collapsed";

  function readSections() {
    try {
      return JSON.parse(localStorage.getItem(SECTION_KEY) || "{}");
    } catch (_) {
      return {};
    }
  }

  function writeSections(map) {
    try {
      localStorage.setItem(SECTION_KEY, JSON.stringify(map));
    } catch (_) {}
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "dark";
  document.documentElement.setAttribute("data-theme", savedTheme);

  window.toggleTheme = function () {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, next);
    window.updateThemeButtons();
    window.dispatchEvent(new CustomEvent("kv-theme-change", { detail: { theme: next } }));
  };

  window.updateThemeButtons = function () {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    document.querySelectorAll(".theme-toggle").forEach((btn) => {
      btn.textContent = cur === "dark" ? "☀️ Day" : "🌙 Night";
    });
  };

  window.toggleSidebarRail = function (forceCollapsed) {
    const sb = document.getElementById("sidebar");
    if (!sb) return;
    const next = typeof forceCollapsed === "boolean"
      ? forceCollapsed
      : !sb.classList.contains("is-collapsed");
    sb.classList.toggle("is-collapsed", next);
    try { localStorage.setItem(RAIL_KEY, next ? "1" : "0"); } catch (_) {}
  };

  window.toggleSection = function (sectionId, forceCollapsed) {
    const card = document.getElementById(sectionId);
    if (!card) return;
    const nextCollapsed = typeof forceCollapsed === "boolean"
      ? forceCollapsed
      : !card.classList.contains("is-collapsed");
    card.classList.toggle("is-collapsed", nextCollapsed);

    const btn = card.querySelector(".section-head");
    if (btn) btn.setAttribute("aria-expanded", String(!nextCollapsed));

    const map = readSections();
    map[sectionId] = nextCollapsed;
    writeSections(map);
  };

  window.setAllSections = function (collapsed) {
    const map = readSections();
    document.querySelectorAll(".section-card[id]").forEach((card) => {
      card.classList.toggle("is-collapsed", collapsed);
      const btn = card.querySelector(".section-head");
      if (btn) btn.setAttribute("aria-expanded", String(!collapsed));
      map[card.id] = collapsed;
    });
    writeSections(map);
  };

  window.toggleCollapse = function (id) {
    const el = document.getElementById(id);
    if (!el) return;
    if (el.classList.contains("section-body") && el.parentElement && el.parentElement.classList.contains("section-card")) {
      window.toggleSection(el.parentElement.id);
      return;
    }
    el.classList.toggle("collapsed");
  };

  window.toggleDrawer = function (drawerId, groupPrefix, rowId) {
    const target = document.getElementById(drawerId);
    if (!target) return;
    const willOpen = target.classList.contains("collapsed");
    if (groupPrefix && rowId !== undefined) {
      document.querySelectorAll(`[data-drawer-group="${groupPrefix}-${rowId}"]`).forEach((el) => {
        el.classList.add("collapsed");
      });
    }
    target.classList.toggle("collapsed", !willOpen);
  };

  window.toggleSidebar = function () {
    const sb = document.getElementById("sidebar");
    const bd = document.getElementById("backdrop");
    if (!sb) return;
    const open = sb.classList.toggle("open");
    if (bd) bd.classList.toggle("open", open);
  };

  document.addEventListener("DOMContentLoaded", () => {
    window.updateThemeButtons();
    try {
      if (localStorage.getItem(RAIL_KEY) === "1" && window.innerWidth > 900) {
        document.getElementById("sidebar")?.classList.add("is-collapsed");
      }
    } catch (_) {}
    const map = readSections();
    document.querySelectorAll(".section-card[id]").forEach((card) => {
      const saved = map[card.id];
      const defaultCollapsed = card.dataset.defaultCollapsed === "true";
      const collapsed = typeof saved === "boolean" ? saved : defaultCollapsed;
      card.classList.toggle("is-collapsed", collapsed);
      const btn = card.querySelector(".section-head");
      if (btn) btn.setAttribute("aria-expanded", String(!collapsed));
    });
  });
})();
