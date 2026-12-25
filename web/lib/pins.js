// The slips on the spike as a table: one line per receipt.

export const money = (v) => v.toLocaleString("vi-VN");

/** Sum of the totals, and how many slips have none. */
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
