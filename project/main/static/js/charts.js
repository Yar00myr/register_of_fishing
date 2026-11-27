(() => {
  const root = document.querySelector("[data-charts]");
  const dataEl = document.getElementById("chart-data");
  const canvas = document.getElementById("mainChart");
  if (!root || !dataEl || !canvas || typeof Chart === "undefined") return;

  const data = JSON.parse(dataEl.textContent);
  const empty = root.querySelector(".chart-empty");
  const tabs = root.querySelectorAll(".chart-tab");
  const PALETTE = ["#0d6efd", "#0a9396", "#fbbf24", "#e76f51", "#8e7dff", "#2a9d8f", "#f472b6", "#94a3b8"];

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const kg = (v) => `${Number(v).toFixed(2)} kg`;

  function baseOptions() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 600 },
      plugins: { legend: { labels: { color: css("--text-primary"), usePointStyle: true } } },
    };
  }

  function axes(extra = {}) {
    const grid = { color: css("--border") };
    const ticks = { color: css("--text-muted"), precision: 0 };
    return {
      x: { grid, ticks, ...(extra.x || {}) },
      y: { grid, ticks, beginAtZero: true, ...(extra.y || {}) },
    };
  }

  function gradient(ctx, color) {
    const g = ctx.createLinearGradient(0, 0, 0, canvas.parentElement.clientHeight);
    g.addColorStop(0, color + "66");
    g.addColorStop(1, color + "00");
    return g;
  }

  const builders = {
    fish() {
      const d = data.fish;
      if (!d.labels.length) return null;
      return {
        type: "doughnut",
        data: {
          labels: d.labels,
          datasets: [{
            data: d.fish,
            backgroundColor: d.labels.map((_, i) => PALETTE[i % PALETTE.length]),
            borderColor: css("--bg-card"),
            borderWidth: 3,
            hoverOffset: 10,
          }],
        },
        options: {
          ...baseOptions(),
          cutout: "62%",
          plugins: {
            ...baseOptions().plugins,
            legend: { position: "right", labels: { color: css("--text-primary"), usePointStyle: true } },
            tooltip: {
              callbacks: {
                label: (c) => ` ${c.label}: ${c.parsed} fish · ${kg(d.weight[c.dataIndex])}`,
              },
            },
          },
        },
      };
    },

    months() {
      const d = data.months;
      if (!d.labels.length) return null;
      return {
        type: "bar",
        data: {
          labels: d.labels,
          datasets: [
            { label: "Fish", data: d.fish, backgroundColor: css("--stat-fish"), borderRadius: 8 },
            { label: "Trips", data: d.trips, backgroundColor: css("--stat-trips"), borderRadius: 8 },
          ],
        },
        options: { ...baseOptions(), scales: axes() },
      };
    },

    weight(ctx) {
      const d = data.months;
      if (!d.labels.length) return null;
      const color = css("--stat-weight");
      return {
        type: "line",
        data: {
          labels: d.labels,
          datasets: [{
            label: "Total weight, kg (cumulative)",
            data: d.cumulative,
            borderColor: color,
            backgroundColor: gradient(ctx, color),
            fill: true,
            tension: 0.35,
            pointRadius: 5,
            pointHoverRadius: 7,
            pointBackgroundColor: color,
          }],
        },
        options: {
          ...baseOptions(),
          plugins: {
            ...baseOptions().plugins,
            tooltip: {
              callbacks: {
                label: (c) => ` Total: ${kg(c.parsed.y)}`,
                afterLabel: (c) => ` This month: ${kg(d.weight[c.dataIndex])}`,
              },
            },
          },
          scales: axes({ y: { ticks: { color: css("--text-muted"), precision: 1 } } }),
        },
      };
    },

    countries() {
      const d = data.countries;
      if (!d.labels.length) return null;
      return {
        type: "bar",
        data: {
          labels: d.labels,
          datasets: [
            { label: "Fish", data: d.fish, backgroundColor: css("--stat-fish"), borderRadius: 8 },
            { label: "Trips", data: d.trips, backgroundColor: css("--stat-trips"), borderRadius: 8 },
          ],
        },
        options: { ...baseOptions(), indexAxis: "y", scales: axes() },
      };
    },
  };

  let chart = null;
  let current = "fish";

  function render() {
    if (chart) chart.destroy();
    const config = builders[current](canvas.getContext("2d"));
    empty.classList.toggle("d-none", config !== null);
    canvas.classList.toggle("d-none", config === null);
    chart = config ? new Chart(canvas, config) : null;
  }

  tabs.forEach((tab) =>
    tab.addEventListener("click", () => {
      current = tab.dataset.chart;
      tabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", String(active));
      });
      render();
    })
  );

  new MutationObserver(render).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });

  render();
})();