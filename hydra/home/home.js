/* Home's own script, after the kit's (/kit/app.js). The kit paints the sky and runs the saves; this is what only Home
   does: the greeting for the hour, the apps' grid, what lights with what, and the one day read across every chart. It talks to nothing but the kit. */
(() => {
  'use strict';
  const kit = window.HydraKit; if (!kit) return;
  const { $, $$ } = kit;
  /* The suggestion tile while the morning review hasn't run this morning: once Home's server says it's late (110 minutes
     past the review's time with no run today, 09:30 for 7:40, from its first morning on), the tile says so in its own hidden line, which says how to run it
     now, in place of an older suggestion or its empty line, and its stamp says it's waiting for the Claude app, never
     when the next comes. Once the review has run, Home builds again. */
  { const tile = $('main [data-block=today]'), late = tile && $('.sgt-late', tile), stamp = tile && $('.m-stamp[data-late]', tile);
    const words = stamp && ([...stamp.childNodes].find(n => n.nodeType === 3) || stamp.appendChild(document.createTextNode('')));
    const was = words ? words.textContent : '', bare = !!(stamp && stamp.hidden);
    if (tile && late) kit.onPanel(p => {
      const on = !!(p && p.review && p.review.state === 'late');
      late.hidden = !on;
      for (const e of $$('.sgx:not(.sgt-late), .sgm, .sgb', tile)) e.hidden = on;  /* the older suggestion, its because and its links */
      if (stamp) { words.textContent = on ? stamp.dataset.late : was; stamp.hidden = on ? false : bare; }
    });
  }

  /* The first goal, the day it comes in: its ring fades by itself, and under reduced motion, which holds every
     animation still, it's there, then gone after about a second, with no fade. Its line under the band is said this
     visit: Home's server keeps it as seen as the page goes, as a tip is, so it doesn't come back. */
  { const ring = $('.gband a.g.landed'), landed = $('.m-landed[data-tip]');
    if (ring && matchMedia('(prefers-reduced-motion: reduce)').matches) setTimeout(() => ring.classList.remove('landed'), 1200);
    if (landed && kit.live) addEventListener('pagehide', () => {
      try { fetch('/api/tips/seen', { method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true,
                                      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ app: 'home', tip: landed.dataset.tip }) }).catch(() => {}); } catch (e) {}
    }, { once: true });
  }

  /* Arriving from the checkout: Home opened at /#add=<key>, from the thank-you page's Add to Hydra-OS. The key comes out
     of the address at once, so a reload never adds twice, and stays in this page alone, never kept. Any page on the web
     can open this address, so nothing is added until the person presses Add: Home's top line names the page with Add
     beside it, and only that press sends the key to Home's server, as a pasted key goes; while it's being added, Home
     asks again each second. Its line shows at the top of the
     page, and while it says the page is added, Undo beside it takes the add back (POST /api/shop/undo), saying that
     answer and then the next. While the line says to set the page up in the chat, the page's own Set up on Home (its
     next-step chip, its tile's Set up) steps aside, so one place says it. Any other fragment, and a key the core's key
     shape refuses, are left alone. While the line carries the step, Home's next-step chip steps aside, so one step
     is on screen; once it carries none (Undo's), the chip is back. The line is kept for this visit, so it stays when
     Home opens again in place with the new page in its rail. When the add or its Undo ends before Home shows the page
     in its place (its rail link,
     its tile) or gone from it, Home opens again once first, so the line shows with the page where it says. While the
     line is there, Home's tips wait for a later visit, so the line is said first. On a busy Mac an ask that gets no
     answer is asked again, never read as the end; and if Home's server started again since and its line is gone, the
     page's own bought record says how it went: "<Page> is added." with Undo, in a plain line beside Home's own step.
     Home's server may answer the key before it marks the page at work, so until Home has seen the add at work, or the
     page where it ends, it asks again (thirty seconds at most); the line is kept from before the key goes, so Home
     opening again in that first second still asks; and an add never seen at work or done says it wasn't added. */
  { const KEY = /^#add=(([a-z][a-z0-9]{0,23})-[A-Za-z0-9-]{8,128})$/, KEPT = 'hydra-add-line', FOR = 10 * 60 * 1000;
    const NOT_ADDED = 'Not added. Paste the key in the Shop instead.';  /* a key never goes in the chat */
    const ID = /^[a-z][a-z0-9]{0,23}$/;
    let line = null, said = null, undo = null, add = null, page = '', again = false;  /* again: Home has opened again once for this line */
    const aside = (at, on) => {  /* set aside while the line says it, and back after */
      if (on && !at.hidden) { at.hidden = true; at.dataset.held = ''; }
      else if (!on && 'held' in at.dataset) { at.hidden = false; delete at.dataset.held; }
    };
    const hold = chips => {  /* Home's own chip, set aside while the line carries the step, and back after */
      for (const c of $$('main > .nstep')) if (c !== line) aside(c, chips);
    };
    const draw = (text, canUndo, busy, rest) => {  /* busy: an add or its Undo still under way ('add' or 'undo'), asked about again after a reload; rest: the line carries no step (Undo's) */
      if (!line) {
        const main = $('main'); if (!main) return;
        line = document.createElement('p'); line.dataset.block = 'adding';
        const mark = document.createElement('span'), art = $('#nsi-chat'); mark.className = 'nsi'; mark.setAttribute('aria-hidden', 'true');
        if (art) mark.append(art.content.cloneNode(true));
        said = document.createElement('span'); said.className = 'nst'; said.setAttribute('role', 'status');
        undo = document.createElement('button'); undo.type = 'button'; undo.className = 'cta'; undo.textContent = 'Undo';
        undo.addEventListener('click', back);
        add = document.createElement('button'); add.type = 'button'; add.className = 'cta'; add.hidden = true; add.dataset.add = '';
        line.append(mark, said, undo, add); main.insertBefore(line, main.firstChild);
      }
      said.textContent = text; undo.hidden = !canUndo; add.hidden = true;
      line.className = rest ? 't upd' : 't nstep'; $('.nsi', line).hidden = !!rest;  /* a lime chip while it carries Home's one step; Undo's, carrying none, a plain line */
      hold(!rest);
      kit.keep.set(KEPT, { text, undo: canUndo, page, busy: busy || '', again, rest: !!rest, at: Date.now() });
    };
    const wait = (then, more, tries = 0) => kit.send('GET', '/api/shop').then(d => {
      const ask = !d || (!!more && more(d, tries)) || !!d.working;  /* no answer yet, not begun yet, or at work: each second, ten minutes at most */
      if (ask && tries < 600) { setTimeout(() => wait(then, more, tries + 1), 1000); return; }
      then(d && typeof d === 'object' ? d : {});
    });
    const placed = () => !!$(`.rail a[href="/${page}/"]`) || !!$(`.card[data-app="${page}"], .m-tile[data-app="${page}"]`);  /* the page in its place on Home */
    const finish = kind => { let saw = false; wait(d => {  /* how it went: an add's line has Undo while it says the page is added */
      const p = (Array.isArray(d.pages) ? d.pages : []).find(x => x && x.id === page), text = typeof d.said === 'string' && d.said ? d.said : '';
      const lost = !!p && !text && !d.working;  /* its line gone since (Home's server started again): its bought record says how it went */
      const added = kind === 'add' && !!p && (text.startsWith(`${p.title} is added.`) || (lost && !!p.have));
      const removed = kind === 'undo' && !!p && (text.startsWith(`${p.title} is removed.`) || (lost && !p.have));
      if (!again && page && ((added && !placed()) || (removed && placed()))) {  /* Home opens again once, so the line shows with the page where it says */
        kit.keep.set(KEPT, { text: said ? said.textContent : '', undo: false, page, busy: kind, again: true, at: Date.now() });
        location.reload();
        return;
      }
      if (kind === 'undo') draw(text || (removed ? `${p.title} is removed.` : 'Taken back.'), false, '', true);
      else if (lost && added) draw(`${p.title} is added.`, true, '', true);  /* a plain line: Home's own step says what to type */
      else draw(added || (!!p && text.includes(p.title)) ? text : NOT_ADDED, added);
    }, (d, tries) => {  /* not begun yet: until it's seen at work, or the page where it ends, thirty seconds at most */
      if (page && d.working === page) saw = true;
      const p = (Array.isArray(d.pages) ? d.pages : []).find(x => x && x.id === page);
      return !saw && tries < 30 && !!p && (kind === 'add' ? !p.have : !!p.have);
    }); };
    function back() {
      undo.disabled = true;
      kit.send('POST', '/api/shop/undo', { id: page }).then(a => {
        undo.disabled = false;
        if (!a || !a.ok) { draw(a && typeof a.said === 'string' && a.said ? a.said : 'Not taken back. Try again in a moment.', false); return; }
        again = false; draw(a.said, false, 'undo'); finish('undo');  /* the Undo gets its own once */
      });
    }
    /* The person's press: the key goes to Home's server, and the line says how it went. */
    const go = key => {
      draw('Adding…', false, 'add');  /* kept before the key goes: Home opening again before its answer still asks how it went */
      kit.send('POST', '/api/shop/key', { key }).then(a => {
        if (a && !a.ok) { draw(typeof a.said === 'string' && a.said ? a.said : NOT_ADDED, false); return; }
        draw(a && typeof a.said === 'string' && a.said ? a.said : 'Adding…', false, 'add'); finish('add');  /* no answer: Home's server says how it went */
      });
    };
    const m = KEY.exec(location.hash);
    if (m) {
      if (kit.holdTips) kit.holdTips();
      history.replaceState(null, '', location.pathname + location.search);
      page = m[2];
      const key = m[1];
      kit.keep.set(KEPT, null);  /* an older line of this tab's gives way to this one */
      kit.send('GET', '/api/shop').then(d => {  /* the page by its name, from the Shop's list, with Add; nothing is sent before the press */
        const p = (d && Array.isArray(d.pages) ? d.pages : []).find(x => x && x.id === page), title = p && typeof p.title === 'string' ? p.title : '';
        if (!p || !title) { draw("That page isn't in the Shop right now.", false, '', true); kit.keep.set(KEPT, null); return; }  /* nothing to offer that could be added */
        if (p.have) { draw(`${title} is already in Hydra-OS.`, false, '', true); kit.keep.set(KEPT, null); return; }
        draw(`${title} is ready to add.`, false, '', false);
        kit.keep.set(KEPT, null);  /* never kept: the key isn't, so a reload has nothing to add */
        add.textContent = `Add ${title}`; add.hidden = false;
        add.addEventListener('click', () => { add.hidden = true; go(key); }, { once: true });
      });
    } else {
      const k = kit.keep.get(KEPT);
      if (k && typeof k.text === 'string' && k.text && Date.now() - Number(k.at) < FOR) {
        if (kit.holdTips) kit.holdTips();
        page = typeof k.page === 'string' && ID.test(k.page) ? k.page : '';
        again = k.again === true && (k.busy === 'add' || k.busy === 'undo');
        draw(k.text, !!k.undo && !!page, k.busy === 'add' || k.busy === 'undo' ? k.busy : '', k.rest === true);
        if (k.busy === 'add' || k.busy === 'undo') finish(k.busy);  /* Home opened again before it was said: ask again */
      }
    }
  }

  /* Not you?: the name Home greets with, from the Mac account, changed on the page. Save sends it to Home's server, and
     the greeting takes it at once, arriving with opacity and a scale from .98, 300 ms, or a fade with reduced motion; an
     empty one means no name. The name is theirs then, so Not you? goes. */
  { const nm = $('[data-rename]'), box = $('.nmf'), h = $('[data-greet]');
    if (nm && box && h) {
      const inp = $('input', box), save = $('.save', box), said = $('.said', box);
      nm.addEventListener('click', () => { box.hidden = false; nm.hidden = true; if (save) save.hidden = false; inp.value = h.dataset.name || ''; inp.focus(); inp.select(); });
      const go = () => {
        const name = inp.value.trim().replace(/\s+/g, ' ');
        if (save) save.disabled = true;
        kit.send('POST', '/api/name', { name }).then(a => {
          if (save) save.disabled = false;
          if (!a || !a.ok) { said.textContent = a && typeof a.said === 'string' && a.said ? a.said : 'Not saved. Try again in a moment.'; return; }
          h.dataset.name = name; box.hidden = true; nm.hidden = true; said.textContent = '';
          h.tabIndex = -1; h.focus();
          kit.paintSky(); h.classList.remove('arrive'); void h.offsetWidth; h.classList.add('arrive');
        });
      };
      inp.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); go(); } if (e.key === 'Escape') { box.hidden = true; nm.hidden = false; nm.focus(); } });
      if (save) save.addEventListener('click', go);
    }
  }

  /* What's new, once: Home's server is told it was seen as the page goes, so the next build leaves it out. */
  if ($('[data-block=whats-new]') && kit.live) addEventListener('pagehide', () => {
    try { fetch('/api/whats-new', { method: 'POST', credentials: 'same-origin', cache: 'no-store', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {}); } catch (e) {}
  }, { once: true });
  const web = $('.web'); if (!web) return;
  const NEW = web.classList.contains('new');
  const grid = $('.grid', web), add = $('.add', web);
  const rows = $$('.g[data-g]', web), cards = $$('.card, .m-tile', web), engs = $$('.sp', web);
  const app = n => cards.find(c => c.dataset.app === n), feeds = c => (c.dataset.feeds || '').split(' ').filter(Boolean);
  const goal = g => rows.find(r => r.dataset.g === g), col = el => getComputedStyle(el).getPropertyValue('--c').trim();

  /* The greeting keeps to the day's own hours: evening from five, winding down in the hour and a half before lights
     out, and a nudge after it. With no lights out to go by, the nudge comes after midnight, so every state says the
     same at the same hour. */
  const greet = $('[data-greet]');
  if (greet) kit.onPaint(({ t }) => {
    const m = t < 300 ? t + 1440 : t, name = greet.dataset.name ? ', ' + greet.dataset.name : '', out = parseInt(greet.dataset.out, 10);
    const part = m < 720 ? 'Good morning' : m < 1020 ? 'Good afternoon' : 'Good evening';
    greet.textContent = m >= (out || 1440) ? `Still up${name}?` : out && m >= out - 90 ? `Winding down${name}.` : `${part}${name}.`;
  });

  /* Sunset on the date line, once their place is set: the kit's own sun for the page's place,
     so it always agrees with the sky. A day with no sunset there, near a pole, says none. */
  const more = $('[data-more]');
  if (more && 'sunset' in more.dataset) kit.onPaint(({ sun }) => {
    const m = Math.round(sun.set), h = Math.floor((m % 1440 + 1440) % 1440 / 60), mm = (m % 60 + 60) % 60, day = sun.set - sun.rise;
    const parts = [day > 0 && day < 1440 ? `Sunset ${h % 12 || 12}:${String(mm).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}` : '', more.dataset.lo ? `bedtime ${more.dataset.lo}` : ''].filter(Boolean);
    if (parts.length) parts[0] = parts[0][0].toUpperCase() + parts[0].slice(1);
    more.textContent = parts.length ? ' \u00b7 ' + parts.join(', ') : '';  /* one dot at most */
  });

  /* The apps' grid: up to four across on a wide window, two on a tablet, one on a phone. Among those it takes the
     count that fills every row, or failing that leaves no card alone on the last one; if one must be, the add tile
     takes the whole row. */
  const wide = matchMedia('(min-width:840px)'), mid = matchMedia('(min-width:681px)');
  const colsFor = (n, M) => { const ok = [...Array(M + 1).keys()].slice(2).reverse(); return M === 1 ? 1 : n <= M ? Math.max(2, n) : ok.find(k => n % k === 0) || ok.find(k => n % k !== 1) || M; };
  const fitGrid = () => {
    if (!grid) return;
    const n = cards.length + (add ? 1 : 0), c = colsFor(n, wide.matches ? 4 : mid.matches ? 2 : 1);
    grid.style.setProperty('--cols', c); if (add) add.classList.toggle('wide', c > 1 && n > c && n % c === 1);
  };
  /* Lighting. A goal rings the widgets that feed it, in its own colour. A widget lights its goal. A row under the
     apps rings the widgets its engine fed. Nothing dims. Nothing is drawn between any of them. Just
     installed, nothing lights: nothing is connected to anything yet. */
  let pin = null, sd = null;
  const light = el => {
    if (NEW || sd !== null) el = null;
    const on = new Set(), ring = (k, c) => { on.add(k); k.style.setProperty('--ring', c); };
    web.classList.toggle('focus', !!el);
    cards.forEach(k => k.style.removeProperty('--ring'));
    if (el) on.add(el);
    if (el && el.classList.contains('sp')) cards.filter(k => (k.dataset.fed || '').split(' ').includes(el.dataset.eng)).forEach(k => { ring(k, `var(--${el.dataset.eng})`); feeds(k).forEach(g => on.add(goal(g))); });
    else if (el && el.classList.contains('g')) cards.filter(k => feeds(k).includes(el.dataset.g)).forEach(k => ring(k, col(el)));
    else if (el) feeds(el).forEach(g => on.add(goal(g)));
    [...rows, ...cards, ...engs].forEach(x => x.classList.toggle('on', on.has(x)));
  };
  /* Hover or focus lights it; a tap holds it, and a second tap lets go. */
  if (!NEW) [...rows, ...cards, ...engs].forEach(el => {
    el.addEventListener('mouseenter', () => light(el)); el.addEventListener('mouseleave', () => light(pin));
    el.addEventListener('focus', () => light(el)); el.addEventListener('blur', () => light(pin));
    el.addEventListener('click', e => { if (e.target.closest('a,button,input,.ins')) return; pin = pin === el ? null : el; light(pin); });
    el.addEventListener('keydown', e => { if (e.target === el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); pin = pin === el ? null : el; light(pin); } });
  });
  document.addEventListener('click', e => { if (pin && !e.target.closest('.g,.card,.m-tile,.sp')) { pin = null; light(null); } });

  /* Scrub. A day pointed at in one chart is the day in all of them: one line, that day's bars lit, the rest quiet,
     and the day read out beside Your pages, in each app's own words. While it runs it takes over from the lighting;
     leaving hands it back. */
  const dayEl = $('.day', web), DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const charts = $$('.card .ins, .m-tile .ins', web).map(el => { let says = []; try { says = JSON.parse(el.dataset.says || '[]'); } catch (e) {} return { el, pl: $('.pl', el), bars: $$('.pl > *', el), says, name: el.closest('.card, .m-tile').dataset.name || '' }; }).filter(c => c.pl);
  /* The 14 days end on the charts' own last day, an old export's included, and only that day of today says so. */
  const last14 = web.dataset.to ? new Date(web.dataset.to + 'T12:00:00') : null, isToday = (web.dataset.today || web.dataset.to) === web.dataset.to;
  const dayName = i => { if (!last14) return ''; const d = new Date(last14); d.setDate(d.getDate() - (13 - i)); return `${DOW[d.getDay()]} ${MON[d.getMonth()]} ${d.getDate()}${i === 13 && isToday ? ', today' : ''}`; };
  const say = i => { const parts = charts.map(c => typeof c.says[i] === 'string' && c.says[i].trim() ? (charts.length > 1 ? c.name + ': ' : '') + c.says[i].trim().replace(/[.?!]+$/, '') : '').filter(Boolean); return parts.length ? parts.join('. ') + '.' : ''; };
  let hold = false, last = 13;
  const setDay = i => {
    if (i === sd) return;
    sd = i; const live = i !== null;
    if (live) { last = i; web.style.setProperty('--sd', i); if (dayEl) { dayEl.textContent = ''; const b = document.createElement('b'); b.textContent = dayName(i) + (say(i) ? ':' : ''); dayEl.append(b, say(i) ? ' ' + say(i) : ''); } }
    web.classList.toggle('scrub', live);
    charts.forEach(c => c.bars.forEach((b, j) => b.classList.toggle('hi', j === i)));
    light(live ? null : pin || cards.find(c => c.matches(':hover')) || null);
  };
  const dayAt = (c, e) => { const r = c.pl.getBoundingClientRect(); return Math.max(0, Math.min(13, Math.floor((e.clientX - r.left) / r.width * 14))); };
  const keyed = () => !!document.activeElement && document.activeElement.matches('.ins:focus-visible');
  charts.forEach(c => {
    /* A mouse scrubs as it moves and lets go as it leaves. A tap shows the day and holds it; a tap on the same day, or anywhere else, lets go. */
    c.el.addEventListener('pointermove', e => { if (e.pointerType === 'mouse') setDay(dayAt(c, e)); });
    c.el.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && !hold && !keyed()) setDay(null); });
    c.el.addEventListener('click', e => { e.stopPropagation(); const i = dayAt(c, e), touch = e.pointerType && e.pointerType !== 'mouse'; if (touch && hold && i === sd) { hold = false; setDay(null); } else { hold = true; setDay(i); } });
    /* A focused chart takes Left and Right, Home and End; Escape or moving on lets go. */
    c.el.addEventListener('focus', () => { if (c.el.matches(':focus-visible')) setDay(sd === null ? last : sd); });
    c.el.addEventListener('blur', () => { if (!hold) setDay(null); });
    c.el.addEventListener('keydown', e => {
      const k = e.key, to = k === 'Home' ? 0 : k === 'End' ? 13 : k === 'ArrowLeft' ? (sd === null ? last : sd) - 1 : k === 'ArrowRight' ? (sd === null ? last : sd) + 1 : null;
      if (to !== null) { e.preventDefault(); e.stopPropagation(); setDay(Math.max(0, Math.min(13, to))); } else if (k === 'Escape') { hold = false; setDay(null); }
    });
  });
  document.addEventListener('click', e => { if (!e.target.closest('.ins')) { hold = false; setDay(null); } }, true);

  /* An added widget's button takes it off Home: Home's server takes it out of the layout, the
     tile goes at once, focus moves to what followed it, and the page built next leaves it out. */
  $$('[data-remove]', web).forEach(b => b.addEventListener('click', () => {
    if (b.disabled) return;
    b.disabled = true;
    kit.send('POST', '/api/widget/remove', { id: b.dataset.remove }).then(a => {
      if (!a || !a.ok) { b.disabled = false; kit.tip(b, kit.notSaved(a || {})); return; }
      const card = b.closest('.card'), next = card.nextElementSibling;
      cards.splice(cards.indexOf(card), 1);
      for (let i = charts.length - 1; i >= 0; i--) if (card.contains(charts[i].el)) charts.splice(i, 1);
      card.remove(); fitGrid();
      if (next) next.focus();
    });
  }));

  /* ?lit=<app or goal> holds one thing lit from the start, for checks only. */
  const lit = new URLSearchParams(location.search).get('lit'); if (lit && !NEW) { pin = app(lit) || goal(lit) || null; light(pin); }
  fitGrid(); addEventListener('resize', fitGrid);

})();
