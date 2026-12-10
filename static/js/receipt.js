document.addEventListener("DOMContentLoaded", async () => {
  const meta = document.getElementById("receipt-meta");
  if (!meta) return;
  const bookingId = meta.dataset.bookingId;
  const alertBox = document.getElementById("receipt-alert");

  try {
    const res = await SlotBookAPI.request(`/api/payments/receipt/${bookingId}/`);
    if (res.status === 401) {
      window.location.href = "/login/";
      return;
    }
    const data = await res.json();
    if (!res.ok) {
      alertBox.textContent = data.booking || data.booking_id || data.detail || "Receipt unavailable.";
      alertBox.style.display = "block";
      return;
    }

    document.getElementById("rcpt-number").textContent = data.receipt_number;
    document.getElementById("rcpt-booking-ref").textContent = data.booking_reference;
    document.getElementById("rcpt-txn-id").textContent = data.transaction_id;
    document.getElementById("rcpt-customer").textContent = `${data.customer_name} (${data.customer_email})`;
    document.getElementById("rcpt-venue").textContent = `${data.venue_name} - ${data.venue_location}`;
    document.getElementById("rcpt-slot").textContent = new Date(data.slot_start).toLocaleString([], {
      dateStyle: "medium",
      timeStyle: "short",
    });
    document.getElementById("rcpt-method").textContent = data.payment_method;
    document.getElementById("rcpt-paid-at").textContent = new Date(data.paid_at).toLocaleString([], {
      dateStyle: "medium",
      timeStyle: "short",
    });
    document.getElementById("rcpt-amount").textContent = `${data.currency} ${data.amount}`;
    document.getElementById("rcpt-download-btn").href = `/api/payments/receipt/${bookingId}/download/`;
  } catch (err) {
    alertBox.textContent = "Error loading receipt.";
    alertBox.style.display = "block";
  }
});
