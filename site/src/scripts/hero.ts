// Every strand is one possible run of a contract. The two outer lines are the
// rule. When the rule holds, no strand can leave. When it breaks, one does.
// Phones get a lighter weave; slow devices drop to half of that, then to a still image.
const SMALL = innerWidth < 760;
const STRANDS = SMALL ? 66 : 132, SEGMENTS = SMALL ? 64 : 110;

const vertex = `#version 300 es
precision highp float;
in vec2 a;
uniform vec2 uSize; uniform float uTime, uBreak, uDpr, uGrow; uniform vec2 uPointer; uniform float uWide;
out float vT; out float vDepth; out float vSide; flat out float vKind; out float vOut;
const float N = float(${STRANDS});
float hash(float n){ return fract(sin(n*127.1)*43758.5453); }
float room(float t){ return uSize.y * (.02 + .335*smoothstep(0., .8, t)) * (1. + .045*sin(t*5. - uTime*.35)); }
float mid(float t){ return uSize.y * (.515 + .035*sin(t*3.1 + uTime*.22) * smoothstep(0.,.5,t)); }
vec3 at(float t, float id){
  float x = mix(uWide > .5 ? uSize.x*.43 : -uSize.x*.04, uSize.x*1.03, t);
  float A = room(t), y, z = 0.;
  if (id >= N + 1.) { y = mid(t) + (id > N + 1.5 ? 1. : -1.) * A; }
  else {
    bool rogue = id >= N;
    float s = rogue ? .58 : (id/(N-1.))*2. - 1.;
    float sheet = rogue ? 0. : mod(id, 3.);
    float turn = t*(3.1 + sheet*.55) + uTime*(.16 + sheet*.03) + sheet*2.1;
    float w = s*cos(turn)*.72 + .3*sin(turn*.7 + sheet*1.9 + s*1.3) + .05*sin(t*13. + uTime*.6 + hash(id)*6.28);
    z = s*sin(turn);
    y = mid(t) + A * .95 * tanh(w*1.25);
    if (rogue) { float e = smoothstep(.5, .93, t); y = mid(t) - A*(.55*smoothstep(0.,.45,t) + uBreak*e*e*1.55 - (1.-uBreak)*.1*sin(t*6.+uTime*.5)); z = 1.; }
  }
  vec2 d = vec2(x, y) - uPointer; float f = exp(-dot(d,d)/(uSize.y*uSize.y*.018));
  if (id < N) y += d.y * f * .42;
  return vec3(x, y, z);
}
void main(){
  float id = float(gl_InstanceID), t = a.x;
  vec3 p = at(t, id), q = at(t + .004, id);
  vec2 n = normalize(vec2(p.y - q.y, q.x - p.x));
  vKind = id >= N + 1. ? 2. : id >= N ? 1. : 0.;
  float w = vKind > 1.5 ? 1.5 : vKind > .5 ? mix(1.3, 3.4, uBreak) : 1.25 + p.z*.35;
  p.xy += n * a.y * (w*.5*uDpr + uDpr);
  vT = t; vDepth = p.z; vSide = a.y * (w*.5 + 1.);
  vOut = vKind > .5 && vKind < 1.5 ? smoothstep(.98, 1.04, abs(p.y - mid(t))/room(t)) : 0.;
  gl_Position = vec4(p.x/uSize.x*2.-1., 1.-p.y/uSize.y*2., 0., 1.);
}`;
const fragment = `#version 300 es
precision highp float;
in float vT, vDepth, vSide, vOut; flat in float vKind;
uniform float uBreak, uTime, uGrow, uWide;
out vec4 color;
void main(){
  float w = vKind > 1.5 ? 1.5 : vKind > .5 ? mix(1.3, 3.4, uBreak) : 1.25 + vDepth*.35;
  float edge = 1. - smoothstep(w*.5 - .5, w*.5 + .5, abs(vSide));
  float shown = 1. - smoothstep(uGrow - .06, uGrow, vT);
  vec3 c; float o;
  if (vKind > 1.5) { c = vec3(.05,.106,.133); o = .85*smoothstep(.12,.3,vT); }
  else if (vKind > .5) {
    c = mix(vec3(.043,.478,.357), vec3(.878,.27,.165), uBreak);
    float pulse = exp(-pow((fract(uTime*.16) * 1.25 - vT)*22., 2.));
    o = mix(.5, .95, uBreak) ; c = mix(c, vec3(1.,.62,.45), pulse*uBreak*.8);
  } else {
    float d = vDepth*.5 + .5;
    c = mix(vec3(.45,.72,.78), mix(vec3(.02,.36,.31), vec3(.06,.62,.45), vT), d);
    c = mix(c, vec3(.52,.62,.65), uBreak*.62);
    o = mix(.26, .78, d) * smoothstep(0., .05, vT);
  }
  float a = o * edge * shown; color = vec4(c*a, a);
}`;

export function hero(root: HTMLElement) {
  const canvas = root.querySelector("canvas")!;
  const gl = canvas.getContext("webgl2", { alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: "low-power" });
  if (!gl) return void root.classList.add("still");
  const make = (type: number, src: string) => {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(s));
    return s;
  };
  const prog = gl.createProgram()!;
  gl.attachShader(prog, make(gl.VERTEX_SHADER, vertex));
  gl.attachShader(prog, make(gl.FRAGMENT_SHADER, fragment));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return void root.classList.add("still");
  gl.useProgram(prog);
  const mesh = new Float32Array((SEGMENTS + 1) * 4);
  for (let i = 0; i <= SEGMENTS; i++) mesh.set([i / SEGMENTS, -1, i / SEGMENTS, 1], i * 4);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, mesh, gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "a");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const u = Object.fromEntries(["uSize", "uTime", "uBreak", "uDpr", "uGrow", "uPointer", "uWide"].map((n) => [n, gl.getUniformLocation(prog, n)]));

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let time = 9, last = 0, broken = 0, target = 0, grow = calm.matches ? 1.1 : 0.05, seen = true, paused = calm.matches, raf = 0, dpr = 1, slow = 0, frames = 0, step = 1;
  let px = -1e4, py = -1e4, gx = -1e4, gy = -1e4;

  const draw = () => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(u.uSize, canvas.width, canvas.height);
    gl.uniform1f(u.uTime, time); gl.uniform1f(u.uBreak, broken); gl.uniform1f(u.uDpr, dpr);
    gl.uniform1f(u.uGrow, grow); gl.uniform2f(u.uPointer, px, py);
    gl.uniform1f(u.uWide, innerWidth > 1040 ? 1 : 0);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (SEGMENTS + 1) * 2, STRANDS + 3);
  };
  const frame = (now: number) => {
    if (SMALL && now - last < 28) { raf = 0; return wake(); }
    const gap = now - last;
    if (gap < 1000 && ++frames > 3) {
      slow = slow * 0.85 + gap * 0.15;
      if (frames > 14 && slow > 42) {
        if (step === 1) { step = 2; frames = 0; slow = 0; dpr = 1; canvas.width = canvas.clientWidth; canvas.height = canvas.clientHeight; }
        else if (!paused && frames > 24) { paused = true; grow = 1.1; broken = target; label(); }
      }
    }
    const dt = Math.min(0.05, gap / 1000 || 0);
    last = now; raf = 0;
    if (!paused) time += dt;
    grow = Math.min(1.1, grow + dt * 1.1);
    broken += (target - broken) * Math.min(1, dt * 4.5);
    if (gx > -1e3 && px < -1e3) { px = gx; py = gy; }
    px += (gx - px) * Math.min(1, dt * 9); py += (gy - py) * Math.min(1, dt * 9);
    draw();
    if (seen && !document.hidden && (!paused || Math.abs(target - broken) > 0.002 || grow < 1.1)) wake();
  };
  const wake = () => { raf ||= requestAnimationFrame(frame); };
  const restart = () => { last = performance.now(); wake(); };

  new ResizeObserver(() => {
    if (step === 1) dpr = Math.min(devicePixelRatio || 1, SMALL ? 1.5 : 1.75);
    canvas.width = Math.round(canvas.clientWidth * dpr);
    canvas.height = Math.round(canvas.clientHeight * dpr);
    draw(); restart();
  }).observe(canvas);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) restart(); }).observe(canvas);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) restart(); });
  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); root.classList.add("still"); });
  if (matchMedia("(hover: hover)").matches) {
    root.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      gx = (e.clientX - r.left) * dpr; gy = (e.clientY - r.top) * dpr;
    });
    root.addEventListener("pointerleave", () => { gx = gy = px = py = -1e4; });
  }

  const choices = [...root.querySelectorAll<HTMLButtonElement>("[data-show]")];
  const choose = (kind: string) => {
    target = kind === "broken" ? 1 : 0;
    root.dataset.kind = kind;
    choices.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.show === kind)));
    if (calm.matches) { broken = target; draw(); }
    restart();
  };
  let touched = false;
  choices.forEach((b) => b.addEventListener("click", () => { touched = true; choose(b.dataset.show!); }));
  if (!calm.matches) setTimeout(() => { if (!touched) choose("broken"); }, 5200);
  const pause = root.querySelector<HTMLButtonElement>("[data-pause]")!;
  const label = () => { pause.setAttribute("aria-label", paused ? "Play animation" : "Pause animation"); pause.toggleAttribute("data-paused", paused); };
  pause.addEventListener("click", () => { paused = !paused; touched = true; label(); restart(); });
  label();
}

const el = document.querySelector<HTMLElement>("[data-hero]");
// Text and buttons first. The animation starts once the browser has nothing better to do.
const begin = () => ("requestIdleCallback" in window ? requestIdleCallback(() => hero(el!), { timeout: 1500 }) : setTimeout(() => hero(el!), 200));
if (el) (document as any).prerendering ? document.addEventListener("prerenderingchange", begin, { once: true }) : begin();
