/* Hydra-OS's kit, before the first paint. A page named by its address is drawn as itself from the start, so nothing moves
   when the kit's script (or the Shop's) opens it after: on Goals' page a goal named by ?g= is the open one, and on the Shop
   a page named by ?p= is the one shown. It only adds a few style rules; the page's own script takes them away once it
   has opened the same thing (data-early), so a press after that opens whatever is pressed. ?p= is the Shop's alone, at
   its own address: on any other page no script would take its rules away. Anything else it leaves. */
(() => {
  'use strict';
  let q; try { q = new URLSearchParams(location.search); } catch (e) { return; }
  const ok = v => (/^[a-z0-9][a-z0-9-]{0,40}$/.test(v || '') ? v : null);
  const g = ok(q.get('g')), p = /^\/shop\/?$/.test(location.pathname) ? ok(q.get('p')) : null;
  let css = '';
  if (g) css += `.m-goals .m-goal[data-goal]:not(#d-${g}),.m-brks .m-brk[data-goal]:not(#d-${g}){display:none}`
    + `#d-${g}{display:block!important}.m-closed[data-goal="${g}"]{display:none!important}`
    + `.m-closed[data-goal][hidden]:not([data-goal="${g}"]){display:grid!important}`;  /* the goal drawn open at first, back to its row */
  if (p) css += `section.shop[data-block=shop],section[data-block=header] .sub{display:none}.spg[data-view="${p}"]{display:block!important}`;
  if (!css) return;
  const s = document.createElement('style'); s.dataset.early = ''; s.textContent = css; document.head.append(s);
})();
