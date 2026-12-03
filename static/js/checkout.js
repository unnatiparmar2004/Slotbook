/**
 * Checkout & 10:00 Countdown Timer Logic with Razorpay Integration
 */
document.addEventListener("DOMContentLoaded", async () => {
  const meta = document.getElementById("checkout-meta");
  if (!meta) return;
  const bookingId = meta.dataset.bookingId;

  const countdownDisplay = document.getElementById("countdown-display");
  const countdownSubtext = document.getElementById("countdown-subtext");
  const payBtn = document.getElementById("pay-now-btn");
  const cancelBtn = document.getElementById("cancel-hold-btn");
  const alertBox = document.getElementById("checkout-alert");

  let timerInterval = null;
  let expiresAt = null;

  function showAlert(msg) {
    if (!alertBox) return;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
  }

  async function loadBooking() {
    try {
      const res = await SlotBookAPI.request("/api/bookings/");
      if (!res.ok) {
        window.location.href = "/login/";
        return;
      }

      const bookingsData = await res.json();
      const bookings = bookingsData.results || bookingsData;
      const booking = bookings.find((b) => b.id === parseInt(bookingId, 10));

      if (!booking) {
        showAlert("Booking not found or not owned by current user.");
        payBtn.disabled = true;
        return;
      }

      // Populate summary safely
      document.getElementById("summary-venue").textContent = booking.slot.venue_id ? `Venue #${booking.slot.venue_id}` : "Venue";
      const start = new Date(booking.slot.start_time).toLocaleString([], {
        dateStyle: "medium",
        timeStyle: "short",
      });
      document.getElementById("summary-time").textContent = start;
      document.getElementById("summary-price").textContent = `₹${booking.slot.price}`;

      if (booking.status !== "PENDING") {
        handleExpiredOrProcessed(booking.status);
        return;
      }

      expiresAt = new Date(booking.expires_at).getTime();
      startCountdown();
    } catch (err) {
      showAlert("Error loading booking details.");
    }
  }

  function startCountdown() {
    updateTimer();
    timerInterval = setInterval(updateTimer, 1000);
  }

  function updateTimer() {
    const now = Date.now();
    const remaining = expiresAt - now;

    if (remaining <= 0) {
      clearInterval(timerInterval);
      handleExpiredOrProcessed("EXPIRED");
      return;
    }

    const minutes = Math.floor(remaining / 60000);
    const seconds = Math.floor((remaining % 60000) / 1000);
    countdownDisplay.textContent = `${minutes.toString().padStart(2, "0")}:${seconds
      .toString()
      .padStart(2, "0")}`;
  }

  function handleExpiredOrProcessed(status) {
    if (timerInterval) clearInterval(timerInterval);
    countdownDisplay.textContent = "00:00";

    if (status === "CONFIRMED") {
      countdownSubtext.textContent = "Booking Confirmed! Thank you.";
      payBtn.disabled = true;
      payBtn.textContent = "Paid & Confirmed";
      cancelBtn.style.display = "none";
      setTimeout(() => (window.location.href = "/my-bookings/"), 2000);
    } else {
      countdownSubtext.textContent = "Slot Hold Expired. The slot has been released.";
      payBtn.disabled = true;
      payBtn.textContent = "Slot Expired";
      cancelBtn.textContent = "Back to Venues";
      cancelBtn.onclick = () => (window.location.href = "/");
    }
  }

  // Poll booking until CONFIRMED or timeout
  async function pollBookingConfirmation(maxAttempts = 10) {
    payBtn.disabled = true;
    payBtn.textContent = "Verifying payment confirmation...";

    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      try {
        const res = await SlotBookAPI.request("/api/bookings/");
        if (res.ok) {
          const bookingsData = await res.json();
          const bookings = bookingsData.results || bookingsData;
          const current = bookings.find((b) => b.id === parseInt(bookingId, 10));

          if (current && current.status === "CONFIRMED") {
            handleExpiredOrProcessed("CONFIRMED");
            return;
          }
        }
      } catch (err) {
        console.error("Polling status error:", err);
      }
      // Wait 1.5 seconds between status checks
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }

    // Fallback if webhook delayed
    window.location.href = "/my-bookings/";
  }

  payBtn.addEventListener("click", async () => {
    payBtn.disabled = true;
    payBtn.textContent = "Preparing Razorpay...";

    try {
      const orderRes = await SlotBookAPI.request("/api/payments/create-order/", {
        method: "POST",
        body: { booking_id: bookingId },
      });

      const orderData = await orderRes.json();
      if (!orderRes.ok) {
        showAlert(orderData.booking || orderData.detail || "Unable to initiate payment.");
        payBtn.disabled = false;
        payBtn.textContent = "💳 Pay Now with Razorpay";
        return;
      }

      const user = SlotBookAPI.getUser() || {};
      const options = {
        key: orderData.key_id,
        amount: orderData.amount,
        currency: orderData.currency,
        name: "SlotBook Platform",
        description: `Booking #${bookingId}`,
        order_id: orderData.order_id,
        prefill: {
          name: `${user.first_name || ""} ${user.last_name || ""}`.trim() || user.username,
          email: user.email || "",
        },
        theme: {
          color: "#2563eb",
        },
        handler: async function (response) {
          // Do not assume confirmed: poll the booking status until webhook confirms
          await pollBookingConfirmation();
        },
        modal: {
          ondismiss: function () {
            payBtn.disabled = false;
            payBtn.textContent = "💳 Pay Now with Razorpay";
          },
        },
      };

      const rzp = new Razorpay(options);
      rzp.open();
    } catch (err) {
      showAlert("Error communicating with Razorpay.");
      payBtn.disabled = false;
      payBtn.textContent = "💳 Pay Now with Razorpay";
    }
  });

  cancelBtn.addEventListener("click", async () => {
    if (confirm("Are you sure you want to release this slot?")) {
      try {
        await SlotBookAPI.request(`/api/bookings/${bookingId}/cancel/`, {
          method: "POST",
        });
        window.location.href = "/";
      } catch (err) {
        showAlert("Error cancelling booking.");
      }
    }
  });

  loadBooking();
});
