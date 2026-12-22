// Đọc hóa đơn: show a recorded read of a sample on arrival, read new photos through the API, and put each value
// next to the strip of the photo it was read from.
"use strict";

const API = (document.querySelector('meta[name="vndoc-api"]')?.content || "").replace(/\/$/, "");
const MAX_SIDE = 2000;
const STRIP_H = 34;
const NAMES = { seller: "Tên cửa hàng", address: "Địa chỉ", date: "Ngày", time: "Giờ", total: "Tổng tiền" };
const SAMPLES = {
  "ca-phe": { name: "Quán cà phê", image: "samples/ca-phe.jpg", result: "examples/ca-phe.json" },
  "tap-hoa": { name: "Tạp hóa", image: "samples/tap-hoa.jpg", result: "examples/tap-hoa.json" },
};
const ERRORS = {
  "too-large": "Ảnh lớn hơn 8 MB. Hãy chọn ảnh nhỏ hơn.",
  "too-many-pixels": "Ảnh có quá nhiều điểm ảnh. Hãy chọn ảnh nhỏ hơn.",
  "not-an-image": "Máy chủ không mở được tệp này như một ảnh JPG, PNG hay WebP.",
  "visitor-hour": "Bạn đã dùng hết lượt đọc của giờ này. Hãy thử lại sau ít phút, hoặc xem các hóa đơn mẫu.",
  "visitor-day": "Bạn đã dùng hết lượt đọc hôm nay. Các hóa đơn mẫu vẫn xem được.",
  day: "Demo đã hết lượt đọc của hôm nay. Các hóa đơn mẫu vẫn xem được.",
  "reader-failed": "Mô hình đọc không trả lời kịp. Hãy bấm đọc lại.",
};

const $ = (id) => document.getElementById(id);
const frame = $("frame"), photo = $("photo"), boxes = $("boxes"), scan = $("scan"), bedCap = $("bed-cap");
const statusEl = $("status"), statusText = $("status-text"), statusUse = $("status-use"), clock = $("clock");
const fieldsEl = $("fields"), meta = $("meta"), liveBtn = $("live"), copyBtn = $("copy"), file = $("file");
const rows = [...document.querySelectorAll(".field")];
const chips = [...document.querySelectorAll(".chip")];
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const narrow = matchMedia("(max-width: 1000px)");
const sec = (v) => v.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

// what is on the bench: the image, where it came from, and the result shown for it
let current = { blob: null, url: "", sample: null, result: null };
let busy = false, warm = null, hot = null, tick = null;
// every sample switch, upload and live read takes a ticket; only the newest may change the bench
let ticket = 0;

function setStatus(state, text) {
  statusEl.dataset.state = state;
  statusText.textContent = text;
  const icon = { idle: "info", busy: "loader-circle", done: "check-check", error: "triangle-alert" }[state];
  statusUse.setAttribute("href", `icons.svg#i-${icon}`);
}

const footMsg = document.getElementById("foot-msg");
function fail(text, { keep = "", retry = null } = {}) {
  setStatus("error", text);
  footMsg.textContent = keep ? `${text} ${keep}` : text;
  if (retry) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "link-btn";
    b.textContent = retry.label;
    b.addEventListener("click", retry.run);
    footMsg.append(" ", b);
  }
  footMsg.hidden = false;
}
function setBusy(on) {
  footMsg.hidden = true;
  busy = on;
  fieldsEl.classList.toggle("is-busy", on);
  fieldsEl.setAttribute("aria-busy", String(on));
  scan.classList.toggle("is-on", on);
  for (const b of [liveBtn, ...chips]) b.disabled = on;
  if (on) for (const b of [copyBtn, ...rows]) b.disabled = true;
  file.disabled = on;
  document.getElementById("pick").setAttribute("aria-disabled", String(on));
  clearInterval(tick);
  clock.textContent = "";
  if (on) {
    const t0 = performance.now();
    tick = setInterval(() => (clock.textContent = `${sec((performance.now() - t0) / 1000)} giây`), 100);
  }
}

// the server sleeps when nobody uses it; wake it once a visitor shows intent to read a photo of their own
function wake() {
  if (!warm) warm = fetch(`${API}/api/health`).then((r) => r.ok).catch(() => false);
  return warm;
}
for (const el of [$("pick"), file, liveBtn]) {
  el.addEventListener("pointerenter", wake, { once: true });
  el.addEventListener("focus", wake, { once: true });
}

// upright (EXIF applied by the browser) and no larger than MAX_SIDE, so boxes match what is shown
async function prepare(blob) {
  const bmp = await createImageBitmap(blob, { imageOrientation: "from-image" });
  const r = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bmp.width * r);
  canvas.height = Math.round(bmp.height * r);
  canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
  bmp.close?.();
  return new Promise((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error("encode"))), "image/jpeg", 0.9));
}

async function putImage(url) {
  photo.src = url;
  await photo.decode().catch(() => {});
}

function clear() {
  copyBtn.disabled = true;
  for (const li of rows) li.disabled = true;
  focus(null);
  boxes.replaceChildren();
  meta.textContent = "";
  for (const s of document.querySelectorAll("[data-time]")) s.textContent = "";
  for (const li of rows) {
    li.classList.remove("is-fresh");
    li.querySelector(".val").textContent = "";
    li.querySelector(".val").classList.remove("is-missing");
    li.querySelector(".note").textContent = "";
    li.querySelector(".crops").replaceChildren();
  }
}

// ------------------------------------------------------------------ show a result
const pct = (v, of) => `${((v / of) * 100).toFixed(3)}%`;

function strip(box, d, width, field) {
  const [, y0, x1, y1] = box;
  // the total often repeats a subtotal; reach left so the strip shows the label printed beside it
  const x0 = field === "total" ? Math.max(0, box[0] - 4 * (box[2] - box[0])) : box[0];
  const h = y1 - y0;
  const padX = h * 0.15, padY = h * 0.04;
  const s = Math.min(STRIP_H / (h + 2 * padY), width / (x1 - x0 + 2 * padX));
  const el = document.createElement("span");
  el.className = "crop";
  el.style.width = `${(x1 - x0 + 2 * padX) * s}px`;
  el.style.height = `${(h + 2 * padY) * s}px`;
  el.style.backgroundImage = `url("${current.url}")`;
  el.style.backgroundSize = `${d.width * s}px auto`;
  el.style.backgroundPosition = `${-(x0 - padX) * s}px ${-(y0 - padY) * s}px`;
  return el;
}

function drawStrips() {
  const d = current.result;
  if (!d) return;
  for (const li of rows) {
    const f = d.fields[li.dataset.field];
    const holder = li.querySelector(".crops");
    const width = holder.parentElement.clientWidth - 48;
    holder.replaceChildren(...(f?.boxes || []).slice(0, 3).map((b) => strip(b, d, width, li.dataset.field)));
  }
}
new ResizeObserver(() => current.result && drawStrips()).observe(fieldsEl);

function show(d, { recorded }) {
  current.result = d;
  current.recorded = recorded;
  let n = 0;
  for (const [field, f] of Object.entries(d.fields)) {
    f.boxes.forEach(([x0, y0, x1, y1], k) => {
      const el = document.createElement("div");
      el.className = "box";
      el.dataset.field = field;
      el.style.cssText = `--c: var(--${field}); left:${pct(x0, d.width)}; top:${pct(y0, d.height)}; width:${pct(x1 - x0, d.width)}; height:${pct(y1 - y0, d.height)}`;
      if (k === 0) {
        const tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = NAMES[field];
        el.append(tag);
        if (y0 / d.height < 0.05) el.classList.add("tag-below");
      }
      boxes.append(el);
      const delay = reduced.matches ? 0 : 60 + n++ * 80;
      setTimeout(() => el.classList.add("is-in"), delay);
    });
  }

  rows.forEach((li, i) => {
    const f = d.fields[li.dataset.field];
    const val = li.querySelector(".val"), note = li.querySelector(".note");
    li.style.setProperty("--d", `${i * 0.06}s`);
    li.classList.add("is-fresh");
    if (!f || f.printed == null) {
      val.textContent = "Không thấy trên hóa đơn";
      val.classList.add("is-missing");
      return;
    }
    val.textContent = f.printed;
    const parts = [];
    if (li.dataset.field === "date" && f.value) parts.push(`chuẩn hóa ${f.value}`);
    if (li.dataset.field === "total" && f.value != null) parts.push(`${f.value.toLocaleString("vi-VN")} đồng`);
    note.textContent = parts.join(" · ");
    if (!f.boxes.length) {
      const w = document.createElement("span");
      w.className = "warn";
      w.textContent = `${parts.length ? " · " : ""}không tìm thấy dòng in khớp trên ảnh, nên kiểm lại`;
      note.append(w);
    }
  });
  drawStrips();
  copyBtn.disabled = false;
  liveBtn.disabled = busy || !current.blob;
  for (const li of rows) li.disabled = !d.fields[li.dataset.field]?.boxes?.length;

  const r = d.latency_s;
  const cost = d.cost_usd.toLocaleString("vi-VN", { maximumFractionDigits: 4 });
  meta.textContent = `${recorded ? "Lượt ghi" : "Lượt này"}: ${d.model}, đọc ${sec(r.read)} giây, tìm dòng in ${sec(r.locate)} giây, chi phí khoảng ${cost} USD.`;
  document.querySelector('[data-time="read"]').textContent = `${recorded ? "Ở lượt ghi" : "Ở lượt vừa rồi"}: ${sec(r.read)} giây`;
  document.querySelector('[data-time="locate"]').textContent = `${recorded ? "Ở lượt ghi" : "Ở lượt vừa rồi"}: ${sec(r.locate)} giây`;
}

// ------------------------------------------------------------------ samples: recorded, no server call
async function openSample(key, { announce = true } = {}) {
  if (busy) return;
  const s = SAMPLES[key];
  const mine = ++ticket;
  setStatus("busy", "Đang mở ví dụ…");
  let d, blob;
  try {
    [d, blob] = await Promise.all([
      fetch(s.result).then((r) => (r.ok ? r.json() : Promise.reject())),
      fetch(s.image).then((r) => (r.ok ? r.blob() : Promise.reject())),
    ]);
  } catch {
    // nothing changes on the bench: selection, photo, values and JSON stay those of the previous receipt
    if (mine !== ticket) return;
    return fail(`Không mở được hóa đơn mẫu “${s.name}”. Hóa đơn đang hiện vẫn là hóa đơn trước.`, {
      retry: { label: `Mở lại “${s.name}”`, run: () => openSample(key) },
    });
  }
  // a newer action (an upload, another sample) started meanwhile: it owns the bench
  if (mine !== ticket || busy) return;
  try {
    for (const c of chips) c.setAttribute("aria-pressed", String(c.dataset.sample === key));
    clear();
    footMsg.hidden = true;
    if (current.url && !current.sample) URL.revokeObjectURL(current.url);
    current = { blob, url: s.image, sample: key, result: null };
    liveBtn.querySelector("span").textContent = "Đọc trực tiếp ảnh này";
    await putImage(s.image);
    bedCap.textContent = `Hóa đơn mẫu tự vẽ, cửa hàng hư cấu: ${s.name}`;
    show(d, { recorded: true });
    const day = d.recorded.split("-").reverse().join("/");
    setStatus("done", announce
      ? `Kết quả ghi sẵn từ API ngày ${day}. Chọn một trường để thấy nó in ở đâu, hoặc đọc trực tiếp.`
      : `Ví dụ: kết quả ghi sẵn từ API ngày ${day}. Chọn một trường để thấy nó in ở đâu.`);
  } catch {
    fail("Không hiển thị được hóa đơn mẫu. Hãy tải lại trang.");
  }
}

// ------------------------------------------------------------------ live read through the API
async function readLive() {
  if (busy || !current.blob) return;
  const mine = ++ticket, sent = current;
  const fromKeys = document.activeElement === liveBtn;
  wake();
  const prev = current.result, prevRecorded = current.recorded;
  current.result = null;
  clear();
  setBusy(true);
  const slow = setTimeout(() => setStatus("busy", "Máy chủ đang khởi động, lần đầu mất thêm khoảng mười giây…"), 4000);
  setStatus("busy", "Đang đọc trực tiếp qua API…");
  let ok = false;
  try {
    const body = new FormData();
    body.append("image", current.blob, "receipt.jpg");
    const res = await fetch(`${API}/api/read`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (mine !== ticket || current !== sent) return;
    if (!res.ok) throw new Error(ERRORS[data.detail] || `Máy chủ báo lỗi ${res.status}. Hãy thử lại.`);
    clearTimeout(slow);
    setBusy(false);
    show(data, { recorded: false });
    ok = true;
    setStatus("done", "Đã đọc trực tiếp xong. Chọn một trường để thấy nó in ở đâu.");
    if (fromKeys) liveBtn.focus();
  } catch (e) {
    if (mine !== ticket || current !== sent) return;
    clearTimeout(slow);
    setBusy(false);
    // keep what was on the bench, so a failed read never leaves it empty
    if (prev) show(prev, { recorded: prevRecorded });
    fail(e instanceof TypeError ? "Không kết nối được máy chủ demo. Hãy thử lại sau ít phút." : e.message, {
      keep: prev ? "Các giá trị bên trên là của lần đọc trước." : "",
    });
    liveBtn.focus();
  }
  if (ok) liveBtn.querySelector("span").textContent = "Đọc lại ảnh này";
}

const TYPES = ["image/jpeg", "image/png", "image/webp"];
async function readFile(f) {
  if (!f) return;
  if (busy) return setStatus("busy", "Đang đọc một ảnh khác. Hãy chờ lượt này xong rồi gửi ảnh mới.");
  if (!TYPES.includes(f.type)) return fail("Tệp này không phải ảnh JPG, PNG hay WebP. Hãy chọn ảnh khác.");
  if (f.size > 25 * 1024 * 1024) return fail("Ảnh lớn hơn 25 MB. Hãy chọn ảnh nhỏ hơn.");
  const mine = ++ticket;
  let small;
  try {
    small = await prepare(f);
  } catch {
    if (mine !== ticket) return;
    return fail("Trình duyệt không mở được ảnh này. Hãy chọn ảnh JPG hoặc PNG khác.");
  }
  // something newer (a sample, another file, a live read) started while this image was being prepared
  if (mine !== ticket || busy) return;
  for (const c of chips) c.setAttribute("aria-pressed", "false");
  if (current.url && !current.sample) URL.revokeObjectURL(current.url);
  const url = URL.createObjectURL(small);
  current = { blob: small, url, sample: null, result: null };
  clear();
  await putImage(url);
  if (mine !== ticket) return;
  bedCap.textContent = "Ảnh của bạn, chỉ dùng cho lượt đọc này";
  document.getElementById("bench").scrollIntoView({ block: "start", behavior: reduced.matches ? "auto" : "smooth" });
  await readLive();
}

// ------------------------------------------------------------------ value ⇄ box
function focus(field) {
  hot = field;
  frame.classList.toggle("is-focus", !!field);
  for (const b of boxes.children) b.classList.toggle("is-hot", b.dataset.field === field);
  for (const li of rows) li.setAttribute("aria-pressed", String(li.dataset.field === field));
}
for (const li of rows) {
  li.addEventListener("click", () => {
    if (!current.result) return;
    focus(hot === li.dataset.field ? null : li.dataset.field);
    // stacked layout: the photo is not beside the list, so bring the marked line into view
    const box = hot && narrow.matches && boxes.querySelector(".box.is-hot");
    box?.scrollIntoView({ block: "center", behavior: reduced.matches ? "auto" : "smooth" });
  });
  li.addEventListener("pointerenter", (e) => e.pointerType === "mouse" && current.result && !hot && peek(li.dataset.field));
  li.addEventListener("pointerleave", (e) => e.pointerType === "mouse" && !hot && peek(null));
}
// hover previews without taking the pinned choice
function peek(field) {
  frame.classList.toggle("is-focus", !!field);
  for (const b of boxes.children) b.classList.toggle("is-hot", b.dataset.field === field);
}
boxes.addEventListener("click", (e) => {
  const b = e.target.closest(".box");
  if (!b) return;
  focus(hot === b.dataset.field ? null : b.dataset.field);
  rows.find((li) => li.dataset.field === b.dataset.field)?.focus({ preventScroll: true });
});
document.addEventListener("keydown", (e) => e.key === "Escape" && hot && focus(null));

// ------------------------------------------------------------------ inputs
for (const c of chips) c.addEventListener("click", () => openSample(c.dataset.sample));
liveBtn.addEventListener("click", readLive);
file.addEventListener("change", () => {
  readFile(file.files[0]);
  file.value = "";
});

let depth = 0;
const hasFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
document.addEventListener("dragenter", (e) => {
  if (!hasFile(e)) return;
  depth++;
  document.body.classList.add("is-dragging");
  wake();
});
document.addEventListener("dragleave", () => {
  if (--depth <= 0) {
    depth = 0;
    document.body.classList.remove("is-dragging");
  }
});
document.addEventListener("dragover", (e) => hasFile(e) && e.preventDefault());
document.addEventListener("drop", (e) => {
  if (!hasFile(e)) return;
  e.preventDefault();
  depth = 0;
  document.body.classList.remove("is-dragging");
  readFile(e.dataTransfer.files[0]);
});
document.addEventListener("paste", (e) => {
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/"));
  if (f) readFile(f);
});

copyBtn.addEventListener("click", async () => {
  if (!current.result) return;
  const out = Object.fromEntries(Object.entries(current.result.fields).map(([k, v]) => [k, { printed: v.printed, value: v.value, boxes: v.boxes }]));
  const label = copyBtn.querySelector("span");
  try {
    await navigator.clipboard.writeText(JSON.stringify(out, null, 2));
    label.textContent = "Đã sao chép";
  } catch {
    label.textContent = "Trình duyệt chặn sao chép";
  }
  setTimeout(() => (label.textContent = "Sao chép JSON"), 1800);
});

openSample("ca-phe", { announce: false });
