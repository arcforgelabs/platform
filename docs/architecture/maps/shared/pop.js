/* Shared page code for the Arc Forge vendor map and system map (not the kit).
   1. Pop-up facts: "Label: text" gets a bold group label; "Name [address]" becomes a link showing only the name.
   2. Pop-up placement: beside the clicked item, never on top of it, fitted to the viewport and scrolling inside.
   3. Hash parameters: AF.hash() reads #a=b&c=d. */
(function () {
  var AF = window.AF = window.AF || {};
  AF.hash = function () { var o = {}; location.hash.replace(/^#/, '').split('&').forEach(function (p) { if (!p) return; var kv = p.split('='); o[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1] || ''); }); return o; };
  AF.reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  function linkify(li) {
    var t = li.textContent, m = /^([A-Z][A-Za-z\u2019' ]{1,28}):\s/.exec(t), out = document.createDocumentFragment();
    if (m) { var b = document.createElement('b'); b.className = 'vl-gl'; b.textContent = m[1]; out.appendChild(b); t = t.slice(m[0].length); }
    var re = /([^;\[\]]+?)\s\[((?:https?:\/\/|\.\.?\/|#)[^\]\s]+)\]/g, last = 0, r, any = false;
    while ((r = re.exec(t))) {
      var url;
      try { url = new URL(r[2], document.baseURI); } catch (_) { continue; }
      // Offline maps also link to sibling pages and fragments in the same file.
      if (url.protocol !== 'https:' && url.protocol !== 'http:' &&
          !(location.protocol === 'file:' && url.protocol === 'file:' && url.host === location.host)) continue;
      any = true;
      out.appendChild(document.createTextNode(t.slice(last, r.index) + (r.index && /;\s*$/.test(t.slice(0, r.index)) ? '' : '')));
      var a = document.createElement('a'); a.href = url.href; a.textContent = r[1].trim();
      if (/^https?:/.test(r[2])) { a.target = '_blank'; a.rel = 'noopener'; }
      out.appendChild(document.createTextNode(r[1].match(/^\s*/)[0])); out.appendChild(a); last = re.lastIndex;
    }
    if (!m && !any) return;
    out.appendChild(document.createTextNode(t.slice(last)));
    li.textContent = ''; li.appendChild(out);
  }
  function place(pop) {
    var el = document.querySelector('[aria-expanded="true"][data-ex]'); if (!el || pop.hidden) return;
    var r = el.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = innerHeight, g = 10, w = pop.offsetWidth;
    var right = vw - r.right - g, left = r.left - g, below = vh - r.bottom - g, above = r.top - g, x, y, mh;
    if (right >= w + 8) { x = r.right + g; y = r.top; mh = vh - 24; }
    else if (left >= w + 8) { x = r.left - g - w; y = r.top; mh = vh - 24; }
    else { x = Math.max(8, Math.min(r.left, vw - w - 8)); if (below >= above) { y = r.bottom + g; mh = below - 8; } else { mh = above - 8; y = null; } }
    mh = Math.max(160, Math.min(mh, 560)); pop.style.maxHeight = mh + 'px';
    var h = Math.min(pop.scrollHeight, mh);
    if (y === null) y = r.top - g - h;
    if (x > r.right || x + w < r.left) y = Math.max(12, Math.min(y, vh - h - 12));
    pop.style.left = (x + scrollX) + 'px'; pop.style.top = (y + scrollY) + 'px';
  }
  function hook() {
    var pop = document.querySelector('.ex-pop'); if (!pop) return setTimeout(hook, 50);
    var ol = pop.querySelector('ol');
    new MutationObserver(function () { ol.querySelectorAll('li').forEach(function (li) { if (!li.dataset.af) { li.dataset.af = 1; linkify(li); } }); requestAnimationFrame(function () { place(pop); }); }).observe(ol, { childList: true });
    new MutationObserver(function () { if (!pop.hidden) place(pop); }).observe(pop, { attributes: true, attributeFilter: ['hidden'] });
    addEventListener('resize', function () { place(pop); });
    /* facts lists repeat pop-up lines: show only the label of a "Name [address]" source */
    document.querySelectorAll('details.ex-facts').forEach(function (d) { new MutationObserver(function () { d.querySelectorAll('button, li').forEach(function (b) { if (/\s\[[^\]]+\]/.test(b.textContent) && !b.children.length) b.textContent = b.textContent.replace(/\s\[[^\]]+\]/g, ''); }); }).observe(d, { childList: true, subtree: true }); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', hook); else hook();
})();
