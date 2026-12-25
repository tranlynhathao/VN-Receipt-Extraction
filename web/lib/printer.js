// Motion of the paper. Everything here is decoration over a finished page: the values are in place before it starts.

const copy = (el) => {
  const c = el.cloneNode(true);
  for (const x of [c, ...c.querySelectorAll("[id]")]) x.removeAttribute("id");
  c.setAttribute("aria-hidden", "true");
  c.inert = true;
  return c;
};
/** A copy of `el` lying over `stage` exactly where `el` is. */
function lift(el, stage) {
  const a = el.getBoundingClientRect(), s = stage.getBoundingClientRect(), c = copy(el);
  Object.assign(c.style, { position: "absolute", margin: 0, left: `${a.left - s.left}px`, top: `${a.top - s.top}px`, width: `${el.offsetWidth}px`, zIndex: 5, pointerEvents: "none" });
  stage.append(c);
  return c;
}

let flying = [];
export function stop() {
  for (const { clone, crop } of flying) (clone.remove(), (crop.style.visibility = ""));
  flying = [];
}

/** The paper comes out of the slot line by line, with the short stop of a print head between two lines. */
export function print(paper, lines) {
  const top = paper.getBoundingClientRect().top, height = paper.offsetHeight, steps = [];
  let time = 0, out = 0;
  for (const line of lines) {
    const end = Math.min(height, line.getBoundingClientRect().bottom - top);
    if (end <= out) continue;
    steps.push({ time, out, easing: `steps(${Math.max(2, Math.round((end - out) / 9))}, end)` });
    time += 50 + (end - out) * 1.5;
    steps.push({ time, out: end, easing: "linear" });
    time += 55;
    out = end;
  }
  steps.push({ time, out: height });
  return paper.animate(steps.map(({ time: t, out: o, easing }) => ({ offset: t / time, transform: `translateY(${height - o}px)`, easing: easing ?? "linear" })), { duration: time });
}

/** Each strip leaves its line on the photo and sticks under the value it proves. */
export function stick(pairs, stage, delay) {
  stop();
  const ends = pairs.map(({ crop, box }) => ({ crop, box, clone: lift(crop, stage), to: crop.getBoundingClientRect(), from: box.getBoundingClientRect() }));
  flying = ends;
  ends.forEach(({ crop, box, clone, to, from }, i) => {
    crop.style.visibility = "hidden";
    clone.style.transformOrigin = "0 0";
    const scale = from.height / to.height, start = `translate(${from.right - to.width * scale - to.left}px, ${from.top - to.top}px) scale(${scale})`;
    const run = clone.animate(
      [{ transform: start, opacity: 0 }, { transform: start, opacity: 1, offset: 0.12, easing: "cubic-bezier(.6,0,.15,1)" }, { transform: "none", opacity: 1 }],
      { duration: 760, delay: delay + i * 110, fill: "both" },
    );
    setTimeout(() => box.classList.add("is-in"), delay + i * 110);
    run.finished.then(() => (clone.remove(), (crop.style.visibility = "")), () => {});
  });
}

/** An unwanted slip falls off the counter. */
export function discard(paper, stage) {
  stop();
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = lift(paper, stage);
  c.animate([{ transform: "none", opacity: 1 }, { transform: "translate(40px, 420px) rotate(14deg)", opacity: 0 }], { duration: 420, easing: "cubic-bezier(.5,0,.9,.6)" }).finished.then(() => c.remove());
}

/** A torn slip shrinks onto the spike; its place there shows up when it lands. */
export function throwTo(paper, slip, stage) {
  stop();
  const c = lift(paper, stage), from = c.getBoundingClientRect(), to = slip.getBoundingClientRect();
  c.style.transformOrigin = "0 0";
  slip.style.visibility = "hidden";
  const scale = to.width / from.width;
  c.animate(
    [
      { transform: "none", easing: "cubic-bezier(.3,0,.6,1)" },
      { transform: "translate(14px, -46px) rotate(5deg)", offset: 0.3, easing: "cubic-bezier(.5,0,.2,1)" },
      { transform: `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${scale}, ${to.height / from.height})`, opacity: 1, offset: 0.96 },
      { transform: `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${scale}, ${to.height / from.height})`, opacity: 0 },
    ],
    { duration: 640 },
  ).finished.then(() => {
    c.remove();
    slip.style.visibility = "";
    slip.animate([{ translate: "0 -10px" }, { translate: "0 0" }], { duration: 180, easing: "ease-in" });
  });
}
