import assert from "node:assert/strict";
import { test } from "node:test";
import { csv, fix, standing, table, total, tsv } from "../web/lib/pins.js";

const pin = (seller, value, date = "03/12/2026") => ({ result: { fields: { seller: { printed: seller }, address: { printed: "45 Ngõ Trạm, Hà Nội" }, date: { printed: date, value: date === "?" ? null : "2026-12-03" }, time: { printed: null }, total: { printed: value == null ? null : String(value), value } } } });

test("the table has one line per receipt, the first added first", () => {
  const rows = table([pin("B", 2000), pin("A", 1000, "?")]);
  assert.deepEqual(rows, [["Cửa hàng", "Địa chỉ", "Ngày", "Giờ", "Tổng tiền"], ["A", "45 Ngõ Trạm, Hà Nội", "?", "", 1000], ["B", "45 Ngõ Trạm, Hà Nội", "2026-12-03", "", 2000]]);
});

test("a receipt without a total is counted, not guessed", () => assert.deepEqual(total([pin("A", 1000), pin("B", null), pin("C", 0)]), { sum: 1000, unknown: 1 }));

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

test("a corrected total is a number however it is written, and never a guess", () => {
  for (const [text, value] of [["181.000", 181000], ["181,000 đ", 181000], ["1 250 000 VNĐ", 1250000], ["181000", 181000], ["18.5", null], ["-5.000", null], ["abc", null]]) assert.equal(fix("total", text).value, value, text);
});

test("a corrected date must exist in the calendar", () => {
  for (const [text, value] of [["3/12/2026", "2026-12-03"], ["03-12-26", "2026-12-03"], ["31/02/2026", null], ["2026", null], ["", null]]) assert.equal(fix("date", text).value, value, text);
  assert.deepEqual(fix("seller", "  Quán\n Đỏ "), { printed: "Quán Đỏ", value: "Quán Đỏ" });
});

test("a value is trusted only when it stands on the photo or was typed", () => {
  assert.equal(standing({ printed: "1", value: 1, boxes: [[0, 0, 1, 1]] }), "match");
  assert.equal(standing({ printed: "1", value: 1, boxes: [] }), "unmatched");
  assert.equal(standing({ printed: null, value: null, boxes: [] }), "absent");
  assert.equal(standing({ printed: "x", value: null, boxes: [], typed: true }), "unclear");
  assert.equal(standing({ printed: "2", value: 2, boxes: [], typed: true }), "typed");
});
