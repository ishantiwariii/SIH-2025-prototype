// signup.js
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("signupForm");
  const msg = document.getElementById("message");

  if (!form || !msg) {
    console.error("Signup form or message element not found!");
    return;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault(); // stop default form submission
    msg.className = "msg";
    msg.textContent = "";

    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;
    const confirm = document.getElementById("confirm").value;

    if (!username || !password) {
      msg.textContent = "Please fill all fields.";
      return;
    }
    if (password !== confirm) {
      msg.textContent = "Passwords do not match.";
      return;
    }

    try {
      // Signup request
      const res = await fetch("http://127.0.0.1:5000/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });

      const data = await res.json().catch(() => ({}));

      if (res.ok) {
        const token = data.access_token;
        if (token) {
          console.log("🔑 Saving token and redirecting:", token);
          localStorage.setItem("access_token", token);

          // Mark user as just logged in to trigger chatbot popup
          sessionStorage.setItem("justLoggedIn", "true");

          // Redirect immediately to index.html
          window.location.replace("index.html");
          return;
        } else {
          msg.textContent = "Signup succeeded but no token received.";
          return;
        }
      } else {
        msg.textContent =
          data.error || data.message || `Signup failed (status ${res.status})`;
      }
    } catch (err) {
      console.error(err);
      msg.textContent = "Network error. Make sure your server is running.";
    }
  });
});
