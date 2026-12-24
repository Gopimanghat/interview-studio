async function api(url, options = {}) {
  const response = await fetch(url, options);
  let data = {};
  try { data = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error(data.detail || "The request failed.");
  return data;
}

async function csrf() {
  const data = await api("/api/v1/auth/csrf");
  return data.csrf_token;
}

function setPasswordToggles() {
  document.querySelectorAll("[data-password-toggle]").forEach(button => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.passwordToggle);
      input.type = input.type === "password" ? "text" : "password";
      button.textContent = input.type === "password" ? "Show" : "Hide";
    });
  });
}

async function startDemo(button, errorElement) {
  if (button.disabled) return;
  button.disabled = true;
  errorElement.textContent = "";
  try {
    const token = await csrf();
    await api("/api/v1/auth/demo", {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": token}
    });
    sessionStorage.removeItem("interviewPointer");
    localStorage.removeItem("interviewState");
    location.replace("/app");
  } catch (error) {
    errorElement.textContent = error.message;
    button.disabled = false;
  }
}

window.authPage = { api, csrf, setPasswordToggles, startDemo };
