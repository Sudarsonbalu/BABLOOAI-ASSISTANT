/* blue-to-gold.js
 * Finds every blue/cyan colour on the page (text, backgrounds, borders, icons, shadows, gradients)
 * and swaps it for the gold HUD palette. Works without knowing any class names.
 * Green/red status colours are left alone. Overview (has "Tap to speak") is skipped.
 */
(function () {
  var opts = {
    root: document.documentElement,
    exclude: '[data-keep-blue]',
    skip: function () { try { return (document.body.innerText || '').indexOf('Tap to speak') > -1; } catch (e) { return false; } }
  };

  var PROPS = [['color','color'],['backgroundColor','background-color'],['fill','fill'],['stroke','stroke'],['caretColor','caret-color']];
  var SIDES = [['borderTopColor','border-top-color','borderTopWidth'],['borderRightColor','border-right-color','borderRightWidth'],
               ['borderBottomColor','border-bottom-color','borderBottomWidth'],['borderLeftColor','border-left-color','borderLeftWidth']];
  var STRS  = [['boxShadow','box-shadow'],['textShadow','text-shadow'],['backgroundImage','background-image']];
  var RGB = /rgba?\(\s*(\d+(?:\.\d+)?)[,\s]+(\d+(?:\.\d+)?)[,\s]+(\d+(?:\.\d+)?)(?:\s*[,\/]\s*([\d.]+%?))?\s*\)/g;

  // oklch()/lab()/color-mix() results -> plain rgba via a 1px canvas, so they get recoloured too
  var MODERN = /(?:oklch|oklab|lab|lch|color)\([^)]*\)/g, cv = document.createElement('canvas'), cx;
  cv.width = cv.height = 1; try { cx = cv.getContext('2d', { willReadFrequently: true }); } catch (e) {}
  function modern(m) {
    try { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = m; cx.fillRect(0, 0, 1, 1);
      var d = cx.getImageData(0, 0, 1, 1).data; return 'rgba(' + d[0] + ',' + d[1] + ',' + d[2] + ',' + (d[3] / 255).toFixed(3) + ')'; } catch (e) { return m; }
  }

  function rgb2hsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) {
      s = l > .5 ? d / (2 - mx - mn) : d / (mx + mn);
      h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h *= 60;
    }
    return [h, s, l];
  }
  function hsl2rgb(h, s, l) {
    var c = (1 - Math.abs(2 * l - 1)) * s, x = c * (1 - Math.abs((h / 60) % 2 - 1)), m = l - c / 2, r = 0, g = 0, b = 0;
    if (h < 60) { r = c; g = x; } else if (h < 120) { r = x; g = c; } else { g = c; b = x; }
    return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)];
  }
  var clamp = function (v, a, b) { return Math.min(b, Math.max(a, v)); };

  function toGold(r, g, b) {
    var hsl = rgb2hsl(r, g, b), h = hsl[0], s = hsl[1], l = hsl[2];
    if (h < 175 || h > 268 || s < .1) return null;
    var nh, ns, nl = l;
    if (l > .85) { nh = 40; ns = Math.min(s, .3); }
    else if (s < .3) { nh = 38; ns = s * .7; }
    else if (l < .3) { nh = 36; ns = Math.min(s, .55) * .6; }
    else { nh = l > .7 ? 46 : 42; ns = clamp(s, .6, .95); nl = clamp(l, .45, .75); }
    return hsl2rgb(nh, ns, nl);
  }
  function sub(m, r, g, b, a) {
    var c = toGold(+r, +g, +b);
    if (!c) return m;
    return a == null ? 'rgb(' + c.join(',') + ')' : 'rgba(' + c.join(',') + ',' + a + ')';
  }

  var skipped = false, changed = 0, saved = new Map(), active = false, pending = new Set(), timer = 0, mo = null;

  function apply(el, css, val) {
    var m = saved.get(el);
    if (!m) { m = new Map(); saved.set(el, m); }
    if (!m.has(css)) m.set(css, [el.style.getPropertyValue(css), el.style.getPropertyPriority(css)]);
    el.style.setProperty(css, val, 'important');
  }
  function fix(el, cs, js, css) {
    var v = cs[js];
    if (!v || v === 'none') return;
    var conv = cx ? v.replace(MODERN, modern) : v, nv = conv.replace(RGB, sub);
    if (nv !== conv) { apply(el, css, nv); changed++; }
  }
  function processEl(el) {
    if (el.nodeType !== 1) return;
    if (opts.exclude && el.closest && el.closest(opts.exclude)) return;
    var cs = getComputedStyle(el), i;
    for (i = 0; i < PROPS.length; i++) fix(el, cs, PROPS[i][0], PROPS[i][1]);
    for (i = 0; i < SIDES.length; i++) if (cs[SIDES[i][2]] !== '0px' && cs['border' + SIDES[i][0].slice(6, -5) + 'Style'] !== 'none') fix(el, cs, SIDES[i][0], SIDES[i][1]);
    if (cs.outlineStyle !== 'none') fix(el, cs, 'outlineColor', 'outline-color');
    for (i = 0; i < STRS.length; i++) fix(el, cs, STRS[i][0], STRS[i][1]);
  }
  function scan(node) {
    if (!node || node.nodeType !== 1 || !node.isConnected) return;
    processEl(node);
    var all = node.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) processEl(all[i]);
  }
  function restore() {
    saved.forEach(function (m, el) {
      m.forEach(function (old, css) {
        if (old[0]) el.style.setProperty(css, old[0], old[1]); else el.style.removeProperty(css);
      });
    });
    saved.clear();
  }
  function flush() {
    timer = 0;
    if (opts.skip && opts.skip()) { if (active) { active = false; restore(); } pending.clear(); skipped = true; return; }
    skipped = false;
    if (!active) { active = true; pending.clear(); scan(opts.root); console.info('[BlueToGold] recoloured ' + changed + ' properties on ' + saved.size + ' elements'); return; }
    pending.forEach(scan); pending.clear();
    saved.forEach(function (_, el) { if (!el.isConnected) saved.delete(el); });
  }
  function queue(n) { if (n) pending.add(n); if (!timer) timer = setTimeout(flush, 60); }

  function start(o) {
    if (mo) return;
    if (o) for (var k in o) opts[k] = o[k];
    mo = new MutationObserver(function (list) {
      list.forEach(function (r) {
        if (r.type === 'childList') r.addedNodes.forEach(function (n) { queue(n); });
        else queue(r.target);
      });
      queue(null);
    });
    mo.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    ['mouseover', 'focusin'].forEach(function (ev) { document.addEventListener(ev, function (e) { queue(e.target); }, true); });
    queue(opts.root);
  }
  function stop() { if (mo) mo.disconnect(); mo = null; active = false; restore(); }

  window.BlueToGold = { debug: function () { return { running: !!mo, active: active, skippedAsOverview: skipped, elementsChanged: saved.size }; }, start: start, stop: stop, rescan: function () { queue(opts.root); } };
  if (!window.BLUE_TO_GOLD_MANUAL) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { start(); });
    else start();
  }
})();
