(() => {
  const root = document.documentElement;
  const themeButtons = document.querySelectorAll("[data-theme-toggle]");
  const themeColor = document.querySelector('meta[name="theme-color"]');

  function syncThemeControls(theme) {
    const nextTheme = theme === "dark" ? "light" : "dark";
    themeButtons.forEach((button) => {
      button.setAttribute("aria-label", `Switch to ${nextTheme} mode`);
      button.setAttribute("title", `Switch to ${nextTheme} mode`);
      button.setAttribute("aria-pressed", String(theme === "dark"));
      button.querySelector("[data-theme-icon]").textContent = theme === "dark" ? "☼" : "◐";
      button.querySelector("[data-theme-label]").textContent = `${nextTheme === "dark" ? "Dark" : "Light"} mode`;
    });
    if (themeColor) {
      themeColor.content = theme === "dark"
        ? "#101914"
        : (location.pathname === "/landingpage" ? "#f5f3ed" : "#172720");
    }
  }

  function applyTheme(theme, savePreference) {
    root.setAttribute("data-theme", theme);
    syncThemeControls(theme);
    if (!savePreference) return;
    try {
      localStorage.setItem("stockroom-theme", theme);
    } catch (error) {
      console.warn("Stockroom could not save the theme preference.", error);
    }
  }

  const initialTheme = root.getAttribute("data-theme") === "dark" ? "dark" : "light";
  syncThemeControls(initialTheme);
  themeButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const currentTheme = root.getAttribute("data-theme") === "dark" ? "dark" : "light";
      applyTheme(currentTheme === "dark" ? "light" : "dark", true);
    });
  });
})();
