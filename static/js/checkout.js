/**
 * Checkout & 10:00 Countdown Timer Logic with Internal Mock Payment Gateway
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

  const gatewayCard = document.getElementById("payment-gateway-card");
  const processingCard = document.getElementById("payment-processing-card");
  const successCard = document.getElementById("payment-success-card");
  const failureCard = document.getElementById("payment-failure-card");
  const retryBtn = document.getElementById("retry-payment-btn");

  let timerInterval = null;
  let expiresAt = null;
  let expectedAmount = null;

  function showAlert(msg) {
    if (!alertBox) return;
    alertBox.textContent = msg;
    alertBox.style.display = "block";
  }

  function hideAlert() {
    if (alertBox) alertBox.style.display = "none";
  }

  // Toggle method details UI
  document.querySelectorAll('input[name="payment_method"]').forEach((radio) => {
    radio.addEventListener("change", (e) => {
      document.getElementById("method-upi").style.display = e.target.value === "UPI" ? "block" : "none";
      document.getElementById("method-card").style.display = e.target.value === "CARD" ? "block" : "none";
      document.getElementById("method-netbanking").style.display = e.target.value === "NET_BANKING" ? "block" : "none";
      document.getElementById("method-wallet").style.display = e.target.value === "WALLET" ? "block" : "none";
    });
  });

  async function loadBooking() {
    try {
      const res = await SlotBookAPI.request("/api/payments/mock/initiate/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ booking_id: parseInt(bookingId, 10) }),
      });

      if (res.status === 401) {
        window.location.href = "/login/";
        return;
      }

      const data = await res.json();
      if (!res.ok) {
        showAlert(data.booking || data.booking_id || data.detail || "Unable to load checkout details.");
        payBtn.disabled = true;
        return;
      }

      expectedAmount = data.amount;
      document.getElementById("summary-ref").textContent = data.booking_reference;
      document.getElementById("summary-venue").textContent = data.venue_name;
      const start = new Date(data.slot_start).toLocaleString([], {
        dateStyle: "medium",
        timeStyle: "short",
      });
      document.getElementById("summary-time").textContent = start;
      document.getElementById("summary-customer").textContent = data.customer_name;
      document.getElementById("summary-price").textContent = `₹${data.amount}`;

      expiresAt = new Date(data.expires_at).getTime();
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
      handleExpired();
      return;
    }

    const minutes = Math.floor(remaining / 60000);
    const seconds = Math.floor((remaining % 60000) / 1000);
    countdownDisplay.textContent = `${minutes.toString().padStart(2, "0")}:${seconds
      .toString()
      .padStart(2, "0")}`;
  }

  function handleExpired() {
    if (timerInterval) clearInterval(timerInterval);
    countdownDisplay.textContent = "00:00";
    countdownSubtext.textContent = "Slot Hold Expired. The slot has been released.";
    document.getElementById("summary-status").textContent = "EXPIRED";
    document.getElementById("summary-status").className = "badge badge-expired";
    payBtn.disabled = true;
    payBtn.textContent = "Slot Expired";
    if (retryBtn) retryBtn.disabled = true;
    cancelBtn.textContent = "Back to Venues";
    cancelBtn.onclick = () => (window.location.href = "/");
  }

  if (payBtn) {
    payBtn.addEventListener("click", async () => {
      hideAlert();
      const methodEl = document.querySelector('input[name="payment_method"]:checked');
      const outcomeEl = document.querySelector('input[name="simulate_outcome"]:checked');
      const paymentMethod = methodEl ? methodEl.value : "UPI";
      const simulateOutcome = outcomeEl ? outcomeEl.value : "SUCCESS";

      gatewayCard.style.display = "none";
      processingCard.style.display = "block";

      // Brief simulated processing delay for realistic UX
      await new Promise((r) => setTimeout(r, 800));

      try {
        const res = await SlotBookAPI.request("/api/payments/mock/process/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            booking_id: parseInt(bookingId, 10),
            payment_method: paymentMethod,
            simulate_outcome: simulateOutcome,
            amount: expectedAmount,
          }),
        });

        const contentType = res.headers.get("content-type") || "";
        if (!contentType.includes("application/json")) {
          processingCard.style.display = "none";
          gatewayCard.style.display = "block";
          showAlert(`Server error (${res.status}). Make sure database migrations are applied (python manage.py makemigrations payments && python manage.py migrate).`);
          return;
        }

        const data = await res.json();
        processingCard.style.display = "none";

        if (res.ok && data.status === "SUCCESS") {
          if (timerInterval) clearInterval(timerInterval);
          document.getElementById("summary-status").textContent = "CONFIRMED";
          document.getElementById("summary-status").className = "badge badge-confirmed";
          document.getElementById("success-txn-id").textContent = data.transaction_id;
          document.getElementById("success-booking-ref").textContent = data.booking_reference;
          document.getElementById("success-amount").textContent = `₹${data.amount} (${data.payment_method})`;
          document.getElementById("view-receipt-link").href = `/receipt/${bookingId}/`;
          successCard.style.display = "block";
        } else if (data.status === "FAILED") {
          document.getElementById("failure-message").textContent = data.message || "Simulated payment failed.";
          document.getElementById("failure-txn-id").textContent = data.transaction_id || "-";
          failureCard.style.display = "block";
        } else {
          gatewayCard.style.display = "block";
          showAlert(data.booking || data.amount || data.detail || "Payment could not be processed.");
        }
      } catch (err) {
        processingCard.style.display = "none";
        gatewayCard.style.display = "block";
        showAlert("Network error while processing simulated payment.");
      }
    });
  }

  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      failureCard.style.display = "none";
      gatewayCard.style.display = "block";
    });
  }

  if (cancelBtn) {
    cancelBtn.addEventListener("click", async () => {
      if (!confirm("Release this slot hold?")) return;
      try {
        const res = await SlotBookAPI.request(`/api/bookings/${bookingId}/cancel/`, {
          method: "POST",
        });
        if (res.ok) {
          window.location.href = "/my-bookings/";
        } else {
          const contentType = res.headers.get("content-type") || "";
        if (!contentType.includes("application/json")) {
          processingCard.style.display = "none";
          gatewayCard.style.display = "block";
          showAlert(`Server error (${res.status}). Make sure database migrations are applied (python manage.py makemigrations payments && python manage.py migrate).`);
          return;
        }

        const data = await res.json();
          showAlert(data.detail || "Could not cancel hold.");
        }
      } catch (err) {
        showAlert("Error cancelling hold.");
      }
    });
  }

  loadBooking();
});
