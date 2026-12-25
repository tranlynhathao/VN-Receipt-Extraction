// The page in a browser, with the API replaced: node tests/page.mjs (needs Playwright; PLAYWRIGHT may name its folder)
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
import { extname, join } from "node:path";

const root = new URL("../web/", import.meta.url).pathname;
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? join(execSync("npm root -g").toString().trim(), "playwright"));
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".jpg": "image/jpeg" };
const server = createServer(async (req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/\/$/, "/index.html");
  const body = await readFile(join(root, path)).catch(() => null);
  res.writeHead(body ? 200 : 404, { "content-type": types[extname(path)] ?? "application/octet-stream" }).end(body);
}).listen(0);
await new Promise((ok) => server.once("listening", ok));
const home = `http://localhost:${server.address().port}/`;
const browser = await chromium.launch();

async function open(options = {}, answer = null) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true, ...options });
  const page = await context.newPage(), outside = [], errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route((url) => url.hostname !== "localhost", async (route) => {
    const path = new URL(route.request().url()).pathname;
    outside.push(path);
    if (path === "/api/health") return route.fulfill({ json: {}, headers: { "access-control-allow-origin": "*" } });
    const { status = 200, json, wait = 0 } = answer(outside.filter((p) => p === "/api/read").length);
    await new Promise((ok) => setTimeout(ok, wait));
    return route.fulfill({ status, json, headers: { "access-control-allow-origin": "*" } });
  });
  await page.goto(home);
  await page.waitForSelector("[data-ready] #list tr");
  return { page, outside, errors, close: () => context.close() };
}
const values = (page) => page.$$eval(".field textarea", (all) => all.map((v) => v.value));
const states = (page) => page.$$eval(".field .state", (all) => all.map((v) => v.textContent));
const row = (page, n) => page.$eval(`#list tr:nth-child(${n})`, (tr) => [...tr.cells].slice(0, 5).map((c) => c.textContent));
const example = async (name) => JSON.parse(await readFile(join(root, `examples/${name}.json`), "utf8"));

const tests = {
  async "photo, values and all receipts are seen together on arrival, without calling the server"() {
    for (const viewport of [{ width: 1440, height: 900 }, { width: 2560, height: 1355 }]) {
      const { page, outside, errors, close } = await open({ viewport });
      assert.deepEqual(await values(page), ["CÀ PHÊ GÓC PHỐ ĐỎ", "45 Ngõ Trạm, Hoàn Kiếm, Hà Nội", "03/12/2026", "09:58", "181.000"]);
      assert.deepEqual(await states(page), Array(5).fill("Khớp dòng in"));
      assert.deepEqual(await row(page, 2), ["TẠP HOÁ NHÀ MÂY", "14/11/2026", "18:42", "154.500", "Đủ 5 mục"]);
      assert.equal(await page.textContent("#sum"), "2 hóa đơn, cộng 335.500 đồng");
      const look = await page.evaluate(() => {
        const inside = (el) => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth; };
        const words = [...document.querySelectorAll("body *")].filter((e) => e.checkVisibility() && !e.children.length && (e.textContent.trim() || e.value));
        return { scrolls: document.documentElement.scrollHeight - innerHeight, seen: [...document.querySelectorAll(".box, .field, .crop, #list tr, #csv")].every(inside), sizes: [...new Set(words.map((e) => parseFloat(getComputedStyle(e).fontSize)))] };
      });
      assert.deepEqual([look.scrolls, look.seen], [0, true]);
      assert.ok(Math.max(...look.sizes) <= 20 && look.sizes.length <= 5, `type sizes ${look.sizes}`);
      assert.deepEqual([outside, errors], [[], []]);
      await close();
    }
  },
  async "a value and its place on the photo are chosen together"() {
    const { page, errors, close } = await open();
    await page.click('.field[data-field="total"] .crops');
    assert.equal(await page.locator(".box.is-on").getAttribute("data-field"), "total");
    await page.waitForTimeout(300);
    const [box, view] = [await page.locator(".box.is-on").boundingBox(), await page.locator("#viewer").boundingBox()];
    assert.ok(box.x > view.x && box.x + box.width < view.x + view.width && box.y > view.y && box.y + box.height < view.y + view.height);
    assert.ok(parseInt(await page.textContent("#scale")) > 100);
    await page.keyboard.press("Escape");
    assert.equal(await page.textContent("#scale"), "100%");
    await page.waitForTimeout(300);
    await page.click('.box[data-field="date"]');
    assert.equal(await page.locator(".field.is-on").getAttribute("data-field"), "date");
    assert.deepEqual(errors, []);
    await close();
  },
  async "a correction by hand reaches the table, the JSON and the file"() {
    const { page, errors, close } = await open();
    const total = page.locator('.field[data-field="total"] textarea'), state = page.locator('.field[data-field="total"] .state');
    await total.fill("một trăm");
    assert.equal(await state.textContent(), "Kiểm lại");
    assert.equal((await row(page, 1))[4], "Kiểm lại tổng tiền");
    await total.fill("191.000 đ");
    assert.equal(await state.textContent(), "Đã sửa tay");
    assert.equal(await page.textContent("#sum"), "2 hóa đơn, cộng 345.500 đồng");
    await page.click('[data-view="json"]');
    const json = JSON.parse(await page.textContent("#json"));
    assert.deepEqual([json.total.value, json.total.corrected, json.date.corrected], [191000, true, undefined]);
    const wait = page.waitForEvent("download");
    await page.click("#csv");
    const text = await readFile(await (await wait).path(), "utf8");
    assert.deepEqual(text.trim().split("\r\n").slice(1).map((l) => l.split(",").at(-1)), ["154500", "191000"]);
    await page.click('[data-view="fields"]');
    await total.fill("181.000");
    assert.equal(await state.textContent(), "Khớp dòng in");
    await page.click("#list tr:nth-child(2)");
    await page.waitForFunction(() => document.querySelector(".field textarea").value.startsWith("TẠP HOÁ"));
    for (let n = 0; n < 2; n++) await page.locator(".drop").first().click();
    assert.ok(await page.locator("#blank").isVisible());
    await page.click("#samples");
    await page.waitForFunction(() => document.querySelectorAll("#list tr").length === 2);
    assert.deepEqual(errors, []);
    await close();
  },
  async "photos of the visitor are read one after another, and a failure keeps what was there"() {
    const partial = await example("ca-phe"), whole = await example("tap-hoa");
    partial.fields.time = { printed: null, value: null, boxes: [] };
    partial.fields.total = { printed: "181000", value: 181000, boxes: [] };
    const { page, outside, errors, close } = await open({}, (n) => (n === 1 ? { json: whole, wait: 300 } : n === 2 ? { json: partial, wait: 300 } : { status: 429, json: { detail: "visitor-hour" } }));
    await page.setInputFiles("#file", [join(root, "samples/tap-hoa.jpg"), join(root, "samples/ca-phe.jpg")]);
    await page.waitForFunction(() => document.querySelector("#list tr:nth-child(1) .state").textContent === "Đang chờ" && document.querySelector("#list tr:nth-child(2) .state").textContent.startsWith("Đang đọc"));
    await page.waitForFunction(() => document.querySelector("#list tr:nth-child(1) .state").textContent === "Kiểm lại giờ, tổng tiền");
    assert.equal(outside.filter((p) => p === "/api/read").length, 2);
    await page.click("#list tr:nth-child(1)");
    await page.waitForFunction(() => document.querySelector(".field textarea").value.startsWith("CÀ PHÊ"));
    assert.deepEqual((await states(page)).slice(3), ["Không thấy", "Kiểm lại"]);
    assert.match(await page.textContent('.field[data-field="total"] .note'), /181\.000 đồng .*Không có dòng in nào/);
    await page.click("#live");
    await page.waitForSelector("#message:not([hidden])");
    assert.match(await page.textContent("#message"), /hết lượt đọc của giờ này.*lần đọc trước/);
    assert.equal((await values(page))[4], "181000");
    assert.deepEqual(errors, []);
    await close();
  },
  async "a photo that is no receipt, and a file that is no photo, are told so"() {
    const none = await example("ca-phe");
    for (const k of Object.keys(none.fields)) none.fields[k] = { printed: null, value: null, boxes: [] };
    const { page, errors, close } = await open({}, () => ({ json: none }));
    await page.setInputFiles("#file", join(root, "samples/ca-phe.jpg"));
    await page.waitForFunction(() => document.querySelector("#list tr .state").textContent === "Không thấy mục nào");
    assert.match(await page.textContent("#message"), /có thể không phải hóa đơn/);
    assert.equal(await page.textContent("#sum"), "3 hóa đơn, cộng 335.500 đồng, 1 tờ thiếu tổng tiền");
    await page.setInputFiles("#file", { name: "ghi chú.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
    await page.waitForFunction(() => document.querySelector("#message").textContent.includes("không phải ảnh JPG"));
    assert.equal(await page.locator("#list tr").count(), 3);
    assert.deepEqual(errors, []);
    await close();
  },
  async "phones get no sideways scroll, and reduced motion gets none"() {
    for (const width of [390, 320]) {
      const phone = await open({ viewport: { width, height: 844 } });
      assert.equal(await phone.page.evaluate(() => document.documentElement.scrollWidth), width);
      await phone.page.click('.field[data-field="date"] .crops');
      assert.equal(await phone.page.locator(".box.is-on").count(), 1);
      assert.deepEqual(phone.errors, []);
      await phone.close();
    }
    const still = await open({ reducedMotion: "reduce" });
    await still.page.click('.field[data-field="total"] .crops');
    assert.equal(await still.page.evaluate(() => document.getAnimations().length), 0);
    await still.close();
  },
};
let failed = 0;
await Promise.all(Object.entries(tests).map(([name, run]) => run().then(() => console.log("ok  ", name), (e) => (failed++, console.log("FAIL", name, "\n", e.message)))));
await browser.close();
server.close();
process.exit(failed ? 1 : 0);
