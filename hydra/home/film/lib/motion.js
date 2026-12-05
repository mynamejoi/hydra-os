// motion.js: the small toolkit the welcome film is drawn with. Everything here is a pure function of its
// arguments: no timers, no randomness, no state carried between frames (the text layout cache only memoises).

export const TAU = Math.PI * 2;
export const W = 1920, H = 1080;

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const prog = (u, a, b) => clamp((u - a) / (b - a));

export const E = {
  linear: (t) => t,
  inOutSine: (t) => -(Math.cos(Math.PI * t) - 1) / 2,
  // CSS-style cubic-bezier(x1, y1, x2, y2), solved by bisection.
  bezier: (x1, y1, x2, y2) => (x) => {
    const b = (p1, p2, t) => 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3;
    let lo = 0, hi = 1;
    for (let i = 0; i < 26; i++) { const m = (lo + hi) / 2; if (b(x1, x2, m) < x) lo = m; else hi = m; }
    return b(y1, y2, (lo + hi) / 2);
  },
};

export const font = (size, weight, family) => `${Math.round(weight)} ${Math.round(size)}px ${family}`;
const layoutCache = new Map();
// a string's width with tracking, memoised by font and text
export function layout(ctx, str, f, track = 0) {
  const key = `${f}|${track}|${str}`;
  if (layoutCache.has(key)) return layoutCache.get(key);
  ctx.save();
  ctx.font = f; ctx.letterSpacing = `${track}px`;
  const m = ctx.measureText(str);
  ctx.restore();
  const L = { width: m.width - (str.length ? track : 0) };
  if (layoutCache.size > 4000) layoutCache.clear();
  layoutCache.set(key, L);
  return L;
}
export function rrect(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, Math.max(0, Math.min(r, w / 2, h / 2))); }
