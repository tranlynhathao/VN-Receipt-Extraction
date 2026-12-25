// The receipts as a table, one line each, and what a correction by hand means.

export const money = (v) => v.toLocaleString("vi-VN");

/** Text typed over a value, with what it stands for: a date as YYYY-MM-DD, a total as a number, null if it is neither. */
export function fix(field, text) {
  const printed = text.replace(/\s+/g, " ").trim() || null;
  if (!printed) return { printed, value: null };
  if (field === "total") {
    const digits = printed.replace(/\s*(đồng|vnđ|vnd|đ|₫)\.?$/i, "").replace(/[.,\s](?=\d{3}(?!\d))/g, "");
    return { printed, value: /^\d+$/.test(digits) ? Number(digits) : null };
  }
  if (field === "date") {
    const [, d, m, y] = printed.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})$/) ?? [];
    const iso = d && `${y.length === 2 ? `20${y}` : y}-${m.padStart(2, "0")}-${d.padStart(2, "0")}`;
    const real = iso && new Date(`${iso}T00:00:00Z`);
    return { printed, value: real && !Number.isNaN(+real) && real.toISOString().startsWith(iso) ? iso : null };
  }
  return { printed, value: printed };
}

/** How far a value can be trusted: "match" stands on a line of the photo, "typed" was corrected by hand. */
export function standing(f) {
  if (f?.typed) return f.printed != null && f.value == null ? "unclear" : "typed";
  if (f?.printed == null) return "absent";
  return f.boxes.length ? "match" : "unmatched";
}

/** Sum of the totals, and how many receipts have none. */
export function total(pins) {
  const known = pins.map((p) => p.result.fields.total?.value).filter((v) => v != null);
  return { sum: known.reduce((a, b) => a + b, 0), unknown: pins.length - known.length };
}

/** Oldest receipt first. The date is the normalised one where the reader could normalise it. */
export function table(pins) {
  const line = ({ result: { fields: f } }) => [f.seller?.printed, f.address?.printed, f.date?.value ?? f.date?.printed, f.time?.printed, f.total?.value ?? f.total?.printed].map((v) => v ?? "");
  return [["Cửa hàng", "Địa chỉ", "Ngày", "Giờ", "Tổng tiền"], ...[...pins].reverse().map(line)];
}

/** What a stranger printed on a receipt must not become a formula in a spreadsheet. */
const plain = (v) => (typeof v === "string" && /^[=+\-@\t\r]/.test(v) ? `'${v}` : String(v));

export const tsv = (rows) => rows.map((r) => r.map((v) => plain(v).replace(/[\t\r\n]+/g, " ")).join("\t")).join("\n");

/** Starts with a byte order mark, without which Excel garbles Vietnamese. */
export const csv = (rows) => "\ufeff" + rows.map((r) => r.map((v) => (/[",\r\n]/.test(plain(v)) ? `"${plain(v).replaceAll('"', '""')}"` : plain(v))).join(",")).join("\r\n") + "\r\n";
