// OABS front-end helpers: countdown timers and live price polling.

function formatLeft(ms) {
  if (ms <= 0) return "Ended";
  const s = Math.floor(ms / 1000);
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
        m = Math.floor((s % 3600) / 60), sec = s % 60;
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m ${sec}s`;
  return `${m}m ${sec}s`;
}

function tickTimers() {
  document.querySelectorAll("[data-end]").forEach(el => {
    const end = new Date(el.dataset.end);
    el.textContent = formatLeft(end - new Date());
  });
}
tickTimers();
setInterval(tickTimers, 1000);

// Auction page: poll the JSON endpoint so other users' bids appear without reload
function startLivePrice(auctionId) {
  const priceEl = document.getElementById("live-price");
  if (!priceEl) return;
  async function refresh() {
    try {
      const r = await fetch(`/api/auction/${auctionId}`);
      if (!r.ok) return;
      const a = await r.json();
      if (priceEl.textContent !== a.current_price_text) {
        priceEl.textContent = a.current_price_text;
        priceEl.classList.add("flash-price");
        setTimeout(() => priceEl.classList.remove("flash-price"), 1200);
      }
      const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
      set("live-bids", a.bid_count);
      set("live-min", a.min_next_bid_text);
      const amt = document.getElementById("bid-amount");
      if (amt && Number(amt.value) < a.min_next_bid) { amt.min = a.min_next_bid; amt.placeholder = a.min_next_bid; }
      if (a.status === "CLOSED" || a.status === "CANCELLED") setTimeout(() => location.reload(), 800);
    } catch (e) { /* ignore network hiccups */ }
  }
  setInterval(refresh, 5000);
}

// confirm dialogs for destructive buttons
document.addEventListener("submit", e => {
  const msg = e.target.dataset.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
});

// auction form: show reserve price only for RESERVE auctions
const typeSel = document.getElementById("auction_type");
if (typeSel) {
  const toggle = () => {
    document.getElementById("reserve-wrap").style.display = typeSel.value === "RESERVE" ? "block" : "none";
  };
  typeSel.addEventListener("change", toggle);
  toggle();
}
