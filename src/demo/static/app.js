"use strict";

const element = (id) => document.getElementById(id);
const controls = {
  case: element("case"),
  primary: element("primary"),
  comparison: element("comparison"),
  segment: element("segment"),
  start: element("start"),
  end: element("end"),
  spectrum: element("spectrum"),
};
const results = element("results");
const message = element("message");
const pngButtons = [element("time-png"), element("frequency-png")];
const number = new Intl.NumberFormat("vi-VN", { maximumSignificantDigits: 4 });
const duration = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });
const seriesStyle = {
  raw: { color: "#ad5329", width: 1.0 },
  truth: { color: "#087e69", width: 2.0, dash: "dot" },
  primary: { color: "#2457cb", width: 1.75 },
  comparison: { color: "#7c479c", width: 1.55 },
};

let catalog;
let view;
let activeRequest;
let presets = [];

function setMessage(text = "", isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
  message.hidden = !text;
}

function setBusy(busy) {
  results.setAttribute("aria-busy", String(busy));
  pngButtons.forEach((button) => { button.disabled = busy || !view; });
}

async function fetchJSON(url, signal) {
  const response = await fetch(url, { signal, cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function fillSelect(select, items, preferred, fallback) {
  const options = items.map(({ id, label, disabled }) => {
    const option = new Option(label, id);
    option.disabled = Boolean(disabled);
    return option;
  });
  select.replaceChildren(...options);
  const selection = [preferred, fallback]
    .map((id) => options.find((option) => option.value === id && !option.disabled))
    .find(Boolean) || options.find((option) => !option.disabled);
  if (selection) select.value = selection.value;
  select.disabled = !selection;
}

function profileOptions() {
  return catalog.profiles.map((profile) => {
    const available = profile.cases === null || profile.cases.includes(controls.case.value);
    return {
      id: profile.id,
      label: available ? profile.label : `${profile.label} · Chưa có kết quả`,
      disabled: !available,
    };
  });
}

function setComparison(preferred) {
  const options = profileOptions().map((option) => ({
    ...option, disabled: option.disabled || option.id === controls.primary.value,
  }));
  fillSelect(controls.comparison, [{ id: "", label: "Chỉ xem A" }, ...options], preferred, "");
}

function setProfiles(primary, comparison) {
  const options = profileOptions();
  const firstAvailable = options.find((option) => !option.disabled);
  fillSelect(
    controls.primary,
    [{ id: "", label: "Tín hiệu gốc" }, ...options],
    primary,
    firstAvailable?.id,
  );
  setComparison(comparison);
}

function textNode(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function renderMetrics(data) {
  const cards = data.scores.map((score) => {
    const card = document.createElement("div");
    card.className = `metric ${score.role}`;
    const values = document.createElement("div");
    values.className = "metric-values";
    values.append(
      textNode("strong", number.format(score.rmse)),
      textNode("span", `${data.unit} RMSE`),
    );
    if (score.role !== "raw") {
      const sign = score.delta_snr_db >= 0 ? "+" : "";
      values.append(textNode(
        "span",
        `${sign}${duration.format(score.delta_snr_db)} dB ΔSNR`,
        score.delta_snr_db >= 0 ? "positive" : "negative",
      ));
    }
    card.append(textNode("div", score.label, "metric-name"), values);
    return card;
  });
  element("metrics").replaceChildren(...cards);
}

function updatePresets(data) {
  presets = [
    { id: "all", label: "Toàn bản ghi", start: 0, end: data.duration },
    { id: "first", label: "Giây đầu", start: 0, end: Math.min(1, data.duration) },
    ...data.segments.map((segment, index) => ({
      ...segment, id: String(index), label: `${segment.name} · ${duration.format(segment.start)} s`,
    })),
  ];
  const match = presets.find((preset) => (
    Math.abs(preset.start - data.window.start) < 0.5 / data.fs
    && Math.abs(preset.end - data.window.end) < 0.5 / data.fs
  ));
  fillSelect(controls.segment, [{ id: "", label: "Tùy chỉnh" }, ...presets], match?.id || "");
  controls.start.value = data.window.start;
  controls.end.value = data.window.end;
  controls.start.max = data.duration;
  controls.end.max = data.duration;
}

function chartTraces(data, domain) {
  return data.traces.filter((trace) => trace[domain]?.x.length).map((trace) => ({
    ...trace[domain],
    name: trace.label,
    type: "scatter",
    mode: trace[domain].x.length === 1 ? "markers" : "lines",
    line: seriesStyle[trace.role],
    marker: { color: seriesStyle[trace.role].color },
    opacity: trace.role === "raw" ? 0.67 : 1,
    hovertemplate: domain === "time"
      ? `%{x:.4f} s<br>%{y:.5g} ${data.unit}<extra>%{fullData.name}</extra>`
      : "%{x:.1f} Hz<br>%{y:.2f} dB<extra>%{fullData.name}</extra>",
  }));
}

function chartLayout(data, domain) {
  const isTime = domain === "time";
  const axes = { gridcolor: "#e6ecf6", zeroline: false, linecolor: "#c0cde0", automargin: true };
  const shapes = isTime ? [] : data.bands.map(({ low, high }) => ({
    type: low === high ? "line" : "rect",
    xref: "x",
    yref: "paper",
    x0: low,
    x1: high,
    y0: 0,
    y1: 1,
    fillcolor: "rgba(75, 124, 230, 0.13)",
    line: { width: low === high ? 1.3 : 0, color: "#8eaeec" },
    layer: "below",
  }));
  return {
    autosize: true,
    paper_bgcolor: "#fff",
    plot_bgcolor: "#fff",
    margin: { t: 24, l: 64, r: 20, b: 75 },
    font: { family: "Inter, system-ui, sans-serif", size: 13, color: "#34445f" },
    xaxis: { ...axes, title: { text: isTime ? "Thời gian (s)" : "Tần số (Hz)" } },
    yaxis: { ...axes, title: { text: isTime ? data.unit : `dB re (${data.unit})²/Hz` } },
    legend: { orientation: "h", x: 0, y: -0.23, font: { size: 12 } },
    shapes,
    hovermode: "closest",
    uirevision: `${data.case}/${data.axis}/${data.window.start}/${data.window.end}/${domain}/${data.spectrum}`,
  };
}

async function render(data) {
  view = data;
  results.hidden = false;
  element("recording").textContent = [
    data.case, `${number.format(data.fs)} Hz`, `${number.format(data.window.samples)} mẫu`,
    `${duration.format(data.duration)} s`, data.version && `v${data.version}`,
  ].filter(Boolean).join(" · ");
  const quantity = data.axis.startsWith("gyro") ? "Gyro" : "Gia tốc";
  element("time-context").textContent = `${quantity} ${data.axis.at(-1).toUpperCase()} · ${duration.format(data.window.start)}–${duration.format(data.window.end)} s`;
  controls.spectrum.options[0].disabled = !data.truth;
  controls.spectrum.value = data.spectrum;
  updatePresets(data);
  renderMetrics(data);
  const plotOptions = {
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["toImage", "select2d", "lasso2d"],
  };
  await Promise.all([
    Plotly.react("time-chart", chartTraces(data, "time"), chartLayout(data, "time"), plotOptions),
    Plotly.react("frequency-chart", chartTraces(data, "frequency"), chartLayout(data, "frequency"), plotOptions),
  ]);
}

async function refreshView({ resetWindow = false, range } = {}) {
  if (!controls.case.value) return;
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;
  const sensor = document.querySelector('input[name="sensor"]:checked').value;
  const axis = document.querySelector('input[name="axis"]:checked').value;
  const params = new URLSearchParams({
    case: controls.case.value,
    axis: `${sensor}_${axis}`,
    primary: controls.primary.value,
    comparison: controls.comparison.value,
    spectrum: controls.spectrum.value,
  });
  const window = range || (view?.case === controls.case.value && !resetWindow ? view.window : null);
  if (window) {
    params.set("start", window.start);
    params.set("end", window.end);
  }
  setBusy(true);
  setMessage("Đang dựng đồ thị…");
  try {
    const data = await fetchJSON(`/api/view?${params}`, request.signal);
    if (request.signal.aborted) return;
    await render(data);
    if (!request.signal.aborted) {
      setMessage(data.truth ? "" : "Bản ghi chỉ có dữ liệu đầu vào. Thêm file truth để tính RMSE và ΔSNR.");
    }
  } catch (error) {
    if (!request.signal.aborted) setMessage(error.message, true);
  } finally {
    if (activeRequest === request) setBusy(false);
  }
}

async function loadCatalog() {
  const reload = element("reload");
  reload.disabled = true;
  setMessage("Đang đọc danh sách bản ghi…");
  try {
    const previous = catalog ? {
      case: controls.case.value, primary: controls.primary.value, comparison: controls.comparison.value,
    } : {};
    catalog = await fetchJSON("/api/catalog");
    if (!catalog.cases.length) {
      element("controls").hidden = true;
      results.hidden = true;
      setMessage("Chưa có bản ghi IMU. Sinh dữ liệu baseline hoặc chạy demo với --data-dir trỏ đến thư mục có file *_input.npz.");
      return;
    }
    fillSelect(
      controls.case,
      catalog.cases.map((id) => ({ id, label: id })),
      previous.case,
      catalog.default_case,
    );
    setProfiles(previous.primary ?? catalog.default_profile, previous.comparison ?? catalog.comparison_profile);
    element("controls").hidden = false;
    await refreshView();
  } catch (error) {
    setMessage(error.message, true);
  } finally {
    reload.disabled = false;
  }
}

async function exportPNG(domain) {
  if (!view) return;
  const caseName = view.case.replace(/[^a-zA-Z0-9_-]/g, "_");
  try {
    await Plotly.downloadImage(element(`${domain}-chart`), {
      format: "png",
      width: 1350,
      height: 680,
      scale: 2,
      filename: `${caseName}_${view.axis}_${domain}_${view.window.start}-${view.window.end}s`,
    });
  } catch (error) {
    setMessage(`Lỗi khi xuất PNG. ${error.message}`, true);
  }
}

element("reload").addEventListener("click", loadCatalog);
controls.case.addEventListener("change", () => {
  setProfiles(controls.primary.value, controls.comparison.value);
  refreshView({ resetWindow: true });
});
controls.primary.addEventListener("change", () => {
  setComparison(controls.comparison.value);
  refreshView();
});
controls.comparison.addEventListener("change", () => refreshView());
controls.spectrum.addEventListener("change", () => refreshView());
document.querySelectorAll("input[type='radio']").forEach((input) => {
  input.addEventListener("change", () => refreshView());
});
controls.segment.addEventListener("change", () => {
  const range = presets.find(({ id }) => id === controls.segment.value);
  if (range) refreshView({ range });
  else controls.start.focus();
});
element("time-range").addEventListener("submit", (event) => {
  event.preventDefault();
  refreshView({ range: { start: controls.start.valueAsNumber, end: controls.end.valueAsNumber } });
});
pngButtons[0].addEventListener("click", () => exportPNG("time"));
pngButtons[1].addEventListener("click", () => exportPNG("frequency"));
loadCatalog();
