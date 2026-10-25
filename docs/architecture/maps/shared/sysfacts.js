/* Shared pop-up facts for the system graph (AF_SYS), read by the vendor map and the system map.
   AF.sysFacts(base) fills window.EX with 'n.<id>' for every actor, system, part and function, 'j.<id>' for journeys,
   'tz.<id>' for trust zones and 'dk.<id>' for data kinds. base.vendorHref(id) and base.mapHref(q) build the cross-links. */
(function () {
  var AF = window.AF = window.AF || {};
  var ST = { live: 'Live', testing: 'Testing', planned: 'Planned', retired: 'Retired' };
  AF.ST = ST;
  AF.sysFacts = function (base) {
    var G = window.AF_SYS, V = window.VL_V, S = window.VL_S, EX = window.EX = window.EX || {}, by = {}, N = {};
    V.forEach(function (v) { by[v.id] = v; });
    G.actors.concat(G.systems, G.parts, G.fns).forEach(function (n) { N[n.id] = n; });
    function short(v) { return v.n.replace(/\s*\(.*\)$/, ''); }
    function and(a) { return a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]; }
    function src(k) { var s = S[k]; if (!s) throw new Error('no source ' + k); return s[0] + (s[1] ? ' [' + s[1] + ']' : ''); }
    function srcs(keys) { var seen = {}; return 'Sources: ' + (keys || []).filter(function (k) { if (seen[k]) return false; seen[k] = 1; return true; }).map(src).join('; ') + '.'; }
    function dot(s) { s = String(s).trim(); return /[.?!)]$/.test(s) ? s : s + '.'; }
    AF.srcs = srcs; AF.N = N; AF.by = by;
    function kind(n) { return n.part ? 'Function' : n.sys ? 'Service' : G.systems.indexOf(n) >= 0 ? 'System' : 'Actor'; }
    AF.kind = kind;
    function qLine(q) { return /^Genuine gap/.test(q) ? dot(q) : 'Open question: ' + dot(q); }
    function prodLine(p) {
      if (!p || !p.length) return 'Product: none named yet.';
      return 'Product: ' + p.map(function (id) { return short(by[id]) + ' [' + base.vendorHref(id) + ']'; }).join('; ') + '.';
    }
    function provLine(p) {
      if (!p || !p.length) return '';
      var c = []; p.forEach(function (id) { var co = by[id].co; if (c.indexOf(co) < 0) c.push(co); });
      return 'Provider: ' + and(c) + '.';
    }
    function stWord(n) { return n.stLabel || (n.st ? ST[n.st] : 'Live'); }
    function stLine(n) {
      var s = stWord(n);
      return 'Status: ' + s + (n.only === 'target' ? ', in the target only.' : n.only === 'current' ? ', today only; it goes in the target.' : '.');
    }
    G.actors.concat(G.systems, G.parts, G.fns).forEach(function (n) {
      var x = [];
      if (n.p) x.push(prodLine(n.p));
      var pv = provLine(n.p); if (pv) x.push(pv);
      if (n.sys || n.part || G.systems.indexOf(n) >= 0) x.push(stLine(n));
      if (n.part) x.push('Part of: ' + N[n.part].t + ', in ' + N[N[n.part].sys].t + '.');
      else if (n.sys) x.push('Part of: ' + N[n.sys].t + '; it has ' + G.fns.filter(function (f) { return f.part === n.id; }).length + ' functions.');
      else if (G.systems.indexOf(n) >= 0) x.push('Inside: ' + G.parts.filter(function (p) { return p.sys === n.id; }).map(function (p) { return p.t; }).join(', ') + '.');
      else x.push('Links: ' + G.edges.filter(function (e) { return e.a === n.id || e.b === n.id; }).map(function (e) { return e.l; }).join(', ') + '.');
      if (n.q) x.push(qLine(n.q));
      if (base.mapHref) x.push('System map: Open it in the system map [' + base.mapHref((n.part || n.sys ? 'function=' : 'focus=') + n.id) + '].');
      if (x.length < 3) x.push(kind(n) === 'Actor' ? 'Kind: An actor outside the systems.' : 'Kind: A ' + kind(n).toLowerCase() + '.');
      if (x.length < 3 && !(n.sys || n.part || G.systems.indexOf(n) >= 0)) x.push(stLine(n));
      x.push(srcs(n.src));
      EX['n.' + n.id] = { t: n.t, l: kind(n) + (n.stLabel || n.st ? ' · ' + stWord(n) : ''), d: n.d, x: x.slice(0, 8) };
    });
    G.journeys.forEach(function (j) {
      var unk = j.steps.filter(function (s) { return typeof s !== 'string'; }).length, sk = [];
      j.steps.forEach(function (s) { if (typeof s === 'string') sk = sk.concat(N[s].src || []); });
      EX['j.' + j.id] = { t: j.t, l: 'Journey · ' + j.steps.length + ' steps', d: j.d, x: [
        'Steps: ' + j.steps.map(function (s, i) { return (i + 1) + '. ' + (typeof s === 'string' ? N[s].t : s.t + ' (unknown)'); }).join('; ') + '.',
        'Products: ' + and(uniq([].concat.apply([], j.steps.map(function (s) { return typeof s === 'string' ? N[s].p || [] : []; }))).map(function (id) { return short(by[id]); })) + '.',
        unk ? 'Unknown steps: ' + j.steps.filter(function (s) { return typeof s !== 'string'; }).map(function (s) { return s.t + ': ' + s.q.replace(/\.$/, ''); }).join('; ') + '.' : 'Unknown steps: none; every step is recorded.',
        'How to read it: each step lights in order, out to the vendors it uses.', srcs(uniq(sk)).slice(0, 2000)] };
    });
    function uniq(a) { var o = []; a.forEach(function (x) { if (o.indexOf(x) < 0) o.push(x); }); return o; }
    AF.uniq = uniq;
    G.trust.forEach(function (z) {
      var vs = z.p.filter(function (id) { return by[id]; });
      EX['tz.' + z.id] = { t: z.t, l: 'Trust zone', d: z.d, x: ['Vendors here: ' + vs.length + '.', 'Live here: ' + (vs.filter(function (id) { return by[id].st === 'live'; }).map(function (id) { return short(by[id]); }).join(', ') || 'none') + '.', 'Not live yet: ' + (vs.filter(function (id) { return by[id].st === 'testing' || by[id].st === 'planned'; }).map(function (id) { return short(by[id]); }).join(', ') || 'none') + '.', srcs(['net', 'plt', 'sup'])] };
    });
    G.data.forEach(function (d) {
      var vs = AF.dataVendors(d);
      EX['dk.' + d.id] = { t: d.t, l: 'Kind of data', d: d.d, x: ['Vendors: ' + vs.length + ' hold it or pass it through.', 'Stored by: ' + (vs.filter(function (id) { return d.k && by[id].holds[d.k] === 2; }).map(function (id) { return short(by[id]); }).join(', ') || (d.k ? 'none' : 'see the list')) + '.', d.k ? 'Passes through: ' + (vs.filter(function (id) { return by[id].holds[d.k] === 1; }).map(function (id) { return short(by[id]); }).join(', ') || 'none') + '.' : 'Listed: ' + vs.map(function (id) { return short(by[id]); }).join(', ') + '.', d.note ? 'Note: ' + dot(d.note) : 'Where each one keeps it is in its own pop-up.', srcs(['sup', 'inf'])] };
    });
  };
  AF.dataVendors = function (d) {
    var V = window.VL_V;
    return d.p ? d.p.slice() : V.filter(function (v) { return v.st !== 'retired' && v.holds[d.k]; }).map(function (v) { return v.id; });
  };
  /* visibility in a mode: current hides target-only and planned items; target hides current-only items */
  AF.shown = function (n, mode) { if (mode === 'current') return n.only !== 'target' && n.st !== 'planned'; return n.only !== 'current'; };
})();
