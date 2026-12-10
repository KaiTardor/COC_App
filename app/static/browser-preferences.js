(() => {
  const favoritesKey = "clanreport.favorites.v1";

  function read(key) {
    try {
      return JSON.parse(localStorage.getItem(key));
    } catch {
      return null;
    }
  }

  function save(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch {
      return false;
    }
  }

  function favorites() {
    const stored = read(favoritesKey);
    return Array.isArray(stored) ? stored.filter((entry) =>
      ["clanes", "jugadores"].includes(entry?.path) &&
      typeof entry.name === "string" && typeof entry.tag === "string"
    ) : [];
  }

  const sameProfile = (first, second) => first.path === second.path && first.tag === second.tag;

  for (const marker of document.querySelectorAll("[data-report-language]:not([data-report-ready])")) {
    marker.dataset.reportReady = "";
    const {name, locale, base} = JSON.parse(marker.dataset.reportLanguage);
    const path = "/" + base.replace(/^\/+|\/+$/g, "");
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${name}=${locale}; Path=${path}; Max-Age=31536000; SameSite=Lax${secure}`;
  }

  for (const button of document.querySelectorAll("[data-report-favorite]:not([data-report-ready])")) {
    button.dataset.reportReady = "";
    const entry = JSON.parse(button.dataset.reportFavorite);
    const status = button.nextElementSibling;
    function updateStar() {
      const active = favorites().some((saved) => sameProfile(saved, entry));
      const label = active ? button.dataset.remove : button.dataset.add;
      button.textContent = active ? "★" : "☆";
      button.setAttribute("aria-pressed", String(active));
      button.setAttribute("aria-label", label);
      button.title = label;
    }
    updateStar();
    button.addEventListener("click", () => {
      const current = favorites();
      const next = current.some((saved) => sameProfile(saved, entry))
        ? current.filter((saved) => !sameProfile(saved, entry)) : [...current, entry];
      status.textContent = save(favoritesKey, next) ? "" : status.dataset.error;
      updateStar();
    });
  }

  for (const panel of document.querySelectorAll("[data-report-saved]:not([data-report-ready])")) {
    panel.dataset.reportReady = "";
    const options = JSON.parse(panel.dataset.reportSaved);
    const list = panel.querySelector("ul");
    const status = panel.querySelector("[role=status]");
    const base = options.base.replace(/^\/+|\/+$/g, "");
    const setLink = (link, path, params) => {
      const url = new URL(window.location.origin);
      url.pathname = `/${base ? base + "/" : ""}${path}`;
      url.search = params.toString();
      link.href = url.href;
    };

    function renderFavorites() {
      const current = favorites();
      list.replaceChildren();
      for (const entry of current) {
        const row = document.createElement("li");
        const link = document.createElement("a");
        const hint = document.createElement("small");
        const params = new URLSearchParams({tag: entry.tag, lang: options.lang});
        setLink(link, entry.path, params);
        link.textContent = entry.name;
        hint.textContent = `${entry.path === "clanes" ? options.clan : options.player} · ${entry.tag}`;
        link.append(hint);

        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "×";
        const label = options.remove.replace("{name}", entry.name);
        remove.setAttribute("aria-label", label);
        remove.title = label;
        remove.addEventListener("click", () => {
          if (save(favoritesKey, favorites().filter((saved) => !sameProfile(saved, entry)))) {
            status.textContent = "";
            renderFavorites();
            list.querySelector("button")?.focus();
          } else {
            status.textContent = options.error;
          }
        });
        row.append(link, remove);
        list.append(row);
      }
      panel.hidden = !current.length;
    }

    renderFavorites();
  }
})();
