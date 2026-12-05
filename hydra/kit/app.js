/* Hydra-OS's kit: the one script every page loads, last in its body, from Home's server at /kit/app.js.
   It paints the sky for the hour, turns the glass light or dark, and runs what a page can do: answer a question,
   save an entry or a goal with Undo, hand Claude a request, tell Claude where the person is, and reload when the
   page has been rebuilt. It talks only to Home's server on this Mac, and a page opened with no server still reads:
   its saves say "Not saved." */
(() => {
  'use strict';
  /* A newer build is swapped in place, never reloaded under the person (swap(), below): the kit and the page's own
     scripts run again on the new body, so what this copy of them set on the window and the document, its listeners,
     timers and frames, is kept here once, and let go at the swap. Installed by the first copy alone. */
  const REC = window.__hydraRec || (window.__hydraRec = (() => {
    const rec = { on: [], timers: new Set(), frames: new Set() };
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (type, fn, opts) {
      if (this === window || this === document) rec.on.push([this, type, fn, opts]);
      return add.call(this, type, fn, opts);
    };
    const si = window.setInterval, sto = window.setTimeout, raf = window.requestAnimationFrame;
    window.setInterval = function (...a) { const id = si.apply(window, a); rec.timers.add(id); return id; };
    window.setTimeout = function (fn, ...a) { const id = sto.call(window, typeof fn === 'function' ? (...x) => { rec.timers.delete(id); fn(...x); } : fn, ...a); rec.timers.add(id); return id; };
    window.requestAnimationFrame = function (fn) { const id = raf.call(window, t => { rec.frames.delete(id); fn(t); }); rec.frames.add(id); return id; };
    rec.drop = () => {
      for (const [t, type, fn, o] of rec.on.splice(0)) t.removeEventListener(type, fn, o);
      for (const id of rec.timers) { clearInterval(id); clearTimeout(id); }
      for (const id of rec.frames) cancelAnimationFrame(id);
      rec.timers.clear(); rec.frames.clear();
    };
    return rec;
  })());
  const root = document.documentElement, body = document.body, st = root.style;
  const q = new URLSearchParams(location.search);
  const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => [...(el || document).querySelectorAll(s)];
  const APP = body.dataset.app || '';
  /* A film's shot (data-film on its body): a copy of a page drawn from made-up data, shown by the film's runner. It never
     reads or writes the person's own kept place or appearance, and it follows its own sky. */
  const FILMED = body.hasAttribute('data-film');
  const meta = n => { const m = $(`meta[name="${n}"]`); return m ? m.content : ''; };
  const keep = {
    get(k) { try { return JSON.parse(sessionStorage.getItem(k)); } catch (e) { return null; } },
    set(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  };

  /* The clock and the sun. The sky always keeps the real time; only the glass and the type change with the appearance.
     For checks only: ?t=HH:MM pins the time, ?d=YYYY-MM-DD the day, ?tz= the minutes west of Greenwich,
     ?at=lat,lon the place, and ?theme=light|dark the glass. */
  const clamp = x => Math.max(0, Math.min(1, x)), ss = (a, b, x) => { const u = clamp((x - a) / (b - a)); return u * u * (3 - 2 * u); };
  const hm = s => { const [h, m] = s.split(':').map(Number); return h * 60 + (m || 0); };
  const pv = /^\d{1,2}:\d{2}$/.test(q.get('t') || '') ? hm(q.get('t')) : null;
  /* A film's shot holds its own clock: the film's runner sets window.HydraClock ({min, day, tz}) on the shot's page and
     repaints it, so each shot shows its own hour under the sky. Nothing else sets it. */
  const held = () => { const c = window.HydraClock; return c && typeof c === 'object' ? c : null; };
  const nowMin = () => { const c = held(); if (c && Number.isFinite(c.min)) return ((c.min % 1440) + 1440) % 1440; if (pv != null) return pv; const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
  const today = () => { const c = held(), m = /^(\d{4})-(\d\d)-(\d\d)$/.exec((c && c.day) || q.get('d') || ''); return m ? new Date(+m[1], +m[2] - 1, +m[3], 12) : new Date(); };
  /* The place is the one Claude saved in you.json, which every page carries as it was when the page was built. The
     newest-built page's place, or its having none, is kept for the others, so a page built before the place was set or
     cleared doesn't make the sky jump. Without one the sky goes by this Mac's time zone: the middle of the zone, at a
     middle latitude, south when the zone's summer falls in January. Sunrise is then right to within the hour. */
  const place = (() => {
    const at = /^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/.exec(q.get('at') || '');
    if (at) return { lat: +at[1], lon: +at[2] };
    let lat = parseFloat(body.dataset.lat), lon = parseFloat(body.dataset.lon);
    const mine = Date.parse(meta('built-at')) || 0;
    let kept = null; try { kept = FILMED ? null : JSON.parse(localStorage.getItem('hydra-place')); } catch (e) {}
    if (kept && typeof kept.built === 'number' && kept.built > mine) { lat = kept.lat; lon = kept.lon; }
    else if (!FILMED) try { localStorage.setItem('hydra-place', JSON.stringify({ lat: Number.isFinite(lat) ? lat : null, lon: Number.isFinite(lon) ? lon : null, built: mine })); } catch (e) {}
    if (Number.isFinite(lat) && Number.isFinite(lon)) return { lat, lon };
    const y = new Date().getFullYear(), jan = new Date(y, 0, 1).getTimezoneOffset(), jul = new Date(y, 6, 1).getTimezoneOffset();
    return { lat: jan < jul ? -37 : 40, lon: -Math.max(jan, jul) / 4 };
  })();
  const RAD = Math.PI / 180;
  const sunOn = d => {
    const c = held(), tz = c && Number.isFinite(c.tz) ? c.tz : /^-?\d+$/.test(q.get('tz') || '') ? +q.get('tz') : d.getTimezoneOffset();
    const N = Math.floor((d - new Date(d.getFullYear(), 0, 0)) / 864e5);
    const decl = -23.44 * Math.cos(2 * Math.PI / 365 * (N + 10)) * RAD, B = 2 * Math.PI * (N - 81) / 364;
    const eq = 9.87 * Math.sin(2 * B) - 7.53 * Math.cos(B) - 1.5 * Math.sin(B), noon = 720 - 4 * place.lon - eq - tz;
    const sl = Math.sin(place.lat * RAD) * Math.sin(decl), cl = Math.cos(place.lat * RAD) * Math.cos(decl);
    const H = Math.acos(Math.max(-1, Math.min(1, (Math.sin(-0.833 * RAD) - sl) / cl))) / RAD * 4;
    return { rise: noon - H, set: noon + H, noon, el: t => Math.asin(sl + cl * Math.cos((t - noon) / 4 * RAD)) / RAD };
  };
  /* Colours blend in OKLab, so a sky between two moments stays clean instead of going grey. */
  const lin = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4, gam = c => c <= .0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - .055;
  const toLab = h => { const [r, g, b] = [1, 3, 5].map(i => lin(parseInt(h.slice(i, i + 2), 16) / 255)), l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b), s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b); return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s]; };
  const toHex = ([L, a, b]) => { const l = (L + .3963377774 * a + .2158037573 * b) ** 3, m = (L - .1055613458 * a - .0638541728 * b) ** 3, s = (L - .0894841775 * a - 1.291485548 * b) ** 3; return '#' + [4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s].map(c => Math.round(255 * Math.max(0, Math.min(1, gam(c)))).toString(16).padStart(2, '0')).join(''); };
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  /* The palette: four stops from the top of the sky to the horizon, keyed to the sun's height in degrees, from full
     night at 14 below the horizon, through twilight, sunrise or sunset and the golden hour, to noon. Mornings run
     pinker, evenings more gold. Between two keys the sky is a plain blend, so it never steps. By day each stop sits
     15% closer to a gentler blue, eased in as the sun climbs its first 12 degrees. */
  const GENTLE = ['#3d7ac4', '#5a96da', '#8fbfee', '#cbe3f7'].map(toLab);
  const K = (e, ...c) => [e, c.map((h, j) => mix(toLab(h), GENTLE[j], .15 * ss(0, 12, e)))];
  const NIGHT = ['#050a1c', '#0a1330', '#111e47', '#1a2b5c'], DAY = ['#144c9c', '#2068bc', '#5a9ce0', '#b4d6f3'], NOON = ['#0f4a9e', '#1a63ba', '#4a93de', '#9cc9f1'];
  const AM = [K(-14, ...NIGHT), K(-8, '#090f2a', '#131c48', '#2a2a62', '#4c3d74'), K(-4, '#0e1738', '#232c66', '#5a4a8c', '#a8789c'), K(-.8, '#1c2c6c', '#4a4f98', '#c58fa8', '#f8cdb0'), K(5, '#1b3f8c', '#3f63b0', '#b3a6d2', '#f8d6bc'), K(12, '#18499a', '#3069b9', '#93b2e0', '#f2dccc'), K(24, '#15509f', '#2a6fc0', '#72abe5', '#dee5ee'), K(36, ...DAY), K(60, ...NOON)];
  const PM = [K(-14, ...NIGHT), K(-8, '#080e26', '#101a42', '#22265a', '#3d3468'), K(-4, '#0d1536', '#1f2760', '#4a3c82', '#8f5a86'), K(-.8, '#1a2866', '#3d4390', '#b5688a', '#f2a56c'), K(4, '#1b3c88', '#3f5aa6', '#c08fb4', '#f7b878'), K(10, '#1c4490', '#3a66b0', '#b7b0d0', '#f5cf9a'), K(22, '#174a98', '#2767b8', '#74a6de', '#d2dcea'), K(34, ...DAY), K(60, ...NOON)];
  const skyStops = (sun, t) => {
    const e = sun.el(t), ks = (t - sun.noon + 1440) % 1440 > 720 ? AM : PM;
    let i = 1; while (i < ks.length - 1 && ks[i][0] < e) i++;
    const a = ks[i - 1], b = ks[i], u = clamp((e - a[0]) / (b[0] - a[0]));
    return a[1].map((s, j) => toHex(mix(s, b[1][j], u)));
  };
  /* Appearance: Follow the sun unless the person chose Light, Dark or System (yours/settings.json). The page carries
     the choice it was built with; the poll brings a newer one within a second, and it's remembered for the next page. */
  const explicit = /^(light|dark)$/.test(q.get('theme') || '') ? q.get('theme') : '';
  const MODES = ['sun', 'light', 'dark', 'system'], sysDark = matchMedia('(prefers-color-scheme: dark)');
  let mode = (() => { let m = null; try { m = FILMED ? 'sun' : localStorage.getItem('hydra-appearance'); } catch (e) {} return MODES.includes(m) ? m : MODES.includes(body.dataset.appearance) ? body.dataset.appearance : 'sun'; })();
  const skyEl = $('.sky'), SUN = ['#ff9a58', '#ffd9a3', '#fffbea'].map(toLab), painted = [];
  const paintSky = () => {
    const sun = sunOn(today()), t = nowMin(), e = sun.el(t);
    if (skyEl) {
      const c = skyStops(sun, t), g = `${c[0]},${c[1]} var(--p1),${c[2]} var(--p2),${c[3]}`;
      skyEl.style.backgroundImage = `linear-gradient(${g})`; skyEl.style.backgroundImage = `linear-gradient(in oklab,${g})`;
    }
    /* The sun crosses from sunrise to sunset, reddens as it nears the horizon, then sinks and fades. The moon comes
       in once the sky is dark, by then a little way up its own path from sunset to sunrise. */
    const f = clamp((t - sun.rise) / (sun.set - sun.rise)), nf = clamp((t - sun.set + 1440) % 1440 / (1440 - (sun.set - sun.rise)));
    const V = { sx: f, sy: Math.sin(Math.PI * f), so: ss(-1.6, 1.2, e), sk: ss(2.5, -2, e), sg: 1 + .7 * (1 - ss(0, 14, e)), mx: nf, my: Math.sin(Math.PI * nf), mo: ss(-5, -9, e) * ss(0, .05, nf) * ss(1, .95, nf), staro: ss(-5, -13, e) * .42 };
    for (const k in V) st.setProperty('--' + k, V[k].toFixed(4));
    st.setProperty('--sunc', toHex(mix(mix(SUN[0], SUN[1], ss(-1, 7, e)), SUN[2], ss(7, 30, e))));
    /* An app's colour glows low in the sky, a little stronger as the light goes. Home has none. */
    if (APP && APP !== 'home') st.setProperty('--glo', (.16 + .4 * ss(14, -5, e)).toFixed(3));
    /* Light or dark follows the sky, not the clock: the glass turns in the middle of dusk and of dawn, when the sun is 4 degrees under the horizon. */
    root.dataset.theme = explicit || (mode === 'light' || mode === 'dark' ? mode : mode === 'system' ? (sysDark.matches ? 'dark' : 'light') : e < -4 ? 'dark' : 'light');
    const now = { t, e, sun };
    painted.forEach(fn => fn(now));
    return now;
  };
  /* The footer's "Updated today at 11:16 pm." is the build's own day, said as the reader's today, yesterday or the day. */
  const updated = $('[data-updated]');
  if (updated) painted.push(() => {
    const b = new Date(updated.dataset.updated + 'T12:00:00'), t = today(), n = Math.round((new Date(t.getFullYear(), t.getMonth(), t.getDate(), 12) - b) / 864e5);
    const day = n === 0 ? 'today' : n === 1 ? 'yesterday' : `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][b.getDay()]} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][b.getMonth()]} ${b.getDate()}`;
    if (isFinite(n)) updated.textContent = updated.textContent.replace(/^Updated .*? at /, `Updated ${day} at `);
  });
  const setMode = m => { if (!MODES.includes(m) || m === mode || FILMED) return; mode = m; try { localStorage.setItem('hydra-appearance', m); } catch (e) {} paintSky(); };
  sysDark.addEventListener('change', () => { if (mode === 'system') paintSky(); });
  setInterval(paintSky, 60000);
  /* The theme's colours ease only after the first paint. */
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add('eased')));

  /* Talking to Home's server. Every answer is {ok, said}; anything else, or no answer inside 40 seconds, is a save that didn't happen. */
  const LIVE = location.protocol === 'http:' || location.protocol === 'https:';
  const send = (method, path, payload) => {
    if (!LIVE) return Promise.resolve({ ok: false, said: '' });
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 40000);
    const init = { method, signal: stop.signal, credentials: 'same-origin', cache: 'no-store' };
    if (payload !== undefined) { init.headers = { 'Content-Type': 'application/json' }; init.body = JSON.stringify(payload); }
    return fetch(path, init).then(r => r.json()).then(a => a && typeof a === 'object' ? a : null, () => null).then(a => { clearTimeout(timer); return a; });
  };
  const act = (app, action, fields, token) => send('POST', `/api/act/${encodeURIComponent(app)}/${encodeURIComponent(action)}`, token ? { fields, token } : { fields })
    .then(a => a && typeof a.ok === 'boolean' ? { ok: a.ok, said: typeof a.said === 'string' ? a.said : '', undo: a.undo && typeof a.undo === 'object' ? a.undo : null,
                                                  token: typeof a.token === 'string' ? a.token : '', repair: a.repair === true } : { ok: false, said: '', undo: null, token: '', repair: false });
  const notSaved = a => 'Not saved.' + (a.said ? ' ' + a.said : '');
  /* An answer Repair can mend ("repair": true) puts a Repair button beside its line: Hydra-OS's own checks of the page it's
     about, or of Hydra-OS itself on Home's own pages, run on the page. Any answer that doesn't ask for it takes it away. */
  const mend = (line, a, app) => {
    if (!line || !line.parentElement) return;
    const next = line.nextElementSibling, had = next && next.classList.contains('rpr') ? next : null;
    if (!a || a.repair !== true) {
      if (!had) return;
      for (let n = had.nextElementSibling; n && (n.classList.contains('dsaid') || n.classList.contains('ask0'));) { const x = n; n = n.nextElementSibling; x.remove(); }
      had.remove(); return;
    }
    if (had) return;
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'cta rpr'; b.dataset.do = 'repair'; b.textContent = 'Repair';
    b.dataset.fields = JSON.stringify({ app: ['home', 'help', 'privacy', 'shop'].includes(app) ? '' : String(app || '') });
    line.after(b);
  };
  const flash = (el, text, ms) => { el.textContent = text; clearTimeout(el._t); if (ms) el._t = setTimeout(() => { if (el.textContent === text) el.textContent = ''; }, ms); };
  /* The line that speaks for a field: its question's, or its entry's saved line. */
  const statusOf = el => { for (let a = el && el.parentElement; a && a !== document.body; a = a.parentElement) { const s = a.querySelector('.msg, .svl [role=status]'); if (s) return s; } return null; };
  let busy = 0, holding = 0;  // holding: an item's Undo, or a read-back's Confirm, is showing, so the page doesn't reload under it
  const during = p => { busy++; const done = () => { busy--; }; p.then(done, done); return p; };

  /* On a phone a field's example is a shorter one, so it shows whole. */
  if (matchMedia('(max-width:480px)').matches) $$('input[data-short]').forEach(i => { i.placeholder = i.dataset.short; });

  /* A field: Return saves it, and its Save is always there, pressable once there's something to save. */
  const field = (inp, save) => {
    const go = inp.parentElement.querySelector('.save');
    const sync = () => { if (go) { go.hidden = false; go.disabled = !inp.value.trim(); } };
    inp.addEventListener('input', e => { if (e.isTrusted) delete inp.dataset.back; sync(); });
    inp.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); save(); } });
    if (go) go.addEventListener('click', save);
    sync();
    return sync;
  };
  const line = inp => inp.value.trim().replace(/\s+/g, ' ');

  /* Claude asks. A typed answer saves on Return; a pick saves on its tap. Either shows its saved line
     with Undo, and the answered question stays in place. What was typed is kept for this visit only, in this
     browser, so Undo can hand it back: the record's own copy never comes to a page that didn't write it. */
  $$('.ask').forEach(ask => {
    const app = ask.dataset.app, id = ask.dataset.q, kind = ask.dataset.kind || 'words', key = `hydra-said:${app}:${id}`;
    const msg = $('.msg', ask), ans = $('.ans', ask), undo = $('.undo', ask);
    let last = keep.get('hydra-last:' + app + ':' + id);
    const remember = l => { last = l; keep.set('hydra-last:' + app + ':' + id, l); };
    const takeBack = () => {
      const f = last && last.undo ? last.undo : { question: id, ...(last && last.pick ? { pick: last.pick } : {}) };
      undo.disabled = true;
      return during(act(app, 'unanswer', f)).then(a => { undo.disabled = false; mend(msg, a, app); if (!a.ok) flash(msg, 'Not put back.' + (a.said ? ' ' + a.said : '')); return a.ok; });
    };
    if (kind === 'words') {
      const inp = $('input', ask), fld = $('.fld', ask), said = $('.said', ask);
      if (!ans.hidden && !said.textContent && keep.get(key)) said.textContent = keep.get(key);
      /* An app that says what it kept (data-kept: Goals) has its own one line beside Undo, in place of the fixed one,
         which stays for when it gives none: a bare "Saved." is the server's own word when the app's line can't be
         shown. Kept for this visit, as the words are. */
      const sv = $('.sv', ask), first = sv && sv.firstChild && sv.firstChild.nodeType === 3 ? sv.firstChild : null;
      const fixed = first ? first.nodeValue.trim() : '', keptKey = `hydra-kept:${app}:${id}`;
      const keptLine = l => { if (first && ask.hasAttribute('data-kept')) first.nodeValue = (l || fixed) + ' '; };
      if (!ans.hidden && keep.get(keptKey)) keptLine(keep.get(keptKey));
      const save = () => {
        const text = line(inp); if (!text || inp.disabled) return;
        inp.disabled = true; ask.setAttribute('aria-busy', 'true'); flash(msg, '');
        during(act(app, 'answer', { question: id, words: text })).then(a => {
          inp.disabled = false; ask.removeAttribute('aria-busy'); mend(msg, a, app);
          if (!a.ok) { flash(msg, notSaved(a)); inp.focus(); return; }
          keep.set(key, text); remember({ undo: a.undo, at: Date.now() });
          const told = ask.hasAttribute('data-kept') ? a.said.replace(/\s+/g, ' ').trim() : '', l = told === 'Saved.' ? '' : told;
          keep.set(keptKey, l || null);
          inp.value = ''; sync(); fld.hidden = true; ans.hidden = false; said.textContent = text; keptLine(l); undo.focus();  /* shown, then filled, so its live region says it */
        });
      };
      const sync = field(inp, save);
      undo.addEventListener('click', () => takeBack().then(ok => {
        if (!ok) return;
        const text = keep.get(key) || ''; keep.set(key, null); keep.set(keptKey, null); remember(null); keptLine('');
        ans.hidden = true; fld.hidden = false; said.textContent = ''; inp.value = text; inp.dataset.back = '1'; sync(); inp.focus(); flash(msg, 'Put back.', 2000);
      }));
    } else {
      const picks = $$('.pk', ask), one = kind === 'one', attr = one ? 'aria-checked' : 'aria-pressed', only = ask.dataset.only || '';
      const on = p => p.getAttribute(attr) === 'true', set = (p, v) => p.setAttribute(attr, String(v));
      const sv = $('.sv', ask), show = () => { sv.hidden = !picks.some(on); };
      /* One of a set moves with the arrow keys and is picked with Space or Return, so moving never saves. */
      const rove = () => { if (!one) return; const cur = picks.find(on) || picks[0]; picks.forEach(p => { p.tabIndex = p === cur ? 0 : -1; }); };
      picks.forEach((p, i) => {
        p.addEventListener('click', () => {
          if (p.getAttribute('aria-busy') === 'true' || (one && on(p))) return;
          const want = one ? true : !on(p), f = { question: id, pick: p.dataset.pick };
          if (!one) f.on = want ? 'yes' : 'no';
          p.setAttribute('aria-busy', 'true'); flash(msg, '');
          during(act(app, 'answer', f)).then(a => {
            p.removeAttribute('aria-busy'); mend(msg, a, app);
            if (!a.ok) { flash(msg, notSaved(a)); return; }
            const was = picks.filter(on).map(x => x.dataset.pick);
            if (one) picks.forEach(x => set(x, x === p));
            else { set(p, want); if (want) picks.forEach(x => { if (x !== p && (p.dataset.pick === only || x.dataset.pick === only)) set(x, false); }); }
            remember({ undo: a.undo, pick: p.dataset.pick, was, at: Date.now() });
            rove(); show(); undo.focus();
          });
        });
        if (one) p.addEventListener('keydown', e => {
          const d = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
          if (d) { e.preventDefault(); picks[(i + d + picks.length) % picks.length].focus(); }
        });
      });
      undo.addEventListener('click', () => takeBack().then(ok => {
        if (!ok) return;
        const was = last && last.was ? last.was : []; picks.forEach(x => set(x, was.includes(x.dataset.pick)));
        const back = picks.find(x => last && x.dataset.pick === last.pick) || picks[0]; remember(null);
        rove(); show(); back.focus(); flash(msg, 'Put back.', 2000);
      }));
      rove(); show();
    }
    /* Escape leaves Undo, back to the question. */
    undo.addEventListener('keydown', e => { if (e.key === 'Escape') { const to = $('input:not([hidden]),.pk[tabindex="0"],.pk', ask); if (to && !to.closest('[hidden]')) to.focus(); else undo.blur(); } });
  });

  /* An entry: one line, saved through the action its section names, with any fixed fields beside the typed words.
     What the app says back shows under it, with Undo for ten seconds. The goals band's field is one of these. */
  const pending = () => (keep.get('hydra-undo') || []).filter(u => Date.now() - u.at < 10000);
  $$('.ent').forEach(ent => {
    const app = ent.dataset.app, action = ent.dataset.act, back = ent.dataset.undo || '', key = ent.id || `${app}:${action}`;
    const inp = $('input', ent), stat = $('.svl span', ent), undo = $('.svl .undo', ent);
    let fixed = {}; try { fixed = JSON.parse(ent.dataset.fixed || '{}') || {}; } catch (e) {}
    /* An undo runs with the save's own undo answer when it gives one, else with those of the save's fields that the undo takes. */
    const takes = (ent.dataset.takes || '').split(' ').filter(Boolean);
    let mine = null, timer = 0;
    const offer = u => {
      mine = u; stat.textContent = u.said; undo.hidden = !back; clearTimeout(timer);
      timer = setTimeout(() => { if (document.activeElement === undo) inp.focus(); undo.hidden = true; mine = null; }, Math.max(0, 10000 - (Date.now() - u.at)));
    };
    const save = () => {
      const text = line(inp); if (!text || inp.disabled) return;
      inp.disabled = true; ent.setAttribute('aria-busy', 'true');
      during(act(app, action, { ...fixed, [ent.dataset.field || 'words']: text })).then(a => {
        inp.disabled = false; ent.removeAttribute('aria-busy'); mend(stat, a, app);
        if (!a.ok) { stat.textContent = notSaved(a); undo.hidden = true; inp.focus(); return; }
        const own = Object.fromEntries(Object.entries({ ...fixed, [ent.dataset.field || 'words']: text }).filter(([k]) => takes.includes(k)));
        const u = { key, said: a.said || 'Saved.', fields: a.undo || own, text, at: Date.now() };
        keep.set('hydra-undo', [...pending().filter(x => x.key !== key), u]);
        inp.value = ''; sync(); offer(u); ent.dispatchEvent(new CustomEvent('hydra:saved'));
        if (back) undo.focus(); else inp.focus();
      });
    };
    const sync = field(inp, save);
    undo.addEventListener('click', () => {
      if (!mine) return; const u = mine; undo.disabled = true;
      during(act(app, back, u.fields)).then(a => {
        undo.disabled = false; mend(stat, a, app);
        if (!a.ok) { stat.textContent = 'Not put back.' + (a.said ? ' ' + a.said : ''); return; }
        keep.set('hydra-undo', pending().filter(x => x.key !== key)); clearTimeout(timer); mine = null;
        undo.hidden = true; inp.value = u.text; inp.dataset.back = '1'; sync(); flash(stat, 'Put back.', 2000);
        ent.dispatchEvent(new CustomEvent('hydra:undone'));
        if (!inp.closest('[hidden]')) inp.focus();
      });
    });
    const was = pending().find(x => x.key === key); if (was) offer(was);
  });

  /* Goals' page, and a page's focal card when it counts more than one goal: a stack of goal cards, one of them open.
     Pressing a closed goal opens it in place and closes the open one; the address keeps it (?g=), so a reload and a link
     land on it, and the opened card takes the focus. The fold opens the goals done and set aside, and a goal in it opens
     the same way. */
  $$('.m-goals, .m-brks').forEach(stack => {
    const still = matchMedia('(prefers-reduced-motion:reduce)');
    const fold = $('.m-closed.fold', stack), ended = fold && document.getElementById(fold.getAttribute('aria-controls'));
    const showEnded = on => { if (!ended) return; ended.hidden = !on; fold.setAttribute('aria-expanded', String(on)); };
    const openGoal = (id, user) => {
      const card = document.getElementById('d-' + id); if (!card || !card.matches('.m-goal[data-goal], .m-brk[data-goal]') || !stack.contains(card)) return;
      $$('.m-goal[data-goal], .m-brk[data-goal]', stack).forEach(x => { x.hidden = x !== card; });
      $$('.m-closed[data-goal]', stack).forEach(r => { r.hidden = r.dataset.goal === id; });
      if (ended && ended.contains(card)) showEnded(true);
      if (!user) return;
      try { const u = new URL(location.href); u.searchParams.set('g', id); history.replaceState(history.state, '', u); } catch (e) {}
      const h = $('h2', card); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
      card.scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth', block: 'nearest' });
    };
    stack.addEventListener('click', e => { const r = e.target.closest('.m-closed[data-goal]'); if (r && stack.contains(r)) openGoal(r.dataset.goal, true); });
    if (fold) fold.addEventListener('click', () => showEnded(fold.getAttribute('aria-expanded') !== 'true'));
    if (q.get('g')) openGoal(q.get('g'), false);
  });
  if (q.get('g')) { const early = $('style[data-early]'); if (early) early.remove(); }  /* the goal's open now as early.js drew it */
  /* Change target or date: the line opens in place of the one it changes, holding it as it stands, selected. Return
     saves it through Goals' own action; Cancel or Escape close it. The saved line and its Undo show under the target. */
  $$('.tb[data-edit]').forEach(b => {
    const ent = document.getElementById(b.dataset.edit), meta = b.closest('.meta, .m-ga'); if (!ent || !meta) return;
    const box = $('.edit', ent), inp = box && $('input', box); if (!inp) return;
    const close = focus => { box.hidden = true; meta.hidden = false; if (focus) b.focus(); };
    b.addEventListener('click', () => { meta.hidden = true; box.hidden = false; inp.value = ent.dataset.value || ''; inp.dispatchEvent(new Event('input')); inp.focus(); inp.select(); });
    $('[data-cancel]', box).addEventListener('click', () => close(true));
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); close(true); } });
    ent.addEventListener('hydra:saved', () => close(false));
    ent.addEventListener('hydra:undone', () => close(true));
  });

  /* A file's drop place. Dropping a file there, or choosing one with its button, sends it from disk as
     the body of POST /api/upload/<app>, its name in X-Hydra-File-Name, never read into the page. One file at a time:
     while it goes in, the place says "Sending your file" and takes no other; then it shows Home's server's own line.
     A file dropped anywhere else on the page is ignored, so the window never opens it. */
  const drops = $$('[data-drop]');
  if (drops.length) {
    ['dragover', 'drop'].forEach(type => document.addEventListener(type, e => { if (!e.target.closest || !e.target.closest('[data-drop]')) e.preventDefault(); }));
    const list = kinds => kinds.map(k => '.' + k).join(', ').replace(/, ([^,]*)$/, ' or $1');
    drops.forEach(zone => {
      const app = zone.dataset.drop, kinds = (zone.dataset.accepts || '').split(',').filter(Boolean);
      const btn = $('[data-choose]', zone), input = $('input[type=file]', zone), say = $('.dmsg', zone);
      let sending = false;
      const done = (text, ok) => { sending = false; zone.removeAttribute('aria-busy'); btn.disabled = false; zone.classList.toggle('filed', !!ok); say.textContent = text; };
      const send = file => {
        if (sending || !file) return;
        const ext = ((/\.([A-Za-z0-9]+)$/.exec(file.name) || [])[1] || '').toLowerCase();
        if (kinds.length && !kinds.includes(ext)) { say.textContent = `${zone.dataset.title || 'This page'} takes a ${list(kinds)} file.`; return; }
        if (!file.size) { say.textContent = 'That file is empty.'; return; }
        sending = true; zone.setAttribute('aria-busy', 'true'); btn.disabled = true; zone.classList.remove('filed'); say.textContent = 'Sending your file';
        if (!LIVE) { done("That file couldn't be sent. Drop it again.", false); return; }
        during(fetch(`/api/upload/${encodeURIComponent(app)}`, { method: 'POST', body: file, credentials: 'same-origin', cache: 'no-store',
          headers: { 'X-Hydra-File-Name': encodeURIComponent(file.name), 'Content-Type': 'application/octet-stream' } })
          .then(r => r.json()).then(a => a && typeof a.said === 'string' ? a : null, () => null))
          .then(a => done(a && a.said ? a.said : "That file couldn't be sent. Drop it again.", a && a.ok), () => done("That file couldn't be sent. Drop it again.", false));
      };
      zone.addEventListener('dragover', e => { if (e.dataTransfer && [...e.dataTransfer.types].includes('Files')) { e.preventDefault(); e.dataTransfer.dropEffect = sending ? 'none' : 'copy'; zone.classList.add('over'); } });
      zone.addEventListener('dragleave', e => { if (!zone.contains(e.relatedTarget)) zone.classList.remove('over'); });
      zone.addEventListener('drop', e => {
        e.preventDefault(); zone.classList.remove('over'); if (sending) return;
        const files = e.dataTransfer ? e.dataTransfer.files : null;
        if (files && files.length > 1) say.textContent = 'Drop one file at a time.'; else if (files && files.length) send(files[0]);
      });
      btn.addEventListener('click', () => { if (!sending) input.click(); });
      input.addEventListener('change', () => { const f = input.files && input.files[0]; input.value = ''; send(f); });
    });
    /* Home's tile for an app whose one way in is a file opens its page at #drop: the place comes into view with its
       button ready, out of the fold a just-added page keeps it in ("Add the file yourself"), since that's what was
       asked for. The address then lets go of #drop, so a reload in place keeps where the person is. */
    const land = () => {
      if (location.hash !== '#drop') return;
      try { history.replaceState(history.state, '', location.pathname + location.search); } catch (e) {}
      for (let d = drops[0].closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) d.open = true;
      const btn = drops[0].querySelector('[data-choose]');
      drops[0].scrollIntoView({ block: 'center' });
      if (btn) btn.focus({ preventScroll: true });
    };
    land(); addEventListener('hashchange', land);
  }

  /* One click anywhere does the small things: an example fills its field, and a Connect files its request. */
  let tipT = 0;
  const tip = (el, text) => { $$('.tip').forEach(t => t.remove()); const t = document.createElement('span'); t.className = 'tip'; t.setAttribute('role', 'status'); t.textContent = text; el.append(t); clearTimeout(tipT); tipT = setTimeout(() => t.remove(), 2600); };
  document.addEventListener('click', e => {
    const f = e.target.closest('[data-fill]'), c = e.target.closest('[data-connect]');
    if (f) { const i = $(f.dataset.fill); if (i) { i.value = f.textContent; i.dispatchEvent(new Event('input', { bubbles: true })); i.focus(); } }
    /* A tap can't type into Claude's panel. It files the request, and the note says what to do next. */
    if (c && !c.disabled) {
      const r = { kind: c.dataset.kind || 'connect', app: 'app' in c.dataset ? c.dataset.app : APP }; if (c.dataset.service) r.service = c.dataset.service;
      c.disabled = true;
      const NOT = { connect: 'Not sent. Tell Claude what you use, in the chat beside this page.', repair: 'Not sent. Try again in a moment.',
                    setup: 'Not sent. Ask Claude to set it up, in the chat beside this page.', again: 'Not sent. Ask Claude to show you around again, in the chat beside this page.', about: 'Not sent. Ask Claude about it, in the chat beside this page.' };
      send('POST', '/api/request', r).then(a => { c.disabled = false;  /* what the server answers: "Claude sees it with your next message." */
        tip(c, a && a.ok ? (typeof a.said === 'string' && a.said ? a.said : 'Claude sees it with your next message.') : NOT[r.kind] || NOT.connect); });
    }
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') $$('.tip').forEach(t => t.remove()); });

  /* Telling Claude where the person is: a tap on a block, or on an item in it, sends their ids, at most one a second. Nothing is outlined for it. */
  let sent = 0;
  document.addEventListener('click', e => {
    if (!LIVE || !APP || ['help', 'privacy', 'shop'].includes(APP) || e.target.closest('a,button,input,label,select,summary')) return;  /* Home's own pages aren't an app's */
    const block = e.target.closest('[data-block]'); if (!block) return;
    const item = e.target.closest('[data-item]'), now = Date.now(); if (now - sent < 1000) return; sent = now;
    send('POST', '/api/focus', { app: APP, block: block.dataset.block, item: item && block.contains(item) ? item.dataset.item : '' });
  });

  /* Claude's pointer: the block it names wears the outline and its words until it lets go. */
  let shown = '';
  const point = p => {
    const mine = p && p.app === APP && (!p.until || Date.parse(p.until) > Date.now()) ? p : null, sig = mine ? JSON.stringify([mine.block, mine.items, mine.say]) : '';
    if (sig === shown) return; shown = sig;
    $$('.pointed').forEach(x => x.classList.remove('pointed')); $$('.pnote').forEach(x => x.remove());
    if (!mine) return;
    const block = $(`[data-block="${CSS.escape(String(mine.block || ''))}"]`); if (!block) return;
    block.classList.add('pointed');
    const n = document.createElement('span'); n.className = 'pnote'; n.setAttribute('role', 'status'); n.textContent = typeof mine.say === 'string' && mine.say ? mine.say.slice(0, 60) : 'Claude is talking about this';
    block.append(n);
    const r = block.getBoundingClientRect(); if (r.top < 0 || r.bottom > innerHeight) block.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
  };

  /* A row with more than one action opens in place, as Goals' closed cards do: its name shows the others. */
  $$('.m-rn').forEach(b => {
    const box = document.getElementById(b.getAttribute('aria-controls'));
    if (!box) return;
    b.addEventListener('click', () => { const open = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', String(open)); box.hidden = !open; });
  });

  /* A button that saves on its tap, as Goals' "Set it aside" does, and an item's own buttons:
     its app's action with its fixed fields, then what the app said in the button's place, with Undo for
     ten seconds, focus staying in the item. A read-back action (data-confirm) first shows the app's read-back with
     Confirm and Cancel: Confirm saves with the token the check gave, and Cancel sends nothing. */
  const hold = el => { if (!el.hasAttribute('tabindex')) el.tabIndex = -1; el.focus(); };
  $$('button[data-act]').forEach(b => {
    if (b.closest('.ent, .ask')) return;
    const box = b.parentElement, was = [...box.childNodes];
    let fixed = {}; try { fixed = JSON.parse(b.dataset.fixed || '{}'); } catch (e) {}
    /* What the app said, in the button's place, with Undo for ten seconds; the page waits to reload until Undo has gone,
       so the item and its Undo stay put, then shows what the save built. */
    const saved = a => {
      const said = document.createElement('span'), undo = document.createElement('button');
      said.setAttribute('role', 'status'); said.textContent = a.said || 'Saved.';
      undo.type = 'button'; undo.className = 'undo'; undo.textContent = 'Undo';
      const back = a.undo || (b.dataset.undo ? fixed : null);
      box.replaceChildren(said, ...(back ? [undo] : []));
      if (!back) { hold(said); return; }
      holding++; undo.focus();
      let held = true;
      const let_go = () => { if (held) { held = false; holding--; } };
      const gone = setTimeout(() => { const here = document.activeElement === undo; undo.remove(); if (here) hold(said); let_go(); }, 10000);
      undo.addEventListener('click', () => {
        clearTimeout(gone); undo.disabled = true;
        during(act(b.dataset.app, b.dataset.undo || 'undo', back)).then(r => { said.textContent = r && r.ok ? 'Put back.' : notSaved(r || {}); undo.remove(); mend(said, r, b.dataset.app); hold(said); let_go(); });
      });
    };
    b.addEventListener('click', () => {
      if (b.disabled) return;
      b.disabled = true;
      during(act(b.dataset.app, b.dataset.act, fixed)).then(a => {
        b.disabled = false; mend(b, a, b.dataset.app);
        if (!a || !a.ok) { tip(b, notSaved(a || {})); return; }
        if (b.dataset.confirm !== 'read-back') { saved(a); return; }
        if (!a.token) { tip(b, notSaved({ said: "It couldn't be checked. Try again in a moment." })); return; }
        const said = document.createElement('span'), yes = document.createElement('button'), no = document.createElement('button');
        said.setAttribute('role', 'status'); said.textContent = a.said;
        yes.type = 'button'; yes.className = 'cta'; yes.textContent = 'Confirm';
        no.type = 'button'; no.className = 'alt'; no.textContent = 'Cancel';
        box.replaceChildren(said, yes, no); yes.focus(); holding++;
        no.addEventListener('click', () => { holding--; box.replaceChildren(...was); b.focus(); });
        yes.addEventListener('click', () => {
          if (yes.disabled) return;
          yes.disabled = no.disabled = true;
          during(act(b.dataset.app, b.dataset.act, fixed, a.token)).then(r => {
            holding--;
            if (r && r.ok) { saved(r); return; }
            box.replaceChildren(...was); b.focus(); tip(b, notSaved(r || {})); mend(b, r, b.dataset.app);
          });
        });
      });
    });
  });

  /* A link that leaves the page: Home's server opens it in the person's own browser, never inside the
     pane, where Claude can read what a page shows, and the link says what happened. */
  $$('a[data-open]').forEach(a => a.addEventListener('click', e => {
    e.preventDefault();
    if (!LIVE) { tip(a, "That link opens from Hydra-OS's own pages."); return; }
    send('POST', '/api/open', { link: a.getAttribute('href') }).then(r => tip(a, r && typeof r.said === 'string' && r.said ? r.said : "That link didn't open. Try again in a moment."));
  }));

  /* The layout-changed bar: the page drawn in the layout Claude proposed,
     its changed blocks outlined; Keep makes it the person's own, Undo sets it aside, and either way the page builds again
     and opens in place. */
  const lbar = $('.lbar[data-yours]');
  if (lbar) {
    (lbar.dataset.blocks || '').split(' ').filter(Boolean).forEach(id => { const b = $(`[data-block="${CSS.escape(id)}"]`); if (b) b.classList.add('changed'); });
    const said = $('.said', lbar), app = lbar.dataset.yours;
    const choose = (verb, btn) => {
      if (btn.disabled) return;
      btn.disabled = true;
      during(send('POST', `/api/yours/${encodeURIComponent(app)}/${verb}`, {})).then(a => {
        btn.disabled = false;
        said.textContent = a && a.ok ? (typeof a.said === 'string' ? a.said : '') : notSaved(a || {}); mend(said, a, app);
      });
    };
    $('[data-yours-keep]', lbar).addEventListener('click', e => choose('keep', e.currentTarget));
    $('[data-yours-drop]', lbar).addEventListener('click', e => choose('drop', e.currentTarget));
  }

  /* A page's first-visit hints: each shows until the person has left the page once, remembered
     in this browser. A reload in place isn't leaving. */
  let reloading = false;
  $$('[data-hint]').forEach(h => {
    const k = 'hydra-hint:' + h.dataset.hint;
    let seen = true; try { seen = localStorage.getItem(k) === 'seen'; } catch (e) {}
    if (seen) return;
    h.hidden = false;
    addEventListener('pagehide', () => { if (!reloading) try { localStorage.setItem(k, 'seen'); } catch (e) {} });
  });

  /* An open page asks once a second while it's in front. A newer build reloads it in place, keeping where it was
     scrolled and what had the focus; it waits while something is being typed or saved. Words that Undo handed back
     to a field aren't being typed: they ride through the reload, in this browser alone, and are back in the field after it. */
  const builtAt = Date.parse(meta('built-at')) || 0;
  let misses = 0, wait = 0, heard = [];
  const typing = () => { const a = document.activeElement; return !!a && a.matches('input') && !!a.value && !a.dataset.back; };
  const poll = () => {
    if (!LIVE || !APP || document.visibilityState !== 'visible') return;
    if (wait > 0) { wait--; return; }
    /* The poll names its page, so Home's server knows the page in front: `home` on Home. */
    send('GET', '/api/panel?page=' + encodeURIComponent(APP)).then(p => {
      if (!p) { misses++; wait = misses > 2 ? 9 : 0; return; }
      misses = 0;
      if (typeof p.appearance === 'string') setMode(p.appearance);
      point(p.pointer);
      heard.forEach(fn => fn(p));
      const b = p.built && Date.parse(p.built[APP]);
      if (b && b > builtAt && !busy && !holding && !typing() && keep.get('hydra-reloaded') !== p.built[APP]) {
        keep.set('hydra-reloaded', p.built[APP]);
        const a = document.activeElement, st = a && a.dataset.back ? statusOf(a) : null;
        keep.set('hydra-keep', { path: location.pathname, y: scrollY, id: a && a.id || '', top: !!a && a === $('h1'), back: a && a.dataset.back ? a.value : null,
                                 put: st ? st.textContent.trim() : '', at: Date.now() });
        reloading = true; swap();
      }
    });
  };
  /* The newer build, in place: its body takes this one's place and its scripts run again, so nothing flashes, the
     page keeps where it was scrolled and what had the focus (hydra-keep, as a reload kept them), and words being typed
     are never lost, as it waits while something is typed. A newer kit, a head that changed, or a build that can't be
     read reloads the page instead. */
  const heads = d => [...d.querySelectorAll('head link[rel=stylesheet], head script[src]')].map(e => e.outerHTML).join('\n');
  const swap = () => fetch(location.href, { credentials: 'same-origin', cache: 'no-store' })
    .then(r => (r.ok ? r.text() : Promise.reject(new Error('not read'))))
    .then(html => {
      const doc = new DOMParser().parseFromString(html, 'text/html');
      if (!doc.body || !doc.body.dataset.app || heads(doc) !== heads(document)) { location.reload(); return; }
      dispatchEvent(new Event('pagehide'));  /* what this copy keeps as it goes, as a reload would have */
      REC.drop();
      for (const m of doc.head.querySelectorAll('meta[name]')) { const here = $(`meta[name="${CSS.escape(m.name)}"]`); if (here) here.content = m.content; else document.head.append(m.cloneNode()); }
      document.title = doc.title;
      for (const a of [...body.attributes]) if (!doc.body.hasAttribute(a.name)) body.removeAttribute(a.name);
      for (const a of [...doc.body.attributes]) body.setAttribute(a.name, a.value);
      const theme = root.dataset.theme, mine = [...root.classList].filter(c => /^fr-/.test(c));  /* the first run's, till its script repaints */
      root.className = doc.documentElement.className;
      mine.forEach(c => root.classList.add(c));
      if (theme) root.dataset.theme = theme;  /* the glass stays as it is; the new kit eases it if it changed */
      const scripts = [...doc.body.querySelectorAll('script')];
      scripts.forEach(x => x.remove());
      body.replaceChildren(...[...doc.body.childNodes].map(n => document.importNode(n, true)));
      for (const x of scripts) {  /* in order, as the page's own end-of-body scripts run */
        const n = document.createElement('script');
        for (const a of x.attributes) n.setAttribute(a.name, a.value);
        if (x.src) n.async = false; else n.textContent = x.textContent;
        body.append(n);
      }
    })
    .catch(() => location.reload());
  if (LIVE && APP) { setInterval(poll, 1000); document.addEventListener('visibilitychange', poll); }
  { const k = keep.get('hydra-keep'); keep.set('hydra-keep', null);
    if (k && k.path === location.pathname && Date.now() - k.at < 15000) {
      scrollTo(0, k.y); const el = k.id ? document.getElementById(k.id) : k.top ? $('h1') : null;  /* the page's heading, where it had the focus */
      if (el && k.top && !el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
      if (el && typeof k.said === 'string' && k.said) {  /* a switch's answer, beside its button again */
        const s = document.createElement('span'); s.className = 'dsaid'; s.setAttribute('role', 'status'); s.textContent = k.said; el.after(s);
      }
      if (el && !el.closest('[hidden]')) {
        if (typeof k.back === 'string' && el.matches('input')) {
          el.value = k.back; el.dataset.back = '1'; el.dispatchEvent(new Event('input', { bubbles: true }));
          const st = typeof k.put === 'string' && k.put ? statusOf(el) : null; if (st) flash(st, k.put, 2000);  /* and the line that said so: "Put back." */
        }
        el.focus({ preventScroll: true });
      }
    } }

  paintSky();
  /* What a page's own script may use: Home's is plugins/hydra/home/home.js. */
  /* Home inside another page's frame shows no tip and keeps none. */
  const inWindow = () => { try { return LIVE && window.top === window; } catch (e) { return false; } };

  /* A page's first-open tip, at the top of its main: shown until Got it closes it, or the page goes after it has been
     up five seconds, then kept as the page's first-visit walkthrough, seen (POST /api/walkthrough), and in this
     browser, so a page not built again since doesn't show it. While it's up no other tip shows, and the page's other
     tips wait their half hour after it. Inside another page's frame it shows nothing and keeps nothing. */
  const otip = $('.m-otip[data-otip]');
  let otipUp = false;
  if (otip) (() => {
    const page = otip.dataset.otip, key = `hydra-otip:${page}`;
    let had = false; try { had = localStorage.getItem(key) === '1'; } catch (e) {}
    if (had || !inWindow()) { otip.hidden = true; return; }
    otipUp = true;
    const up = Date.now(); let told = false;
    try { localStorage.setItem('hydra-tip-at', String(up)); } catch (e) {}
    const tell = () => {
      if (told) return; told = true;
      try { localStorage.setItem(key, '1'); } catch (e) {}
      try { fetch('/api/walkthrough', { method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true, headers: { 'Content-Type': 'application/json' },
                                        body: JSON.stringify(page === 'home' ? {} : { page }) }).catch(() => {}); } catch (e) {}
    };
    const done = $('[data-otip-close]', otip);
    if (done) done.addEventListener('click', () => {
      tell(); otip.hidden = true;
      const h = $('h1'); if (h) { if (!h.hasAttribute('tabindex')) h.tabIndex = -1; h.focus({ preventScroll: true }); }  /* focus stays near where the tip was */
    });
    addEventListener('pagehide', () => { if (Date.now() - up >= 5000) tell(); });  /* read, if it was up long enough; else it shows next time */
  })();

  /* The spotlight: a tour's steps, one part of the page lit and the rest dimmed, with its card beside it: n of N, the
     step's title and words, Back and Next, and the last step's Done. × or Escape closes it early. It moves only on a
     press, never by itself, and the open page doesn't reload under it. spotlight(steps, {onEnd}) plays steps, each
     {parts: [elements], title, line}; a step whose parts aren't drawn is left out, and none left ends it at once as
     closed. onEnd(how) comes once: "done" at Done, "skipped" for × or Escape. Home's first run plays its own steps
     through it, and each page its column.json's tour. */
  const drawn = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  let spotUp = false;
  const spotlight = (raw, { onEnd = () => {}, done = 'Done' } = {}) => {
    const steps = raw.map(x => ({ ...x, parts: (x.parts || []).filter(drawn) })).filter(x => x.parts.length);
    if (!steps.length || spotUp) { onEnd('skipped'); return; }
    spotUp = true; holding++;
    const spot = document.createElement('div'), pop = document.createElement('div');
    const n = document.createElement('p'), h = document.createElement('h2'), p = document.createElement('p'), x = document.createElement('button');
    const acts = document.createElement('p'), back = document.createElement('button'), next = document.createElement('button');
    spot.className = 'hspot'; spot.setAttribute('aria-hidden', 'true');
    pop.className = 'htb'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-labelledby', 'htb-h'); pop.setAttribute('aria-describedby', 'htb-p');
    n.className = 'htb-n'; h.id = 'htb-h'; p.id = 'htb-p'; acts.className = 'htb-acts';
    x.type = back.type = next.type = 'button'; x.className = 'htb-x'; x.setAttribute('aria-label', 'Close the tour'); x.textContent = '×';
    back.className = 'htb-back'; back.textContent = 'Back'; next.className = 'htb-next';
    acts.append(back, next); pop.append(n, x, h, p, acts); document.body.append(spot, pop);
    let at = 0, over = false;
    const place = () => {
      if (over) return;
      const parts = steps[at].parts, fixed = !!parts[0].closest('.rail'), rs = parts.map(e => e.getBoundingClientRect());
      const r = { left: Math.min(...rs.map(e => e.left)), top: Math.min(...rs.map(e => e.top)), right: Math.max(...rs.map(e => e.right)), bottom: Math.max(...rs.map(e => e.bottom)) };
      const pad = fixed ? 4 : 8, sx = fixed ? 0 : scrollX, sy = fixed ? 0 : scrollY;
      spot.classList.toggle('fixed', fixed); pop.classList.toggle('fixed', fixed);
      Object.assign(spot.style, { left: `${r.left - pad + sx}px`, top: `${r.top - pad + sy}px`, width: `${r.right - r.left + 2 * pad}px`, height: `${r.bottom - r.top + 2 * pad}px`,
                                  borderRadius: parts.length > 1 || fixed ? '.875rem' : getComputedStyle(parts[0]).borderRadius });
      const w = pop.offsetWidth, ph = pop.offsetHeight;
      if (fixed) {  /* a part of the rail: beside it, to its right, as fixed as the rail is */
        pop.style.left = `${Math.min(r.right + 16, innerWidth - w - 16)}px`;
        pop.style.top = `${Math.max(16, Math.min(r.top + (r.bottom - r.top) / 2 - ph / 2, innerHeight - ph - 16))}px`;
        return;
      }
      const below = r.bottom + pad + 12 + ph <= innerHeight || r.top - pad - 12 - ph < 0;
      pop.style.left = `${Math.max(16, Math.min(r.left, innerWidth - w - 16)) + sx}px`;
      pop.style.top = `${(below ? Math.min(r.bottom + pad + 12, innerHeight - ph - 16) : r.top - pad - 12 - ph) + sy}px`;
    };
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(() => place()) : null;
    const keys = e => { if (e.key === 'Escape') { e.preventDefault(); end('skipped'); } };
    const was = document.activeElement;
    const end = how => {
      if (over) return; over = true; spotUp = false; holding = Math.max(0, holding - 1);
      spot.remove(); pop.remove(); removeEventListener('resize', place); removeEventListener('scroll', place); if (ro) ro.disconnect(); document.removeEventListener('keydown', keys);
      if (was && was.isConnected && was.focus) was.focus({ preventScroll: true });
      onEnd(how);
    };
    const show = i => {
      at = i; const s = steps[i];
      n.textContent = `${i + 1} of ${steps.length}`;
      h.textContent = s.title; p.textContent = s.line; back.disabled = i === 0; next.textContent = i === steps.length - 1 ? done : 'Next';
      if (!s.parts[0].closest('.rail')) s.parts[0].scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      requestAnimationFrame(() => { place(); spot.classList.add('on'); pop.classList.add('on'); });
      next.focus({ preventScroll: true });
    };
    back.addEventListener('click', () => { if (at > 0) show(at - 1); });
    next.addEventListener('click', () => (at < steps.length - 1 ? show(at + 1) : end('done')));
    x.addEventListener('click', () => end('skipped'));
    addEventListener('resize', place); addEventListener('scroll', place, { passive: true }); if (ro) ro.observe($('main') || document.body);
    document.addEventListener('keydown', keys);
    show(0);
  };
  /* a step's part on a page: its block, or, by "at", the block's first item's buttons, its add field or its drop place */
  const partOf = (block, at) => {
    const b = $(`main [data-block="${CSS.escape(block)}"]`);
    if (!b) return null;
    const sub = { acts: '.acts', field: '.ent, form, input', drop: '[data-drop]' }[at];
    return (sub && $(sub, b)) || b;
  };

  /* A page's own tour (the kit's m-tour, from its column.json): played once, the first time the page opens after the
     person's first session has had Home's tour (data-due), and kept as seen (POST /api/walkthrough) when it's done or
     closed, never as it opens. ?tour=1, Help's Show me around this page, plays it again and keeps nothing. Inside
     another page's frame it doesn't play. While it's due, the page's tips wait. */
  const tourList = $('ol.m-tour[data-tour]');
  const replayTour = /(?:^|[?&])tour=1(?:&|$)/.test(location.search);
  let tourDue = !!tourList && inWindow() && (replayTour || 'due' in tourList.dataset);
  if (tourDue) {
    const page = tourList.dataset.tour;
    const steps = $$('li', tourList).map(li => ({ parts: [partOf(li.dataset.block, li.dataset.at)].filter(Boolean), title: li.dataset.title || '', line: li.textContent.trim() }));
    const go = () => spotlight(steps, { onEnd: () => {
      tourDue = false;
      if (replayTour) { try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) {} return; }
      try { fetch('/api/walkthrough', { method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true, headers: { 'Content-Type': 'application/json' },
                                        body: JSON.stringify({ page }) }).catch(() => {}); } catch (e) {}
    } });
    if (document.readyState === 'complete') requestAnimationFrame(go); else addEventListener('load', () => requestAnimationFrame(go), { once: true });
  }

  /* A page's tip: one line in the page, straight after the part it's about, drawn there from the first paint by the kit,
     so nothing moves when it shows and nothing is covered. One at a time (none while the first-open tip is up), none
     within half an hour of the last on any page, and each once: it's kept as seen in this browser once it has been in
     view, and told to Home's server (POST /api/tips/seen) on Got it or as the page goes, since a seen tip builds the
     page again without it. One that waits for data waits while its block is empty. A page's own script may hold it for
     this visit (HydraKit.holdTips()), while the page says something first: it isn't kept as seen then, and shows next
     time. Inside another page's frame it doesn't show. */
  const tipLine = $('.m-tipl[data-tip]');
  let tipHeld = false;
  if (tipLine) (() => {
    const app = tipLine.dataset.app, id = tipLine.dataset.tip, mine = `hydra-tips:${app}`, GAP = 30 * 60 * 1000;
    const read = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
    const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
    const had = read(mine, []), seen = Array.isArray(had) ? had : [];
    const block = tipLine.dataset.for ? $(`[data-block="${CSS.escape(tipLine.dataset.for)}"]`) : null;
    const empty = tipLine.dataset.when === 'data' && block && (block.matches('.new, .quiet') || !!$('.es, .new, .exm', block));
    if (!inWindow() || otipUp || tourDue || seen.includes(id) || Date.now() - Number(read('hydra-tip-at', 0)) < GAP || empty) { tipLine.hidden = true; return; }
    let told = false;
    const tell = () => {  /* once: on Got it, or as the page goes, so it's heard even then */
      if (told || tipHeld) return; told = true;
      try { fetch('/api/tips/seen', { method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true, headers: { 'Content-Type': 'application/json' },
                                      body: JSON.stringify({ app, tip: id }) }).catch(() => {}); } catch (e) {}
    };
    const io = new IntersectionObserver(es => {
      if (!es.some(e => e.isIntersecting) || tipHeld) return;
      io.disconnect(); write('hydra-tip-at', Date.now()); write(mine, [...seen, id]); addEventListener('pagehide', tell);
    }, { threshold: 0.6 });
    /* watched only once the page's own scripts have run, so a hold that one of them sets, as Home's does while an
       arrival is said, comes before the tip can be kept as seen */
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => io.observe(tipLine), { once: true }); else io.observe(tipLine);
    const done = $('[data-tip-close]', tipLine);
    if (done) done.addEventListener('click', () => {
      tell(); tipLine.hidden = true;
      const next = (block && $('a[href], button, input', block)) || $('h1');  /* focus stays near where the tip was */
      if (next) { if (!next.matches('a[href], button, input') && !next.hasAttribute('tabindex')) next.tabIndex = -1; next.focus({ preventScroll: true }); }
    });
  })();

  /* A line to say to Claude: pressing its chip copies its words, to paste in the chat beside the page, since a page
     can't type in the chat. The status under the lines says what happened, in the kit's own words. */
  document.addEventListener('click', e => {
    const chip = e.target.closest ? e.target.closest('[data-copy]') : null;
    if (!chip) return;
    const text = chip.dataset.copy, box = chip.closest('.says') ? chip.closest('.says').parentElement : chip.closest('.nstep, .m-strip') || body, said = $('.cpd', box);
    const tell = ok => { if (said) said.textContent = (ok ? said.dataset.ok : said.dataset.no) || ''; };
    const byHand = () => {
      const t = document.createElement('textarea'); t.value = text; t.setAttribute('readonly', ''); t.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
      body.appendChild(t); t.select(); let ok = false; try { ok = document.execCommand('copy'); } catch (er) {} t.remove(); tell(ok);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(() => tell(true), byHand); else byHand();
  });

  /* A button Hydra-OS carries out itself, on the page, with no turn in the chat: data-do names Home's server's route and
     data-fields what it sends. data-question asks first, in its place, with data-yes and Keep it. The answer is said
     beside it; "repair": true puts Repair beside that, and "claude": true offers Ask Claude about it, for what only
     Claude can finish. */
  const beside = (el, text) => {
    let s = el.nextElementSibling;
    if (!s || !s.classList.contains('dsaid')) { s = document.createElement('span'); s.className = 'dsaid'; s.setAttribute('role', 'status'); el.after(s); }
    s.textContent = text; return s;
  };
  const askAfter = (said, a, route, app) => {
    const next = said.nextElementSibling, ask = next && next.classList.contains('ask0') ? next : null;
    if (!(a && a.claude === true)) { if (ask) ask.remove(); return; }
    if (ask) return;
    const c = document.createElement('button'), kind = route === 'review' ? 'review' : 'repair';  /* the review's task is Claude's to make */
    c.type = 'button'; c.className = 'cta ask0'; c.dataset.connect = ''; c.dataset.kind = kind;
    c.dataset.app = kind === 'repair' && !['home', 'help', 'privacy', 'shop'].includes(app) ? String(app || '') : ''; c.textContent = 'Ask Claude about it'; said.after(c);
  };
  /* What a press that's done leaves: data-then="hide" takes a one-way button away, and data-then="reload" opens the
     page again, focus back on the button by its id and its answer beside it, for a row that says its new state only
     from a new build, unless Claude has the rest to do; data-then="home" opens Home, once the page itself is gone. */
  const reopen = (b, text, ms) => {
    keep.set('hydra-keep', { path: location.pathname, y: scrollY, id: b.id || '', top: false, back: null, said: text, at: Date.now() });
    holding++; setTimeout(() => { reloading = true; swap(); }, ms);  /* in place, as a newer build is */
  };
  const finish = (b, said, a) => {
    if (b.dataset.then === 'home') { setTimeout(() => { try { window.top.location.assign('/'); } catch (e) { location.assign('/'); } }, 1200); return; }  /* the page is gone: Home */
    if (b.dataset.then === 'hide') { b.hidden = true; if (!said.hasAttribute('tabindex')) said.tabIndex = -1; said.focus(); }
    if (b.dataset.then === 'reload' && !(a && a.claude === true)) reopen(b, said.textContent, 700);
  };
  /* Update, the helpers, Repair and a page's own Remove each run on their own: the answer says it has started, and its end comes in the
     panel under the route's name, which keeps it a while after. The run is this press's by its "at"; with none, once
     it has been seen working, or once it's no longer the state from before the press. An update that's done opens
     the new build, and a switch that's done opens its page again at once, its row saying the new state; one that
     failed says why, and the button is back. */
  const RUNS = ['update', 'helpers', 'repair', 'remove'];  /* Remove with an app: a page's; Hydra-OS's own answers at once */
  let panelNow = null; heard.push(p => { panelNow = p; });
  const watch = (b, said, route, app, a, before) => {
    const at = typeof a.at === 'string' ? a.at : '';
    let seen = false, polls = 0, over = false;
    if (route === 'update') b.hidden = true;
    b.disabled = true; holding++;
    heard.push(p => {
      const u = p && p[route]; if (over) return; polls++;
      if (!u || typeof u !== 'object' || (at && u.at !== at)) return;
      if (u.state === 'working') { seen = true; return; }
      if (u.state !== 'done' && u.state !== 'failed') return;
      if (!at && !seen && JSON.stringify(u) === before && polls < 10) return;
      over = true; holding = Math.max(0, holding - 1); b.disabled = false;
      if (route === 'update' && u.state === 'done') { location.reload(); return; }
      if (u.state === 'done' && b.dataset.then === 'reload' && u.claude !== true) { reopen(b, '', 0); return; }
      said.textContent = typeof u.said === 'string' && u.said ? u.said : u.state === 'done' ? 'Done.' : "That didn't go through. Try again in a moment.";
      mend(said, u, app); askAfter(said, u, route, app);
      if (route === 'update') b.hidden = false;
      if (u.state === 'done') finish(b, said, u);
    });
  };
  const doIt = (b, fields, route) => {
    const app = typeof fields.app === 'string' ? fields.app : APP, before = JSON.stringify((panelNow && panelNow[route]) || null);
    b.disabled = true;
    return send('POST', '/api/' + route, fields).then(a => {
      b.disabled = false;
      const said = beside(b, a && typeof a.said === 'string' && a.said ? a.said : a && a.ok ? 'Done.' : "That didn't go through. Try again in a moment.");
      mend(said, a, app); askAfter(said, a, route, app);
      if (a && a.ok) { if (RUNS.includes(route) && !(route === 'remove' && !fields.app)) watch(b, said, route, app, a, before); else finish(b, said, a); }
      return a;
    });
  };
  document.addEventListener('click', e => {
    const b = e.target.closest('button[data-do]'); if (!b || b.disabled) return;
    let fields = {}; try { fields = JSON.parse(b.dataset.fields || '{}'); } catch (x) {}
    if (!b.dataset.question) { doIt(b, fields, b.dataset.do); return; }
    /* asked first, in its place: the question, then the button's own word and Keep it */
    const box = document.createElement('span'), q = document.createElement('span'), yes = document.createElement('button'), no = document.createElement('button');
    box.className = 'dconf'; q.className = 'dsaid'; q.setAttribute('role', 'status'); q.textContent = b.dataset.question;
    yes.type = 'button'; yes.className = 'cta'; yes.textContent = b.dataset.yes || b.textContent; if (b.dataset.then) yes.dataset.then = b.dataset.then;
    no.type = 'button'; no.className = 'alt'; no.textContent = 'Keep it';
    box.append(q, yes, no); b.hidden = true; b.after(box); holding++; yes.focus();
    no.addEventListener('click', () => { holding = Math.max(0, holding - 1); box.remove(); b.hidden = false; b.focus(); });
    yes.addEventListener('click', () => {
      yes.disabled = no.disabled = true;
      doIt(yes, fields, b.dataset.do).then(a => { if (a && a.ok) { q.remove(); no.remove(); yes.remove(); } else { yes.disabled = no.disabled = false; } });
    });
  });

  window.HydraKit = { $, $$, ss, clamp, spotlight, partOf, nowMin, today, paintSky, onPaint: fn => { painted.push(fn); paintSky(); }, onPanel: fn => heard.push(fn), send, act, tip, notSaved, mend, keep, live: LIVE,
    holdTips: () => { tipHeld = true; const t = $('.m-tipl[data-tip]'); if (t) t.hidden = true; },
    /* A page's own hold on the live reload, as an Undo or a Confirm showing holds it: hold() holds it, and the function
       it gives back lets go, once. */
    hold: () => { holding++; let on = true; return () => { if (on) { on = false; holding = Math.max(0, holding - 1); } }; } };
})();
