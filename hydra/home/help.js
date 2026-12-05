/* Help's "Copy a report": the first press asks Home's server for
   the report (GET /api/report, `hydra report`'s exact text: states and counts only) and shows all of it; then Copy puts
   exactly that text on the clipboard. Nothing is copied before it's shown, and nothing else is ever copied. */
(() => {
  'use strict';
  /* A question the address names (/help/#q-limit, from the first day's "What if I reach my limit?") opens where it's scrolled to. */
  { const asked = /^#q-[a-z0-9-]{1,24}$/.test(location.hash) ? document.getElementById(location.hash.slice(1)) : null;
    if (asked && asked.tagName === 'DETAILS') asked.open = true; }
  const kit = window.HydraKit;
  if (!kit) return;
  const { $, send } = kit;
  /* Your name: Not you? opens its field, and Save sends it to Home's server (POST /api/name); Home's greeting takes it
     at its next build. An empty one means no name. */
  { const nm = $('[data-rename]'), row = $('#name'), field = row && $('.nmf', row), said = row && $('p', row);
    if (nm && field && said) {
      const inp = $('input', field), save = $('.save', field), told = $('.said', field), was = said.textContent;
      nm.addEventListener('click', () => { field.hidden = false; nm.hidden = true; if (save) save.hidden = false; inp.focus(); inp.select(); });
      const go = () => {
        const name = inp.value.trim().replace(/\s+/g, ' ');
        if (save) save.disabled = true;
        send('POST', '/api/name', { name }).then(a => {
          if (save) save.disabled = false;
          if (!a || !a.ok) { told.textContent = a && typeof a.said === 'string' && a.said ? a.said : 'Not saved. Try again in a moment.'; return; }
          said.textContent = name ? `Home greets you as ${name}.` : 'Home greets you with no name.';
          field.hidden = true; nm.hidden = false; told.textContent = ''; nm.focus();
        });
      };
      inp.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); go(); }
        if (e.key === 'Escape') { field.hidden = true; nm.hidden = false; said.textContent = was; nm.focus(); }
      });
      if (save) save.addEventListener('click', go);
    }
  }
  const show = $('#rep-show'), box = $('#rep'), text = $('#rep-text'), copy = $('#rep-copy'), said = $('#rep-said');
  if (!show || !box || !text || !copy || !said) return;
  show.addEventListener('click', () => {
    if (!kit.live) { said.textContent = "The report comes from Hydra-OS's own pages."; return; }
    show.disabled = true; said.textContent = '';
    send('GET', '/api/report').then(r => {
      show.disabled = false;
      if (!r || r.ok !== true || typeof r.report !== 'string' || !r.report) {
        said.textContent = r && typeof r.said === 'string' && r.said ? r.said : "The report couldn't be made. Try again in a moment.";
        return;
      }
      text.textContent = r.report; box.hidden = false; show.hidden = true;
      said.textContent = 'This is all of it. Copy puts exactly this on your clipboard.';
      copy.focus();
    });
  });
  copy.addEventListener('click', () => {
    const all = text.textContent;
    const done = () => { said.textContent = 'Copied. Paste it into your message.'; };
    const by_hand = () => {
      const r = document.createRange(); r.selectNodeContents(text);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      said.textContent = "It's selected. Press Command-C to copy it.";
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(all).then(done, by_hand); else by_hand();
  });
})();
