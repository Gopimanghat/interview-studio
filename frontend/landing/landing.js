const landingHeader = document.querySelector(".landing-header");
const landingNavToggle = document.querySelector(".landing-nav-toggle");
const landingNav = document.querySelector("#primary-navigation");

if (landingHeader && landingNavToggle && landingNav) {
  const closeNavigation = () => {
    landingHeader.classList.remove("is-open");
    landingNavToggle.setAttribute("aria-expanded", "false");
    landingNavToggle.setAttribute("aria-label", "Open navigation");
  };

  landingNavToggle.addEventListener("click", () => {
    const isOpen = landingHeader.classList.toggle("is-open");
    landingNavToggle.setAttribute("aria-expanded", String(isOpen));
    landingNavToggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
  });

  landingNav.addEventListener("click", event => {
    if (event.target.closest("a")) closeNavigation();
  });

  document.addEventListener("keydown", event => {
    if (event.key === "Escape") closeNavigation();
  });
}

const currentYear = document.querySelector("#current-year");
if (currentYear) currentYear.textContent = String(new Date().getFullYear());

const revealItems = document.querySelectorAll("[data-reveal]");
if ("IntersectionObserver" in window && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
  document.body.classList.add("landing-enhanced");
  const revealObserver = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        revealObserver.unobserve(entry.target);
      }

      async function startLandingDemo(button) {
        if (button.disabled) return;
        button.disabled = true;
        const originalText = button.innerHTML;
        button.textContent = "Starting demo...";
        try {
          const csrfResponse = await fetch("/api/v1/auth/csrf");
          const csrfData = await csrfResponse.json();
          if (!csrfResponse.ok) throw new Error(csrfData.detail || "Could not start demo.");
          const response = await fetch("/api/v1/auth/demo", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRF-Token": csrfData.csrf_token}
          });
          const data = await response.json();
          if (!response.ok) throw new Error(data.detail || "Could not start demo.");
          sessionStorage.removeItem("interviewPointer");
          localStorage.removeItem("interviewState");
          location.href = "/app";
        } catch (error) {
          window.alert(error.message);
          button.disabled = false;
          button.innerHTML = originalText;
        }
      }

      document.querySelectorAll("[data-demo-button]").forEach(button => {
        button.addEventListener("click", () => startLandingDemo(button));
      });
    });
  }, {threshold: 0.12});
  revealItems.forEach(item => revealObserver.observe(item));
} else {
  revealItems.forEach(item => item.classList.add("is-visible"));
}
