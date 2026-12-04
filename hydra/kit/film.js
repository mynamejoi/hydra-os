/* Hydra-OS's film: one runner for every scene, the overview and each page's own, on one timeline.

   A scene (kit/film/scenes/<id>.json, film-scene/v1) is a list of shots. Each shot shows one real page, drawn by the
   kit from made-up data (kit/film/shots/<page>.html, a whole page as the kit builds it), at its own hour under the sky,
   with one caption and a few motions: the sky turning, a scroll, parts coming in one by one, a line drawing in, a number
   typed, a line said to Claude, a part lit. Every frame is a pure function of the time, seek(t), so the film plays live
   here and the renderer steps the same timeline frame by frame for the MP4.

   Each shot's page is its own document, in a frame made from its own markup: its sky, its glass and its scripts are its
   own, and the runner holds its clock (window.HydraClock, which the kit's script reads). Nothing plays until it's
   pressed; with reduced motion, each shot shows as its key frame with its caption, one at a time.

   On a page: a button with data-film="<scene id>" opens the player. For the renderer: ?film=<id>&render opens it
   full-window with no controls, and window.HydraFilm.seek(t) draws the frame at t. */
(() => {
  'use strict';
  const doc = document, $ = (s, el) => (el || doc).querySelector(s), $$ = (s, el) => [...(el || doc).querySelectorAll(s)];
  const clamp = x => Math.max(0, Math.min(1, x)), ease = x => x * x * (3 - 2 * x), lerp = (a, b, p) => a + (b - a) * p;
  const hm = s => { const m = /^(\d{1,2}):(\d{2})$/.exec(String(s || '')); return m ? +m[1] * 60 + +m[2] : null; };
  const FADE = 0.5;  // seconds two shots cross over
  const W = 1280, H = 720, BAND = 88, PAGE = H - BAND;  // the page above, its caption in a band of its own under it
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const get = (path, kind) => fetch(path, { credentials: 'same-origin', cache: 'no-store' }).then(r => {
    if (!r.ok) throw new Error(path);
    return kind === 'json' ? r.json() : r.text();
  });

  /* The scene's shots, each with its start and end on the scene's timeline, its frame and its own motions. */
  const shape = scene => {
    let at = 0;
    const shots = (scene.shots || []).map(s => {
      const len = Math.max(1, Number(s.len) || 5), from = at;
      at += len;
      return { ...s, from, to: at, len, key: from + Math.min(len, Math.max(0, Number(s.key) || len * 0.6)) };
    });
    return { ...scene, shots, length: at };
  };

  function Player(host, scene, opts) {
    this.host = host; this.scene = shape(scene); this.opts = opts || {}; this.frames = new Map(); this.t = 0; this.playing = false;
  }

  /* Each page the scene shows, once, in a frame of its own, made from its markup; resolved once every page's script is up. */
  Player.prototype.load = function () {
    const stage = doc.createElement('div');
    stage.className = 'flm-stage';
    stage.style.width = W + 'px'; stage.style.height = H + 'px';  // one fixed canvas, scaled whole to its room
    this.stage = stage;
    // the caption is in the picture, so the film is clear with the sound off; its words are also what a screen reader hears
    this.say = doc.createElement('p'); this.say.className = 'flm-say'; this.say.setAttribute('aria-hidden', 'true');
    // the same words under the stage, readable however small the stage is, and what a screen reader hears
    this.out = doc.createElement('p'); this.out.className = 'flm-out'; this.out.setAttribute('aria-live', 'polite');
    this.quote = doc.createElement('p'); this.quote.className = 'flm-quote'; this.quote.setAttribute('aria-hidden', 'true');
    stage.append(this.quote, this.say);
    this.host.append(stage);
    if (!this.opts.render) this.host.after(this.out);
    const pages = [...new Set(this.scene.shots.map(s => s.page))];
    return Promise.all(pages.map(page => get(`/kit/film/shots/${encodeURIComponent(page)}.html`).then(html => new Promise(ok => {
      const f = doc.createElement('iframe');
      f.className = 'flm-shot'; f.tabIndex = -1; f.width = W; f.height = PAGE; f.setAttribute('inert', ''); f.setAttribute('aria-hidden', 'true');
      f.addEventListener('load', () => {
        const w = f.contentWindow, ready = n => (w.HydraKit || n > 80 ? ok() : setTimeout(() => ready(n + 1), 25));
        ready(0);
      }, { once: true });
      f.srcdoc = html;
      stage.insertBefore(f, this.quote);
      this.frames.set(page, f);
    })))).then(() => { this.fit(); this.seek(0); return this; });
  };

  /* The stage keeps 16:9 at 1280 by 720 and is scaled to the room it has. */
  Player.prototype.fit = function () {
    const room = this.host.clientWidth || W, k = Math.min(room / W, this.opts.render ? Infinity : 1);
    this.stage.style.setProperty('--flm-k', String(k));
    this.host.classList.toggle('flm-small', k < 0.6);  // the band too small to read: the words under the stage show instead
  };

  /* One motion at its progress p (0 to 1) in a shot's page: the state it leaves, never a step from the last frame. */
  const MOVE = {
    scroll(m, d, p, st) { const to = typeof m.to === 'number' ? m.to : top(d, m.to); st.y = lerp(st.y, to, ease(p)); },
    // p is null for a motion whose shot hasn't come yet: the page as it was, untouched by it
    reveal(m, d, p) {
      const els = $$(m.sel, d), n = els.length || 1;
      els.forEach((e, i) => {
        if (p == null) { e.style.opacity = ''; e.style.translate = ''; return; }
        const q = clamp(p * n - i); e.style.opacity = String(ease(q)); e.style.translate = `0 ${(1 - ease(q)) * 12}px`;
      });
    },
    draw(m, d, p) { $$(m.sel, d).forEach(e => { e.style.clipPath = p == null ? '' : `inset(0 ${(100 - 100 * ease(p)).toFixed(2)}% 0 0)`; }); },
    type(m, d, p) {
      const e = $(m.sel, d), text = String(m.text || ''), n = p == null ? 0 : Math.round(text.length * clamp(p));
      if (!e) return;
      if ('value' in e) e.value = text.slice(0, n); else e.textContent = text.slice(0, n);
    },
    light(m, d, p) {
      const k = p == null ? 0 : Math.sin(Math.PI * clamp(p));
      $$(m.sel, d).forEach(e => { e.style.boxShadow = k > 0.01 ? `0 0 0 ${(3 * k).toFixed(2)}px color-mix(in srgb, var(--c, #4a93de) 70%, transparent)` : ''; });
    },
  };
  const top = (d, sel) => {
    const e = $$(sel, d).find(x => x.getClientRects().length);  // the first of them that's drawn
    if (!e) return 0;
    const r = e.getBoundingClientRect(), y = (d.defaultView.scrollY || 0) + r.top;
    return Math.max(0, y - (PAGE - Math.min(r.height, PAGE)) / 2);  // the part brought to the middle
  };

  /* The frame at t: the shot that's on, crossing over from the last one; its page at its hour, with every motion of
     every shot that shows that page applied as of t, in order; its caption; the line said to Claude, if any. */
  Player.prototype.seek = function (t) {
    const sc = this.scene, shots = sc.shots;
    t = Math.max(0, Math.min(sc.length - 1e-3, Number(t) || 0));
    this.t = t;
    const i = Math.max(0, shots.findIndex(s => t >= s.from && t < s.to)), s = shots[i], prev = shots[i - 1];
    const crossing = prev && prev.page !== s.page && t - s.from < FADE;
    for (const [page, f] of this.frames) {
      const on = page === s.page ? (crossing ? ease((t - s.from) / FADE) : 1) : crossing && page === prev.page ? 1 : 0;
      f.style.opacity = String(on);
      f.style.visibility = on > 0 ? 'visible' : 'hidden';
    }
    this.paint(s, t);
    if (crossing) this.paint(prev, prev.to - 1e-3);
    const said = s.caption || '';
    if (this.say.textContent !== said) this.say.textContent = said;
    const q = (s.motion || []).find(m => m.do === 'quote');
    const qp = q ? clamp((t - s.from - (q.at || [0, 1])[0]) / Math.max(0.01, (q.at || [0, 1])[1] - (q.at || [0, 1])[0])) : 0;
    this.quote.textContent = q && qp > 0 ? String(q.text).slice(0, Math.round(String(q.text).length * qp)) : '';
    this.quote.hidden = !(q && qp > 0);
    const out = said + (q && qp > 0 ? ` Said to Claude: \u201c${q.text}\u201d` : '');
    if (this.out.textContent !== out) this.out.textContent = out;
    if (this.onTime) this.onTime(t);
  };

  Player.prototype.paint = function (s, t) {
    const f = this.frames.get(s.page), w = f && f.contentWindow, d = w && w.document;
    if (!d || !w.HydraKit) return;
    const p = clamp((t - s.from) / s.len), a = hm(s.sky && s.sky.from), b = hm(s.sky && s.sky.to);
    w.HydraClock = { min: a == null ? 720 : lerp(a, b == null ? a : b, p), day: s.day || this.scene.day, tz: Number.isFinite(s.tz) ? s.tz : this.scene.tz };
    w.HydraKit.paintSky();
    const st = { y: 0 };
    for (const o of this.scene.shots) {
      if (o.page !== s.page) continue;
      for (const m of o.motion || []) {
        const fn = MOVE[m.do];
        if (!fn) continue;
        const [x0, x1] = m.at || [0, o.len], q = clamp((t - o.from - x0) / Math.max(0.01, x1 - x0));
        if (o.from > t) { if (m.do !== 'scroll') fn(m, d, null, st); continue; }  // a shot still to come leaves the page as it was
        fn(m, d, q, st);
      }
    }
    w.scrollTo(0, Math.round(st.y));
  };

  /* Live: the same seek, on the real clock, from where it was. */
  Player.prototype.play = function () {
    if (this.playing) return;
    this.playing = true;
    const start = performance.now() - this.t * 1000;
    const step = now => {
      if (!this.playing) return;
      const t = (now - start) / 1000;
      if (t >= this.scene.length) { this.seek(this.scene.length); this.playing = false; if (this.onEnd) this.onEnd(); return; }
      this.seek(t);
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  Player.prototype.pause = function () { this.playing = false; };

  /* The player on a page: a dialog with the stage, its caption, and Play, Back and Next; with reduced motion, each shot's
     key frame and caption, one at a time. */
  const open = id => get(`/kit/film/scenes/${encodeURIComponent(id)}.json`, 'json').then(scene => {
    const dlg = doc.createElement('dialog');
    dlg.className = 'flm';
    dlg.setAttribute('aria-label', scene.title || 'Film');
    dlg.innerHTML = `<div class="flm-in"><div class="flm-top"><h2 class="flm-h">${esc(scene.title || '')}</h2>` +
      `<button type="button" class="alt" data-flm-close>Close</button></div><div class="flm-host"></div>` +
      `<p class="flm-acts"><button type="button" class="cta" data-flm-back>Back</button><button type="button" class="cta" data-flm-play>Play</button>` +
      `<button type="button" class="cta" data-flm-next>Next</button><span class="flm-at" aria-live="off"></span></p></div>`;
    doc.body.append(dlg);
    const player = new Player($('.flm-host', dlg), scene, {});
    const play = $('[data-flm-play]', dlg), back = $('[data-flm-back]', dlg), next = $('[data-flm-next]', dlg), at = $('.flm-at', dlg);
    const still = reduced();  // key frames only, stepped by hand
    let n = 0;
    const show = k => { n = Math.max(0, Math.min(player.scene.shots.length - 1, k)); player.seek(player.scene.shots[n].key); at.textContent = `${n + 1} of ${player.scene.shots.length}`; };
    player.onTime = t => { if (!still) { const k = player.scene.shots.findIndex(s => t >= s.from && t < s.to); at.textContent = `${Math.max(1, k + 1)} of ${player.scene.shots.length}`; } };
    player.onEnd = () => { play.textContent = 'Play again'; };
    play.hidden = still;
    play.addEventListener('click', () => {
      if (player.playing) { player.pause(); play.textContent = 'Play'; return; }
      if (player.t >= player.scene.length - 0.05) player.seek(0);
      play.textContent = 'Pause'; player.play();
    });
    back.addEventListener('click', () => { player.pause(); play.textContent = 'Play'; show(still ? n - 1 : Math.max(0, player.scene.shots.findIndex(s => player.t >= s.from && player.t < s.to) - 1)); });
    next.addEventListener('click', () => { player.pause(); play.textContent = 'Play'; show(still ? n + 1 : player.scene.shots.findIndex(s => player.t >= s.from && player.t < s.to) + 1); });
    const refit = () => player.fit();
    const shut = () => { player.pause(); removeEventListener('resize', refit); dlg.close(); dlg.remove(); };
    $('[data-flm-close]', dlg).addEventListener('click', shut);
    dlg.addEventListener('cancel', e => { e.preventDefault(); shut(); });
    dlg.showModal();
    addEventListener('resize', refit);
    return player.load().then(() => { show(0); (still ? next : play).focus(); return player; });
  });

  doc.addEventListener('click', e => {
    const b = e.target.closest ? e.target.closest('[data-film]') : null;
    if (b) { e.preventDefault(); open(b.dataset.film); }
  });

  /* The renderer's way in: the scene full-window, with no controls, and seek exposed. */
  const q = new URLSearchParams(location.search), id = q.get('film');
  if (id && q.has('render') && /^[a-z0-9-]{1,40}$/.test(id)) {
    get(`/kit/film/scenes/${id}.json`, 'json').then(scene => {
      doc.documentElement.classList.add('flm-render');
      const host = doc.createElement('div'); host.className = 'flm-host flm-full';
      doc.body.append(host);
      const player = new Player(host, scene, { render: true });
      return player.load().then(() => { window.HydraFilm = { seek: t => player.seek(t), scene: player.scene, ready: true }; });
    }).catch(err => { window.HydraFilm = { error: String(err) }; });
  }
  window.HydraFilmPlayer = Player;
})();
