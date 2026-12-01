// frontend/tests/gesture_filter.mjs - One Euro filter and active zone - node --experimental-strip-types tests/gesture_filter.mjs
import { OneEuro2D } from "../src/gesture/oneeuro.ts";
import { mapToScreen, DEFAULT_ZONE } from "../src/gesture/zone.ts";
import { seeded } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const near = (a, b, e = 1e-9) => Math.abs(a - b) < e;

{ // jitter +-0.003 around a still point
  const f = new OneEuro2D();
  const rnd = seeded(3);
  let rawDev = 0, outDev = 0, n = 0;
  for (let i = 0; i < 300; i++) {
    const p = { x: 0.5 + (rnd() - 0.5) * 0.006, y: 0.4 + (rnd() - 0.5) * 0.006 };
    const o = f.filter(p, 1000 + i * 33);
    if (i >= 30) { rawDev += Math.hypot(p.x - 0.5, p.y - 0.4); outDev += Math.hypot(o.x - 0.5, o.y - 0.4); n++; }
  }
  const cut = 1 - outDev / rawDev;
  check("jitter cut by at least 70 percent", cut >= 0.7, `cut=${(cut * 100).toFixed(1)}%`);
}

{ // fast sweep: 2 views per second for 1 s after a settled start, lag measured as time offset on the ramp
  const f = new OneEuro2D();
  for (let i = 0; i < 30; i++) f.filter({ x: 0.1, y: 0.5 }, i * 33);
  const v = 2; // view widths per second
  let lagMs = 0;
  for (let i = 0; i < 40; i++) {
    const t = 1000 + i * 33;
    const raw = 0.1 + (v * (t - 1000)) / 1000;
    const o = f.filter({ x: raw, y: 0.5 }, t);
    lagMs = ((raw - o.x) / v) * 1000;
  }
  check("fast sweep lags under 40 ms after settling", lagMs < 40 && lagMs >= 0, `lag=${lagMs.toFixed(1)}ms`);
}

{ // degenerate timestamps
  const f = new OneEuro2D();
  const a = f.filter({ x: 0.2, y: 0.2 }, 100);
  const b = f.filter({ x: 0.9, y: 0.9 }, 100);
  const c = f.filter({ x: 0.9, y: 0.9 }, 50);
  const d = f.filter({ x: 0.3, y: 0.3 }, 133);
  check("equal timestamp keeps the previous output", near(a.x, b.x) && near(a.y, b.y));
  check("older timestamp keeps the previous output", near(a.x, c.x));
  check("filter stays finite after bad timestamps", Number.isFinite(d.x) && Number.isFinite(d.y));
  f.reset();
  const e = f.filter({ x: 0.7, y: 0.1 }, 10);
  check("reset restarts from the next point", near(e.x, 0.7) && near(e.y, 0.1));
}

{ // zone
  const z = DEFAULT_ZONE;
  const tl = mapToScreen({ x: z.x0, y: z.y0 });
  const br = mapToScreen({ x: z.x1, y: z.y1 });
  const mid = mapToScreen({ x: (z.x0 + z.x1) / 2, y: (z.y0 + z.y1) / 2 });
  check("zone corners map to screen corners", near(tl.x, 0) && near(tl.y, 0) && near(br.x, 1) && near(br.y, 1));
  check("zone centre maps to screen centre", near(mid.x, 0.5) && near(mid.y, 0.5));
  const out = mapToScreen({ x: -0.3, y: 1.4 });
  check("outside the zone is clamped to 0..1", out.x === 0 && out.y === 1);
  const c = mapToScreen({ x: 0.5, y: 0.5 }, { x0: 0.25, x1: 0.75, y0: 0, y1: 1 });
  check("custom zone", near(c.x, 0.5) && near(c.y, 0.5) && near(mapToScreen({ x: 0.75, y: 1 }, { x0: 0.25, x1: 0.75, y0: 0, y1: 1 }).x, 1));
}

console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
