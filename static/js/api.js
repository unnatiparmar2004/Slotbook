/**
 * SlotBook API & Auth Client
 * Manages JWT storage, automated Authorization header attachment,
 * and seamless refresh token recovery on 401 Unauthorized.
 */

const SlotBookAPI = (function () {
  const ACCESS_TOKEN_KEY = "slotbook_access_token";
  const REFRESH_TOKEN_KEY = "slotbook_refresh_token";
  const USER_KEY = "slotbook_user_data";

  function getAccessToken() {
    return localStorage.getItem(ACCESS_TOKEN_KEY);
  }

  function getRefreshToken() {
    return localStorage.getItem(REFRESH_TOKEN_KEY);
  }

  function getUser() {
    const raw = localStorage.getItem(USER_KEY);
    try {
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function setSession(authData) {
    if (authData.tokens) {
      localStorage.setItem(ACCESS_TOKEN_KEY, authData.tokens.access);
      localStorage.setItem(REFRESH_TOKEN_KEY, authData.tokens.refresh);
    } else if (authData.access) {
      localStorage.setItem(ACCESS_TOKEN_KEY, authData.access);
      if (authData.refresh) {
        localStorage.setItem(REFRESH_TOKEN_KEY, authData.refresh);
      }
    }
    if (authData.user) {
      localStorage.setItem(USER_KEY, JSON.stringify(authData.user));
    }
    updateNavUI();
  }

  function clearSession() {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    updateNavUI();
  }

  async function refreshAccessToken() {
    const refresh = getRefreshToken();
    if (!refresh) {
      clearSession();
      return null;
    }

    try {
      const response = await fetch("/api/auth/refresh/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });

      if (!response.ok) {
        clearSession();
        return null;
      }

      const data = await response.json();
      localStorage.setItem(ACCESS_TOKEN_KEY, data.access);
      return data.access;
    } catch (err) {
      clearSession();
      return null;
    }
  }

  async function request(url, options = {}) {
    options.headers = options.headers || {};
    let token = getAccessToken();

    if (token) {
      options.headers["Authorization"] = `Bearer ${token}`;
    }

    if (options.body && typeof options.body === "object" && !(options.body instanceof FormData)) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.body);
    }

    let response = await fetch(url, options);

    // Auto refresh on 401
    if (response.status === 401 && getRefreshToken()) {
      token = await refreshAccessToken();
      if (token) {
        options.headers["Authorization"] = `Bearer ${token}`;
        response = await fetch(url, options);
      }
    }

    return response;
  }

  function updateNavUI() {
    const user = getUser();
    const guestLinks = document.querySelectorAll(".guest-only");
    const authLinks = document.querySelectorAll(".auth-only");
    const customerLinks = document.querySelectorAll(".customer-only");
    const ownerLinks = document.querySelectorAll(".owner-only");
    const userBadge = document.getElementById("nav-user-badge");

    if (user) {
      guestLinks.forEach((el) => (el.style.display = "none"));
      authLinks.forEach((el) => (el.style.display = ""));
      if (user.role === "OWNER") {
        customerLinks.forEach((el) => (el.style.display = "none"));
        ownerLinks.forEach((el) => (el.style.display = ""));
      } else {
        customerLinks.forEach((el) => (el.style.display = ""));
        ownerLinks.forEach((el) => (el.style.display = "none"));
      }
      if (userBadge) {
        userBadge.textContent = `${user.username} (${user.role})`;
        userBadge.style.display = "inline-block";
      }
    } else {
      guestLinks.forEach((el) => (el.style.display = ""));
      authLinks.forEach((el) => (el.style.display = "none"));
      customerLinks.forEach((el) => (el.style.display = "none"));
      ownerLinks.forEach((el) => (el.style.display = "none"));
      if (userBadge) {
        userBadge.style.display = "none";
      }
    }
  }

  return {
    getAccessToken,
    getRefreshToken,
    getUser,
    setSession,
    clearSession,
    request,
    updateNavUI,
  };
})();

document.addEventListener("DOMContentLoaded", () => {
  SlotBookAPI.updateNavUI();
  const logoutBtn = document.getElementById("nav-logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", (e) => {
      e.preventDefault();
      SlotBookAPI.clearSession();
      window.location.href = "/";
    });
  }
});

