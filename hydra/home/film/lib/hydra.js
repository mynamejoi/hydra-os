// hydra.js: Hydra-OS's look for the welcome film, from the product's kit (style.css, icons.json).
// Cut from the marketing film's own hydra.js: the tiles are drawn here rather than from shots, the words a person
// reads are larger so they hold at the side panel's width, and the captions are Home's own HTML, not drawn here.
// Everything here draws at a given alpha and position; film.js owns the timing.
//
// Who says what:
//   You     typed into the chat box letter by letter, sent as a dark bubble, labelled "You" (a dark pill)
//   Claude  a reply in plain ink text on the chat card, labelled "Claude" (a light pill): lighter than You
//   tool    Hydra-OS's discs and tiles by page; a tile's role label is the kit's glass plate with the page's bar
import * as M from './motion.js';

const { W, H, prog, lerp, clamp, rrect, layout, font, TAU } = M;
void W;

// ------------------------------------------------------------------ tokens (style.css)
export const SANS = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", system-ui, sans-serif';
export const C = {
  ink: '#10141f', ink2: 'rgba(16,20,31,0.72)', white: '#ffffff',
  lime: '#b7e541',                                   // --stepfill: the one thing moving the story
  glass: 'rgba(255,255,255,0.86)', disc: 'rgba(255,255,255,0.74)', edge: 'rgba(255,255,255,0.62)',
  solid: '#f5f6f8', shade: 'rgba(10,30,70,0.30)', you: '#161a24', line: 'rgba(16,20,31,0.12)',
};
export const SKY = [[0, '#144c9c'], [0.45, '#2068bc'], [0.78, '#5a9ce0'], [1, '#b4d6f3']];

// The pages: the kit's approved colour pair where it has one, else oklch(48% .12 accent) (style.css :where(body)).
// The five from the Shop carry their own "does" line from the Shop's catalog; Building its own column's line.
export const PAGE = {
  home: { name: 'Home', icon: 'home', color: C.ink },
  goals: { name: 'Goals', icon: 'target', color: '#0e6b74' },
  research: { name: 'Research', icon: 'scope', color: '#7c3f90' },
  finance: { name: 'Finance', icon: 'wallet', color: '#1c56ad', does: 'Counts your money goals for you, every morning.' },
  people: { name: 'People', icon: 'users', color: '#934419', does: 'Who to reach out to this week, and why now, every morning.' },
  inbox: { name: 'Inbox', icon: 'mail', color: 'oklch(48% 0.12 325)', does: 'Says what’s waiting on you in your mail and calendar, every morning.' },
  content: { name: 'Content', icon: 'video', color: '#ad2f2f', does: 'Shows what to publish next from your plan, and how each video did against your usual.' },
  wellbeing: { name: 'Wellbeing', icon: 'heart', color: '#176b46', does: 'Shows your sleep, bedtime, resting heart and workouts, each against your own usual.' },
  building: { name: 'Building', icon: 'hammer', color: '#7a5700', does: 'What you\u2019re working on, by area.' },
};
export const SHOP_ORDER = ['finance', 'people', 'inbox', 'content', 'wellbeing'];

// The kit's icons (icons.json): 24-unit stroke paths, stroke 1.75, round caps and joins.
const ICON_D = {
  home: ['M5 12l-2 0l9 -9l9 9l-2 0', 'M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2 -2v-7', 'M9 21v-6a2 2 0 0 1 2 -2h2a2 2 0 0 1 2 2v6'],
  target: ['M12 12m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0', 'M12 12m-5 0a5 5 0 1 0 10 0a5 5 0 1 0 -10 0', 'M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0'],
  scope: ['M6 21l6 -5l6 5', 'M12 13v8', 'M3.294 13.678l.166 .281c.52 .88 1.624 1.265 2.605 .91l14.242 -5.165a1.023 1.023 0 0 0 .565 -1.456l-2.62 -4.705a1.087 1.087 0 0 0 -1.447 -.42l-.056 .032l-12.694 7.618c-1.02 .613 -1.357 1.897 -.76 2.905z', 'M14 5l3 5.5'],
  heart: ['M19.5 12.572l-7.5 7.428l-7.5 -7.428a5 5 0 1 1 7.5 -6.566a5 5 0 1 1 7.5 6.572'],
  wallet: ['M17 8v-3a1 1 0 0 0 -1 -1h-10a2 2 0 0 0 0 4h12a1 1 0 0 1 1 1v3m0 4v3a1 1 0 0 1 -1 1h-12a2 2 0 0 1 -2 -2v-12', 'M20 12v4h-4a2 2 0 0 1 0 -4h4'],
  users: ['M9 7m-4 0a4 4 0 1 0 8 0a4 4 0 1 0 -8 0', 'M3 21v-2a4 4 0 0 1 4 -4h4a4 4 0 0 1 4 4v2', 'M16 3.13a4 4 0 0 1 0 7.75', 'M21 21v-2a4 4 0 0 0 -3 -3.85'],
  mail: ['M3 7a2 2 0 0 1 2 -2h14a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-10z', 'M3 7l9 6l9 -6'],
  video: ['M15 10l4.553 -2.276a1 1 0 0 1 1.447 .894v6.764a1 1 0 0 1 -1.447 .894l-4.553 -2.276v-4z', 'M3 6m0 2a2 2 0 0 1 2 -2h8a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-8a2 2 0 0 1 -2 -2z'],
  hammer: ['M11.414 10l-7.383 7.418a2.091 2.091 0 0 0 0 2.967a2.11 2.11 0 0 0 2.976 0l7.407 -7.385', 'M18.121 15.293l2.586 -2.586a1 1 0 0 0 0 -1.414l-7.586 -7.586a1 1 0 0 0 -1.414 0l-2.586 2.586a1 1 0 0 0 0 1.414l7.586 7.586a1 1 0 0 0 1.414 0z'],
  sun: ['M12 12m-4 0a4 4 0 1 0 8 0a4 4 0 1 0 -8 0', 'M3 12h1m8 -9v1m8 8h1m-9 8v1m-6.4 -15.4l.7 .7m12.1 -.7l-.7 .7m0 11.4l.7 .7m-12.1 -.7l-.7 .7'],
  message: ['M8 9h8', 'M8 13h6', 'M18 4a3 3 0 0 1 3 3v8a3 3 0 0 1 -3 3h-5l-5 3v-3h-2a3 3 0 0 1 -3 -3v-8a3 3 0 0 1 3 -3h12z'],
};
const ICONS = Object.fromEntries(Object.entries(ICON_D).map(([k, ds]) => [k, ds.map((d) => new Path2D(d))]));

// ------------------------------------------------------------------ motion: two curves and an ease
export const OUT = M.E.bezier(0.23, 1, 0.32, 1);      // anything arriving
export const INOUT = M.E.bezier(0.77, 0, 0.175, 1);   // anything travelling, and the camera
export const EASE = M.E.bezier(0.25, 0.1, 0.25, 1);   // dimming and lighting
// 0 before a move and 1 after it, exactly
export const P = (u, a, d, ease = OUT) => { const x = prog(u, a, a + d); return x <= 0 ? 0 : x >= 1 ? 1 : ease(x); };
// a value moved by eased steps: [[u, to, duration, ease], ...]
export function steps(u, v0, keys) {
  let v = v0;
  for (const [a, to, d, ease] of keys) { if (u <= a) break; v = lerp(v, to, P(u, a, d, ease || EASE)); }
  return v;
}
export const life = (u, a, b, din, dout) => Math.min(P(u, a, din), 1 - P(u, b, dout, EASE));
export const invEase = (ease, f) => { let lo = 0, hi = 1; for (let i = 0; i < 22; i++) { const m = (lo + hi) / 2; if (ease(m) < f) lo = m; else hi = m; } return (lo + hi) / 2; };

// ------------------------------------------------------------------ drawing basics
export function makeSky(ctx) { const g = ctx.createLinearGradient(0, 0, 0, H); for (const [o, c] of SKY) g.addColorStop(o, c); return g; }
export function txt(ctx, s, x, y, size, weight, color, align = 'left', track = 0) {
  ctx.font = font(size, weight, SANS); ctx.fillStyle = color; ctx.textAlign = align;
  ctx.letterSpacing = `${track}px`; ctx.fillText(s, x, y); ctx.letterSpacing = '0px';
}
export function width(ctx, s, size, weight, track = 0) { return layout(ctx, s, font(size, weight, SANS), track).width; }
export function wrap(ctx, s, size, weight, maxW) {
  const words = s.split(' '), lines = [];
  let cur = '';
  for (const w of words) {
    const t = cur ? `${cur} ${w}` : w;
    if (cur && width(ctx, t, size, weight) > maxW) { lines.push(cur); cur = w; } else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}
export function icon(ctx, name, x, y, size, color, lw = 1.75) {
  const k = size / 24;
  ctx.save(); ctx.translate(x - size / 2, y - size / 2); ctx.scale(k, k);
  ctx.lineWidth = lw; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = color;
  for (const p of ICONS[name]) ctx.stroke(p);
  ctx.restore();
}
export function shadow(ctx, blur, dy, color = C.shade) { ctx.shadowColor = color; ctx.shadowBlur = blur; ctx.shadowOffsetY = dy; }
export function noShadow(ctx) { ctx.shadowColor = 'transparent'; ctx.shadowBlur = 0; ctx.shadowOffsetX = 0; ctx.shadowOffsetY = 0; }
export function pill(ctx, x, y, w, h, rad, fillStyle, a, sh = true) {
  ctx.save(); ctx.globalAlpha *= a;
  if (sh) shadow(ctx, 28, 10);
  rrect(ctx, x, y, w, h, rad); ctx.fillStyle = fillStyle; ctx.fill(); noShadow(ctx);
  ctx.restore();
}

// A page's disc: frosted glass, the kit's icon in the page's colour, its name in white under it.
export function disc(ctx, x, y, d, pageId, a, { label = true, labelA = 1, labelSize = 26, subs = [], subSize = 30 } = {}) {
  if (a <= 0.002) return;
  const pg = PAGE[pageId], r = d / 2;
  ctx.save(); ctx.globalAlpha *= a;
  shadow(ctx, d * 0.24, d * 0.09);
  ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fillStyle = C.disc; ctx.fill();
  noShadow(ctx);
  ctx.lineWidth = 1.5; ctx.strokeStyle = C.edge; ctx.stroke();
  icon(ctx, pg.icon, x, y, d * 0.29, pg.color);
  if (label && labelA > 0.002) {
    ctx.globalAlpha *= labelA;
    shadow(ctx, 10, 1, 'rgba(10,30,70,0.35)');
    txt(ctx, pg.name, x, y + r + labelSize * 1.38, labelSize, 600, C.white, 'center');
    // its second line(s), cross-fading: [[text, alpha], ...], under the name
    for (const [t, sa, row = 0, ss = subSize] of subs) {
      if (sa <= 0.002) continue;
      ctx.save(); ctx.globalAlpha *= sa;
      txt(ctx, t, x, y + r + labelSize * 1.38 + ss * 1.35 + row * ss * 1.2, ss, 500, 'rgba(255,255,255,0.9)', 'center');
      ctx.restore();
    }
    noShadow(ctx);
  }
  ctx.restore();
}
// The tour's lime ring: the one thing moving the story. zoom keeps its stroke 5 px on screen under a camera push.
export function ring(ctx, x, y, r, a, zoom = 1) {
  if (a <= 0.002) return;
  ctx.save(); ctx.globalAlpha *= a; ctx.lineWidth = 5 / zoom; ctx.strokeStyle = C.lime;
  shadow(ctx, 12, 0, 'rgba(183,229,65,0.35)');
  ctx.beginPath(); ctx.arc(x, y, r + 9, 0, TAU); ctx.stroke(); ctx.restore();
}
export function dot(ctx, p, a, r = 10) {
  if (a <= 0.002) return;
  ctx.save(); ctx.globalAlpha *= a; shadow(ctx, 16, 0, 'rgba(183,229,65,0.6)');
  ctx.beginPath(); ctx.arc(p[0], p[1], r, 0, TAU); ctx.fillStyle = C.lime; ctx.fill(); ctx.restore();
}
export function quad(p0, p1, p2, n = 48) {
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n, a = (1 - t) * (1 - t), b = 2 * (1 - t) * t, c = t * t;
    pts.push([a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]]);
  }
  return pts;
}
export function seg(p0, p1, n = 24) { const pts = []; for (let i = 0; i <= n; i++) pts.push([lerp(p0[0], p1[0], i / n), lerp(p0[1], p1[1], i / n)]); return pts; }
export function polyAt(pts, f) {
  const L = [0];
  for (let i = 1; i < pts.length; i++) L.push(L[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const target = clamp(f) * L[L.length - 1];
  let i = 1; while (i < L.length - 1 && L[i] < target) i++;
  const k = (target - L[i - 1]) / (L[i] - L[i - 1] || 1);
  const p = [lerp(pts[i - 1][0], pts[i][0], k), lerp(pts[i - 1][1], pts[i][1], k)];
  return { p, upto: pts.slice(0, i).concat([p]), mid: pts[Math.floor(pts.length / 2)] };
}
export function strokePts(ctx, pts, color, lw, a, dash = null) {
  if (pts.length < 2 || a <= 0.002) return;
  ctx.save(); ctx.globalAlpha *= a; ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (dash) ctx.setLineDash(dash);
  ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for (const q of pts.slice(1)) ctx.lineTo(q[0], q[1]); ctx.stroke(); ctx.restore();
}

// ------------------------------------------------------------------ the tiles, drawn as the kit draws them
// Home's three sections, drawn in the canvas at the kit's own sizes (device scale 2: 1 unit is half a CSS pixel),
// so they stay sharp at any scale. Every word is made up. x, y: the tile's CENTRE; s: its scale.
// The kit: its glass rgba(255,255,255,.86), ink #10141f, ink2 rgba(16,20,31,.72), the page's colour bar.
export const GOAL_NAME = 'Learn conversational Spanish by summer';
export const TILE = {
  // Research's "This week": the goal, its find, the move and its why, and the find's source
  research: { w: 1000, h: 464, rad: 40, source: [50, 386, 0] },
  // Goals' row inside 18 of its own list's glass: the bar band and the words band
  goals: { w: 840, h: 204, rad: 40 },
  // Home's morning suggestion: sun, "This morning's suggestion", the move, its review line
  home: { w: 920, h: 224, rad: 40 },
};
export const WORDS = {
  research: {
    head: 'This week', chip: 'Learn',
    find: 'A beginner listening plan, ten minutes a day',
    day: 'Found Monday',
    move: 'Watch a 10-minute Spanish video today.',
    why: 'Short, daily listening builds the ear that talking starts from.',
    source: 'Source: example.com',
  },
  home: { head: 'This morning’s suggestion', move: 'Watch a 10-minute Spanish video today.', from: 'From this morning’s review, at 7:40 am.', link: 'See why on Research' },
  goals: { before: 'Can’t tell yet · Just started', after: 'On pace · Lands by summer' },
};
const MUTED = 'rgba(16,20,31,0.66)';
// the frame every tile sits in: its shadow, its glass, its white edge; body() draws the inside in tile units
function framed(ctx, t, x, y, s, a, body) {
  if (a <= 0.002 || s <= 0.01) return null;
  const w = t.w * s, h = t.h * s, left = x - w / 2, top = y - h / 2;
  ctx.save(); ctx.globalAlpha *= a;
  ctx.shadowColor = 'rgba(10,30,70,0.24)'; ctx.shadowBlur = 34 * s; ctx.shadowOffsetX = 20000; ctx.shadowOffsetY = 14 * s;
  rrect(ctx, left - 20000, top, w, h, t.rad * s); ctx.fillStyle = '#000'; ctx.fill();
  noShadow(ctx);
  ctx.save(); rrect(ctx, left, top, w, h, t.rad * s); ctx.clip();
  ctx.fillStyle = 'rgba(246,248,252,0.99)'; ctx.fillRect(left, top, w, h);  // solid, so nothing behind shows through
  ctx.translate(left, top); ctx.scale(s, s); body(ctx);
  ctx.restore();
  ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(255,255,255,0.62)'; rrect(ctx, left + 0.75, top + 0.75, w - 1.5, h - 1.5, t.rad * s); ctx.stroke();
  ctx.restore();
  return { left, top, w, h };
}
function underline(ctx, x, y, w, color, lw = 2) { ctx.fillStyle = color; ctx.fillRect(x, y, w, lw); }
function research(ctx) {
  const R = WORDS.research, purple = PAGE.research.color;
  rrect(ctx, 50, 56, 6, 31, 3); ctx.fillStyle = purple; ctx.fill();
  txt(ctx, R.head, 73, 83, 34, 600, C.ink);
  txt(ctx, GOAL_NAME, 51, 148, 30, 600, C.ink);
  const cx = 51 + width(ctx, GOAL_NAME, 30, 600) + 17, cw = width(ctx, R.chip, 26, 600) + 32;
  rrect(ctx, cx, 122, cw, 36, 18); ctx.fillStyle = 'rgba(124,63,144,0.13)'; ctx.fill();
  txt(ctx, R.chip, cx + 16, 149, 26, 600, purple);
  txt(ctx, R.find, 51, 192, 28, 400, C.ink);
  txt(ctx, R.day, 51, 232, 26, 400, MUTED);
  txt(ctx, R.move, 51, 288, 28, 600, C.ink);
  txt(ctx, R.why, 51, 328, 28, 400, C.ink);
  txt(ctx, R.source, 51, 380, 26, 400, MUTED);
  underline(ctx, 51, 385, width(ctx, R.source, 26, 400), MUTED);
}
function sun(ctx, x, y) {
  ctx.beginPath(); ctx.arc(x, y, 40, 0, TAU); ctx.fillStyle = 'rgba(252,232,200,0.95)'; ctx.fill();
  icon(ctx, 'sun', x, y, 44, '#b0620f', 1.9);
}
function home(ctx) {
  const Hm = WORDS.home;
  sun(ctx, 78, 74);
  txt(ctx, Hm.head, 147, 63, 26, 600, MUTED);
  txt(ctx, Hm.move, 147, 119, 34, 600, C.ink);
  txt(ctx, Hm.from, 147, 168, 26, 400, MUTED);
  const lx = 147 + width(ctx, Hm.from + ' ', 26, 400);
  txt(ctx, Hm.link, lx, 168, 26, 400, MUTED);
  underline(ctx, lx, 174, width(ctx, Hm.link, 26, 400), MUTED);
}
// Goals' row: Can't tell yet, then the teal fill grows from the bar's start to Goals' due mark by `grow`,
// then the words cross-fade to On pace by `words`
function goals(ctx, grow, words) {
  const G = WORDS.goals;
  rrect(ctx, 18, 18, 803, 167, 24); ctx.fillStyle = 'rgba(16,20,31,0.075)'; ctx.fill();
  txt(ctx, GOAL_NAME, 35, 71, 30, 600, C.ink);
  rrect(ctx, 34, 100, 772, 11, 5.5); ctx.fillStyle = 'rgba(16,20,31,0.2)'; ctx.fill();
  if (grow > 0) { rrect(ctx, 34, 100, lerp(11, 132, grow), 11, 5.5); ctx.fillStyle = PAGE.goals.color; ctx.fill(); }
  // Goals' due mark: a dark bar in a white edge
  rrect(ctx, 151, 90, 9, 31, 3); ctx.fillStyle = '#f5f6f8'; ctx.fill();
  rrect(ctx, 153.5, 92.5, 4, 26, 2); ctx.fillStyle = C.ink; ctx.fill();
  for (const [s, k] of [[G.before, 1 - words], [G.after, words]]) {
    if (k <= 0.002) continue;
    ctx.save(); ctx.globalAlpha *= k; txt(ctx, s, 35, 151, 26, 400, MUTED); ctx.restore();
  }
}
// draw one of the three tiles by name at centre (x, y), scale s
export function tile(ctx, which, x, y, s, a, { grow = 0, words = 0 } = {}) {
  const t = TILE[which];
  return framed(ctx, t, x, y, s, a, (c) => (which === 'goals' ? goals(c, grow, words) : which === 'home' ? home(c) : research(c)));
}
export function sourceWidth(ctx) { return width(ctx, WORDS.research.source, 26, 400); }

// ------------------------------------------------------------------ labels: who says what, and the lines' words
// A role label sits above a tile's top-left corner (x = the tile's left, y = the label's bottom).
//   tool:   the kit's glass plate with the page's colour bar, ink text
//   claude: a light solid pill, ink text: Claude's lighter style
//   you:    a dark pill, white text: the person's own colour
export function roleLabel(ctx, kind, text, x, y, a, color = C.ink, size = 28) {
  if (a <= 0.002) return;
  const tw = width(ctx, text, size, 600), h = size + 22, pad = kind === 'tool' ? 34 : 20, w = tw + pad + 20, top = y - h;
  ctx.save(); ctx.globalAlpha *= a;
  shadow(ctx, 18, 6, 'rgba(10,30,70,0.22)');
  rrect(ctx, x, top, w, h, kind === 'tool' ? 12 : h / 2);
  ctx.fillStyle = kind === 'you' ? C.you : kind === 'claude' ? C.solid : C.glass; ctx.fill();
  noShadow(ctx);
  if (kind === 'tool') { rrect(ctx, x + 14, top + 11, 5, h - 22, 2.5); ctx.fillStyle = color; ctx.fill(); }
  txt(ctx, text, x + pad, top + h / 2 + size * 0.36, size, 600, kind === 'you' ? C.white : C.ink);
  ctx.restore();
  return { w, h };
}
// A line's words, on the line: a small glass pill, ink2
export function edgeLabel(ctx, text, x, y, a, size = 24) {
  if (a <= 0.002) return;
  const tw = width(ctx, text, size, 600), h = size + 18, w = tw + 32;
  ctx.save(); ctx.globalAlpha *= a;
  shadow(ctx, 14, 4, 'rgba(10,30,70,0.2)');
  rrect(ctx, x - w / 2, y - h / 2, w, h, h / 2); ctx.fillStyle = C.glass; ctx.fill(); noShadow(ctx);
  txt(ctx, text, x, y + size * 0.36, size, 600, C.ink2, 'center');
  ctx.restore();
}
export function example(ctx, a = 1) {
  if (a <= 0.002) return;
  const f = 28, w = width(ctx, 'Example', f, 600) + 44, h = 54, x = 1824 - w, y = 54;
  ctx.save(); ctx.globalAlpha *= a;
  rrect(ctx, x, y, w, h, h / 2); ctx.fillStyle = 'rgba(255,255,255,0.96)'; ctx.fill();
  ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(16,20,31,0.5)'; ctx.stroke();
  txt(ctx, 'Example', x + w / 2, y + h / 2 + f * 0.36, f, 600, C.ink, 'center');
  ctx.restore();
}

// A Shop page's own line from the catalog, on the kit's glass plate with the page's colour bar, beside its disc.
// side: 'right' or 'left' of the disc; text 36, wrapped at 440 so every card stays inside the frame's margin.
export function pageCard(ctx, pageId, [px, py], d, side, a, slide = 0, text = null, nameSize = 34) {
  if (a <= 0.002) return;
  const pg = PAGE[pageId], size = 36, lh = 46, lines = wrap(ctx, text || pg.does, size, 500, 430);
  const tw = Math.max(...lines.map((l) => width(ctx, l, size, 500)));
  const w = tw + 60, h = lines.length * lh + 30;
  // clear of the page's name as well as its disc, so the name under the disc never runs into the card
  const off = Math.max(d / 2, width(ctx, pg.name, nameSize, 600) / 2) + 24;
  const x = side === 'right' ? px + off : px - off - w, y = py - h / 2;
  ctx.save(); ctx.globalAlpha *= a; ctx.translate(slide * (side === 'right' ? -14 : 14), 0);
  pill(ctx, x, y, w, h, 16, C.glass, 1);
  rrect(ctx, x + 16, y + 15, 5, h - 30, 2.5); ctx.fillStyle = pg.color; ctx.fill();
  lines.forEach((l, j) => txt(ctx, l, x + 38, y + 15 + size * 0.98 + j * lh, size, 500, C.ink));
  ctx.restore();
}

// ------------------------------------------------------------------ the chat: You and Claude
// The card: "Claude, in the chat" with the kit's message icon (no Claude mark), messages top-down, the box.
// st = { a, x, y, w, h, typed: string, caret: 0..1, msgs: [{ who: 'you'|'claude', text, a, rise, words }] }
//   typed: what's in the box so far; caret: the caret's alpha; words: for Claude, how many words have come in
export const CHAT = { x: 1344, y: 170, w: 500, h: 620 };
const CT = 36, CL = 46;                                   // the chat's text size and line height
export function chat(ctx, st) {
  const a = st.a ?? 1;
  if (a <= 0.002) return;
  const { x, y, w, h } = { ...CHAT, ...st };
  ctx.save(); ctx.globalAlpha *= a;
  shadow(ctx, 40, 16); rrect(ctx, x, y, w, h, 28); ctx.fillStyle = C.glass; ctx.fill(); noShadow(ctx);
  ctx.lineWidth = 1.5; ctx.strokeStyle = C.edge; rrect(ctx, x + 0.75, y + 0.75, w - 1.5, h - 1.5, 28); ctx.stroke();
  // header
  icon(ctx, 'message', x + 42, y + 44, 30, C.ink2);
  txt(ctx, 'Claude, in the chat', x + 70, y + 55, 28, 600, C.ink2);
  ctx.fillStyle = C.line; ctx.fillRect(x + 24, y + 86, w - 48, 1.5);
  // messages, top-down
  let my = y + 112;
  for (const m of st.msgs || []) {
    if (!m.a || m.a <= 0.002) continue;
    ctx.save(); ctx.globalAlpha *= m.a;
    const dy = (1 - (m.rise ?? 1)) * 22;
    if (m.who === 'you') {
      const lines = wrap(ctx, m.text, CT, 500, w - 120), lw = Math.max(...lines.map((l) => width(ctx, l, CT, 500)));
      const bw = lw + 44, bh = lines.length * CL + 26, bx = x + w - 28 - bw;
      roleLabel(ctx, 'you', 'You', x + w - 28 - (width(ctx, 'You', 24, 600) + 40), my + dy + 38, 1, C.ink, 24);
      rrect(ctx, bx, my + dy + 48, bw, bh, 22); ctx.fillStyle = C.you; ctx.fill();
      lines.forEach((l, i) => txt(ctx, l, bx + 22, my + dy + 48 + 13 + CT * 0.9 + i * CL, CT, 500, C.white));
      my += 48 + bh + 24;
    } else {
      roleLabel(ctx, 'claude', 'Claude', x + 28, my + dy + 38, 1, C.ink, 24);
      const all = m.text.split(' '), n = m.words ?? all.length;
      const shown = all.slice(0, Math.ceil(n)).join(' ');
      const lines = wrap(ctx, m.text, CT, 500, w - 64);
      // lay out the whole reply, draw only the words that have come in (the last one fading in)
      let k = 0;
      lines.forEach((l, i) => {
        let lx = x + 32;
        for (const word of l.split(' ')) {
          const wa = clamp(n - k);
          if (wa > 0) { ctx.save(); ctx.globalAlpha *= wa; txt(ctx, word, lx, my + dy + 48 + CT * 0.9 + i * CL, CT, 500, C.ink); ctx.restore(); }
          lx += width(ctx, word + ' ', CT, 500); k++;
        }
      });
      void shown;
      my += 44 + lines.length * CL + 30;
    }
    ctx.restore();
  }
  // the box
  const t = st.typed || '', room = w - 40 - 44;
  // the whole line in view: a long one wraps to a second line, and the box grows to hold it
  const rows = t ? wrap(ctx, t, CT, 500, room) : [''], LH = CT * 1.3;
  const bh = 72 + (rows.length - 1) * LH, bx = x + 20, by = y + h - 20 - bh, bw = w - 40;
  rrect(ctx, bx, by, bw, bh, 16); ctx.fillStyle = 'rgba(255,255,255,0.97)'; ctx.fill();
  ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(16,20,31,0.18)'; ctx.stroke();
  ctx.save(); rrect(ctx, bx + 2, by + 2, bw - 4, bh - 4, 14); ctx.clip();
  const top = by + 36 + CT * 0.36 - LH * 0;
  rows.forEach((r, i) => txt(ctx, r, bx + 20, top + i * LH, CT, 500, C.ink));
  const last = rows[rows.length - 1], tw = width(ctx, last, CT, 500);
  if ((st.caret ?? 0) > 0.002) { ctx.globalAlpha *= st.caret; ctx.fillStyle = C.ink; ctx.fillRect(bx + 21 + tw, top + (rows.length - 1) * LH - CT * 0.85, 3, CT * 1.05); }
  ctx.restore();
  ctx.restore();
}
// typing: how much of `s` is in the box at u, from u0 at cps characters per unit of u (a pure function of u)
export const typedAt = (s, u, u0, cps) => s.slice(0, clamp(Math.floor((u - u0) * cps + 1e-6), 0, s.length));
// the caret: solid while typing, a slow blink (period `per` u) while waiting; 0 outside [on, off]
export function caretAt(u, on, off, typingFrom, typingTo, per) {
  if (u < on || u > off) return 0;
  if (u >= typingFrom && u <= typingTo + per * 0.5) return 1;
  return Math.cos(((u - on) / per) * TAU) > -0.2 ? 1 : 0;
}
// ------------------------------------------------------------------ the growth: six pages join, then they all work together
// Each page comes off Home on its own spoke, and one simple moment shows they all work together, never a web of
// links. Eight pages ring Home, 36 degrees apart, with the bottom slot open; Goals and Finance flank the top.
export const GROW = {
  slot: { research: 0, wellbeing: -36, goals: -72, finance: -108, content: -144, inbox: 180, people: 144, building: 36 },
  order: ['finance', 'people', 'inbox', 'content', 'wellbeing', 'building'],
  side: { finance: 'left', people: 'left', inbox: 'left', content: 'left', wellbeing: 'right', building: 'right' },
  arc: [144, 396],       // the ring round every page: open at the bottom, from People over the top to Building
};
const RUN = M.E.inOutSine;   // the ring's pulse keeps an even pace, so each page lights in its own turn
export function growGeo(hc, R = 290, dH = 170, dP = 112, nameSize = 34) {
  const rh = dH / 2, rp = dP / 2, rad = (d) => (d * Math.PI) / 180;
  const pos = { home: hc };
  for (const [k, d] of Object.entries(GROW.slot)) pos[k] = [hc[0] + R * Math.cos(rad(d)), hc[1] + R * Math.sin(rad(d))];
  // each page's spoke runs from Home's edge to its disc, or stops short of its name where the name is in the way
  const spokes = {};
  for (const k of Object.keys(GROW.slot)) {
    const p = pos[k], d = Math.hypot(p[0] - hc[0], p[1] - hc[1]), ux = (p[0] - hc[0]) / d, uy = (p[1] - hc[1]) / d;
    const a0 = [hc[0] + ux * (rh + 6), hc[1] + uy * (rh + 6)];
    let a1 = [p[0] - ux * (rp + 6), p[1] - uy * (rp + 6)];
    const box = [p[0] - 95, p[1] + rp + 2, p[0] + 95, p[1] + rp + nameSize * 1.38 + 12];
    for (let i = 0; i <= 60; i++) {
      const q = [lerp(a0[0], a1[0], i / 60), lerp(a0[1], a1[1], i / 60)];
      if (q[0] > box[0] && q[0] < box[2] && q[1] > box[1] && q[1] < box[3]) {
        const j = Math.max(1, i - 3);
        a1 = [lerp(a0[0], a1[0], j / 60), lerp(a0[1], a1[1], j / 60)];
        break;
      }
    }
    spokes[k] = seg(a0, a1, 24);
  }
  // the ring runs just outside the pages, clear of every disc and name (names sit under their discs)
  const RA = R + rp + 44, arc = [], at = {};
  for (let i = 0; i <= 160; i++) {
    const d = rad(lerp(GROW.arc[0], GROW.arc[1], i / 160));
    arc.push([hc[0] + RA * Math.cos(d), hc[1] + RA * Math.sin(d)]);
  }
  for (const [k, d] of Object.entries(GROW.slot)) {
    let a = d;
    while (a < GROW.arc[0]) a += 360;
    at[k] = (a - GROW.arc[0]) / (GROW.arc[1] - GROW.arc[0]);
  }
  return { pos, spokes, arc, at, rh, rp, dH, dP };
}
// when the ring's pulse passes each page, and when Home lights (the last glint arriving), in the film's units
export function ringTimes(geo, T) {
  const t = {};
  for (const [k, f] of Object.entries(geo.at)) t[k] = T.ring[0] + invEase(RUN, f) * T.ring[1];
  t.home = T.ring[0] + T.ring[1] + T.glint;
  return t;
}
const blink = (u, t, w) => Math.min(P(u, t - w * 0.3, w * 0.3, EASE), 1 - P(u, t, w, EASE));
// one frame of the joining part. T, in the film's units: join {page: t}, line, arrive, settle, ring [t, d], glint
export function joins(ctx, u, geo, T, { nameSize = 28, baseA = 1, namesA = 1, linesA = 1, subs = {}, top = ctx } = {}) {
  const { pos, spokes, arc, dH, dP } = geo;
  const order = GROW.order, next = (k) => order[order.indexOf(k) + 1];
  const lineC = 'rgba(255,255,255,0.55)';
  // the spokes: Goals' and Research's at rest; each new page's draws out from Home behind a lime dot
  for (const k of ['goals', 'research']) strokePts(ctx, spokes[k], lineC, 2.5, baseA * linesA);
  for (const k of order) {
    const draw = P(u, T.join[k], T.line, INOUT);
    if (draw <= 0) continue;
    const { upto, p } = polyAt(spokes[k], draw);
    strokePts(ctx, upto, lineC, 2.5, linesA);
    if (draw < 1) dot(ctx, p, 1, 8);
  }
  // they all work together: a thin ring draws through every page behind one soft lime pulse; as the pulse passes a
  // page, the page lights and a glint runs down its spoke into Home; Home lights as the last glint arrives
  const times = ringTimes(geo, T), f = P(u, T.ring[0], T.ring[1], RUN);
  if (f > 0) {
    strokePts(ctx, polyAt(arc, f).upto, 'rgba(255,255,255,0.6)', 2.5, linesA);
    if (f < 1) {
      for (let i = 0; i < 10; i++) {
        const a1 = f - 0.1 * (i / 10), a0 = f - 0.1 * ((i + 1) / 10);
        if (a1 <= 0) break;
        strokePts(ctx, [polyAt(arc, Math.max(0, a0)).p, polyAt(arc, a1).p], C.lime, 4, 0.85 * (1 - i / 10));
      }
      dot(ctx, polyAt(arc, f).p, Math.min(1, f * 12, (1 - f) * 12), 8);
    }
    for (const k of Object.keys(GROW.slot)) {
      const g = clamp((u - times[k]) / T.glint);
      if (g <= 0 || g >= 1) continue;
      const s = spokes[k].slice().reverse();
      strokePts(ctx, [polyAt(s, Math.max(0, g - 0.35)).p, polyAt(s, g).p], 'rgba(255,255,255,1)', 3.5, Math.sin(Math.PI * g));
    }
  }
  // the discs: the base three, then the six as they join; the newest wears the ring until the next one comes
  disc(ctx, pos.home[0], pos.home[1], dH, 'home', baseA, { labelSize: nameSize + 2, subs: subs.home || [], labelA: namesA });
  disc(ctx, pos.goals[0], pos.goals[1], dP, 'goals', baseA, { labelSize: nameSize, subs: subs.goals || [], labelA: namesA });
  disc(ctx, pos.research[0], pos.research[1], dP, 'research', baseA, { labelSize: nameSize, subs: subs.research || [], labelA: namesA });
  for (const k of order) {
    const t0 = T.join[k] + T.line * 0.8, g = P(u, t0, T.arrive);
    if (g <= 0) continue;
    disc(ctx, pos[k][0], pos[k][1], dP * lerp(0.9, 1, g), k, Math.min(1, g * 1.4), { labelSize: nameSize, labelA: P(u, t0 + T.arrive * 0.4, T.arrive * 0.7) * namesA });
    ring(ctx, pos[k][0], pos[k][1], dP / 2, Math.min(P(u, t0, T.arrive * 0.4, EASE), 1 - P(u, next(k) ? T.join[next(k)] : T.ring[0], T.settle * 0.6, EASE)));
  }
  if (f > 0) {
    for (const k of Object.keys(GROW.slot)) ring(ctx, pos[k][0], pos[k][1], dP / 2, blink(u, times[k], T.glint * 0.9));
    ring(ctx, pos.home[0], pos.home[1], dH / 2, blink(u, times.home, T.glint * 1.4));
  }
  // each joining page's own words from the Shop's catalog (Building's from its column), beside it, while it's the newest
  for (const k of order) {
    const t0 = T.join[k] + T.line * 0.8 + T.arrive * 0.7, nx = next(k);
    const ca = Math.min(P(u, t0, T.arrive, EASE), 1 - P(u, nx ? T.join[nx] + T.line * 0.2 : T.ring[0] - T.arrive * 0.5, T.arrive * 0.6, EASE));
    pageCard(top, k, pos[k], dP, GROW.side[k], ca, 1 - P(u, t0, T.arrive), null, nameSize);
  }
}
