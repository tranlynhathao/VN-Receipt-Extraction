// Đọc hóa đơn: send a receipt photo to the API, show the five fields and box each where it is printed.
"use strict";

const API = (document.querySelector('meta[name="vndoc-api"]')?.content || "").replace(/\/$/, "");
const MAX_SIDE = 2000;
const NAMES = { seller: "Tên cửa hàng", address: "Địa chỉ", date: "Ngày", time: "Giờ", total: "Tổng tiền" };
const ERRORS = {
  "too-large": "Ảnh lớn hơn 8 MB. Hãy chọn ảnh nhỏ hơn.",
  "too-many-pixels": "Ảnh có quá nhiều điểm ảnh. Hãy chọn ảnh nhỏ hơn.",
  "not-an-image": "Tệp này không phải ảnh JPG, PNG hay WebP mà máy chủ đọc được.",
  "visitor-hour": "Bạn đã dùng hết lượt đọc của giờ này. Hãy thử lại sau ít phút.",
  "visitor-day": "Bạn đã dùng hết lượt đọc hôm nay. Hãy quay lại vào ngày mai.",
  day: "Demo đã hết lượt đọc của hôm nay. Hãy quay lại vào ngày mai.",
  "reader-failed": "Mô hình đọc không trả lời kịp. Hãy thử lại.",
};

const $ = (id) => document.getElementById(id);
const drop = $("drop"), file = $("file"), samples = $("samples"), sheet = $("sheet"), frame = $("frame");
const photo = $("photo"), boxes = $("boxes"), scan = $("scan"), statusEl = $("status"), statusText = $("status-text");
const statusUse = $("status-use"), meta = $("meta"), actions = $("actions");
const rows = [...document.querySelectorAll(".field")];
let last = null, photoURL = null, warm = null, busy = false;

function setStatus(state, text) {
  statusEl.dataset.state = state;
  statusText.textContent = text;
  const icon = { idle: "info", busy: "loader-circle", done: "check-check", error: "triangle-alert" }[state];
  statusUse.setAttribute("href", `icons.svg#i-${icon}`);
}

// the server sleeps when nobody uses it; start it as soon as a visitor shows intent
function wake() {
  if (!warm) warm = fetch(`${API}/api/health`).then((r) => r.ok).catch(() => false);
  return warm;
}
for (const el of [drop, samples]) {
  el.addEventListener("pointerenter", wake, { once: true });
  el.addEventListener("focusin", wake, { once: true });
}

// upright (EXIF applied by the browser) and no larger than MAX_SIDE, so the boxes match what is shown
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

function resetFields() {
  for (const li of rows) {
    li.classList.remove("has-value", "is-fresh", "is-hot");
    li.querySelector(".val").textContent = "—";
    li.querySelector(".note").textContent = "";
  }
  boxes.replaceChildren();
  meta.textContent = "";
  actions.hidden = true;
}

async function read(blob) {
  if (busy) return;
  busy = true;
  resetFields();
  let small;
  try {
    small = await prepare(blob);
  } catch {
    busy = false;
    return setStatus("error", "Trình duyệt không mở được ảnh này. Hãy chọn ảnh JPG hoặc PNG.");
  }
  if (photoURL) URL.revokeObjectURL(photoURL);
  photoURL = URL.createObjectURL(small);
  photo.src = photoURL;
  drop.hidden = true;
  samples.hidden = true;
  sheet.hidden = false;
  scan.classList.add("is-on");

  const t = setTimeout(() => setStatus("busy", "Máy chủ đang khởi động, lần đầu mất thêm khoảng mười giây…"), 4000);
  setStatus("busy", "Đang đọc hóa đơn…");
  try {
    const body = new FormData();
    body.append("image", small, "receipt.jpg");
    const res = await fetch(`${API}/api/read`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(ERRORS[data.detail] || `Máy chủ báo lỗi ${res.status}. Hãy thử lại.`);
    last = data;
    await photo.decode().catch(() => {});
    show(data);
  } catch (e) {
    const msg = e instanceof TypeError ? "Không kết nối được máy chủ demo. Hãy thử lại sau ít phút." : e.message;
    setStatus("error", msg);
    actions.hidden = false;
  } finally {
    clearTimeout(t);
    scan.classList.remove("is-on");
    busy = false;
  }
}

function pct(v, of) {
  return `${((v / of) * 100).toFixed(3)}%`;
}

function show(d) {
  // one colour per field, a name tag on the first box of each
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
        if (y0 / d.height < 0.04) el.classList.add("tag-below");
      }
      boxes.append(el);
      setTimeout(() => el.classList.add("is-in"), 80 + n++ * 90);
    });
  }

  rows.forEach((li, i) => {
    const f = d.fields[li.dataset.field];
    const val = li.querySelector(".val"), note = li.querySelector(".note");
    li.style.setProperty("--d", `${0.1 + i * 0.07}s`);
    li.classList.add("is-fresh");
    if (f.printed == null) {
      val.textContent = "Không thấy trên hóa đơn";
      return;
    }
    li.classList.add("has-value");
    val.textContent = f.printed;
    const parts = [];
    if (li.dataset.field === "date" && f.value) parts.push(`chuẩn hóa: ${f.value}`);
    if (li.dataset.field === "total" && f.value != null) parts.push(`${f.value.toLocaleString("vi-VN")} đồng`);
    note.textContent = parts.join(" · ");
    if (!f.boxes.length) {
      const w = document.createElement("span");
      w.className = "warn";
      w.textContent = (parts.length ? " · " : "") + "không tìm thấy dòng in khớp trên ảnh, nên kiểm lại";
      note.append(w);
    }
  });

  const s = (v) => v.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  meta.textContent = `Đọc bằng ${d.model} trong ${s(d.latency_s.read)} giây, tìm vị trí trong ${s(d.latency_s.locate)} giây · chi phí khoảng ${d.cost_usd.toLocaleString("vi-VN", { maximumFractionDigits: 4 })} USD`;
  actions.hidden = false;
  setStatus("done", "Đã đọc xong. Chạm hoặc rê chuột lên một trường để thấy nó được in ở đâu.");
}

// hovering a field lights its boxes, hovering a box lights its field
function focus(field) {
  frame.classList.toggle("is-focus", !!field);
  for (const b of boxes.children) b.classList.toggle("is-hot", b.dataset.field === field);
  for (const li of rows) li.classList.toggle("is-hot", li.dataset.field === field);
}
for (const li of rows) {
  li.addEventListener("pointerenter", () => last && focus(li.dataset.field));
  li.addEventListener("pointerleave", () => focus(null));
  li.addEventListener("click", () => last && focus(li.classList.contains("is-hot") ? null : li.dataset.field));
}
boxes.addEventListener("pointerover", (e) => {
  const b = e.target.closest(".box");
  if (b) focus(b.dataset.field);
});
boxes.addEventListener("pointerleave", () => focus(null));
boxes.style.pointerEvents = "auto";

// inputs: file picker, drag and drop, paste, samples
file.addEventListener("change", () => file.files[0] && read(file.files[0]));
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("is-over"); wake(); });
drop.addEventListener("dragleave", () => drop.classList.remove("is-over"));
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.classList.remove("is-over");
  const f = e.dataTransfer.files[0];
  if (f) read(f);
});
document.addEventListener("paste", (e) => {
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/"));
  if (f) read(f);
});
samples.addEventListener("click", async (e) => {
  const btn = e.target.closest(".sample");
  if (!btn) return;
  wake();
  const res = await fetch(btn.dataset.src);
  read(await res.blob());
});

$("again").addEventListener("click", () => {
  last = null;
  resetFields();
  sheet.hidden = true;
  drop.hidden = false;
  samples.hidden = false;
  file.value = "";
  setStatus("idle", "Kết quả sẽ hiện ở đây sau khi đọc.");
  drop.focus();
});
$("copy").addEventListener("click", async (e) => {
  if (!last) return;
  const out = Object.fromEntries(Object.entries(last.fields).map(([k, v]) => [k, { printed: v.printed, value: v.value }]));
  await navigator.clipboard.writeText(JSON.stringify(out, null, 2));
  e.target.textContent = "Đã sao chép";
  setTimeout(() => (e.target.textContent = "Sao chép JSON"), 1600);
});
drop.tabIndex = 0;
drop.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); }
});
