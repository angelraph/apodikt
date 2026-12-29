// Starts the landing animation, off the main thread where the browser allows it.
import type { Setup, State } from "./strands";

async function hero(root: HTMLElement) {
  const canvas = root.querySelector("canvas")!;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const setup: Setup = { small: innerWidth < 760, calm };
  let paused = calm, touched = false;
  const pause = root.querySelector<HTMLButtonElement>("[data-pause]")!;
  const label = () => { pause.setAttribute("aria-label", paused ? "Play animation" : "Pause animation"); pause.toggleAttribute("data-paused", paused); };
  const tell = (what: string) => {
    if (what === "none") root.classList.add("still");
    else { paused = true; label(); }
  };

  let send: (s: State) => void;
  if ("transferControlToOffscreen" in canvas && "requestAnimationFrame" in window) {
    const worker = new Worker(new URL("./hero.worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (e) => tell(e.data);
    worker.onerror = () => tell("none");
    const off = canvas.transferControlToOffscreen();
    worker.postMessage({ canvas: off, setup }, [off]);
    send = (s) => worker.postMessage(s);
  } else {
    const { engine } = await import("./strands");
    const update = engine(canvas, setup, tell);
    if (!update) return;
    send = update;
  }

  new ResizeObserver(() => send({
    width: canvas.clientWidth, height: canvas.clientHeight, wide: innerWidth > 1040,
    dpr: Math.min(devicePixelRatio || 1, setup.small ? 1.5 : 1.75),
  })).observe(canvas);
  let near = true;
  const seen = () => send({ seen: near && !document.hidden });
  new IntersectionObserver(([e]) => { near = e.isIntersecting; seen(); }).observe(canvas);
  document.addEventListener("visibilitychange", seen);
  if (matchMedia("(hover: hover)").matches) {
    root.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      send({ pointer: [e.clientX - r.left, e.clientY - r.top] });
    });
    root.addEventListener("pointerleave", () => send({ pointer: null }));
  }

  const choices = [...root.querySelectorAll<HTMLButtonElement>("[data-show]")];
  const choose = (kind: string) => {
    root.dataset.kind = kind;
    choices.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.show === kind)));
    send({ broken: kind === "broken" });
  };
  choices.forEach((b) => b.addEventListener("click", () => { touched = true; choose(b.dataset.show!); }));
  pause.addEventListener("click", () => { paused = !paused; touched = paused; label(); send({ paused }); });
  label();
  setTimeout(() => choose(root.dataset.kind!), calm ? 0 : 900); // let the strands grow in, then break the rule
  // The story plays on by itself until someone takes over, reads with the keyboard or rests the pointer on it.
  const card = root.querySelector<HTMLElement>(".story")!;
  if (!calm) setInterval(() => {
    if (touched || paused || !near || document.hidden || card.matches(":hover, :focus-within")) return;
    choose(choices[(choices.findIndex((b) => b.dataset.show === root.dataset.kind) + 1) % choices.length].dataset.show!);
  }, 6500);
}

const el = document.querySelector<HTMLElement>("[data-hero]");
// Text and buttons first. The animation starts once the browser has nothing better to do.
const begin = () => ("requestIdleCallback" in window ? requestIdleCallback(() => hero(el!), { timeout: 1500 }) : setTimeout(() => hero(el!), 200));
if (el) (document as any).prerendering ? document.addEventListener("prerenderingchange", begin, { once: true }) : begin();
