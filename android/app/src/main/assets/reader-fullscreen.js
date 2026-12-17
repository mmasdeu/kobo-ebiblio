(function () {
  // eBiblio's online reader (Nubereader, Readium-based), restyled to use the whole screen.
  // Its page = a card with 50 px side margins (for the arrows), a 56 px top margin and 32 px
  // padding, so the text got ~60% of a phone's width. The arrows stay, invisible: taps on the
  // middle-left / middle-right of the text press them (see the tap handler below). The
  // reader's footer (pages left in the chapter, % read) is kept as one line at the bottom.
  var FOOTER = 26;    // px
  var css =
    '.nr-background{display:none!important}' +
    '#epub-reader-container{top:0!important;height:calc(100% - ' + FOOTER + 'px)!important}' +
    '#viewport{margin:0!important;width:100%!important;height:100%!important;left:0!important;top:0!important}' +
    '#reflowable-book-frame{width:100%!important;height:100%!important;padding:0!important;' +
      'margin:0!important;border:0!important;border-radius:0!important;box-shadow:none!important}' +
    '#reflowable-content-frame{box-sizing:border-box!important;width:100%!important;height:100%!important;padding:10px 14px 4px!important;' +
      'margin:0!important;border:0!important;border-radius:0!important;box-shadow:none!important}' +
    '#epubContentIframe{width:100%!important;height:100%!important}' +
    '#left-page-btn,#right-page-btn{opacity:0!important;pointer-events:none!important}' +
    '.page-switch-overlay-icon.embedded{pointer-events:none!important}' +
    '.footer-progress-bar{position:fixed!important;left:0!important;right:0!important;bottom:0!important;top:auto!important;' +
      'height:' + FOOTER + 'px!important;margin:0!important;z-index:3!important}' +
    '.footer-progress-bar .footer-card{width:auto!important;height:100%!important;margin:0!important;padding:4px 14px 0!important;' +
      'box-shadow:none!important;border:0!important;border-radius:0!important}' +
    '.footer-progress-bar .footer{font-size:12px!important;line-height:18px!important;opacity:.75}' +
    '.footer-progress-bar .reading-progress-bar__linear{display:none!important}';
  var s = document.getElementById('ebk-fullscreen');
  if (!s) {
    s = document.createElement('style');
    s.id = 'ebk-fullscreen';
    document.head.appendChild(s);
    s.textContent = css;
  }

  // Page turns on taps. Only a tap on the book's text counts (never on a menu, a button or
  // the side panel), only on the middle-left / middle-right of the screen, and never while a
  // menu, panel or dialog is open.
  function overlayOpen() {
    var sel = 'md-backdrop, md-dialog, .md-dialog-container, .md-open-menu-container.md-active, ' +
              'md-sidenav:not(.md-closed), md-bottom-sheet, .md-panel-outer-wrapper.md-panel-is-showing';
    var els = document.querySelectorAll(sel);
    for (var i = 0; i < els.length; i++) {
      var r = els[i].getBoundingClientRect(), cs = getComputedStyle(els[i]);
      if (r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity > 0) return true;
    }
    return false;
  }
  function turn(dir) {
    var b = document.getElementById(dir > 0 ? 'right-page-btn' : 'left-page-btn');
    if (b) b.click();
  }
  // One tap = pointerdown ... pointerup, touchend, mousedown, mouseup, click. The reader reacts
  // to several of these (it shows its header bar), so a tap that turns the page is hidden
  // from it completely; every other gesture reaches it untouched.
  var gesture = null;
  function sideOf(e, dx, dy) {
    if (overlayOpen()) return 0;
    var t = e.target;
    if (t && t.closest && t.closest('a[href], button, input, select, textarea, [role=button], audio, video')) return 0;
    var x = e.clientX + dx, y = e.clientY + dy, w = window.innerWidth, h = window.innerHeight;
    if (y < h * 0.15 || y > h * 0.85) return 0;
    return x < w * 0.3 ? -1 : x > w * 0.7 ? 1 : 0;
  }
  function hook(d, offset) {
    d.addEventListener('pointerdown', function (e) {
      var o = offset();
      gesture = {x: e.clientX, y: e.clientY, t: Date.now(), side: sideOf(e, o[0], o[1]), turned: false};
      if (gesture.side) e.stopPropagation();
    }, true);
    d.addEventListener('pointerup', function (e) {
      var g = gesture;
      if (!g || !g.side) return;
      if (Date.now() - g.t < 500 && Math.abs(e.clientX - g.x) < 24 && Math.abs(e.clientY - g.y) < 24) {
        g.turned = true;
        e.stopPropagation();
        turn(g.side);
      } else {
        g.side = 0;                               // a swipe or a long press: not ours
      }
    }, true);
    ['touchstart', 'touchend', 'mousedown', 'mouseup', 'click'].forEach(function (type) {
      d.addEventListener(type, function (e) {
        var g = gesture;
        if (!g || !g.side) return;
        if (type === 'touchstart' || type === 'mousedown') { e.stopPropagation(); return; }
        if (g.turned) {
          e.stopPropagation();
          if (e.cancelable) e.preventDefault();
          if (type === 'click') gesture = null;
        }
      }, true);
    });
  }
  function hookFrame() {
    var f = document.getElementById('epubContentIframe');
    var d = f && f.contentDocument;
    if (d && !d.__ebkTap) {
      d.__ebkTap = true;
      hook(d, function () { var r = f.getBoundingClientRect(); return [r.left, r.top]; });
    }
  }
  if (!window.__ebkTapHook) {
    window.__ebkTapHook = setInterval(hookFrame, 500);   // the frame gets a new document per chapter
  }
  hookFrame();
  window.dispatchEvent(new Event('resize'));          // let the reader lay its pages out again
  return document.getElementById('epubContentIframe') ? 'reader' : 'waiting';
})();
