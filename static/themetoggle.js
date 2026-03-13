const themeToggleBtn = document.getElementById("theme-toggle");
const navbar = document.querySelector(".navbar");

// Function to position toggle below navbar
function positionToggle() {
  const navbarHeight = navbar.offsetHeight;
  themeToggleBtn.style.top = `${navbarHeight + 20}px`; // 20px spacing below navbar
}

// Run on page load
positionToggle();

// Update position on window resize
window.addEventListener("resize", positionToggle);

// --- THEME TOGGLE FUNCTIONALITY ---

// Load saved theme from localStorage
const savedTheme = localStorage.getItem("theme");
if (savedTheme) {
  document.documentElement.setAttribute("data-theme", savedTheme);
  updateButtonText(savedTheme);
} else {
  // Default to light
  document.documentElement.setAttribute("data-theme", "light");
  updateButtonText("light");
}

// Function to update button text/icon
function updateButtonText(theme) {
  if (theme === "dark") {
    themeToggleBtn.textContent = "☀️ Light Mode";
  } else {
    themeToggleBtn.textContent = "🌙 Dark Mode";
  }
}

// Event listener to toggle theme
themeToggleBtn.addEventListener("click", () => {
  const currentTheme = document.documentElement.getAttribute("data-theme");
  const newTheme = currentTheme === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", newTheme);
  localStorage.setItem("theme", newTheme);
  updateButtonText(newTheme);
});
