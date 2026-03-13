document.addEventListener("DOMContentLoaded", () => {
  // create a single global token holder and populate it from localStorage if needed
  if (!window.AUTH_TOKEN) {
    window.AUTH_TOKEN = localStorage.getItem("access_token") || null;
  }

  // If there's no token and this is a protected page (not login/signup), redirect.
  const path = window.location.pathname || "";
  if (!window.AUTH_TOKEN && !/login\.html|signup\.html/i.test(path)) {
    // redirect to login
    window.location.href = "login.html";
    return;
  }

  const userMenu = document.getElementById("userMenu");
  const dropdown = document.getElementById("dropdownMenu");
  const usernameDisplay = document.getElementById("usernameDisplay");

  // safe jwt parse
  function parseJwt(t) {
    try {
      if (!t) return {};
      const base64Url = t.split(".")[1];
      const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
      return JSON.parse(atob(base64));
    } catch (e) {
      return {};
    }
  }

  // show username if available
  const payload = parseJwt(window.AUTH_TOKEN);
  if (usernameDisplay) {
    usernameDisplay.textContent = payload.username
      ? payload.username + " ▼"
      : "▼";
  }

  // click toggle dropdown (works on click, closes on outside click)
  if (userMenu && dropdown) {
    userMenu.addEventListener("click", (e) => {
      dropdown.style.display =
        dropdown.style.display === "block" ? "none" : "block";
      e.stopPropagation();
    });
    document.addEventListener("click", () => {
      dropdown.style.display = "none";
    });
  }

  // logout handler
  const logoutBtn = document.getElementById("logoutBtn");
  logoutBtn?.addEventListener("click", (e) => {
    e.preventDefault();
    localStorage.removeItem("access_token");
    window.AUTH_TOKEN = null;
    sessionStorage.removeItem("justLoggedIn");
    localStorage.removeItem("chatClosed");
    localStorage.removeItem("chatMessages");
    window.location.href = "login.html";
  });
});
