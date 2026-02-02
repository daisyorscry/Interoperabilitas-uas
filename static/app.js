const FAVORITE_KEY = "skysnap:favorites";

const getFavorites = () => {
  try {
    const raw = localStorage.getItem(FAVORITE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (err) {
    return [];
  }
};

const saveFavorites = (items) => {
  localStorage.setItem(FAVORITE_KEY, JSON.stringify(items));
};

const renderFavorites = () => {
  const container = document.getElementById("favorites");
  if (!container) return;

  const unitSelect = document.querySelector("select[name='unit']");
  const unit = unitSelect ? unitSelect.value : "metric";
  const favorites = getFavorites();

  container.innerHTML = "";
  if (!favorites.length) {
    const empty = document.createElement("p");
    empty.className = "text-sm text-slate-400";
    empty.textContent = "No favorites yet.";
    container.appendChild(empty);
    return;
  }

  favorites.forEach((city) => {
    const link = document.createElement("a");
    link.href = `/weather?city=${encodeURIComponent(city)}&unit=${unit}`;
    link.className =
      "rounded-full border border-white/15 px-3 py-1 text-sm text-slate-200 hover:border-white/40";
    link.textContent = city;
    container.appendChild(link);
  });
};

const setupFavorites = () => {
  const addButton = document.querySelector("[data-favorite]");
  if (!addButton) return;

  addButton.addEventListener("click", () => {
    const city = addButton.dataset.favorite;
    if (!city) return;
    const favorites = getFavorites();
    if (!favorites.includes(city)) {
      favorites.unshift(city);
      saveFavorites(favorites.slice(0, 8));
    }
    renderFavorites();
  });
};

const buildHourlyChart = () => {
  const chartEl = document.getElementById("hourlyChart");
  if (!chartEl || !window.__WEATHER__ || !window.__WEATHER__.hourly) return;
  if (!window.Chart) return;

  const data = window.__WEATHER__.hourly;
  const unit = window.__WEATHER__.unit === "imperial" ? "°F" : "°C";

  const labels = data.map((row) => {
    if (!row.time) return "";
    const parts = row.time.split("T");
    return parts.length > 1 ? parts[1] : row.time;
  });

  const temps = data.map((row) => row.temperature);
  const feels = data.map((row) => row.apparent);

  new Chart(chartEl, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `Temperature (${unit})`,
          data: temps,
          borderColor: "#fbbf24",
          backgroundColor: "rgba(251, 191, 36, 0.2)",
          tension: 0.4,
          fill: true,
        },
        {
          label: `Feels like (${unit})`,
          data: feels,
          borderColor: "#38bdf8",
          backgroundColor: "rgba(56, 189, 248, 0.15)",
          tension: 0.4,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: "#e2e8f0" } },
      },
      scales: {
        x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(148, 163, 184, 0.15)" } },
        y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(148, 163, 184, 0.15)" } },
      },
    },
  });
};

const initRadarMap = async () => {
  const mapEl = document.getElementById("radarMap");
  if (!mapEl || !window.L || !window.__WEATHER__ || !window.__WEATHER__.location) return;

  const { lat, lon } = window.__WEATHER__.location;
  const map = L.map(mapEl, { zoomControl: true }).setView([lat, lon], 6);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  const timestampEl = document.getElementById("radarTimestamp");
  if (timestampEl) timestampEl.textContent = "Loading radar frame...";

  try {
    const response = await fetch("https://api.rainviewer.com/public/weather-maps.json");
    if (!response.ok) throw new Error("Radar API unavailable");
    const data = await response.json();
    const frames = data?.radar?.past || [];
    if (!frames.length) throw new Error("No radar frames");

    const latest = frames[frames.length - 1];
    const host = data.host || "https://tilecache.rainviewer.com";
    const radarUrl = `${host}${latest.path}/256/{z}/{x}/{y}/2/1_1.png`;

    L.tileLayer(radarUrl, {
      maxZoom: 7,
      opacity: 0.6,
      zIndex: 10,
    }).addTo(map);

    if (timestampEl) {
      const date = new Date(latest.time * 1000);
      timestampEl.textContent = `Radar frame: ${date.toLocaleString("en-US")}`;
    }
  } catch (err) {
    if (timestampEl) timestampEl.textContent = "Radar unavailable right now.";
  }
};

const setupAutocomplete = (inputId, listId, options = {}) => {
  const input = document.getElementById(inputId);
  const list = document.getElementById(listId);
  if (!input || !list) return;

  let debounceId = null;

  const hideList = () => {
    list.classList.add("hidden");
    list.innerHTML = "";
  };

  const renderList = (items) => {
    if (!items.length) {
      hideList();
      return;
    }
    list.innerHTML = "";
    items.forEach((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.city = item.name || "";
      button.className =
        "flex w-full items-start gap-2 px-4 py-3 text-left hover:bg-white/5";
      const primary = document.createElement("span");
      primary.className = "font-semibold";
      primary.textContent = item.name || "Unknown";
      const secondary = document.createElement("span");
      secondary.className = "text-slate-400";
      const parts = [item.admin1, item.country].filter(Boolean);
      secondary.textContent = parts.length ? `(${parts.join(", ")})` : "";
      button.appendChild(primary);
      button.appendChild(secondary);
      list.appendChild(button);
    });
    list.classList.remove("hidden");
  };

  const fetchSuggestions = async (query) => {
    if (query.length < 2) {
      hideList();
      return;
    }
    try {
      const response = await fetch(`/api/geocode?q=${encodeURIComponent(query)}`);
      if (!response.ok) throw new Error("Autocomplete error");
      const data = await response.json();
      renderList(data.results || []);
    } catch (err) {
      hideList();
    }
  };

  input.addEventListener("input", (event) => {
    const raw = event.target.value;
    const value = options.extract ? options.extract(raw) : raw.trim();
    clearTimeout(debounceId);
    debounceId = setTimeout(() => fetchSuggestions(value), 150);
  });

  input.addEventListener("blur", () => {
    setTimeout(() => hideList(), 150);
  });

  input.addEventListener("focus", () => {
    const raw = input.value;
    const value = options.extract ? options.extract(raw) : raw.trim();
    if (value.length >= 2) fetchSuggestions(value);
  });

  list.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-city]");
    if (!button) return;
    const city = button.dataset.city || "";
    if (options.insert) {
      input.value = options.insert(input.value, city);
    } else {
      input.value = city;
    }
    hideList();
    input.focus();
  });

};

document.addEventListener("DOMContentLoaded", () => {
  renderFavorites();
  setupFavorites();
  buildHourlyChart();
  initRadarMap();
  setupAutocomplete("city", "citySuggestions");
  setupAutocomplete("compareCities", "compareSuggestions", {
    extract: (value) => {
      const parts = value.split(",");
      return parts[parts.length - 1].trim();
    },
    insert: (value, city) => {
      const parts = value.split(",");
      parts[parts.length - 1] = ` ${city}`;
      return parts
        .map((part, index) => (index === 0 ? part.trim() : part.trim()))
        .filter(Boolean)
        .join(", ");
    },
  });
  const unitSelect = document.querySelector("select[name='unit']");
  if (unitSelect) {
    const compareUnit = document.querySelector("form[action='/compare'] input[name='unit']");
    unitSelect.addEventListener("change", () => {
      renderFavorites();
      if (compareUnit) compareUnit.value = unitSelect.value;
    });
  }
});
