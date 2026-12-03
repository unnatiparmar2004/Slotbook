/**
 * Venues Explorer (Search, Filter, Pagination)
 */
document.addEventListener("DOMContentLoaded", () => {
  let currentPage = 1;
  const filterForm = document.getElementById("venues-filter-form");
  const container = document.getElementById("venues-container");
  const loading = document.getElementById("venues-loading");
  const empty = document.getElementById("venues-empty");
  const prevBtn = document.getElementById("prev-page-btn");
  const nextBtn = document.getElementById("next-page-btn");
  const pageIndicator = document.getElementById("page-indicator");

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  async function loadVenues(page = 1) {
    currentPage = page;
    container.innerHTML = "";
    empty.style.display = "none";
    loading.style.display = "block";

    const search = document.getElementById("filter-search").value.trim();
    const category = document.getElementById("filter-category").value;
    const maxPrice = document.getElementById("filter-max-price").value;

    const params = new URLSearchParams({ page });
    if (search) params.append("search", search);
    if (category) params.append("category", category);
    if (maxPrice) params.append("max_price", maxPrice);

    try {
      const res = await SlotBookAPI.request(`/api/venues/?${params.toString()}`);
      const data = await res.json();
      loading.style.display = "none";

      const venues = data.results || (Array.isArray(data) ? data : []);

      if (venues.length === 0) {
        empty.style.display = "block";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        pageIndicator.textContent = `Page ${page}`;
        return;
      }

      venues.forEach((venue) => {
        const card = document.createElement("div");
        card.className = "venue-card";

        const topSection = document.createElement("div");

        const catSpan = document.createElement("span");
        catSpan.className = "venue-category";
        catSpan.textContent = venue.category || "General";

        const title = document.createElement("h3");
        title.className = "venue-name";
        title.textContent = venue.name;

        const loc = document.createElement("p");
        loc.className = "venue-location";
        loc.textContent = `📍 ${venue.location}`;

        const desc = document.createElement("p");
        desc.style.fontSize = "0.875rem";
        desc.style.color = "var(--text-muted)";
        desc.style.marginBottom = "1rem";
        desc.textContent = venue.description || "No description provided.";

        topSection.appendChild(catSpan);
        topSection.appendChild(title);
        topSection.appendChild(loc);
        topSection.appendChild(desc);

        const bottomSection = document.createElement("div");

        const priceRow = document.createElement("div");
        priceRow.style.display = "flex";
        priceRow.style.justifyContent = "space-between";
        priceRow.style.alignItems = "baseline";
        priceRow.style.marginBottom = "0.75rem";

        const priceSpan = document.createElement("span");
        priceSpan.className = "venue-price";
        priceSpan.textContent = `₹${venue.price_per_slot}`;

        const perSlotSpan = document.createElement("span");
        perSlotSpan.style.fontSize = "0.8rem";
        perSlotSpan.style.color = "var(--text-muted)";
        perSlotSpan.textContent = "per slot";

        priceRow.appendChild(priceSpan);
        priceRow.appendChild(perSlotSpan);

        const bookLink = document.createElement("a");
        bookLink.href = `/venues/${venue.id}/`;
        bookLink.className = "btn btn-primary";
        bookLink.style.width = "100%";
        bookLink.textContent = "View Slots & Book";

        bottomSection.appendChild(priceRow);
        bottomSection.appendChild(bookLink);

        card.appendChild(topSection);
        card.appendChild(bottomSection);
        container.appendChild(card);
      });

      prevBtn.disabled = !data.previous;
      nextBtn.disabled = !data.next;
      pageIndicator.textContent = `Page ${page}`;
    } catch (err) {
      loading.style.display = "none";
      empty.textContent = "Error loading venues. Please try again.";
      empty.style.display = "block";
    }
  }

  if (filterForm) {
    filterForm.addEventListener("submit", (e) => {
      e.preventDefault();
      loadVenues(1);
    });
  }

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      if (currentPage > 1) loadVenues(currentPage - 1);
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      loadVenues(currentPage + 1);
    });
  }

  loadVenues(1);
});
