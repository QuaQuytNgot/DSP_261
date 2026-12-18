"use strict";

const english = document.documentElement.lang === "en";
const tr = (vi, en) => english ? en : vi;
const translatedLabels = new Map([
  ["Đo gốc", "Raw measurement"],
  ["Bộ lọc của nhóm", "Team filter"],
  ["Notch động + LP 40 Hz", "Dynamic notch + LP 40 Hz"],
]);

function translateError(message) {
  if (!message) return message;
  return message
    .replace(/Khoảng xem phải nằm trong bản ghi từ 0 đến (.+) giây/, "Window must be between 0 and $1 seconds")
    .replace("Khoảng xem cần chứa ít nhất một mẫu", "Select at least one sample")
    .replace("Cấu hình demo cần một mapping profiles trong YAML", "Demo YAML requires a profiles mapping")
    .replace("Mỗi hồ sơ bộ lọc cần một khóa dạng văn bản", "Each filter profile needs a text key")
    .replace(/Hồ sơ (.+) cần một label dạng văn bản/, "Profile $1 requires a text label")
    .replace(/Hồ sơ (.+) cần một nguồn bộ lọc/, "Profile $1 requires a filter source")
    .replace(/Hồ sơ (.+) dùng cấu hình dự án với project_default: true/, "Profile $1 requires project_default: true")
    .replace("Bản ghi đã chọn không có trong thư mục dữ liệu", "Recording missing from the data directory")
    .replace("Trục IMU không hợp lệ", "Invalid IMU axis")
    .replace("Chế độ phổ không hợp lệ", "Invalid spectrum mode")
    .replace(/Bộ lọc (.+) không có trong cấu hình/, "Filter $1 is missing from the configuration")
    .replace(/(.+) chưa có kết quả cho (.+)/, "$1 has no results for $2")
    .replace("Không tìm thấy tài nguyên này", "Resource not found");
}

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
const number = new Intl.NumberFormat(document.documentElement.lang, { maximumSignificantDigits: 4 });
const duration = new Intl.NumberFormat(document.documentElement.lang, { maximumFractionDigits: 3 });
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
  if (!response.ok) throw new Error((english ? translateError(data.error) : data.error) || `HTTP ${response.status}`);
  if (english) {
    for (const item of [...(data.profiles || []), ...(data.scores || []), ...(data.traces || [])]) {
      item.label = translatedLabels.get(item.label) ?? item.label;
    }
  }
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
      label: available ? profile.label : `${profile.label} · ${tr("Chưa có kết quả", "No results")}`,
      disabled: !available,
    };
  });
}

function setComparison(preferred) {
  const options = profileOptions().map((option) => ({
    ...option, disabled: option.disabled || option.id === controls.primary.value,
  }));
  fillSelect(controls.comparison, [{ id: "", label: tr("Chỉ xem A", "A only") }, ...options], preferred, "");
}

function setProfiles(primary, comparison) {
  const options = profileOptions();
  const firstAvailable = options.find((option) => !option.disabled);
  fillSelect(
    controls.primary,
    [{ id: "", label: tr("Tín hiệu gốc", "Raw signal") }, ...options],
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
    { id: "all", label: tr("Toàn bản ghi", "Entire recording"), start: 0, end: data.duration },
    { id: "first", label: tr("Giây đầu", "First second"), start: 0, end: Math.min(1, data.duration) },
    ...data.segments.map((segment, index) => ({
      ...segment, id: String(index), label: `${segment.name} · ${duration.format(segment.start)} s`,
    })),
  ];
  const match = presets.find((preset) => (
    Math.abs(preset.start - data.window.start) < 0.5 / data.fs
    && Math.abs(preset.end - data.window.end) < 0.5 / data.fs
  ));
  fillSelect(controls.segment, [{ id: "", label: tr("Tùy chỉnh", "Custom") }, ...presets], match?.id || "");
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
    xaxis: { ...axes, title: { text: isTime ? tr("Thời gian (s)", "Time (s)") : tr("Tần số (Hz)", "Frequency (Hz)") } },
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
    data.case, `${number.format(data.fs)} Hz`, `${number.format(data.window.samples)} ${tr("mẫu", "samples")}`,
    `${duration.format(data.duration)} s`, data.version && `v${data.version}`,
  ].filter(Boolean).join(" · ");
  const quantity = data.axis.startsWith("gyro") ? "Gyro" : tr("Gia tốc", "Acceleration");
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
  setMessage(tr("Đang dựng đồ thị…", "Drawing charts…"));
  try {
    const data = await fetchJSON(`/api/view?${params}`, request.signal);
    if (request.signal.aborted) return;
    await render(data);
    if (!request.signal.aborted) {
      setMessage(data.truth ? "" : tr("Bản ghi chỉ có dữ liệu đầu vào. Thêm file truth để tính RMSE và ΔSNR.", "Input only. Add the truth file to compute RMSE and ΔSNR."));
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
  setMessage(tr("Đang đọc danh sách bản ghi…", "Loading recordings…"));
  try {
    const previous = catalog ? {
      case: controls.case.value, primary: controls.primary.value, comparison: controls.comparison.value,
    } : {};
    catalog = await fetchJSON("/api/catalog");
    if (!catalog.cases.length) {
      element("controls").hidden = true;
      results.hidden = true;
      setMessage(tr("Chưa có bản ghi IMU. Sinh dữ liệu baseline hoặc chạy demo với --data-dir trỏ đến thư mục có file *_input.npz.", "No IMU recordings found. Generate the baseline or set --data-dir to a folder with *_input.npz files."));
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
    setMessage(`${tr("Lỗi khi xuất PNG.", "PNG export failed.")} ${error.message}`, true);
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
