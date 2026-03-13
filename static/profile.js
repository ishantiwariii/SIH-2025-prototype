document.addEventListener("DOMContentLoaded", () => {
  const token = localStorage.getItem("access_token");
  if (!token) {
    window.location.href = "login.html";
    return;
  }

  const API_URL = "http://127.0.0.1:5000/profile";

  // element refs
  const statusEl = document.getElementById("status");
  const form = document.getElementById("profileForm");
  const ed = document.getElementById("education");
  const skills = document.getElementById("skills");
  const interests = document.getElementById("interests");
  const loc = document.getElementById("location");

  if (!form || !ed || !skills || !interests || !loc) {
    console.error("profile.js: Missing required form elements.");
    return;
  }

  function toCommaString(value) {
    if (!value) return "";
    if (Array.isArray(value)) return value.join(", ");
    return String(value);
  }

  async function loadProfile() {
    try {
      const resp = await fetch(API_URL, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!resp.ok) {
        statusEl.textContent = "Could not load profile";
        return;
      }
      const data = await resp.json();
      const profile = data.profile || {};

      ed.value = profile.education || "";
      skills.value = toCommaString(profile.skills);
      loc.value = profile.location || "";

      if (profile.interests) {
        const options = Array.isArray(profile.interests)
          ? profile.interests
          : profile.interests.split(",").map((s) => s.trim());
        if (options.length > 0) {
          const val = options[0];
          if (Array.from(interests.options).some((o) => o.value === val)) {
            interests.value = val;
          } else {
            interests.value = "";
          }
        }
      }

      statusEl.textContent = "";
    } catch (err) {
      console.error("Error loading profile:", err);
      statusEl.textContent = "Error loading profile (see console)";
    }
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    statusEl.textContent = "Saving...";

    const payload = {
      education: ed.value.trim(),
      skills: skills.value
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      interests: interests.value ? [interests.value] : [],
      location: loc.value.trim(),
    };

    try {
      const resp = await fetch(API_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });

      if (!resp.ok) {
        const text = await resp.text().catch(() => "");
        throw new Error(`Server ${resp.status}: ${text}`);
      }

      await resp.json();

      statusEl.textContent = "Profile saved ✅ Redirecting...";

      // force redirect immediately
      window.location.replace("index.html");
    } catch (err) {
      console.error("Error saving profile:", err);
      statusEl.textContent = "Error: " + (err.message || err);
    }
  });

  loadProfile();
});
