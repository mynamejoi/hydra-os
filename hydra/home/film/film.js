// Hydra-OS's welcome film: the short film in Home's welcome card. A pure function of time: draw(ctx, t) paints
// frame t (seconds) on a W x H 2D context, with no timers, no sound and nothing carried between frames.
// Home plays it, draws CAPTIONS as its own HTML (so they read at the side panel's width) and plays SOUND, the
// music, behind a sound toggle that starts off.
//
// It is the marketing film's cut (90 bpm; its times below are in its beats): without its title and end cards,
// with the slower captions of the walkthrough's opening (each on screen 4.4 s or more), and the made-up goal
// "Learn conversational Spanish by summer". TIMELINE maps the film's seconds onto those beats: it plays them in
// order, holds a frame where a caption or the typing needs longer, and leaves out a beat of each page's wait
// while the pages join. The music is cut on the same TIMELINE, so every note still lands on its move.
import * as M from './lib/motion.js';
import * as K from './lib/hydra.js';

const { lerp, clamp } = M;
const { C, P, INOUT, EASE, life } = K;
export const W = M.W, H = M.H;
export const SOUND = 'score.mp4';

// ------------------------------------------------------------------ the timeline: the film's seconds onto its beats
const BEAT = 60 / 90;
// [from, to]: play those beats; ['hold', u, beats]: hold the frame at u (the typing still runs on the clock)
export const TIMELINE = [
  [3.7, 13.4], ['hold', 13.4, 1],          // the goal is typed
  [13.4, 32.4], ['hold', 32.4, 2],         // Research's find, on centre stage
  [32.4, 36.2], ['hold', 36.2, 2],         // Home's suggestion, on centre stage
  [36.2, 40.2], ['hold', 40.2, 2],         // what you did is typed
  [40.2, 51.5],                            // On pace; each page keeps its part
  [54.5, 60], [61, 65], [66, 69.2], [70.2, 75], [76, 80.5], [81.5, 84.5], [85.5, 97.9],  // the pages join
  ['hold', 97.9, 4],                       // it grows with you
];
const PIECES = (() => {
  let t = 0;
  return TIMELINE.map((p) => {
    const q = p[0] === 'hold' ? { hold: true, u0: p[1], u1: p[1], d: p[2] * BEAT } : { u0: p[0], u1: p[1], d: (p[1] - p[0]) * BEAT };
    q.t0 = t; t += q.d; return q;
  });
})();
export const DURATION = Math.round(PIECES.reduce((s, q) => s + q.d, 0) * 1000) / 1000;
// the film's beat at second t
function beatAt(t) {
  for (const q of PIECES) if (t < q.t0 + q.d) return q.hold ? q.u0 : q.u0 + Math.max(0, t - q.t0) / BEAT;
  const q = PIECES[PIECES.length - 1];
  return q.u1;
}
// the second at which beat u plays (the first time; a beat left out maps to where the cut lands)
function secondOf(u) {
  for (const q of PIECES) if (!q.hold && u <= q.u1) return q.t0 + Math.max(0, u - q.u0) * BEAT;
  return DURATION;
}

// ------------------------------------------------------------------ the stage: bigger, centred
const HC = [960, 555], R = 270, D_HOME = 180, D_PAGE = 128, NAME = 36, HOME_NAME = 38, SUB = 30;
const at = (deg, r = R) => [HC[0] + r * Math.cos((deg * Math.PI) / 180), HC[1] + r * Math.sin((deg * Math.PI) / 180)];
const POS = { home: HC, goals: at(-90), research: at(0) };
// the growth: six pages join a bigger ring, each on its own spoke from Home
const GEO = K.growGeo([960, 570], 310, 170, 112, 34);

const fr = (n) => n / 20;
const ARRIVE = fr(12), LEAVE = fr(9), DIMD = fr(9), STAGE = 0.9;

// ------------------------------------------------------------------ the day loop: one tile at a time
// each comes out of its page to centre stage at `out`, is read, and goes back into its page at `back`
const CENTRE = { goals: [960, 480], research: [960, 470], home: [960, 480] };
const ON_STAGE = { goals: 1.6, research: 1.45, home: 1.55 };   // so the kit's words read at the panel's width
const ROLE = {
  goals: ['tool', 'Goal progress', K.PAGE.goals.color],
  research: ['tool', 'Researched', K.PAGE.research.color],
  home: ['claude', 'Claude suggests', C.ink],
};
const STEPS = [
  { tile: 'goals', out: 25.5, back: 28.5 },
  { tile: 'research', out: 30, back: 33.5 },
  { tile: 'home', out: 35, back: 38.5 },
  { tile: 'goals', out: 45.25, back: 49.5 },                // Goal progress again: On pace
];
const GROW = [46.5, 1], WORDS = [48, fr(12)];               // the fill grows to the due mark, then the words
const SOURCE_LINE = [31.6, fr(12)];                         // Research's source takes a lime underline
const kept = (u, st) => P(u, st.back + STAGE * 0.6, DIMD, EASE);

// ------------------------------------------------------------------ the chat
const GOAL = K.GOAL_NAME;
const REPLY = 'Saved to Goals, due by summer.';
const DID = 'I watched a 10-minute Spanish video.';
const CHAT1 = { in: 12.5, out: 22.5, type: 13.25, send: 17.75, reply: [18.75, 1.25], dot: [20.5, 1] };
const CHAT2 = { in: 39.5, out: 45, type: 40, send: 43, dot: [43.75, 1] };
// typing runs on the clock, through the held frames: from `type` to just before `send`, letter by letter
const typing = (c, s) => { const a = secondOf(c.type), b = secondOf(c.send) - 0.3; return { a, b, cps: s.length / (b - a) }; };
const TYPE1 = typing(CHAT1, GOAL), TYPE2 = typing(CHAT2, DID);

// ------------------------------------------------------------------ the growth: six pages join, then they all work together
const FOLD = 56;
const T = {
  join: { finance: 57.5, people: 62.5, inbox: 67.5, content: 72.5, wellbeing: 77.5, building: 82.5 },
  line: fr(15), arrive: fr(12), settle: 0.5,
  ring: [88, 4.5],
  glint: 0.75,
};

// ------------------------------------------------------------------ the captions: Home draws them, one at a time
// [from beat, to beat, words]; each is on screen 4.4 s or more (checked below)
const SAYS = [
  [3.9, 12.3, 'This is Home, with Goals and Research around it.'],
  [12.8, 29.3, 'You tell Claude a goal, and it lands on Goals.'],
  [29.5, 34.4, 'Each week, Research looks into your goal.'],
  [34.6, 39.4, 'Each morning, Home shows you one thing to do today.'],
  [39.6, 51.4, 'Do it, and Goals shows you’re on pace.'],
  [55.6, 63.4, 'More pages join as you need them.'],
  [87.9, 94.6, 'They all work together.'],
  [94.8, 999, 'It grows with you.'],
];
const r2 = (x) => Math.round(x * 100) / 100;
export const CAPTIONS = SAYS.map(([a, b, text]) => ({ at: r2(secondOf(a)), to: r2(b > 900 ? DURATION : secondOf(b)), text }));

// ------------------------------------------------------------------ the lines the lime travels
const LINES = {
  chatGoals: K.quad([K.CHAT.x - 6, 392], [1190, 150], [POS.goals[0] + 56, POS.goals[1] - 34]),
  goalsResearch: K.quad([POS.goals[0] + 64, POS.goals[1] + 20], [POS.research[0], POS.goals[1] + 24], [POS.research[0], POS.research[1] - D_PAGE / 2 - 8]),
  researchHome: K.seg([POS.research[0] - D_PAGE / 2 - 8, POS.research[1]], [HC[0] + D_HOME / 2 + 8, HC[1]]),
};

// ------------------------------------------------------------------ the circle
function circleLayer(ctx, u) {
  const homeIn = P(u, 4, ARRIVE);
  if (u >= FOLD + 1) {
    K.joins(ctx, u, GEO, T, { nameSize: 34 });
    return;
  }
  const aside = 1 - P(u, FOLD, LEAVE, EASE);                 // the parts step aside for the growth
  const glide = P(u, FOLD, 1, INOUT);                         // the three move to their places in the bigger ring
  const at3 = (k) => [lerp(POS[k][0], GEO.pos[k][0], glide), lerp(POS[k][1], GEO.pos[k][1], glide)];
  const g1 = kept(u, STEPS[0]), g2 = kept(u, STEPS[3]);
  const subs = {
    goals: [['Goal progress', g1 * (1 - g2) * aside], ['Goal progress · On pace', g2 * aside]],
    research: [['Researched', kept(u, STEPS[1]) * aside]],
    home: [['Claude suggests', kept(u, STEPS[2]) * aside]],
  };
  if (homeIn > 0) {
    const h = at3('home');
    K.disc(ctx, h[0], h[1], lerp(D_HOME, GEO.dH, glide) * lerp(22 / D_HOME, 1, homeIn), 'home', Math.min(1, homeIn * 1.6),
      { labelA: P(u, 4.3, ARRIVE), labelSize: lerp(HOME_NAME, 36, glide), subs: subs.home, subSize: SUB });
  }
  for (const [k, t0] of [['goals', 8], ['research', 9]]) {
    const p = P(u, t0, ARRIVE);
    if (p <= 0) continue;
    const to = at3(k);
    K.disc(ctx, lerp(HC[0], to[0], p), lerp(HC[1], to[1], p), lerp(D_PAGE, GEO.dP, glide) * lerp(0.95, 1, p), k, Math.min(1, p * 1.5),
      { labelSize: lerp(NAME, 34, glide), subs: subs[k], subSize: SUB });
  }
  for (const sp of ['goals', 'research']) K.strokePts(ctx, GEO.spokes[sp], 'rgba(255,255,255,0.55)', 2.5, P(u, FOLD + 0.5, 0.5, EASE));
}

// rings on the three pages: the goal lands on Goals, then the ring follows the loop
function rings(ctx, u) {
  const r = {
    goals: Math.max(Math.min(P(u, 21.5, DIMD, EASE), 1 - P(u, 29.5, DIMD, EASE)), Math.min(P(u, 44.75, DIMD, EASE), 1 - P(u, 50.4, DIMD, EASE))),
    research: Math.min(P(u, 29.5, DIMD, EASE), 1 - P(u, 34.5, DIMD, EASE)),
    home: Math.min(P(u, 34.5, DIMD, EASE), 1 - P(u, 39.5, DIMD, EASE)),
  };
  for (const k of ['goals', 'research', 'home']) K.ring(ctx, POS[k][0], POS[k][1], (k === 'home' ? D_HOME : D_PAGE) / 2, r[k]);
  for (const [t0, line] of [[29.5, LINES.goalsResearch], [34.5, LINES.researchHome]]) {
    const k = clamp((u - t0) / DIMD);
    if (k > 0 && k < 1) K.dot(ctx, K.polyAt(line, EASE(k)).p, Math.sin(Math.PI * k), 8);
  }
}

// the dot that carries a sent message to Goals, drawing its line lime behind it
function messageDot(ctx, u, d0, d) {
  const run = P(u, d0, d, INOUT), land = P(u, d0 + d, DIMD, EASE);
  if (u < d0 || land >= 1) return;
  const { p, upto } = K.polyAt(LINES.chatGoals, run);
  K.strokePts(ctx, upto, C.lime, 4, 1 - land);
  K.dot(ctx, p, 1 - land);
}

const typedAt = (s, t, ty) => s.slice(0, clamp(Math.floor((t - ty.a) * ty.cps + 1e-6), 0, s.length));
// the caret: solid while typing, a slow blink while waiting (seconds)
function caretAt(t, on, off, ty) {
  if (t < on || t > off) return 0;
  if (t >= ty.a && t <= ty.b + 0.35) return 1;
  return Math.cos(((t - on) / 0.67) * M.TAU) > -0.2 ? 1 : 0;
}
function chatCard(ctx, u, t) {
  const one = life(u, CHAT1.in, CHAT1.out, ARRIVE, LEAVE), two = life(u, CHAT2.in, CHAT2.out, ARRIVE, LEAVE);
  if (one > 0.002) {
    const sent = u >= CHAT1.send;
    K.chat(ctx, {
      a: one, x: K.CHAT.x + (1 - P(u, CHAT1.in, ARRIVE)) * 40,
      typed: sent ? '' : typedAt(GOAL, t, TYPE1),
      caret: caretAt(t, secondOf(CHAT1.in + 0.3), secondOf(CHAT1.send), TYPE1),
      msgs: [
        { who: 'you', text: GOAL, a: P(u, CHAT1.send, ARRIVE), rise: P(u, CHAT1.send, ARRIVE) },
        { who: 'claude', text: REPLY, a: P(u, CHAT1.reply[0], fr(6)), rise: 1, words: clamp((u - CHAT1.reply[0]) / CHAT1.reply[1]) * REPLY.split(' ').length },
      ],
    });
  }
  if (two > 0.002) {
    const sent = u >= CHAT2.send;
    K.chat(ctx, {
      a: two, x: K.CHAT.x + (1 - P(u, CHAT2.in, ARRIVE)) * 40,
      typed: sent ? '' : typedAt(DID, t, TYPE2),
      caret: caretAt(t, secondOf(CHAT2.in + 0.3), secondOf(CHAT2.send), TYPE2),
      msgs: [{ who: 'you', text: DID, a: P(u, CHAT2.send, ARRIVE), rise: P(u, CHAT2.send, ARRIVE) }],
    });
  }
}

// how much a tile is on centre stage at u (the circle dims behind it)
function stageAt(u) {
  let a = 0;
  for (const st of STEPS) a = Math.max(a, Math.min(P(u, st.out, STAGE, INOUT), 1 - P(u, st.back, STAGE, INOUT)));
  return a;
}

// the tile being read: out of its page to centre stage, then back into its page (no card left at rest)
function tiles(ctx, u) {
  const grow = P(u, GROW[0], GROW[1], INOUT), words = P(u, WORDS[0], WORDS[1], EASE);
  for (const st of STEPS) {
    const go = P(u, st.out, STAGE, INOUT), back = P(u, st.back, STAGE, INOUT);
    if (go <= 0 || back >= 1) continue;
    const home = POS[st.tile], mid = CENTRE[st.tile], S = ON_STAGE[st.tile];
    const c = [lerp(lerp(home[0], mid[0], go), home[0], back), lerp(lerp(home[1], mid[1], go), home[1], back)];
    const s = Math.exp(lerp(lerp(Math.log(0.12), Math.log(S), go), Math.log(0.12), back));
    const a = Math.min(1, go * 2.2, (1 - back) * 2.5);
    const box = K.tile(ctx, st.tile, c[0], c[1], s, a, st.tile === 'goals' ? { grow, words } : {});
    if (!box) continue;
    const [kind, text, color] = ROLE[st.tile];
    ctx.save(); ctx.globalAlpha *= a; ctx.translate(box.left, box.top - 12); ctx.scale(Math.max(s, 0.4), Math.max(s, 0.4));
    K.roleLabel(ctx, kind, text, 0, 0, 1, color); ctx.restore();
    if (st.tile === 'research') {
      const k = P(u, SOURCE_LINE[0], SOURCE_LINE[1]) * (1 - P(u, 33.5, DIMD, EASE));
      if (k > 0) {
        const [lx, ly] = K.TILE.research.source, lw = K.sourceWidth(ctx);
        ctx.save(); ctx.globalAlpha *= a; ctx.fillStyle = C.lime;
        M.rrect(ctx, box.left + lx * s, box.top + (ly - 1) * s, lw * s * k, 5 * Math.max(1, s * 0.8), 2.5); ctx.fill(); ctx.restore();
      }
    }
  }
}

// one scratch layer, the size of the frame, for the circle: it dims and softens behind a tile on centre stage
let LAYER = null;
function layer() {
  if (!LAYER) LAYER = typeof OffscreenCanvas !== 'undefined' ? new OffscreenCanvas(W, H) : Object.assign(document.createElement('canvas'), { width: W, height: H });
  return LAYER;
}
let SKY = null, SKYCTX = null;

export function draw(ctx, t) {
  t = clamp(t, 0, DURATION);
  const u = beatAt(t);
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.textBaseline = 'alphabetic'; ctx.filter = 'none';
  if (SKYCTX !== ctx) { SKY = K.makeSky(ctx); SKYCTX = ctx; }
  ctx.fillStyle = SKY; ctx.fillRect(0, 0, W, H);

  const L = layer(), lc = L.getContext('2d');
  lc.setTransform(1, 0, 0, 1, 0, 0); lc.globalAlpha = 1; lc.textBaseline = 'alphabetic'; lc.clearRect(0, 0, W, H);
  circleLayer(lc, u);
  rings(lc, u);
  const stage = stageAt(u);
  ctx.save();
  ctx.globalAlpha = lerp(1, 0.38, stage);
  if (stage * 5 > 0.3) ctx.filter = `blur(${(stage * 5).toFixed(2)}px)`;
  ctx.drawImage(L, 0, 0);
  ctx.restore();

  messageDot(ctx, u, CHAT1.dot[0], CHAT1.dot[1]);
  messageDot(ctx, u, CHAT2.dot[0], CHAT2.dot[1]);
  tiles(ctx, u);
  chatCard(ctx, u, t);
  K.example(ctx);
  ctx.restore();
}

// the film draws with the system's own face and no pictures: ready once the page's fonts are settled
export function ready() {
  const f = typeof document !== 'undefined' && document.fonts;
  return f ? f.ready.then(() => undefined) : Promise.resolve();
}
