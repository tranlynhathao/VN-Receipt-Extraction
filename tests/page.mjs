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
  await page.waitForFunction(() => !document.querySelector("#tear").disabled);
  return { page, outside, errors, close: () => context.close() };
}
const values = (page) => page.$$eval(".val", (all) => all.map((v) => v.textContent));
const strips = (page) => page.waitForFunction(() => { const c = [...document.querySelectorAll("#paper .crop")]; return c.length && c.every((x) => getComputedStyle(x).visibility === "visible") && !document.querySelector("#bench > .crop"); });

const tests = {
  async "opening the page prints a recorded receipt without calling the server"() {
    const { page, outside, errors, close } = await open();
    assert.deepEqual(await values(page), ["CÀ PHÊ GÓC PHỐ ĐỎ", "45 Ngõ Trạm, Hoàn Kiếm, Hà Nội", "03/12/2026", "09:58", "181.000"]);
    await strips(page);
    assert.equal(await page.locator("#paper .crop").count(), 5);
    assert.equal(await page.locator(".box.is-in").count(), 5);
    await page.locator('.field[data-field="total"]').click();
    assert.equal(await page.locator(".box.is-hot").getAttribute("data-field"), "total");
    assert.deepEqual([outside, errors], [[], []]);
    await close();
  },
  async "slips go onto the spike, come back, and leave as a table"() {
    const { page, errors, close } = await open();
    await page.click("#tear");
    await page.waitForFunction(() => document.querySelector("#sum").textContent === "1 tờ, cộng 181.000 đồng");
    assert.ok(await page.locator("#tear").isDisabled());
    await page.click('[data-sample="tap-hoa"]');
    await page.waitForFunction(() => !document.querySelector("#tear").disabled);
    await strips(page);
    const edge = await page.locator("#edge").boundingBox();
    await page.mouse.move(edge.x + 100, edge.y + 10);
    await page.mouse.down();
    await page.mouse.move(edge.x + 130, edge.y, { steps: 3 });
    assert.equal(await page.locator("#pins li").count(), 1, "a short pull must not tear");
    await page.mouse.move(edge.x + 270, edge.y - 40, { steps: 5 });
    await page.mouse.up();
    assert.equal(await page.textContent("#sum"), "2 tờ, cộng 335.500 đồng");
    const wait = page.waitForEvent("download");
    await page.click("#csv");
    const file = await readFile(await (await wait).path(), "utf8");
    assert.deepEqual(file.trim().split("\r\n").slice(1).map((l) => l.split(",").at(-1)), ["181000", "154500"]);
    await page.waitForTimeout(800);
    await page.locator(".slip").last().click();
    await page.waitForFunction(() => document.querySelector(".total .val").textContent === "181.000" && !document.querySelector("#tear").disabled);
    await page.locator(".off").first().click();
    assert.equal(await page.textContent("#sum"), "1 tờ, cộng 181.000 đồng");
    assert.deepEqual(errors, []);
    await close();
  },
  async "a photo of the visitor is read through the server, and a failure keeps what was there"() {
    const example = JSON.parse(await readFile(join(root, "examples/ca-phe.json"), "utf8"));
    const partial = structuredClone(example);
    partial.fields.time = { printed: null, value: null, boxes: [] };
    partial.fields.total = { printed: "181000", value: 181000, boxes: [] };
    const { page, outside, errors, close } = await open({}, (n) => (n === 1 ? { json: partial, wait: 400 } : { status: 429, json: { detail: "visitor-hour" } }));
    await page.setInputFiles("#file", join(root, "samples/tap-hoa.jpg"));
    await page.waitForSelector("#scan.is-on", { state: "attached" });
    await page.waitForFunction(() => document.querySelector("#status-text").textContent.startsWith("Đã đọc xong"));
    const [, , , time, total] = await values(page);
    assert.deepEqual([time, total], ["Không thấy trên hóa đơn", "181000"]);
    assert.match(await page.textContent(".total .note"), /181\.000 đồng .*nên kiểm lại/);
    await page.click("#live");
    await page.waitForFunction(() => document.querySelector("#status").dataset.state === "error");
    assert.match(await page.textContent("#foot-msg"), /hết lượt đọc của giờ này.*lần đọc trước/);
    assert.equal((await values(page))[4], "181000");
    assert.deepEqual(outside.filter((p) => p === "/api/read").length, 2);
    assert.deepEqual(errors, []);
    await close();
  },
  async "phones get no sideways scroll, and reduced motion gets the finished slip"() {
    const phone = await open({ viewport: { width: 390, height: 844 } });
    assert.equal(await phone.page.evaluate(() => document.documentElement.scrollWidth), 390);
    await phone.page.locator('.field[data-field="date"]').click();
    assert.deepEqual(phone.errors, []);
    await phone.close();
    const still = await open({ reducedMotion: "reduce" });
    assert.deepEqual(await still.page.evaluate(() => [document.getAnimations().length, document.querySelectorAll(".box.is-in").length, document.querySelectorAll("#bench > .crop").length]), [0, 5, 0]);
    await still.page.click("#tear");
    assert.equal(await still.page.locator(".slip").isVisible(), true);
    await still.close();
  },
};
let failed = 0;
await Promise.all(Object.entries(tests).map(([name, run]) => run().then(() => console.log("ok  ", name), (e) => (failed++, console.log("FAIL", name, "\n", e.message)))));
await browser.close();
server.close();
process.exit(failed ? 1 : 0);
