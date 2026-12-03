/**
 * Customer Bookings History & Cancellation Management
 */
document.addEventListener("DOMContentLoaded", async () => {
  const loading = document.getElementById("bookings-loading");
  const empty = document.getElementById("bookings-empty");
  const table = document.getElementById("bookings-table");
  const tbody = document.getElementById("bookings-tbody");
  const alertBox = document.getElementById("bookings-alert");

  function showAlert(msg, isSuccess = false) {
    if (!alertBox) return;
    alertBox.className = `alert ${isSuccess ? "alert-success" : "alert-danger"}`;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
  }

  async function loadMyBookings() {
    const user = SlotBookAPI.getUser();
    if (!user) {
      window.location.href = "/login/?next=/my-bookings/";
      return;
    }

    try {
      const res = await SlotBookAPI.request("/api/bookings/");
      if (!res.ok) {
        loading.textContent = "Error loading bookings.";
        return;
      }

      const data = await res.json();
      const bookings = data.results || (Array.isArray(data) ? data : []);

      loading.style.display = "none";

      if (bookings.length === 0) {
        empty.style.display = "block";
        table.style.display = "none";
        return;
      }

      empty.style.display = "none";
      table.style.display = "table";
      tbody.innerHTML = "";

      bookings.forEach((b) => {
        const tr = document.createElement("tr");

        const statusLower = b.status.toLowerCase();
        const start = new Date(b.slot.start_time).toLocaleString([], {
          dateStyle: "medium",
          timeStyle: "short",
        });

        const tdId = document.createElement("td");
        tdId.textContent = `#${b.id}`;

        const tdVenue = document.createElement("td");
        const venueName = document.createElement("div");
        venueName.style.fontWeight = "600";
        venueName.textContent = b.slot.venue_id ? `Venue #${b.slot.venue_id}` : "Venue";
        const slotTime = document.createElement("div");
        slotTime.style.fontSize = "0.8rem";
        slotTime.style.color = "var(--text-muted)";
        slotTime.textContent = start;
        tdVenue.appendChild(venueName);
        tdVenue.appendChild(slotTime);

        const tdPrice = document.createElement("td");
        tdPrice.textContent = `₹${b.slot.price}`;

        const tdStatus = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = `badge badge-${statusLower}`;
        badge.textContent = b.status;
        tdStatus.appendChild(badge);

        const tdAction = document.createElement("td");
        if (b.status === "PENDING") {
          const payLink = document.createElement("a");
          payLink.href = `/checkout/${b.id}/`;
          payLink.className = "btn btn-primary btn-sm";
          payLink.style.marginRight = "0.5rem";
          payLink.textContent = "Pay Now";

          const cancelBtn = document.createElement("button");
          cancelBtn.className = "btn btn-danger btn-sm";
          cancelBtn.textContent = "Cancel";
          cancelBtn.addEventListener("click", () => handleCancel(b.id));

          tdAction.appendChild(payLink);
          tdAction.appendChild(cancelBtn);
        } else if (b.status === "CONFIRMED") {
          const cancelBtn = document.createElement("button");
          cancelBtn.className = "btn btn-secondary btn-sm";
          cancelBtn.textContent = "Cancel Booking";
          cancelBtn.addEventListener("click", () => handleCancel(b.id));
          tdAction.appendChild(cancelBtn);
        } else {
          tdAction.textContent = "-";
        }

        tr.appendChild(tdId);
        tr.appendChild(tdVenue);
        tr.appendChild(tdPrice);
        tr.appendChild(tdStatus);
        tr.appendChild(tdAction);

        tbody.appendChild(tr);
      });
    } catch (err) {
      loading.textContent = "Network error loading bookings.";
    }
  }

  async function handleCancel(bookingId) {
    if (!confirm("Are you sure you want to cancel this booking?")) return;

    try {
      const res = await SlotBookAPI.request(`/api/bookings/${bookingId}/cancel/`, {
        method: "POST",
      });

      const data = await res.json();
      if (res.ok) {
        showAlert("Booking cancelled successfully and slot freed.", true);
        loadMyBookings();
      } else {
        const errorMsg = data.booking || data.detail || "Unable to cancel booking.";
        showAlert(Array.isArray(errorMsg) ? errorMsg[0] : errorMsg);
      }
    } catch (err) {
      showAlert("Error cancelling booking.");
    }
  }

  loadMyBookings();
});
