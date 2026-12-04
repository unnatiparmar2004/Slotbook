/**
 * Venue Details & Real-Time Slot Polling (every 5 seconds)
 */
document.addEventListener("DOMContentLoaded", () => {
  const meta = document.getElementById("venue-meta");
  if (!meta) return;
  const venueId = meta.dataset.venueId;

  const datePicker = document.getElementById("slot-date-picker");
  const slotsGrid = document.getElementById("slots-grid");
  const loading = document.getElementById("slots-loading");
  const empty = document.getElementById("slots-empty");
  const alertBox = document.getElementById("slot-booking-alert");

  let pollInterval = null;

  const today = new Date().toISOString().split("T")[0];
  datePicker.value = today;
  datePicker.min = today;

  function showAlert(msg) {
    if (!alertBox) return;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function hideAlert() {
    if (!alertBox) return;
    alertBox.style.display = "none";
  }

  async function loadVenueDetails() {
    try {
      const res = await SlotBookAPI.request(`/api/venues/${venueId}/`);
      if (res.ok) {
        const venue = await res.json();
        document.getElementById("venue-title").textContent = venue.name;
        document.getElementById("venue-location").textContent = `📍 ${venue.location}`;
        document.getElementById("venue-category-badge").textContent = venue.category || "Venue";
        document.getElementById("venue-rate").textContent = `₹${venue.price_per_slot}`;
      }
    } catch (err) {
      console.error("Error fetching venue header:", err);
    }
  }

  async function fetchSlots(showSpinner = false) {
    const selectedDate = datePicker.value;
    if (!selectedDate) return;

    if (showSpinner) {
      slotsGrid.innerHTML = "";
      empty.style.display = "none";
      loading.style.display = "block";
    }

    try {
      const res = await SlotBookAPI.request(`/api/venues/${venueId}/slots/?date=${selectedDate}`);
      if (!res.ok) {
        loading.style.display = "none";
        let errMsg = `Failed to load slots (HTTP ${res.status}).`;
        try {
          const errData = await res.json();
          errMsg = errData.detail || errData.date || errMsg;
        } catch (_) {}
        showAlert(errMsg);
        return;
      }

      const data = await res.json();
      const slots = data.results || (Array.isArray(data) ? data : []);

      loading.style.display = "none";

      if (slots.length === 0) {
        slotsGrid.innerHTML = "";
        empty.style.display = "block";
        return;
      }

      empty.style.display = "none";
      renderSlots(slots);
    } catch (err) {
      console.error("Polling error:", err);
      loading.style.display = "none";
      showAlert("Unable to fetch slots. Please check if the server is running.");
    }
  }

  function formatTime(isoStr) {
    const d = new Date(isoStr);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function renderSlots(slots) {
    slotsGrid.innerHTML = "";
    slots.forEach((slot) => {
      const slotEl = document.createElement("div");
      const statusClass = slot.status.toLowerCase();
      slotEl.className = `slot-item ${statusClass}`;

      const startTimeStr = formatTime(slot.start_time);
      const endTimeStr = formatTime(slot.end_time);

      const timeDiv = document.createElement("div");
      timeDiv.className = "slot-time";
      timeDiv.textContent = `${startTimeStr} - ${endTimeStr}`;

      const priceDiv = document.createElement("div");
      priceDiv.style.fontSize = "0.825rem";
      priceDiv.style.fontWeight = "700";
      priceDiv.style.margin = "0.25rem 0";
      priceDiv.textContent = `₹${slot.price}`;

      const statusDiv = document.createElement("div");
      statusDiv.className = "slot-status-label";
      statusDiv.textContent = slot.status;

      slotEl.appendChild(timeDiv);
      slotEl.appendChild(priceDiv);
      slotEl.appendChild(statusDiv);

      if (slot.status === "AVAILABLE") {
        slotEl.addEventListener("click", () => bookSlot(slot.id));
      }

      slotsGrid.appendChild(slotEl);
    });
  }

  async function bookSlot(slotId) {
    hideAlert();
    const user = SlotBookAPI.getUser();
    if (!user) {
      window.location.href = `/login/?next=/venues/${venueId}/`;
      return;
    }

    if (user.role === "OWNER") {
      showAlert("Venue owners cannot book slots. Please switch to or register a Customer account.");
      return;
    }

    try {
      const res = await SlotBookAPI.request("/api/bookings/", {
        method: "POST",
        body: { slot_id: slotId },
      });

      const data = await res.json();
      if (res.ok) {
        window.location.href = `/checkout/${data.id}/`;
      } else {
        const errorMsg = data.slot_id || data.detail || "Slot could not be booked. It may have just been taken.";
        showAlert(Array.isArray(errorMsg) ? errorMsg[0] : errorMsg);
        fetchSlots(false);
      }
    } catch (err) {
      showAlert("Network error during booking. Please try again.");
    }
  }

  datePicker.addEventListener("change", () => {
    fetchSlots(true);
  });

  loadVenueDetails();
  fetchSlots(true);

  pollInterval = setInterval(() => {
    fetchSlots(false);
  }, 5000);

  window.addEventListener("beforeunload", () => {
    if (pollInterval) clearInterval(pollInterval);
  });
});
