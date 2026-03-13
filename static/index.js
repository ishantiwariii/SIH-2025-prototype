document.addEventListener("DOMContentLoaded", () => {
  const API_URL = "http://127.0.0.1:5000/recommend_user";
  const token = window.AUTH_TOKEN || localStorage.getItem("access_token");
  if (!token) window.location.href = "login.html";

  const status = document.getElementById("status");
  const results = document.getElementById("results");
  const modal = document.getElementById("internship-modal");
  const modalTitle = document.getElementById("modal-title");
  const modalLocation = document.getElementById("modal-location");
  const modalSector = document.getElementById("modal-sector");
  const modalSkills = document.getElementById("modal-skills");
  const modalEducation = document.getElementById("modal-education");
  const modalDescription = document.getElementById("modal-description");
  const modalClose = document.getElementById("modal-close");

  // Make sure modal is hidden on page load
  modal.style.display = "none";

  let currentRecommendations = [];

  // Render a single internship card
  function renderCard(r, idx) {
    return `
      <div class="card internship-card" data-index="${idx}">
        <h4>${r.title || "Untitled"}</h4>
        <p>
          <strong>Location:</strong> ${r.location || "-"}<br/>
          <strong>Sector:</strong> ${r.sector || "-"}<br/>
          <strong>Skills:</strong> ${r.skills || "-"}
        </p>
        <p><strong>Match:</strong> ${Math.round(r.match_percent || 0)}% — ${
      r.similarity || ""
    }</p>
      </div>
    `;
  }

  // Show status messages
  function showServerMessage(msg, isError = false) {
    status.textContent = msg;
    status.style.color = isError ? "#ff6b6b" : "#00ff9c";
  }

  // Fetch recommendations from backend
  async function fetchRecommendations() {
    results.innerHTML = "";
    showServerMessage("Fetching recommendations...");
    try {
      const resp = await fetch(API_URL, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!resp.ok) {
        showServerMessage(`Server error ${resp.status}`, true);
        return;
      }

      const data = await resp.json();
      if (!data?.recommendations?.length) {
        showServerMessage("No recommendations found.", true);

        // show a card with a button to redirect to profile
        results.innerHTML = `<button id="update-profile-btn" class="primary-btn">Update your profile</button>`;

        const updateBtn = document.getElementById("update-profile-btn");
        if (updateBtn) {
          updateBtn.addEventListener("click", () => {
            window.location.href = "profile.html"; // redirect to profile page
          });
        }

        return;
      }

      currentRecommendations = data.recommendations;
      results.innerHTML = currentRecommendations
        .map((r, idx) => renderCard(r, idx))
        .join("");
      attachCardClickHandlers();
      showServerMessage(
        `Showing ${currentRecommendations.length} recommendation(s).`
      );
    } catch (err) {
      console.error(err);
      showServerMessage("Network or code error.", true);
    }
  }

  // Attach click handlers to each card
  function attachCardClickHandlers() {
    document.querySelectorAll(".internship-card").forEach((card) => {
      card.addEventListener("click", () => {
        const idx = parseInt(card.dataset.index);
        const r = currentRecommendations[idx];
        if (!r) return;

        modalTitle.textContent = r.title || "-";
        modalLocation.textContent = r.location || "-";
        modalSector.textContent = r.sector || "-";
        modalSkills.textContent = r.skills || "-";
        modalEducation.textContent = r.education || "-";
        modalDescription.textContent =
          r.description || "No description available.";

        modal.style.display = "flex";
      });
    });
  }

  // Close modal on click
  modalClose.addEventListener("click", () => {
    modal.style.display = "none";
  });

  // Close modal if clicking outside content
  window.addEventListener("click", (e) => {
    if (e.target === modal) {
      modal.style.display = "none";
    }
  });

  // Listen for profile updates
  window.addEventListener("message", (event) => {
    if (event.data?.type === "PROFILE_UPDATED") fetchRecommendations();
  });

  // Initial fetch
  fetchRecommendations();
});
