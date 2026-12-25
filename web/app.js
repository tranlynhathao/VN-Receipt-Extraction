// Đọc hóa đơn: every receipt is a row of the table; the chosen one is shown with its photo, and each value stands beside
// the strip of the photo it was read from, where it can be corrected. Two recorded samples are open on arrival.
import { csv, fix, money, standing, table, total, tsv } from "./lib/pins.js";

const API = (document.querySelector('meta[name="vndoc-api"]')?.content || "").replace(/\/$/, "");
const MAX_SIDE = 2000, MOST = 20;
const NAMES = { seller: "Cửa hàng", address: "Địa chỉ", date: "Ngày", time: "Giờ", total: "Tổng tiền" };
const SAMPLES = [
  { name: "Quán cà phê", image: "samples/ca-phe.jpg", result: "examples/ca-phe.json" },
  { name: "Tạp hóa", image: "samples/tap-hoa.jpg", result: "examples/tap-hoa.json" },
];
const STANDING = {
  match: ["ok", "Khớp dòng in"],
  typed: ["ok", "Đã sửa tay"],
  unmatched: ["warn", "Kiểm lại", "Không có dòng in nào trên ảnh khớp với giá trị này"],
  unclear: ["warn", "Kiểm lại", "Chưa hiểu được giá trị vừa nhập"],
  absent: ["none", "Không thấy"],
};
const ERRORS = {
  "too-large": "Ảnh lớn hơn 8 MB. Hãy chọn ảnh nhỏ hơn.",
  "too-many-pixels": "Ảnh có quá nhiều điểm ảnh. Hãy chọn ảnh nhỏ hơn.",
  "not-an-image": "Máy chủ không mở được tệp này như một ảnh JPG, PNG hay WebP.",
  "visitor-hour": "Bạn đã dùng hết lượt đọc của giờ này. Hãy thử lại sau ít phút.",
  "visitor-day": "Bạn đã dùng hết lượt đọc hôm nay.",
  day: "Demo đã hết lượt đọc của hôm nay.",
  "reader-failed": "Mô hình đọc không trả lời kịp. Hãy bấm đọc lại.",
};

const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...inside) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...inside);
  return el;
};
const photo = $("photo"), stage = $("stage"), viewer = $("viewer"), boxes = $("boxes"), file = $("file"), message = $("message");
const lines = [...document.querySelectorAll(".field")];
const sec = (v) => v.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const day = (iso) => iso.split("-").reverse().join("/");

/** Newest first: { id, name, blob, url, sample, state: "wait" | "read" | "done" | "error", result, recorded, message } */
let receipts = [];
let chosen = null, field = null, reading = null, warm = null, serial = 0;

// ------------------------------------------------------------------ the photo: fit, zoom, drag, look at one field
const view = { k: 1, fit: 1, x: 0, y: 0 };
function place(smooth = true) {
  const w = photo.naturalWidth * view.k, h = photo.naturalHeight * view.k, W = viewer.clientWidth, H = viewer.clientHeight;
  const hold = (at, size, room) => (size <= room ? (room - size) / 2 : Math.min(12, Math.max(room - size - 12, at)));
  view.x = hold(view.x, w, W);
  view.y = hold(view.y, h, H);
  stage.classList.toggle("is-smooth", smooth);
  stage.style.cssText = `width:${w}px; height:${h}px; transform:translate(${view.x}px, ${view.y}px)`;
  viewer.classList.toggle("is-zoomed", view.k > view.fit * 1.01);
  $("scale").textContent = `${Math.round((view.k / view.fit) * 100)}%`;
}
function whole(smooth = true) {
  if (!photo.naturalWidth) return;
  view.k = view.fit = Math.min((viewer.clientWidth - 24) / photo.naturalWidth, (viewer.clientHeight - 24) / photo.naturalHeight);
  place(smooth);
}
/** The total stands far from its label: a wider look, reaching left, shows both. */
const reach = (b) => Math.max(0, b[0] - 4 * (b[2] - b[0]));
/** Zoom about a point of the viewer, by default its middle. */
function zoom(by, px = viewer.clientWidth / 2, py = viewer.clientHeight / 2, smooth = true) {
  const k = Math.min(view.fit * 6, Math.max(view.fit, view.k * by)), r = k / view.k;
  Object.assign(view, { k, x: px - (px - view.x) * r, y: py - (py - view.y) * r });
  place(smooth);
}
function lookAt(name) {
  const all = chosen?.result?.fields[name]?.boxes ?? [];
  if (!all.length) return whole();
  const left = (b) => (name === "total" ? reach(b) : b[0]);
  const x0 = Math.min(...all.map(left)), y0 = Math.min(...all.map((b) => b[1])), x1 = Math.max(...all.map((b) => b[2])), y1 = Math.max(...all.map((b) => b[3]));
  view.k = Math.max(view.fit, Math.min(view.fit * 2.2, (viewer.clientWidth * 0.8) / (x1 - x0)));
  view.x = viewer.clientWidth / 2 - ((x0 + x1) / 2) * view.k;
  view.y = viewer.clientHeight / 2 - ((y0 + y1) / 2) * view.k;
  place();
}
$("in").addEventListener("click", () => zoom(1.4));
$("out").addEventListener("click", () => zoom(1 / 1.4));
$("fit").addEventListener("click", () => pick(null));
viewer.addEventListener("wheel", (e) => {
  if (!e.ctrlKey && !e.metaKey && view.k <= view.fit * 1.01) return;
  e.preventDefault();
  if (e.ctrlKey || e.metaKey) {
    const at = viewer.getBoundingClientRect();
    return zoom(Math.exp(-e.deltaY / 200), e.clientX - at.left, e.clientY - at.top, false);
  }
  view.x -= e.deltaX;
  view.y -= e.deltaY;
  place(false);
}, { passive: false });
let dragged = false;
viewer.addEventListener("pointerdown", (e) => {
  dragged = false;
  if (e.button || view.k <= view.fit * 1.01) return;
  let { clientX: x, clientY: y } = e;
  const move = (m) => {
    if (!dragged && Math.hypot(m.clientX - x, m.clientY - y) < 4) return;
    dragged = true;
    view.x += m.clientX - x;
    view.y += m.clientY - y;
    ({ clientX: x, clientY: y } = m);
    place(false);
  };
  addEventListener("pointermove", move);
  for (const end of ["pointerup", "pointercancel"]) addEventListener(end, () => removeEventListener("pointermove", move), { once: true });
});
new ResizeObserver(() => (field ? lookAt(field) : whole(false))).observe(viewer);

/** Choose a field, on the photo and in the list at once; null shows the whole receipt. */
function pick(name) {
  field = name;
  for (const b of boxes.children) b.classList.toggle("is-on", b.dataset.field === name);
  boxes.classList.toggle("has-on", !!name && [...boxes.children].some((b) => b.dataset.field === name));
  for (const li of lines) li.classList.toggle("is-on", li.dataset.field === name);
  if (name) lookAt(name);
  else whole();
}
const hint = (name) => { for (const b of boxes.children) b.classList.toggle("is-near", b.dataset.field === name); };
boxes.addEventListener("click", (e) => !dragged && e.target.dataset.field && pick(field === e.target.dataset.field ? null : e.target.dataset.field));

// ------------------------------------------------------------------ the chosen receipt
const pct = (v, of) => `${((v / of) * 100).toFixed(3)}%`;

/** The strip of the photo a value was read from. */
function strip(box, r, room, name) {
  const [, y0, x1, y1] = box, x0 = name === "total" ? reach(box) : box[0], h = y1 - y0;
  const padX = h * 0.15, padY = h * (name === "total" ? 0.75 : 0.04), W = x1 - x0 + 2 * padX, H = h + 2 * padY;
  const s = Math.min(34 / H, room / W), el = make("span", { className: "crop" });
  el.style.cssText = `width:${W * s}px; height:${H * s}px; background:url("${r.url}") ${-(x0 - padX) * s}px ${-(y0 - padY) * s}px / ${r.result.width * s}px auto`;
  return el;
}
function drawStrips() {
  if (!chosen?.result) return;
  for (const li of lines) {
    const holder = li.querySelector(".crops"), name = li.dataset.field;
    holder.replaceChildren(...(chosen.result.fields[name]?.boxes ?? []).slice(0, 3).map((b) => strip(b, chosen, holder.clientWidth, name)));
  }
}
const grow = (area) => {
  area.style.height = "auto";
  area.style.height = `${area.scrollHeight}px`;
};
new ResizeObserver(() => (drawStrips(), lines.forEach((li) => grow(li.querySelector("textarea"))))).observe($("fields"));

function drawStanding(li) {
  const f = chosen?.result?.fields[li.dataset.field], state = li.querySelector(".state");
  const [tone, words, why = ""] = f ? STANDING[standing(f)] : ["none", ""];
  Object.assign(state, { className: `state ${tone}`, textContent: words, title: why });
  const said = f?.value == null ? "" : li.dataset.field === "date" ? day(f.value) : li.dataset.field === "total" ? money(f.value) : "";
  li.querySelector(".note").textContent = [said && said !== f.printed ? `= ${said}${li.dataset.field === "total" ? " đồng" : ""}` : "", why, f?.typed && f.read ? `máy đọc: ${f.read}` : ""].filter(Boolean).join(" · ");
}
function drawJson() {
  const f = chosen?.result?.fields;
  $("json").textContent = f ? JSON.stringify(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, { printed: v.printed, value: v.value, ...(v.typed && { corrected: true }), boxes: v.boxes }])), null, 2).replace(/\[\s+([\d.,\s]+?)\s+\]/g, (_, n) => `[${n.replace(/\s+/g, " ")}]`) : "";
  $("copy").disabled = !f;
}
function say(text) {
  message.textContent = text ?? "";
  message.hidden = !text;
}
function drawStatus() {
  const r = chosen, busy = r?.state === "read" || r?.state === "wait";
  $("reading").setAttribute("aria-busy", String(busy));
  viewer.classList.toggle("is-reading", r?.state === "read");
  $("live").disabled = !r || busy;
  $("live").textContent = r?.recorded ? "Đọc trực tiếp" : "Đọc lại";
  const d = r?.result;
  $("status").textContent = !r ? "" : r.state === "wait" ? "Đang chờ đến lượt" : r.state === "read" ? "Đang đọc" : d ? [r.recorded ? `ghi sẵn ngày ${day(r.recorded)}` : "", d.model, `${sec(d.latency_s.read)} giây`, `${d.cost_usd.toLocaleString("vi-VN", { maximumFractionDigits: 4 })} USD`].filter(Boolean).join(" · ") : "Chưa đọc được";
  for (const el of document.querySelectorAll("[data-time]")) el.textContent = d ? ` (${sec(d.latency_s[el.dataset.time])} giây)` : "";
}
function drawResult() {
  const d = chosen?.result, fields = d?.fields;
  boxes.replaceChildren(...(d ? Object.entries(fields).flatMap(([name, f]) => f.boxes.map(([x0, y0, x1, y1]) => {
    const el = make("div", { className: "box", title: NAMES[name] });
    el.dataset.field = name;
    el.style.cssText = `left:${pct(x0, d.width)}; top:${pct(y0, d.height)}; width:${pct(x1 - x0, d.width)}; height:${pct(y1 - y0, d.height)}`;
    return el;
  })) : []));
  for (const li of lines) {
    const area = li.querySelector("textarea");
    area.value = fields?.[li.dataset.field]?.printed ?? "";
    area.disabled = !d;
    area.placeholder = d ? "Không thấy trên hóa đơn" : "";
    if (!d) li.querySelector(".crops").replaceChildren();
    drawStanding(li);
    grow(area);
  }
  drawStrips();
  drawJson();
  drawStatus();
  say(chosen?.message ?? (d && Object.values(fields).every((f) => f.printed == null) ? "Không đọc được mục nào. Ảnh này có thể không phải hóa đơn, hoặc chữ quá mờ." : ""));
}
async function choose(r) {
  chosen = r;
  field = null;
  $("blank").hidden = !!r;
  $("photo-name").textContent = r ? (r.sample ? `${r.name} (hóa đơn mẫu tự vẽ)` : r.name) : "Ảnh hóa đơn";
  drawResult();
  drawList();
  pick(null);
  stage.hidden = true;
  if (!r) return;
  photo.src = r.url;
  photo.alt = `Ảnh hóa đơn: ${r.name}`;
  await photo.decode().catch(() => {});
  if (chosen !== r) return;
  stage.hidden = false;
  whole(false);
}

for (const li of lines) {
  const area = li.querySelector("textarea"), name = li.dataset.field;
  li.addEventListener("click", (e) => e.target !== area && chosen?.result && pick(field === name ? null : name));
  li.addEventListener("pointerenter", () => hint(name));
  li.addEventListener("pointerleave", () => hint(null));
  area.addEventListener("focus", () => field !== name && pick(name));
  area.addEventListener("keydown", (e) => e.key === "Enter" && (e.preventDefault(), area.blur()));
  area.addEventListener("input", () => {
    const f = chosen.result.fields[name];
    f.first ??= { printed: f.printed, value: f.value };
    const next = fix(name, area.value);
    const same = next.printed === f.first.printed;
    Object.assign(f, same ? f.first : next, { typed: !same, read: f.first.printed });
    grow(area);
    drawStanding(li);
    drawJson();
    drawList();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || $("about").open || !field) return;
  document.activeElement?.blur();
  pick(null);
});

// ------------------------------------------------------------------ all receipts
function verdict(r) {
  if (r.state === "wait") return ["none", "Đang chờ"];
  if (r.state === "read") return ["none", `Đang đọc ${sec((performance.now() - reading.since) / 1000)} giây`];
  if (!r.result) return ["warn", "Chưa đọc được"];
  const odd = Object.keys(NAMES).filter((k) => !["match", "typed"].includes(standing(r.result.fields[k])));
  return odd.length === 5 ? ["warn", "Không thấy mục nào"] : odd.length ? ["warn", `Kiểm lại ${odd.map((k) => NAMES[k].toLowerCase()).join(", ")}`] : ["ok", "Đủ 5 mục"];
}
function drawList() {
  $("list").replaceChildren(...receipts.map((r) => {
    const f = r.result?.fields ?? {}, [tone, words] = verdict(r), name = f.seller?.printed ?? r.name;
    const open = make("button", { type: "button", className: "open" }, make("img", { src: r.url, alt: "" }), make("span", { textContent: name }));
    const drop = make("button", { type: "button", className: "drop", innerHTML: '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>' });
    drop.setAttribute("aria-label", `Bỏ ${name} khỏi bảng`);
    drop.addEventListener("click", (e) => (e.stopPropagation(), remove(r)));
    if (r === chosen) open.setAttribute("aria-current", "true");
    const row = make("tr", { className: r === chosen ? "is-on" : "" },
      make("td", {}, open),
      make("td", { textContent: f.date?.value ? day(f.date.value) : (f.date?.printed ?? "–") }),
      make("td", { className: "t", textContent: f.time?.printed ?? "–" }),
      make("td", { className: "num", textContent: f.total?.value != null ? money(f.total.value) : (f.total?.printed ?? "–") }),
      make("td", { className: "c" }, make("span", { className: `state ${tone}`, textContent: words })),
      make("td", {}, drop));
    row.addEventListener("click", () => r !== chosen && choose(r).then(() => $("list").querySelector("[aria-current]")?.focus({ preventScroll: true })));
    return row;
  }));
  const done = receipts.filter((r) => r.result), { sum, unknown } = total(done);
  $("sum").textContent = done.length ? `${done.length} hóa đơn, cộng ${money(sum)} đồng${unknown ? `, ${unknown} tờ thiếu tổng tiền` : ""}` : "";
  $("table").disabled = $("csv").disabled = !done.length;
}
function remove(r) {
  const at = receipts.indexOf(r);
  receipts = receipts.filter((x) => x !== r);
  if (!r.sample) URL.revokeObjectURL(r.url);
  if (r === chosen) choose(receipts[Math.min(at, receipts.length - 1)] ?? null);
  else drawList();
  ($("list").querySelectorAll(".drop")[Math.min(at, receipts.length - 1)] ?? $("samples")).focus();
}
async function flash(button, work, done) {
  const label = button.textContent;
  try {
    await work();
    button.textContent = done;
  } catch {
    button.textContent = "Trình duyệt chặn sao chép";
  }
  setTimeout(() => (button.textContent = label), 1800);
}
const taken = () => table(receipts.filter((r) => r.result));
$("copy").addEventListener("click", (e) => flash(e.currentTarget, () => navigator.clipboard.writeText($("json").textContent), "Đã sao chép"));
$("table").addEventListener("click", (e) => flash(e.currentTarget, () => navigator.clipboard.writeText(tsv(taken())), "Đã chép, dán vào bảng tính"));
$("csv").addEventListener("click", () => {
  const a = make("a", { href: URL.createObjectURL(new Blob([csv(taken())], { type: "text/csv" })), download: "hoa-don.csv" });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

// ------------------------------------------------------------------ reading, one photo at a time
// the server sleeps when nobody uses it; wake it once a visitor shows intent to read a photo
const wake = () => (warm ??= fetch(`${API}/api/health`).then((r) => r.ok).catch(() => false));
for (const el of [$("pick"), file, $("live")]) for (const how of ["pointerenter", "focus"]) el.addEventListener(how, wake, { once: true });

async function work() {
  if (reading) return;
  const r = receipts.findLast((x) => x.state === "wait");
  if (!r) return;
  r.state = "read";
  reading = { since: performance.now() };
  const tick = setInterval(drawList, 200);
  const slow = setTimeout(() => chosen === r && say("Máy chủ đang khởi động, lần đầu mất thêm khoảng mười giây."), 4000);
  const redraw = () => (r === chosen ? drawResult() : null, drawList());
  redraw();
  try {
    const body = new FormData();
    body.append("image", r.blob, "receipt.jpg");
    const res = await fetch(`${API}/api/read`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(ERRORS[data.detail] || `Máy chủ báo lỗi ${res.status}. Hãy thử lại.`);
    Object.assign(r, { state: "done", result: data, recorded: null, message: null });
  } catch (e) {
    // the values of an earlier read stay, and the reason stands above them
    const why = e instanceof TypeError ? "Không kết nối được máy chủ demo. Hãy thử lại sau ít phút." : e.message;
    Object.assign(r, { state: "error", message: r.result ? `${why} Các giá trị bên dưới là của lần đọc trước.` : why });
  }
  clearInterval(tick);
  clearTimeout(slow);
  reading = null;
  redraw();
  work();
}
$("live").addEventListener("click", () => {
  Object.assign(chosen, { state: "wait", message: null });
  drawResult();
  work();
});

// upright (EXIF applied by the browser) and no larger than MAX_SIDE, so boxes match what is shown
async function prepare(blob) {
  const bmp = await createImageBitmap(blob, { imageOrientation: "from-image" });
  const r = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const canvas = make("canvas", { width: Math.round(bmp.width * r), height: Math.round(bmp.height * r) });
  canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
  bmp.close?.();
  return new Promise((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error("encode"))), "image/jpeg", 0.9));
}
async function add(files) {
  const refused = [];
  let first = null;
  for (const f of files) {
    if (receipts.length >= MOST) {
      refused.push(`Bảng đã đủ ${MOST} hóa đơn. Tải bảng về rồi bỏ bớt.`);
      break;
    }
    if (!["image/jpeg", "image/png", "image/webp"].includes(f.type)) refused.push(`${f.name}: không phải ảnh JPG, PNG hay WebP.`);
    else if (f.size > 25 * 1024 * 1024) refused.push(`${f.name}: lớn hơn 25 MB.`);
    else {
      const blob = await prepare(f).catch(() => null);
      if (!blob) refused.push(`${f.name}: trình duyệt không mở được ảnh này.`);
      else {
        const r = { id: ++serial, name: f.name || "Ảnh vừa dán", blob, url: URL.createObjectURL(blob), state: "wait" };
        receipts.unshift(r);
        first ??= r;
      }
    }
  }
  if (first) await choose(first);
  if (refused.length) say(refused.join(" "));
  work();
}
file.addEventListener("change", () => {
  add([...file.files]);
  file.value = "";
});
let depth = 0;
const hasFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
const over = (on) => document.body.classList.toggle("is-dragging", on);
document.addEventListener("dragenter", (e) => hasFile(e) && (depth++, over(true), wake()));
document.addEventListener("dragleave", () => --depth <= 0 && ((depth = 0), over(false)));
document.addEventListener("dragover", (e) => hasFile(e) && e.preventDefault());
document.addEventListener("drop", (e) => {
  if (!hasFile(e)) return;
  e.preventDefault();
  depth = 0;
  over(false);
  add([...e.dataTransfer.files]);
});
document.addEventListener("paste", (e) => {
  const images = [...(e.clipboardData?.files || [])].filter((x) => x.type.startsWith("image/"));
  if (images.length) add(images);
});

// ------------------------------------------------------------------ the rest of the page
for (const b of document.querySelectorAll("[data-view]")) b.addEventListener("click", () => {
  $("reading").dataset.show = b.dataset.view;
  for (const x of document.querySelectorAll("[data-view]")) x.setAttribute("aria-pressed", String(x === b));
  drawStrips();
  for (const li of lines) grow(li.querySelector("textarea"));
});
$("about-open").addEventListener("click", () => $("about").showModal());
$("about-close").addEventListener("click", () => $("about").close());
$("about").addEventListener("click", (e) => { if (e.target === $("about")) $("about").close(); });

async function openSamples() {
  try {
    const get = async (path, how) => { const r = await fetch(path); if (!r.ok) throw new Error(path); return r[how](); };
    const all = await Promise.all(SAMPLES.map(async (s) => {
      const [result, blob] = await Promise.all([get(s.result, "json"), get(s.image, "blob")]);
      return { id: ++serial, name: s.name, blob, url: s.image, sample: true, state: "done", result, recorded: result.recorded };
    }));
    receipts.push(...all);
    if (!chosen) await choose(all[0]);
    else drawList();
  } catch {
    if (!chosen) choose(null);
    say("Không tải được hóa đơn mẫu. Bạn vẫn có thể thêm ảnh của mình.");
  }
  document.documentElement.dataset.ready = "true";
}
$("samples").addEventListener("click", openSamples);
openSamples();
