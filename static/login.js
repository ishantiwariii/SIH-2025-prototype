const form = document.getElementById("loginForm");
const msg = document.getElementById("message");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  msg.className = "msg";
  msg.textContent = "";

  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value;

  if (!username || !password) {
    msg.textContent = "Please fill both fields.";
    return;
  }

  try {
    const res = await fetch("http://127.0.0.1:5000/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    const data = await res.json().catch(() => ({}));

    if (res.ok) {
      const token = data.access_token;
      localStorage.setItem("access_token", token);
      sessionStorage.setItem("justLoggedIn", "true");
      msg.classList.add("success");
      msg.textContent = "Logged in. Redirecting…";
      setTimeout(() => (window.location.href = "index.html"), 700);
    } else {
      msg.textContent =
        data.error || data.message || `Login failed (status ${res.status})`;
    }
  } catch (err) {
    console.error(err);
    msg.textContent = "Network error. Is the server running?";
  }
});
