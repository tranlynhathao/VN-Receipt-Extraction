import assert from "node:assert/strict";
import { test } from "node:test";
import { csv, table, total, tsv } from "../web/lib/pins.js";

const pin = (seller, value, date = "03/12/2026") => ({ result: { fields: { seller: { printed: seller }, address: { printed: "45 Ngõ Trạm, Hà Nội" }, date: { printed: date, value: date === "?" ? null : "2026-12-03" }, time: { printed: null }, total: { printed: value == null ? null : String(value), value } } } });

test("the table has one line per slip, the first torn off first", () => {
  const rows = table([pin("B", 2000), pin("A", 1000, "?")]);
  assert.deepEqual(rows, [["Cửa hàng", "Địa chỉ", "Ngày", "Giờ", "Tổng tiền"], ["A", "45 Ngõ Trạm, Hà Nội", "?", "", 1000], ["B", "45 Ngõ Trạm, Hà Nội", "2026-12-03", "", 2000]]);
});

test("a slip without a total is counted, not guessed", () => assert.deepEqual(total([pin("A", 1000), pin("B", null), pin("C", 0)]), { sum: 1000, unknown: 1 }));

test("CSV keeps commas, quotes and Vietnamese, and starts with a byte order mark", () => {
  const text = csv(table([pin('Quán "Đỏ"', 1000)]));
  assert.ok(text.startsWith("\ufeffCửa hàng,"));
  assert.ok(text.includes('"Quán ""Đỏ""","45 Ngõ Trạm, Hà Nội",2026-12-03,,1000\r\n'));
});

test("text printed on a receipt cannot become a formula", () => {
  for (const evil of ['=HYPERLINK("http://x")', "+1", "-1", "@SUM(A1)"]) {
    assert.ok(tsv([[evil]]).startsWith("'"), evil);
    assert.match(csv([[evil]]), /^\ufeff"?'/);
  }
  assert.equal(tsv([["a\tb\nc", -5]]), "a b c\t-5");
});
