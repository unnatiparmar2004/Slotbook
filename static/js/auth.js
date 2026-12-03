/**
 * Authentication Form Handlers (Login & Register)
 */
document.addEventListener("DOMContentLoaded", () => {
  const loginForm = document.getElementById("login-form");
  const registerForm = document.getElementById("register-form");
  const alertBox = document.getElementById("auth-alert");

  function showAlert(msg) {
    if (!alertBox) return;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
  }

  function hideAlert() {
    if (!alertBox) return;
    alertBox.style.display = "none";
  }

  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideAlert();

      const username = document.getElementById("login-username").value.trim();
      const password = document.getElementById("login-password").value;
      const submitBtn = document.getElementById("login-submit-btn");

      submitBtn.disabled = true;
      submitBtn.textContent = "Logging in...";

      try {
        const res = await fetch("/api/auth/login/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password }),
        });

        const data = await res.json();
        if (res.ok) {
          SlotBookAPI.setSession(data);
          if (data.user && data.user.role === "OWNER") {
            window.location.href = "/dashboard/";
          } else {
            window.location.href = "/";
          }
        } else {
          showAlert(data.detail || "Invalid username or password.");
        }
      } catch (err) {
        showAlert("Network error. Please try again.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Log in";
      }
    });
  }

  if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideAlert();

      const roleInput = document.querySelector('input[name="role"]:checked');
      const role = roleInput ? roleInput.value : "CUSTOMER";
      const username = document.getElementById("reg-username").value.trim();
      const email = document.getElementById("reg-email").value.trim();
      const firstName = document.getElementById("reg-first-name").value.trim();
      const lastName = document.getElementById("reg-last-name").value.trim();
      const password = document.getElementById("reg-password").value;
      const passwordConfirm = document.getElementById("reg-password-confirm").value;
      const submitBtn = document.getElementById("reg-submit-btn");

      if (password !== passwordConfirm) {
        showAlert("Passwords do not match.");
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = "Creating account...";

      try {
        const res = await fetch("/api/auth/register/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            role,
            username,
            email,
            first_name: firstName,
            last_name: lastName,
            password,
            password_confirm: passwordConfirm,
          }),
        });

        const data = await res.json();
        if (res.ok) {
          SlotBookAPI.setSession(data);
          if (data.user && data.user.role === "OWNER") {
            window.location.href = "/dashboard/";
          } else {
            window.location.href = "/";
          }
        } else {
          const firstErr = Object.values(data)[0];
          showAlert(Array.isArray(firstErr) ? firstErr[0] : firstErr || "Failed to register.");
        }
      } catch (err) {
        showAlert("Network error. Please try again.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign up";
      }
    });
  }
});

