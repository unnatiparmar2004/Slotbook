document.addEventListener("DOMContentLoaded", async () => {
  const loading = document.getElementById("history-loading");
  const empty = document.getElementById("history-empty");
  const table = document.getElementById("history-table");
  const tbody = document.getElementById("history-tbody");
  const alertBox = document.getElementById("history-alert");

  try {
    const res = await SlotBookAPI.request("/api/payments/history/");
    if (res.status === 401) {
      window.location.href = "/login/";
      return;
    }

    const data = await res.json();
    loading.style.display = "none";

    const items = data.results || [];
    if (items.length === 0) {
      empty.style.display = "block";
      return;
    }

    table.style.display = "table";
    tbody.innerHTML = items
      .map((p) => {
        const dateStr = new Date(p.paid_at || p.created_at).toLocaleString([], {
          dateStyle: "medium",
          timeStyle: "short",
        });
        const isSuccess = p.status === "SUCCESS" || p.status === "CAPTURED";
        const badgeClass = isSuccess
          ? "badge-confirmed"
          : p.status === "FAILED"
          ? "badge-expired"
          : "badge-pending";
        const receiptCell = isSuccess
          ? `<a href="/receipt/${p.booking_id}/" class="btn btn-secondary" style="padding: 0.3rem 0.65rem; font-size: 0.8rem;">View Receipt</a>`
          : `<span style="color: var(--text-muted); font-size: 0.85rem;">-</span>`;

        return `
          <tr>
            <td style="font-family: monospace; font-size: 0.85rem;">${p.transaction_id}</td>
            <td style="font-family: monospace; font-size: 0.85rem;">${p.booking_reference}</td>
            <td>${p.venue_name}</td>
            <td>${p.payment_method}</td>
            <td style="font-weight: 600;">₹${p.amount}</td>
            <td>${dateStr}</td>
            <td><span class="badge ${badgeClass}">${p.status}</span></td>
            <td>${receiptCell}</td>
          </tr>
        `;
      })
      .join("");
  } catch (err) {
    loading.style.display = "none";
    alertBox.textContent = "Failed to load payment history.";
    alertBox.style.display = "block";
  }
});
