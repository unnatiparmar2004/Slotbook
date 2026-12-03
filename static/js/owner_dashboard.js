/**
 * Owner Dashboard Logic: Venue & Slot Management
 */
document.addEventListener("DOMContentLoaded", () => {
  const user = SlotBookAPI.getUser();
  if (!user || user.role !== "OWNER") {
    window.location.href = "/login/?next=/dashboard/";
    return;
  }

  const venuesList = document.getElementById("owner-venues-list");
  const loading = document.getElementById("venues-loading");
  const empty = document.getElementById("venues-empty");
  const alertBox = document.getElementById("dashboard-alert");

  // Venue Modal elements
  const addVenueModal = document.getElementById("add-venue-modal");
  const openVenueBtn = document.getElementById("open-add-venue-btn");
  const closeVenueBtn = document.getElementById("close-add-venue-btn");
  const addVenueForm = document.getElementById("add-venue-form");

  // Slot Modal elements
  const addSlotModal = document.getElementById("add-slot-modal");
  const closeSlotBtn = document.getElementById("close-add-slot-btn");
  const addSlotForm = document.getElementById("add-slot-form");
  const slotVenueIdInput = document.getElementById("slot-modal-venue-id");

  function showAlert(msg, isSuccess = false) {
    if (!alertBox) return;
    alertBox.className = `alert ${isSuccess ? "alert-success" : "alert-danger"}`;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function loadOwnerVenues() {
    try {
      const res = await SlotBookAPI.request("/api/venues/");
      if (!res.ok) return;

      const data = await res.json();
      const allVenues = data.results || (Array.isArray(data) ? data : []);
      // Filter venues owned by current user
      const myVenues = allVenues.filter((v) => v.owner && v.owner.id === user.id);

      loading.style.display = "none";

      if (myVenues.length === 0) {
        empty.style.display = "block";
        venuesList.innerHTML = "";
        return;
      }

      empty.style.display = "none";
      venuesList.innerHTML = "";

      myVenues.forEach((v) => {
        const card = document.createElement("div");
        card.className = "venue-card";
        card.innerHTML = `
          <div>
            <span class="venue-category">${v.category || "Facility"}</span>
            <h3 class="venue-name">${v.name}</h3>
            <p class="venue-location">📍 ${v.location}</p>
            <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 0.75rem;">
              Base Rate: ₹${v.price_per_slot}
            </p>
          </div>
          <div style="display: flex; gap: 0.5rem; margin-top: 1rem;">
            <a href="/venues/${v.id}/" class="btn btn-secondary btn-sm" style="flex: 1;">View Public</a>
            <button class="btn btn-primary btn-sm add-slot-trigger" data-id="${v.id}" data-price="${v.price_per_slot}" style="flex: 1;">
              + Add Slot
            </button>
          </div>
        `;
        venuesList.appendChild(card);
      });

      document.querySelectorAll(".add-slot-trigger").forEach((btn) => {
        btn.addEventListener("click", () => {
          slotVenueIdInput.value = btn.dataset.id;
          document.getElementById("new-slot-price").value = btn.dataset.price;
          addSlotModal.classList.add("open");
        });
      });
    } catch (err) {
      loading.textContent = "Error loading your venues.";
    }
  }

  // Add Venue handlers
  openVenueBtn.addEventListener("click", () => addVenueModal.classList.add("open"));
  closeVenueBtn.addEventListener("click", () => addVenueModal.classList.remove("open"));

  addVenueForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("new-venue-name").value.trim(),
      category: document.getElementById("new-venue-category").value.trim(),
      location: document.getElementById("new-venue-location").value.trim(),
      price_per_slot: document.getElementById("new-venue-price").value,
      description: document.getElementById("new-venue-description").value.trim(),
    };

    try {
      const res = await SlotBookAPI.request("/api/venues/", {
        method: "POST",
        body: payload,
      });

      if (res.ok) {
        addVenueModal.classList.remove("open");
        addVenueForm.reset();
        showAlert("Venue created successfully!", true);
        loadOwnerVenues();
      } else {
        const data = await res.json();
        showAlert(data.detail || "Error creating venue.");
      }
    } catch (err) {
      showAlert("Network error creating venue.");
    }
  });

  // Add Slot handlers
  closeSlotBtn.addEventListener("click", () => addSlotModal.classList.remove("open"));

  addSlotForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const venueId = slotVenueIdInput.value;
    const startVal = document.getElementById("new-slot-start").value;
    const endVal = document.getElementById("new-slot-end").value;
    const priceVal = document.getElementById("new-slot-price").value;

    const payload = {
      start_time: new Date(startVal).toISOString(),
      end_time: new Date(endVal).toISOString(),
      price: priceVal,
    };

    try {
      const res = await SlotBookAPI.request(`/api/venues/${venueId}/slots/`, {
        method: "POST",
        body: payload,
      });

      if (res.ok) {
        addSlotModal.classList.remove("open");
        addSlotForm.reset();
        showAlert("Slot added successfully!", true);
      } else {
        const data = await res.json();
        const err = Object.values(data)[0];
        showAlert(Array.isArray(err) ? err[0] : err || "Error adding slot.");
      }
    } catch (err) {
      showAlert("Network error adding slot.");
    }
  });

  loadOwnerVenues();
});

