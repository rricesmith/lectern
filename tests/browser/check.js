'use strict';
/* Headless-browser check of the reviewer view, the shared thread panel and the other views.
   Drives Edge/Chrome over the DevTools protocol against a server that
   run_check.py started on a throwaway project; never point it at a real project -- checks
   (f), (n) and (o) open (and cancel) draft comments.

     (h) every thread group is in document order
     (a) the panel scrolls on its own to its last thread
     (b) clicking a highlight centres its card in the panel
     (c) clicking a card scrolls the document to its highlight
     (d) clicking a card in a collapsed item expands it and scrolls
     (e) the in-view marker follows the document, the panel stays put
     (f) a new comment opens in document order, focused and visible
     (j) an orphan card says so, and a click goes to the item head
     (k) a paragraph-level card click scrolls to its paragraph
     (l) a resolved thread's highlight shows only while its card does, and clicking it finds the card
     (m) a drag-selection over a highlight does not move the panel; a plain click does
     (n) an open draft keeps its target and text, refuses a second draft, posts to its target
     (o) real mouse: drag-select, then click Comment
     (p) real mouse: clicking a card scrolls the document
     (i) pane positions survive a reload
     (i2) pane positions survive a reload with an item in the URL
     (q) typed draft text survives a forced 409, then a reload
     (r) typed reply text survives a reload
     (s) navigating away and back keeps the draft text
     (u) a trusted Save reloads without a beforeunload dialog and writes exactly one thread
     (v) double-clicking Save (real mouse) posts exactly once -- no duplicate thread
     (w) a stale create-sha 409 refreshes and retries, posting exactly once
     (x) a reply whose thread got archived away restores as an unsent notice, not misplaced
     (y) a reply box's Cancel button clears it, and it does not return after a reload
     (2a) the home page renders the tiles, "Your turn", Activity and the reviewer card
     (2b) Acknowledge on the latest record persists across a    (2b-2h: only when the project
          reload, and its Activity entry is no longer new        enables the checkpoints module)
     (2c) Approve on "Your turn" moves a decision from the reviewer's owes to the agent's
     (2h) a 409 on a checkpoint write shows the checkpoint toast and re-renders
     (2d) Reject with a reason writes the reason
     (2e) a double-click comment on a record line lands in the thread file and the panel
     (2f) a history item shows no buttons
     (2g) the checkpoint list shows every item, newest first, with its status
     (3a) a manifest slot shows both columns, the status chip, and (for a key plot) the star;
          a to-make slot shows the "Not made yet" tile
     (3b) Comment on a figure: the draft opens in that figure's group; Save writes
          reviews/figures/<id>.md and the card shows beside the slot after the reload
     (3c) empty figure thread groups are hidden
     (3d) the figures list: cards in API order, the to-make filter, the Unplaced list, the
          unclaimed images                                   (3a-3e: only when the project
     (3e) a figure's own page: columns, fields, its thread group   enables the figures module)
     (3f) the home page has the figures card
     (11a) the runs list: one table per series, kept and key  (11a-11c: only when the project
           runs shown, the rest behind "Show more"                    enables the runs module)
     (11b) a run's page: every block's text is the server's, its threads highlight their
           block, output images load, and a superseded run links to the run that replaced it
     (11c) a double-click comment on a run's line lands in the thread file and the panel
     (11d) freshness: a stale kept run is flagged on the list and explained on its page; a
           proposed check has Approve and Reject on the home page, and approving it on the
           run's page writes the verdict and redraws the page
     (11e) a figure made by a run links to it, with the run's staleness, on the figure's page
           and its slot in the document
     (12a) the map: a node per item of /api/map/graph in its lane, no thread panel; a weight
           slider resizes the nodes and is kept for the next visit, "Reset" restores the
           defaults, "Copy as defaults" shows the [modules.map.weights] table, a filter dims
           the rest, and a click on a node opens its item          (only when the project
                                                                      enables the map module)
     (4a) every block's text on the page is the server's text      (4a, 4c, 4e: only when the
                                                                      reviewer reads LaTeX)
     (4c) a double-click on an equation opens a draft on that equation
     (4e) subfigures show as lettered panels; note counts show in the contents and on the
          home page
     (5a) dragging the panel handle (real mouse) and a key resize the panel; the width survives
          a reload; a double-click restores the default
     (5b) the contents collapse and reopen, by their button and by dragging their handle
     (5c) between 760 and 1100 px: two columns, the contents collapsed by default
     (6a) a plain click on a figure image opens the viewer; it zooms at the pointer, pans,
          fits again, steps through a figure's images, holds nothing commentable, closes on a
          click and on Esc; a ctrl-click keeps the link; no pane scrolls; and it opens on a
          figure's own page (when the figures module is on)
     (7a) a selection in a figure caption comments on that caption, in its figure's place
          (both formats; skipped where the page has no caption)
     (8a) every kind of reference on the page (LaTeX: heading, item, figure, equation, table;
          markdown patterns: item, figure) scrolls to its target and flashes it; one into a
          collapsed item expands it (both formats; skipped where the page has no reference)
     (9a) after two revision rounds, on a second copy, every thread points where its
          expectation says (example projects only)
     (9b) no highlight sits in a block other than its thread's own
     (9c) Show changes on a changed thread shows the replacement inserted
     (9d) a best-guess card click flashes its candidate with the dashed outline
     (9e) an orphan card click goes to the item head
     (9f) each thread's source lines are those of the block it should end on
     (10c) the round's reviewer edits are marked, the text layer reads past the marks, and a
           change bar opens its card                   (10a-10j: on the round copy, which has
     (10j) the threads on an edited block still point at it            editing on; examples
     (10a) a paragraph edited through the page (real mouse and keys) lands in its file, and         only)
           nothing else in it changes
     (10b) so do a heading, a caption and an equation
     (10d) unsaved text in the editor is offered back after a reload
     (10e) a save over lines changed underneath is a 409 with the server's message; the text
           stays in the editor and in storage
     (10f) Revert puts an unreviewed edit's old text back
     (10g) an edit accepted with the CLI shows no marks after a reload
     (10h) an edit flagged with the CLI opens a thread waiting on the reviewer, linked from its
           card
     (10i) the show-edits switch hides the marks and bars, keeps the cards, and is remembered
     (10k) with editing off (the main copy): no Edit button, and the edit route refuses
     (13a) a comment across bullets highlights them and leaves the list as it was
     (13b) a triple-click on a bullet (real mouse) comments on that bullet
     (13c) a double-click on a bullet (real mouse) comments on that bullet, not the list
     (13d) tracked changes at a bullet boundary stay inside the bullets
           (13a-13d: skipped where the page has no list)
     (g) under 760 px: one column, a card click scrolls the window
     (no uncaught page errors: reviewer, home, list and record pages)

     node check.js <url> <screenshot-dir> <primary-item> <secondary-item> <project-dir>       */
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

if (typeof WebSocket === 'undefined') {
  console.error('needs Node 22+ (global WebSocket)');
  process.exit(2);
}

const [url, outDir, primary, secondary, projectDir, roundUrl, roundFile] = process.argv.slice(2);
if (!url || !outDir || !primary || !secondary || !projectDir) {
  console.error('usage: node check.js <url> <screenshot-dir> <primary-item> <secondary-item> ' +
    '<project-dir>');
  process.exit(2);
}
const P = JSON.stringify(primary);
const S = JSON.stringify(secondary);
const sleep = ms => new Promise(r => setTimeout(r, ms));

function withTimeout(promise, ms, label) {
  return Promise.race([
    promise,
    new Promise((_, rej) => setTimeout(() => rej(new Error('timed out waiting for ' + label)), ms)),
  ]);
}

/* Run tests/browser/thread_helper.py, which makes a real, out-of-band edit to `projectDir`
   (the SAME throwaway copy the server under test is reading from -- never the original
   project) using the real parser/store, exactly the way a hand edit or a second process would.
   Resolves with stdout (trimmed) on exit 0, rejects with stderr otherwise. */
function runThreadHelper(args) {
  return new Promise((resolve, reject) => {
    const py = spawn('python', [path.join(__dirname, 'thread_helper.py'), ...args],
      { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '', err = '';
    py.stdout.on('data', d => { out += d; });
    py.stderr.on('data', d => { err += d; });
    py.on('close', code => {
      if (code === 0) resolve(out.trim());
      else reject(new Error('thread_helper.py ' + args.join(' ') + ' failed: ' + (err || code)));
    });
  });
}

function findBrowser() {
  return [process.env.CHECK_BROWSER,
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].find(p => p && fs.existsSync(p));
}

async function launch() {
  const exe = findBrowser();
  if (!exe) throw new Error('no Edge/Chrome found; set CHECK_BROWSER');
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'lectern-check-'));
  const proc = spawn(exe, ['--headless=new', '--remote-debugging-port=0',
    '--user-data-dir=' + profile, '--window-size=1600,1000', '--no-first-run',
    '--no-default-browser-check', '--disable-extensions', 'about:blank'],
    { stdio: 'ignore' });
  // On any failure before we return, nothing else knows about the process or the profile.
  try {
    const portFile = path.join(profile, 'DevToolsActivePort');
    let port = '';
    for (let i = 0; i < 150 && !port; i++) {
      if (fs.existsSync(portFile)) port = fs.readFileSync(portFile, 'utf-8').split('\n')[0].trim();
      if (!port) await sleep(100);
    }
    if (!port) throw new Error('browser did not expose a DevTools port');
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const pageTarget = targets.find(t => t.type === 'page');
    if (!pageTarget) throw new Error('no page target: ' + JSON.stringify(targets));
    return { proc, profile, wsUrl: pageTarget.webSocketDebuggerUrl };
  } catch (e) {
    proc.kill();
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e2) { /* Windows locks */ }
    throw e;
  }
}

function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let nextId = 0;
    const pending = new Map(), listeners = [];
    ws.onmessage = ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const { res, rej } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.error) rej(new Error(msg.error.message)); else res(msg.result);
      } else if (msg.method) {
        listeners.filter(l => l.method === msg.method).forEach(l => l.fn(msg.params));
      }
    };
    ws.onerror = reject;
    ws.onopen = () => resolve({
      send: (method, params = {}) => new Promise((res, rej) => {
        const id = ++nextId;
        pending.set(id, { res, rej });
        ws.send(JSON.stringify({ id, method, params }));
      }),
      on: (method, fn) => listeners.push({ method, fn }),
      close: () => ws.close(),
    });
  });
}

/* Two related, transient page-lifecycle races surface late in a long run of real reloads and
   real writes (never fully pinned down to one cause in this test suite -- a renderer swap or
   discard is the leading theory, since it is position- rather than logic-dependent):
     - "Inspected target navigated or closed": a CDP-protocol-level rejection of
       Runtime.evaluate itself, hitting a context that had just gone away.
     - a page-side "__rc is not defined": the call reached a live, fully-loaded page, but one
       whose HELPERS were never (re)installed on it -- i.e. a navigation this test did not
       explicitly drive (and therefore did not follow with its own HELPERS install) happened
       anyway.
   Both are one-offs -- the very next check's own evaluate() call normally shows the page is
   fine underneath -- so each gets exactly one retry: wait for the ready flag, reinstall HELPERS
   (harmless if they are already there), and try the original expression again. */
async function evaluate(cdp, expression, _retried) {
  let r;
  try {
    r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  } catch (e) {
    if (!_retried && /navigated or closed/i.test(e.message || '')) {
      await sleep(400);
      await waitReady(cdp).catch(() => {});
      if (expression !== HELPERS) await evaluate(cdp, HELPERS, true);
      return evaluate(cdp, expression, true);
    }
    throw e;
  }
  if (r.exceptionDetails) {
    const ex = r.exceptionDetails.exception;
    const message = (ex && ex.description) || r.exceptionDetails.text || '';
    if (!_retried && /__rc is not defined/.test(message) && expression !== HELPERS) {
      await waitReady(cdp).catch(() => {});
      await evaluate(cdp, HELPERS, true);
      return evaluate(cdp, expression, true);
    }
    throw new Error(message);
  }
  return r.result.value;
}

async function shot(cdp, name) {
  const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(outDir, name), Buffer.from(data, 'base64'));
}

/* The shell sets body[data-ready="1"] once a route has rendered, threads included. */
async function waitReady(cdp) {
  for (let i = 0; i < 300; i++) {
    const ready = await evaluate(cdp, `!!document.body && document.body.dataset.ready === "1"`)
      .catch(() => false);
    if (ready) return;
    await sleep(100);
  }
  throw new Error('the page never became ready');
}

async function loadAndPrepare(cdp, trigger) {
  const loaded = new Promise(res => cdp.on('Page.loadEventFired', res));
  await trigger();
  await loaded;
  await waitReady(cdp);
  await sleep(300);
  await evaluate(cdp, HELPERS);
}

/* Re-settles the page before a check's first evaluate() call. A check that opens with its own
   evaluate() (not a loadAndPrepare()) is trusting the PREVIOUS check to have left the page in a
   clean, known state -- after several real reloads and real writes in a row, something (never
   fully pinned down; possibly a late navigation this test suite's own accumulated,
   never-removed Page.loadEventFired listeners triggers a second time -- see cdp.on()) can leave
   a stale or mid-navigation context that a plain waitReady()/__rc check does not reliably catch.
   A real, explicit reload is the one thing guaranteed to leave __rc freshly installed on a
   fully-loaded page no matter what came before. */
async function ensureSettled(cdp) {
  await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
}

/* Page-side helpers, installed after every load. */
const HELPERS = `
window.__rc = {
  doc: document.querySelector('.doc'),
  gut: document.getElementById('thread-panel'),
  sleep: ms => new Promise(r => setTimeout(r, ms)),
  // A block's place in its item, as the reviewer orders threads: its position
  // among the item's [data-pid] elements; a pid not on the page keeps its paragraph number.
  ord: pid => {
    const el = document.querySelector('.doc [data-pid="' + CSS.escape(pid || '') + '"]');
    const sec = el && el.closest('section.doc-item');
    if (sec) return [...sec.querySelectorAll('[data-pid]')].indexOf(el) + 1;
    const m = /-p(\\d+)$/.exec(pid || ''); return m ? +m[1] : Infinity;
  },
  frac(pane, el) {            // el's vertical centre within pane: 0 top .. 1 bottom
    const p = pane.getBoundingClientRect(), r = el.getBoundingClientRect();
    return ((r.top + r.height / 2) - p.top) / p.height;
  },
  visibleIn(pane, el) {
    const p = pane.getBoundingClientRect(), r = el.getBoundingClientRect();
    return r.height > 0 && r.bottom > p.top && r.top < p.bottom;
  },
  cardOf(hl) { return document.querySelector('.thread[data-thread-id="' + CSS.escape(hl.dataset.threadId) + '"]'); },
  hlsOf(card) { return [...document.querySelectorAll('.hl[data-thread-id="' + CSS.escape(card.dataset.threadId) + '"]')]; },
  sec(id) { return document.querySelector('section.doc-item[data-item="' + id + '"]'); },
  group(id) { return document.querySelector('.thread-group[data-address="reviewer/' + id + '"]'); },
  anchorOf(card) { try { return JSON.parse(card.dataset.anchor || '{}') || {}; } catch (e) { return {}; } },
  reset() { getSelection().removeAllRanges(); document.getElementById('expand-all').click(); },
  // Smooth scrolling over a long document (tens of thousands of px) takes longer than a fixed
  // wait: settle until the pane's position has held still for 300 ms (at most 5 s).
  async settle(pane) {
    let last = -1, still = 0;
    for (let i = 0; i < 100 && still < 6; i++) {
      await new Promise(r => setTimeout(r, 50));
      if (pane.scrollTop === last) still++; else { still = 0; last = pane.scrollTop; }
    }
  },
};
window.__cp = {
  async until(fn, ms) {
    const end = Date.now() + (ms || 5000);
    while (Date.now() < end) {
      const value = fn();
      if (value) return value;
      await new Promise(r => setTimeout(r, 50));
    }
    return null;
  },
  owes(person) {
    const col = document.querySelector('.status-card .owes-col[data-person="' + person + '"]');
    return col ? [...col.querySelectorAll('li')].map(li => ({ kind: li.dataset.kind,
      n: li.dataset.n || null, href: li.querySelector('a').getAttribute('href') })) : [];
  },
  item(id) { return fetch('/api/checkpoints/items/' + encodeURIComponent(id)).then(r => r.json()); },
};
true`;

/* [name, page-side async expression -> {ok, detail}, screenshot-after] */
const CHECKS = [
  ['(h) every thread group is in document order', `(async () => {
    const { ord, hlsOf, sleep, group, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const bad = [];
    document.querySelectorAll('.thread-group').forEach(g => {
      // Empty figure thread groups (no figure comment yet) are hidden by CSS -- they carry no
      // sequence to check, so skip them explicitly rather than lean on the vacuous-true .every()
      // below.
      if (g.dataset.address && g.dataset.address.startsWith('figures/') &&
          !g.querySelector('.thread')) return;
      const seq = [...g.querySelectorAll('.thread')].map(c => {
        const h = hlsOf(c)[0];
        return h ? ord(h.closest('[data-pid]').dataset.pid) : ord(anchorOf(c).pid);
      });
      if (!seq.every((v, i) => i === 0 || seq[i - 1] <= v))
        bad.push({ address: g.dataset.address, seq: seq.map(String) });
    });
    const primaryCards = group(${P}).querySelectorAll('.thread').length;
    return { ok: bad.length === 0 && primaryCards >= 5, detail: { bad, primaryCards } };
  })()`, null],

  ['(t) a long owner name wraps in the item-head strip instead of being clipped', `(async () => {
    const { sec, sleep } = __rc; __rc.reset(); await sleep(200);
    const head = sec(${P}).querySelector('.item-head');
    head.scrollIntoView({ block: 'center' }); await sleep(200);
    const doc = document.querySelector('.reviewer .doc');
    const owner = head.querySelector('.owner');
    if (!document.querySelector('.item-head .owner'))
      return { skip: 'no item in this project has an owner in its meta' };
    const detail = {
      ownerTextLength: owner ? owner.textContent.trim().length : 0,
      ownerOverflow: owner ? owner.scrollWidth - owner.clientWidth : null,
      headOverflow: head.scrollWidth - head.clientWidth,
      docOverflow: doc.scrollWidth - doc.clientWidth,
    };
    const ok = detail.ownerTextLength > 40 && detail.ownerOverflow <= 1 &&
      detail.headOverflow <= 1 && detail.docOverflow <= 1;
    return { ok, detail };
  })()`, 't-header-strip.png'],

  ['(a) the panel scrolls on its own to its last thread', `(async () => {
    const { doc, gut, sleep, visibleIn } = __rc; __rc.reset(); await sleep(300);
    const cards = [...gut.querySelectorAll('.thread')].filter(c => !c.hidden);
    const last = cards[cards.length - 1], docBefore = doc.scrollTop;
    gut.scrollTop = gut.scrollHeight; await sleep(300);
    const detail = { cards: cards.length, scrollH: gut.scrollHeight, clientH: gut.clientHeight,
      lastVisible: visibleIn(gut, last), docMoved: doc.scrollTop !== docBefore, winY: window.scrollY };
    return { ok: detail.scrollH > detail.clientH + 50 && detail.lastVisible && !detail.docMoved
                 && detail.winY === 0, detail };
  })()`, 'a-panel-scrolled.png'],

  ['(b) clicking a highlight centres its card in the panel', `(async () => {
    const { doc, gut, sleep, frac, cardOf, visibleIn, sec } = __rc; __rc.reset();
    const hls = sec(${P}).querySelectorAll('.hl');
    const hl = hls[hls.length - 1];
    if (!hl) return { ok: false, detail: 'no primary highlight in the fixture' };
    const card = cardOf(hl);
    gut.scrollTop = 0; hl.scrollIntoView({ block: 'center' }); await sleep(300);
    const gutBefore = gut.scrollTop, docBefore = doc.scrollTop;
    hl.click(); await sleep(450);
    const flashed = card.classList.contains('flash');
    await sleep(800);
    const f = frac(gut, card);
    // At the scroll ceiling a card cannot be centred; then it must at least be visible.
    const atMax = Math.abs(gut.scrollTop - (gut.scrollHeight - gut.clientHeight)) < 2;
    const detail = { flashed, frac: +f.toFixed(2), atMax, gutBefore, gutAfter: gut.scrollTop,
                     docMoved: Math.abs(doc.scrollTop - docBefore) >= 2 };
    return { ok: flashed && gut.scrollTop !== gutBefore
                 && ((f > 0.3 && f < 0.7) || (atMax && visibleIn(gut, card)))
                 && !detail.docMoved, detail };
  })()`, 'b-highlight-click.png'],

  ['(c) clicking a card scrolls the document to its highlight', `(async () => {
    const { doc, gut, sleep, frac, hlsOf, group } = __rc; __rc.reset();
    const card = [...group(${S}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    if (!card) return { ok: false, detail: 'no anchored secondary card in the fixture' };
    const hl = hlsOf(card)[0];
    doc.scrollTop = doc.scrollHeight; await sleep(300);
    const gutBefore = gut.scrollTop;
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = hl.classList.contains('flash');
    await __rc.settle(doc);
    const f = frac(doc, hl);
    const detail = { flashed, frac: +f.toFixed(2), gutMoved: Math.abs(gut.scrollTop - gutBefore) >= 2 };
    return { ok: flashed && f > 0.3 && f < 0.7 && !detail.gutMoved, detail };
  })()`, 'c-card-click.png'],

  ['(d) clicking a card in a collapsed item expands it and scrolls', `(async () => {
    const { doc, sleep, visibleIn, hlsOf, sec, group } = __rc; __rc.reset(); await sleep(200);
    const s = sec(${P});
    s.querySelector('.item-head').click(); await sleep(200);
    const collapsedFirst = s.classList.contains('collapsed');
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    card.querySelector('.thread-head').click(); await sleep(1300);
    const detail = { collapsedFirst, expanded: !s.classList.contains('collapsed'),
                     hlVisible: visibleIn(doc, hlsOf(card)[0]) };
    return { ok: detail.collapsedFirst && detail.expanded && detail.hlVisible, detail };
  })()`, null],

  ['(e) the in-view marker follows the document, the panel stays put', `(async () => {
    const { doc, gut, sleep, hlsOf, group } = __rc; __rc.reset(); await sleep(200);
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    const gutBefore = gut.scrollTop;
    hlsOf(card)[0].scrollIntoView({ block: 'center' }); await sleep(400);
    const onWhenVisible = card.classList.contains('in-view');
    doc.scrollTop = 0; await sleep(400);
    const offWhenAway = !card.classList.contains('in-view');
    const detail = { onWhenVisible, offWhenAway, gutMoved: gut.scrollTop !== gutBefore };
    return { ok: onWhenVisible && offWhenAway && !detail.gutMoved, detail };
  })()`, null],

  ['(f) a new comment opens in document order, focused and visible', `(async () => {
    const { gut, sleep, visibleIn, ord, hlsOf, sec, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const s = sec(${P});
    const hlOrds = [...s.querySelectorAll('.hl')].map(h => ord(h.closest('[data-pid]').dataset.pid));
    const lo = Math.min(...hlOrds), hi = Math.max(...hlOrds);
    const target = [...s.querySelectorAll('.prose > p[data-pid]')].find(p => {
      const o = ord(p.dataset.pid);
      return o > lo && o < hi && !p.querySelector('.hl, .math') && p.textContent.trim().length > 40;
    });
    if (!target) return { ok: false, detail: 'no plain paragraph between the primary highlights' };
    target.scrollIntoView({ block: 'center' }); await sleep(200);
    const tn = [...target.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tn) return { ok: false, detail: 'target paragraph has no leading text node' };
    const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 15);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    const btn = document.getElementById('comment-button');
    const btnShown = !btn.hidden;
    const btnNearSel = Math.abs(btn.getBoundingClientRect().top - (r.getBoundingClientRect().bottom + 6)) < 3;
    btn.click(); await sleep(900);
    const draft = gut.querySelector('.thread.draft');
    if (!draft) return { ok: false, detail: { btnShown, btnNearSel, draft: 'none' } };
    const ordOf = c => {
      if (c === draft) return ord(target.dataset.pid);
      const h = hlsOf(c)[0];
      return h ? ord(h.closest('[data-pid]').dataset.pid) : ord(anchorOf(c).pid);
    };
    const seq = [...draft.closest('.thread-group').querySelectorAll('.thread')]
      .filter(c => !c.hidden).map(ordOf);
    const inOrder = seq.every((v, i) => i === 0 || seq[i - 1] <= v);
    const focused = document.activeElement === draft.querySelector('textarea');
    const visible = visibleIn(gut, draft);
    draft.querySelector('.cancel').click(); await sleep(100);   // NEVER Save
    const cancelled = !gut.querySelector('.thread.draft');
    const detail = { btnShown, btnNearSel, seq: seq.map(String), inOrder, focused, visible, cancelled };
    return { ok: btnShown && btnNearSel && inOrder && focused && visible && cancelled, detail };
  })()`, null],

  ['(j) an orphan card says so, and a click goes to the item head', `(async () => {
    const { doc, sleep, visibleIn, group } = __rc; __rc.reset(); await sleep(200);
    const card = group(${P}).querySelector('.thread.orphan');
    if (!card) return { ok: false, detail: 'no orphan card in the fixture' };
    const target = document.querySelector(
      'section.doc-item[data-address="reviewer/' + ${P} + '"] .item-head');
    if (!target) return { ok: false, detail: 'no item head' };
    const note = card.dataset.note || '';
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = target.classList.contains('flash');
    await sleep(900);
    const detail = { note, flashed, visible: visibleIn(doc, target) };
    return { ok: note.startsWith('text not found') && flashed && detail.visible, detail };
  })()`, null],

  ['(k) a paragraph-level card click scrolls to its paragraph', `(async () => {
    const { doc, sleep, visibleIn, group, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => {
      if (c.classList.contains('draft')) return false;
      const a = anchorOf(c);
      return a && a.pid && !a.quote;
    });
    if (!card) return { ok: false, detail: 'no paragraph-level card in the fixture' };
    const target = document.querySelector('[data-pid="' + anchorOf(card).pid + '"]');
    if (!target) return { ok: false, detail: 'no paragraph element for ' + anchorOf(card).pid };
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = target.classList.contains('flash');
    await sleep(900);
    const detail = { flashed, visible: visibleIn(doc, target) };
    return { ok: flashed && detail.visible, detail };
  })()`, null],

  ['(l) a resolved highlight shows only while its card does, and clicking it finds the card', `(async () => {
    const { gut, sleep, visibleIn, cardOf, sec } = __rc; __rc.reset(); await sleep(200);
    const hl = sec(${S}).querySelector('.resolved[data-thread-id]');
    if (!hl) return { ok: false, detail: 'no resolved highlight in the secondary item' };
    const look = () => { const s = getComputedStyle(hl);
      return { hl: hl.matches('.hl'), painted: s.backgroundColor !== 'rgba(0, 0, 0, 0)' ||
               s.borderBottomStyle !== 'none', pointer: s.cursor === 'pointer' }; };
    const card = cardOf(hl);
    if (!card) return { ok: false, detail: 'no card for the resolved highlight' };
    const hiddenBefore = card.hidden, off = look();
    hl.click(); await sleep(450);
    const inert = card.hidden;
    const toggle = card.parentNode.querySelector('.show-resolved[data-for="resolved"]');
    toggle.click(); await sleep(100);
    const on = look();
    hl.click(); await sleep(450);
    const flashed = card.classList.contains('flash');
    await sleep(900);
    const detail = { hiddenBefore, off, inert, on, hiddenAfter: card.hidden, flashed,
                     visible: visibleIn(gut, card) };
    toggle.click(); await sleep(100);
    detail.offAgain = look();
    const plain = (l) => !l.hl && !l.painted && !l.pointer;
    return { ok: hiddenBefore && plain(off) && inert && on.hl && on.painted && on.pointer &&
             !detail.hiddenAfter && flashed && detail.visible && plain(detail.offAgain), detail };
  })()`, null],

  ['(m) a drag-selection over a highlight does not move the panel (a plain click still does)', `(async () => {
    const { gut, sleep, sec } = __rc; __rc.reset(); await sleep(200);
    const hl = sec(${P}).querySelector('.hl');
    if (!hl) return { ok: false, detail: 'no primary highlight' };
    const tn = [...hl.childNodes].find(n => n.nodeType === 3 && n.nodeValue.length > 1);
    if (!tn) return { ok: false, detail: 'no text node inside the highlight' };
    const r = document.createRange();
    r.setStart(tn, 0); r.setEnd(tn, Math.min(2, tn.nodeValue.length));
    getSelection().removeAllRanges(); getSelection().addRange(r);
    gut.scrollTop = gut.scrollHeight; await sleep(200);
    const gutBefore = gut.scrollTop;
    hl.click(); await sleep(300);
    const gutAfterDrag = gut.scrollTop;
    const dragGuardOk = gutAfterDrag === gutBefore;
    getSelection().removeAllRanges();
    hl.click(); await sleep(450);
    const gutAfterPlain = gut.scrollTop;
    const positiveControlOk = gutAfterPlain !== gutAfterDrag;
    const detail = { gutBefore, gutAfterDrag, gutAfterPlain, dragGuardOk, positiveControlOk };
    return { ok: dragGuardOk && positiveControlOk, detail };
  })()`, null],

  ['(n) an open draft keeps its target, survives a stray dblclick, refuses a second draft, and posts to the right target', `(async () => {
    const { gut, sleep, sec } = __rc; __rc.reset(); await sleep(200);
    const plain = s => [...s.querySelectorAll('.prose > p[data-pid]')]
      .filter(p => !p.querySelector('.hl, .math') && p.textContent.trim().length > 40);
    const pP = plain(sec(${P}))[0];
    if (!pP) return { ok: false, detail: 'no plain primary paragraph' };
    const tnP = [...pP.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tnP) return { ok: false, detail: 'primary paragraph has no text node' };
    let r = document.createRange(); r.setStart(tnP, 0); r.setEnd(tnP, 15);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    const btn = document.getElementById('comment-button');
    if (btn.hidden) return { ok: false, detail: 'comment button not shown for the primary selection' };
    btn.click(); await sleep(300);
    const draft = gut.querySelector('.thread.draft');
    if (!draft) return { ok: false, detail: 'draft did not open' };
    const typed = 'a note that must survive a stray selection';
    draft.querySelector('textarea').value = typed;
    const primaryAddress = 'reviewer/' + ${P};

    const pSs = plain(sec(${S}));
    if (!pSs.length) return { ok: false, detail: 'no plain secondary paragraph' };
    const tnS = [...pSs[0].childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tnS) return { ok: false, detail: 'secondary paragraph has no text node' };
    r = document.createRange(); r.setStart(tnS, 0); r.setEnd(tnS, 12);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));   // replaces the pending target

    const pS2 = pSs.length > 1 ? pSs[1] : pSs[0];
    pS2.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
    await sleep(200);
    const afterDblclick = gut.querySelectorAll('.thread.draft');
    const dc = afterDblclick.length === 1 ? afterDblclick[0] : null;
    const dblclickOk = afterDblclick.length === 1 &&
      !!(dc && dc.closest('.thread-group[data-address="' + primaryAddress + '"]')) &&
      dc.querySelector('textarea').value === typed &&
      dc.dataset.address === primaryAddress && dc.dataset.targetPid === pP.dataset.pid &&
      !document.querySelector('.toast');

    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    if (btn.hidden) return { ok: false, detail: 'comment button not shown for the second secondary selection' };
    btn.click(); await sleep(200);
    const afterButton = gut.querySelectorAll('.thread.draft');
    const only = afterButton.length === 1 ? afterButton[0] : null;
    const toastEl = document.querySelector('.toast');
    const refusalOk = afterButton.length === 1 &&
      !!(only && only.closest('.thread-group[data-address="' + primaryAddress + '"]')) &&
      only.querySelector('textarea').value === typed &&
      only.dataset.address === primaryAddress && only.dataset.targetPid === pP.dataset.pid &&
      !!toastEl && toastEl.textContent === 'Finish or cancel the open comment first.';

    const detail = { dblclickOk, afterDblclickCount: afterDblclick.length, refusalOk,
      afterButtonCount: afterButton.length, toastText: toastEl ? toastEl.textContent : null,
      expectedPid: pP.dataset.pid };
    if (!only) return { ok: false, detail };

    // Save with a stubbed fetch answering 409: the post body must name the draft's own target,
    // and the page must not reload (never navigate away mid-check, never write).
    const realFetch = window.fetch;
    let posted = null;
    window.fetch = function (u, init) {
      posted = JSON.parse(init.body);
      return Promise.resolve({ status: 409, ok: false, json: function () { return Promise.resolve({}); } });
    };
    only.querySelector('.save').click();
    await sleep(200);
    window.fetch = realFetch;
    only.querySelector('.cancel').click();
    detail.posted = posted;
    const postOk = !!posted && posted.target === primaryAddress && posted.anchor.pid === pP.dataset.pid;
    return { ok: dblclickOk && refusalOk && postOk, detail };
  })()`, null],
];

/* (g) runs after the viewport is narrowed. */
const NARROW_CHECK = ['(g) under 760 px: one column, a card click scrolls the window', `(async () => {
  const { gut, sleep, hlsOf } = __rc; __rc.reset(); await sleep(300);
  const cols = getComputedStyle(document.getElementById('app')).gridTemplateColumns.split(' ').length;
  const gutOverflow = getComputedStyle(gut).overflowY;
  window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' }); await sleep(200);
  const card = [...gut.querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
  card.querySelector('.thread-head').click(); await sleep(1300);
  const r = hlsOf(card)[0].getBoundingClientRect();
  const detail = { cols, gutOverflow, hlInViewport: r.top >= 0 && r.bottom <= innerHeight };
  return { ok: cols === 1 && gutOverflow === 'visible' && detail.hlInViewport, detail };
})()`, 'g-narrow.png'];

/* Real input via Input.dispatchMouseEvent: a script .click() skips mousedown/mouseup, and a
   real mousedown on a button collapses the text selection unless the page prevents it. */
async function checkRealMouseComment(cdp, report) {
  const name = '(o) real mouse: drag-select, then click Comment';
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const coords = await evaluate(cdp, `(() => {
      const p = [...__rc.sec(${P}).querySelectorAll('.prose > p[data-pid]')]
        .find(el => !el.querySelector('.hl, .math') && el.textContent.trim().length > 40);
      if (!p) return null;
      p.scrollIntoView({ block: 'center' });
      const tn = [...p.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 30);
      if (!tn) return null;
      const r1 = document.createRange(); r1.setStart(tn, 0); r1.setEnd(tn, 1);
      const r2 = document.createRange(); r2.setStart(tn, 24); r2.setEnd(tn, 25);
      const b1 = r1.getBoundingClientRect(), b2 = r2.getBoundingClientRect();
      return { x1: b1.left + 1, y1: b1.top + b1.height / 2, x2: b2.right - 1, y2: b2.top + b2.height / 2 };
    })()`);
    if (!coords) { report(name, { ok: false, detail: 'no plain primary paragraph/text node' }); return; }
    await sleep(250);
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: coords.x1, y: coords.y1, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: coords.x2, y: coords.y2, button: 'left', buttons: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: coords.x2, y: coords.y2, button: 'left', buttons: 1, clickCount: 1 });
    await sleep(300);
    const btnRect = await evaluate(cdp, `(() => {
      const btn = document.getElementById('comment-button');
      if (btn.hidden) return null;
      const r = btn.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })()`);
    if (!btnRect) { report(name, { ok: false, detail: 'comment button not shown after drag-select' }); return; }
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(400);
    const res = await evaluate(cdp, `(() => {
      const draft = document.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'no draft card opened' };
      const header = draft.querySelector('.thread-head').textContent;
      const quoteNonEmpty = header.indexOf('\\u00b7') !== -1;   // "¶N · “quote”" vs bare "¶N"
      const focused = document.activeElement === draft.querySelector('textarea');
      const detail = { header, quoteNonEmpty, focused };
      draft.querySelector('.cancel').click();
      return { ok: focused && quoteNonEmpty, detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkRealMouseCardClick(cdp, report) {
  const name = '(p) real mouse: clicking a card scrolls the document';
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const setup = await evaluate(cdp, `(() => {
      const { doc, gut, hlsOf, group } = __rc;
      const card = [...group(${S}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
      if (!card) return null;
      window.__rcCard = card;
      doc.scrollTop = doc.scrollHeight;
      card.scrollIntoView({ block: 'center' });   // real coordinates need it on screen
      const gutBefore = gut.scrollTop;
      const r = card.querySelector('.thread-head').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, gutBefore };
    })()`);
    if (!setup) { report(name, { ok: false, detail: 'no anchored secondary card in the fixture' }); return; }
    await sleep(300);
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: setup.x, y: setup.y, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: setup.x, y: setup.y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(450);
    const flashed = await evaluate(cdp, `__rc.hlsOf(window.__rcCard)[0].classList.contains('flash')`);
    await evaluate(cdp, `__rc.settle(__rc.doc)`);
    const res = await evaluate(cdp, `(() => {
      const { doc, gut, frac, hlsOf } = __rc;
      const f = frac(doc, hlsOf(window.__rcCard)[0]);
      return { detail: { frac: +f.toFixed(2), gutMoved: Math.abs(gut.scrollTop - (${setup.gutBefore})) >= 2 } };
    })()`);
    res.detail.flashed = flashed;
    res.ok = flashed && res.detail.frac > 0.3 && res.detail.frac < 0.7 && !res.detail.gutMoved;
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* The window never scrolls in the wide layout and Chromium restores only the window's scroll
   on reload, so the shell saves and restores every pane itself. */
async function checkReload(cdp, report, name, withItemInUrl) {
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const before = await evaluate(cdp, `(() => {
      const { doc, gut } = __rc;
      if (${withItemInUrl}) history.replaceState(null, '', location.pathname + location.search + '#/reviewer/' + ${S});
      const toc = document.querySelector('nav.toc');
      // A short panel (few threads) cannot hold 1500 px; ask for one it can hold.
      doc.scrollTop = 3000;
      gut.scrollTop = Math.min(1500, Math.floor((gut.scrollHeight - gut.clientHeight) / 2));
      if (toc) toc.scrollTop = 0;
      return { doc: doc.scrollTop, gut: gut.scrollTop, toc: toc ? toc.scrollTop : null, hash: location.hash };
    })()`);
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const after = await evaluate(cdp, `(() => {
      const { doc, gut } = __rc;
      const toc = document.querySelector('nav.toc');
      return { doc: doc.scrollTop, gut: gut.scrollTop, toc: toc ? toc.scrollTop : null, hash: location.hash };
    })()`);
    const within = (a, b) => Math.abs(a - b) <= 2;
    const nonVacuous = before.doc > 100 && before.gut > 100;
    const ok = nonVacuous && within(after.doc, before.doc) && within(after.gut, before.gut) &&
      (before.toc === null || within(after.toc, before.toc));
    report(name, { ok, detail: { before, after } });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Typed text in an open draft or reply box must survive a 409, a reload, and navigating away
   and back -- it is persisted to sessionStorage on every keystroke and restored after the
   next render. These never click a real Save: the draft check stubs fetch to answer 409 (same
   pattern as check (n) above), and the reply check never attempts a save at all. */
async function checkDraftPersistsAcrossReload(cdp, report) {
  const name = '(q) typed draft text survives a forced 409, then a reload';
  const TYPED = 'draft text that must survive a reload';
  try {
    const setup = await evaluate(cdp, `(async () => {
      const { sec, sleep } = __rc; __rc.reset(); await sleep(200);
      const plain = [...sec(${P}).querySelectorAll('.prose > p[data-pid]')]
        .find(p => !p.querySelector('.hl, .math') && p.textContent.trim().length > 40);
      if (!plain) return { ok: false, detail: 'no plain primary paragraph' };
      const tn = [...plain.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
      if (!tn) return { ok: false, detail: 'no text node' };
      const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 15);
      getSelection().removeAllRanges(); getSelection().addRange(r);
      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
      const btn = document.getElementById('comment-button');
      if (btn.hidden) return { ok: false, detail: 'comment button not shown' };
      btn.click(); await sleep(300);
      const draft = document.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'draft did not open' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      const realFetch = window.fetch;
      window.fetch = () => Promise.resolve({ status: 409, ok: false, json: () => Promise.resolve({}) });
      draft.querySelector('.save').click();
      await sleep(300);
      window.fetch = realFetch;
      return { ok: true };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const after = await evaluate(cdp, `(() => {
      const draft = document.querySelector('.thread.draft');
      return { hasDraft: !!draft, text: draft ? draft.querySelector('textarea').value : null };
    })()`);
    const ok = after.hasDraft && after.text === TYPED;
    if (after.hasDraft) {
      await evaluate(cdp, `(() => { document.querySelector('.thread.draft .cancel').click(); return true; })()`);
    }
    report(name, { ok, detail: after });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkReplyPersistsAcrossReload(cdp, report) {
  const name = '(r) typed reply text survives a reload';
  const TYPED = 'reply text that must survive a reload';
  try {
    const setup = await evaluate(cdp, `(async () => {
      const { sleep, hlsOf, group } = __rc; __rc.reset(); await sleep(200);
      const card = [...group(${S}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
      if (!card) return { ok: false, detail: 'no anchored secondary card' };
      const btn = card.querySelector('.thread-actions .reply');
      if (!btn) return { ok: false, detail: 'no reply button' };
      btn.click(); await sleep(150);
      const ta = card.querySelector('.reply-box textarea');
      if (!ta) return { ok: false, detail: 'reply box did not open' };
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, threadId: card.dataset.threadId };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const after = await evaluate(cdp, `(() => {
      const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(${JSON.stringify(setup.threadId)}) + '"]');
      const box = card ? card.querySelector('.reply-box textarea') : null;
      return { hasBox: !!box, text: box ? box.value : null };
    })()`);
    const ok = after.hasBox && after.text === TYPED;
    report(name, { ok, detail: after });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkDraftSurvivesNavigatingAway(cdp, report) {
  const name = '(s) navigating away and back keeps the draft text';
  const TYPED = 'draft text that must survive navigating away';
  try {
    const setup = await evaluate(cdp, `(async () => {
      const { sec, sleep } = __rc; __rc.reset(); await sleep(200);
      const plain = [...sec(${P}).querySelectorAll('.prose > p[data-pid]')]
        .find(p => !p.querySelector('.hl, .math') && p.textContent.trim().length > 40);
      if (!plain) return { ok: false, detail: 'no plain primary paragraph' };
      const tn = [...plain.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
      if (!tn) return { ok: false, detail: 'no text node' };
      const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 12);
      getSelection().removeAllRanges(); getSelection().addRange(r);
      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
      const btn = document.getElementById('comment-button');
      if (btn.hidden) return { ok: false, detail: 'comment button not shown' };
      btn.click(); await sleep(300);
      const draft = document.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'draft did not open' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await evaluate(cdp, `location.hash = '#/reviewer/' + ${S}`);
    await waitReady(cdp);
    await evaluate(cdp, `location.hash = '#/reviewer/' + ${P}`);
    await waitReady(cdp);
    await sleep(300);
    const after = await evaluate(cdp, `(() => {
      const draft = document.querySelector('.thread.draft');
      return { hasDraft: !!draft, text: draft ? draft.querySelector('textarea').value : null };
    })()`);
    const ok = after.hasDraft && after.text === TYPED;
    if (after.hasDraft) {
      await evaluate(cdp, `(() => { document.querySelector('.thread.draft .cancel').click(); return true; })()`);
    }
    report(name, { ok, detail: after });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* -------------------------------------------------------------- trusted-input Save checks
   The synthetic-event checks above (n, q, r, s) cannot see the "Leave site?" dialog bug: a
   script .click() and a synthetic Event carry no user activation, so a real browser never
   offers a beforeunload dialog for them, and save()'s post-success location.reload() sails
   through silently either way. Reproducing the bug -- and proving the fix -- needs a REAL
   keystroke (Input.insertText, which carries trusted-input semantics) and a REAL mouse click
   (Input.dispatchMouseEvent) on Save, with Page.javascriptDialogOpening watched and answered so
   a still-broken build cannot hang the run. These checks perform a REAL save -- safe here since
   run_check.py always points this file at a throwaway copy, never a real project. */

/* Drag-select a plain paragraph, real-click the Comment button, real-click into the resulting
   draft's textarea, then Input.insertText `typed` into it. Returns {ok, detail} on failure, or
   {ok: true, saveX, saveY} (the Save button's centre, for a later real click) on success. */
async function openTrustedDraft(cdp, typed) {
  await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
  const coords = await evaluate(cdp, `(() => {
    // Only .math is excluded here, not .hl: a real draft this project already saved (checks u,
    // v and w each save one for real) paints a highlight over the substring it selected, and a
    // real document's plain-paragraph supply is finite -- excluding any paragraph that has an
    // .hl *anywhere* in it exhausts that supply after 1-2 real saves on a short section. The
    // per-text-node scan below only ever picks a direct text-node CHILD of the paragraph, which
    // is structurally never inside an .hl span (surroundContents() splits the original text
    // node around the highlighted run, leaving the untouched remainder as a sibling text node)
    // or a .math span, so this stays exactly as safe as the stricter check for what it actually
    // needs -- a plain run of real text to select from -- while surviving reuse of the same
    // paragraph by several checks in one run.
    const candidates = [...__rc.sec(${P}).querySelectorAll('.prose > p[data-pid]')]
      .filter(el => !el.querySelector('.math') && el.textContent.trim().length > 40);
    let p = null, tn = null;
    for (const cand of candidates) {
      const found = [...cand.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 30);
      if (found) { p = cand; tn = found; break; }
    }
    if (!p || !tn) return null;
    p.scrollIntoView({ block: 'center' });
    const r1 = document.createRange(); r1.setStart(tn, 0); r1.setEnd(tn, 1);
    const r2 = document.createRange(); r2.setStart(tn, 24); r2.setEnd(tn, 25);
    const b1 = r1.getBoundingClientRect(), b2 = r2.getBoundingClientRect();
    return { x1: b1.left + 1, y1: b1.top + b1.height / 2, x2: b2.right - 1, y2: b2.top + b2.height / 2 };
  })()`);
  if (!coords) return { ok: false, detail: 'no plain primary paragraph/text node' };
  await sleep(250);
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: coords.x1, y: coords.y1, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: coords.x2, y: coords.y2, button: 'left', buttons: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: coords.x2, y: coords.y2, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(300);
  const btnRect = await evaluate(cdp, `(() => {
    const btn = document.getElementById('comment-button');
    if (btn.hidden) return null;
    const r = btn.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  })()`);
  if (!btnRect) return { ok: false, detail: 'comment button not shown after drag-select' };
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 0, clickCount: 1 });
  await sleep(300);
  const taRect = await evaluate(cdp, `(() => {
    const draft = document.querySelector('.thread.draft');
    if (!draft) return null;
    const r = draft.querySelector('textarea').getBoundingClientRect();
    return { x: r.left + 10, y: r.top + 10 };
  })()`);
  if (!taRect) return { ok: false, detail: 'draft did not open' };
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: taRect.x, y: taRect.y, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: taRect.x, y: taRect.y, button: 'left', buttons: 0, clickCount: 1 });
  await sleep(150);
  const focused = await evaluate(cdp,
    `document.activeElement === document.querySelector('.thread.draft textarea')`);
  if (!focused) return { ok: false, detail: 'the real click did not focus the draft textarea' };
  await cdp.send('Input.insertText', { text: typed });
  await sleep(250);
  const after = await evaluate(cdp, `(() => {
    const draft = document.querySelector('.thread.draft');
    const r = draft.querySelector('.save').getBoundingClientRect();
    return { value: draft.querySelector('textarea').value, saveX: r.left + r.width / 2, saveY: r.top + r.height / 2 };
  })()`);
  if (after.value !== typed) {
    return { ok: false, detail: 'trusted input did not land in the textarea: ' + JSON.stringify(after.value) };
  }
  return { ok: true, saveX: after.saveX, saveY: after.saveY };
}

async function clickReal(cdp, x, y) {
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
}

/* Threads on `address` (page-relative, e.g. "reviewer/03") whose last entry's text is exactly
   `text` -- run via a real fetch from the page after a reload, so it reads whatever the server
   actually has on disk right now (not the pre-reload in-memory render). */
async function countThreadsWithText(cdp, address, text) {
  return evaluate(cdp, `(async () => {
    const res = await fetch('/api/threads?target=' + encodeURIComponent(${JSON.stringify(address)}));
    const data = await res.json();
    return data.threads.filter(t => t.address === ${JSON.stringify(address)} &&
      t.entries.length && t.entries[t.entries.length - 1].text === ${JSON.stringify(text)}).length;
  })()`);
}

/* Watches for a beforeunload/confirm dialog for the duration of `fn(dialogs)` and answers any
   that appear (accept, so a still-broken build's "Leave site?" does not hang the run forever).
   `dialogs` records every one seen, by type and message. */
async function withDialogWatch(cdp, fn) {
  const dialogs = [];
  const onDialog = (params) => {
    dialogs.push({ type: params.type, message: params.message });
    cdp.send('Page.handleJavaScriptDialog', { accept: true }).catch(() => {});
  };
  cdp.on('Page.javascriptDialogOpening', onDialog);
  const detail = await fn(dialogs);
  return Object.assign({ dialogs }, detail);
}

async function checkTrustedSaveNoDialogNoDuplicate(cdp, report) {
  const name = '(u) a trusted Save reloads without a beforeunload dialog and writes exactly one thread';
  const TYPED = 'a trusted-input comment that must be saved exactly once (check u)';
  try {
    const result = await withDialogWatch(cdp, async (dialogs) => {
      const opened = await openTrustedDraft(cdp, TYPED);
      if (!opened.ok) return opened;
      const loaded = new Promise((res) => cdp.on('Page.loadEventFired', res));
      await clickReal(cdp, opened.saveX, opened.saveY);
      await withTimeout(loaded, 8000, 'the post-save reload');
      await waitReady(cdp);
      await sleep(300);
      await evaluate(cdp, HELPERS);
      const matchingThreads = await countThreadsWithText(cdp, 'reviewer/' + primary, TYPED);
      return { ok: dialogs.length === 0 && matchingThreads === 1, matchingThreads };
    });
    report(name, { ok: result.ok, detail: { dialogs: result.dialogs.length, matchingThreads: result.matchingThreads } });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkDoubleClickSaveWritesExactlyOnce(cdp, report) {
  const name = '(v) double-clicking Save (real mouse) posts exactly once -- no duplicate thread';
  const TYPED = 'a trusted-input comment for the double-click Save check (check v)';
  try {
    const result = await withDialogWatch(cdp, async (dialogs) => {
      const opened = await openTrustedDraft(cdp, TYPED);
      if (!opened.ok) return opened;
      const loaded = new Promise((res) => cdp.on('Page.loadEventFired', res));
      // A real double-click: two full press/release sequences at the same point, back to back,
      // with no synthetic help from the page -- the in-flight guard (Save disabled on the first
      // click, before either awaits anything) is what has to make this safe, not timing luck.
      await clickReal(cdp, opened.saveX, opened.saveY);
      await clickReal(cdp, opened.saveX, opened.saveY);
      await withTimeout(loaded, 8000, 'the post-save reload');
      await waitReady(cdp);
      await sleep(300);
      await evaluate(cdp, HELPERS);
      const matchingThreads = await countThreadsWithText(cdp, 'reviewer/' + primary, TYPED);
      return { ok: dialogs.length === 0 && matchingThreads === 1, matchingThreads };
    });
    report(name, { ok: result.ok, detail: { dialogs: result.dialogs.length, matchingThreads: result.matchingThreads } });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Item 5.9: the create-409-retry success path (a stale sha refreshed and retried once) is
   otherwise untested -- check (n) only ever sees repeated 409s, never a retry that succeeds.
   Forces a real, out-of-band write via thread_helper.py between opening the draft (which
   captures the target's THEN-current sha) and clicking Save, so the save's own sha is stale by
   the time it posts for real: server 409 -> refreshSha() -> retry -> success -> reload. */
async function checkCreateRetrySucceedsPostingExactlyOnce(cdp, report) {
  const name = '(w) a stale create-sha 409 refreshes and retries, posting exactly once';
  const TYPED = 'trusted text for the create-retry-success check (check w)';
  try {
    const setup = await evaluate(cdp, `(async () => {
      const { sec, sleep } = __rc; __rc.reset(); await sleep(200);
      // Only .math is excluded (not .hl) and every candidate paragraph is tried, not just the
      // first -- checks (u) and (v) already saved real comments earlier in this run, painting a
      // highlight over the text each one selected, so requiring a paragraph with NO .hl
      // anywhere exhausts a short real section's supply of plain paragraphs by the time this
      // check runs. See openTrustedDraft's own comment for why dropping .hl is still safe.
      const candidates = [...sec(${P}).querySelectorAll('.prose > p[data-pid]')]
        .filter(p => !p.querySelector('.math') && p.textContent.trim().length > 40);
      let plain = null, tn = null;
      for (const cand of candidates) {
        const found = [...cand.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
        if (found) { plain = cand; tn = found; break; }
      }
      if (!plain || !tn) return { ok: false, detail: 'no plain primary paragraph' };
      const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 15);
      getSelection().removeAllRanges(); getSelection().addRange(r);
      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
      const btn = document.getElementById('comment-button');
      if (btn.hidden) return { ok: false, detail: 'comment button not shown' };
      btn.click(); await sleep(300);
      const draft = document.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'draft did not open' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    // Out-of-band write, a separate process entirely: changes reviewer/<primary>'s sha on disk
    // while the open draft above still holds the sha it read when the page last loaded.
    await runThreadHelper(['create', projectDir, 'reviewer/' + primary,
      'an out-of-band comment (check w)']);
    const loaded = new Promise((res) => cdp.on('Page.loadEventFired', res));
    await evaluate(cdp, `document.querySelector('.thread.draft .save').click()`);
    await withTimeout(loaded, 8000, 'the post-retry reload');
    await waitReady(cdp);
    await sleep(300);
    await evaluate(cdp, HELPERS);
    const matchingThreads = await countThreadsWithText(cdp, 'reviewer/' + primary, TYPED);
    report(name, { ok: matchingThreads === 1, detail: { matchingThreads } });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Item 2: a reply is persisted as {address, header, text}, keyed by thread id -- but a hand
   archive (allowed at any time per the agent guide) renumbers every later thread's id, so the
   id a reply was typed under can come to name a completely different thread after a reload.
   This must never land the text on that different thread; it must show as a visible "unsent
   reply" (with Copy/Discard) instead, and stay in storage until Discarded. Uses
   thread_helper.py to archive the secondary item's FIRST thread for real, between typing and
   reloading -- exactly what "moved to an archive file by hand" means. */
async function checkArchivedReplyBecomesUnsentThenDiscardable(cdp, report) {
  const name = '(x) a reply whose thread got archived away restores as an unsent notice, not misplaced';
  const TYPED = 'a reply that must not land on the wrong thread after archiving (check x)';
  let phase = 'settle';
  try {
    await ensureSettled(cdp);
    phase = 'setup';
    const setup = await evaluate(cdp, `(async () => {
      const { sleep } = __rc; __rc.reset(); await sleep(200);
      const res = await fetch('/api/threads?target=' + encodeURIComponent('reviewer/' + ${S}));
      const data = await res.json();
      const target = data.threads.find(t => t.address === 'reviewer/' + ${S} && t.thread_id.endsWith('#0'));
      if (!target) return { ok: false, detail: 'no thread #0 for the secondary item' };
      const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(target.thread_id) + '"]');
      if (!card) return { ok: false, detail: 'no card for thread #0' };
      if (card.hidden) {
        const toggle = card.parentNode.querySelector('.show-resolved');
        if (toggle) toggle.click();
      }
      const btn = card.querySelector('.thread-actions .reply');
      if (!btn) return { ok: false, detail: 'no reply button on thread #0' };
      btn.click(); await sleep(150);
      const ta = card.querySelector('.reply-box textarea');
      if (!ta) return { ok: false, detail: 'reply box did not open' };
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, threadId: target.thread_id, header: target.header };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    // Out-of-band edit: moves thread #0 (the one just replied to) to an archive file, so every
    // remaining thread's id shifts down by one -- #0 now names what used to be #1.
    phase = 'archive-first';
    await runThreadHelper(['archive-first', projectDir, 'reviewer/' + secondary]);
    phase = 'reload-after-archive';
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    phase = 'read-after-archive';
    const afterArchive = await evaluate(cdp, `(() => {
      const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(${JSON.stringify(setup.threadId)}) + '"]');
      const box = card ? card.querySelector('.reply-box textarea') : null;
      // Matched by content, not "the first .unsent-reply on the page": a real project can carry
      // an unrelated unsent notice from an earlier check's own leftover session-storage entry
      // (e.g. check (r) types a reply and never discards it -- an out-of-band archive on this
      // same secondary item, like the one this check just ran, can legitimately orphan THAT
      // reply too, which is correct app behaviour, not this check's business).
      const notices = [...document.querySelectorAll('.unsent-reply')];
      const matchingNotice = notices.find(d => d.textContent.indexOf(${JSON.stringify(TYPED)}) !== -1);
      return {
        cardHeader: card ? card.querySelector('.thread-head').textContent : null,
        cardHasTypedBox: !!box && box.value === ${JSON.stringify(TYPED)},
        matchingNoticeShown: !!matchingNotice,
        totalNotices: notices.length,
      };
    })()`);
    const misplaced = afterArchive.cardHasTypedBox;
    const shownAsUnsent = afterArchive.matchingNoticeShown;
    const headerChanged = afterArchive.cardHeader !== setup.header;
    if (misplaced || !shownAsUnsent || !headerChanged) {
      report(name, { ok: false, detail: Object.assign({ step: 'after-archive', headerChanged }, afterArchive) });
      return;
    }
    // Discard, then reload again: it must not come back.
    phase = 'click-discard';
    await evaluate(cdp, `(() => {
      const notice = [...document.querySelectorAll('.unsent-reply')].find(
        d => d.textContent.indexOf(${JSON.stringify(TYPED)}) !== -1);
      if (!notice) throw new Error('no unsent-reply notice with the typed text was found');
      const btn = notice.querySelector('button:last-child');
      if (!btn) throw new Error('no button in the unsent-reply notice');
      btn.click();
      return true;
    })()`);
    phase = 'reload-after-discard';
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    phase = 'read-after-discard';
    const afterDiscard = await evaluate(cdp, `(() => {
      const bodyText = document.body.textContent;
      const notices = [...document.querySelectorAll('.unsent-reply')];
      return {
        stillInBody: bodyText.indexOf(${JSON.stringify(TYPED)}) !== -1,
        // Specific to THIS check's own notice, same reasoning as after-archive above: another
        // unrelated .unsent-reply can legitimately still be on the page.
        matchingNoticeShown: notices.some(d => d.textContent.indexOf(${JSON.stringify(TYPED)}) !== -1),
        totalNotices: notices.length,
      };
    })()`);
    const ok = !afterDiscard.stillInBody && !afterDiscard.matchingNoticeShown;
    report(name, { ok, detail: Object.assign({ step: 'after-discard' }, afterDiscard) });
  } catch (e) {
    report(name, { ok: false, detail: 'phase=' + phase + ': ' + String(e) });
  }
}

/* The reply box's own Cancel button (distinct from the unsent-reply notice's Discard button
   above): clears the box and its stored text immediately, and it does not come back on a
   reload. Uses the primary item so it does not interact with the secondary item's archiving
   above. */
async function checkReplyCancelClearsStorage(cdp, report) {
  const name = '(y) a reply box\'s Cancel button clears it, and it does not return after a reload';
  const TYPED = 'a reply that must be discarded by Cancel and never come back (check y)';
  try {
    await ensureSettled(cdp);
    const result = await evaluate(cdp, `(async () => {
      const { hlsOf, group, sleep } = __rc; __rc.reset(); await sleep(200);
      const card = [...group(${P}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
      if (!card) return { ok: false, detail: 'no anchored primary card' };
      const btn = card.querySelector('.thread-actions .reply');
      if (!btn) return { ok: false, detail: 'no reply button' };
      btn.click(); await sleep(150);
      const ta = card.querySelector('.reply-box textarea');
      if (!ta) return { ok: false, detail: 'reply box did not open' };
      ta.value = ${JSON.stringify(TYPED)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      const cancel = card.querySelector('.reply-box .cancel');
      if (!cancel) return { ok: false, detail: 'no cancel button in the reply box' };
      cancel.click();
      const boxGoneImmediately = !card.querySelector('.reply-box');
      return { ok: true, boxGoneImmediately };
    })()`);
    if (!result.ok) { report(name, result); return; }
    if (!result.boxGoneImmediately) {
      report(name, { ok: false, detail: 'Cancel did not remove the reply box immediately' });
      return;
    }
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const after = await evaluate(cdp, `(() => ({
      stillInBody: document.body.textContent.indexOf(${JSON.stringify(TYPED)}) !== -1,
    }))()`);
    report(name, { ok: !after.stillInBody, detail: after });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* ---------------------------------------------------------- the home page and checkpoints
   These navigate by hash. go() clears body[data-ready] first, so waitReady() waits for the
   NEW render, and re-renders the current route when the hash is already the one wanted. A
   write re-renders through ctx.refresh(), which also sets data-ready again when it is done. */

async function go(cdp, hash) {
  await evaluate(cdp, `(() => {
    document.body.dataset.ready = '';
    if (location.hash === ${JSON.stringify(hash)}) window.dispatchEvent(new HashChangeEvent('hashchange'));
    else location.hash = ${JSON.stringify(hash)};
    return true;
  })()`);
  await waitReady(cdp);
  await sleep(200);
}

async function checkHome(cdp, report) {
  const name = '(2a) the home page renders the tiles, "Your turn", Activity and the reviewer card';
  try {
    await go(cdp, '#/');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.home .status-card'));
      const project = await (await fetch('/api/project')).json();
      const names = project.modules.map(m => m.name);
      const you = project.reviewer;
      const people = [you].concat(project.people.map(p => p.key).filter(k => k !== you));
      const detail = {
        tiles: [...document.querySelectorAll('.home-tiles .tile[data-person]')].map(t => t.dataset.person),
        cols: [...document.querySelectorAll('.status-card .owes-col')].map(c => c.dataset.person),
        youOpen: !!document.querySelector('.status-card div.owes-col[data-person="' + you + '"]'),
        othersFolded: [...document.querySelectorAll('.status-card details.owes-col')].every(d => !d.open),
        people,
        homeNav: !!document.querySelector('.modnav a[data-module="home"].here'),
        activity: !!document.querySelector('.home .activity-card'),
      };
      let ok = JSON.stringify(detail.cols) === JSON.stringify(people) &&
        JSON.stringify(detail.tiles) === JSON.stringify(people) && detail.youOpen &&
        detail.othersFolded && detail.homeNav && detail.activity;
      if (names.includes('reviewer')) {
        const card = document.querySelector('.home section.card[data-module="reviewer"]');
        detail.reviewerRows = card ? card.querySelectorAll('.card-rows li').length : 0;
        detail.reviewerTile = !!document.querySelector('.home-tiles a.tile[data-module="reviewer"][href="#/reviewer"]');
        ok = ok && detail.reviewerRows > 0 && detail.reviewerTile;
      }
      if (names.includes('checkpoints')) {
        const latest = await __cp.item('latest');
        const first = document.querySelector('.activity li[data-kind="checkpoint"] a.act-title');
        detail.latest = latest.address;
        detail.firstCheckpoint = first ? first.getAttribute('href') : null;
        detail.oldCard = !!document.querySelector('.home section.card[data-module="checkpoints"]');
        ok = ok && detail.firstCheckpoint === '#/' + latest.address && !detail.oldCard;
      }
      // No card holds commentable text, so the page has no thread panel.
      detail.noPanel = document.body.classList.contains('no-panel') &&
        getComputedStyle(document.getElementById('thread-panel')).display === 'none';
      ok = ok && detail.noPanel;
      return { ok, detail };
    })()`);
    report(name, res);
    await shot(cdp, '2a-home.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkAcknowledge(cdp, report) {
  const name = '(2b) Acknowledge persists across a reload, and the Activity entry is no longer new';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => i.id)`);
    await go(cdp, '#/checkpoints/' + latest);
    const clicked = await evaluate(cdp, `(async () => {
      const btn = await __cp.until(() => document.querySelector('.cp-page .cp-ack'));
      if (!btn) return { ok: false, detail: 'no Acknowledge button on the latest record' };
      document.body.dataset.ready = '';
      btn.click();
      return { ok: true };
    })()`);
    if (!clicked.ok) { report(name, clicked); return; }
    await waitReady(cdp);
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const res = await evaluate(cdp, `(async () => {
      const project = await (await fetch('/api/project')).json();
      const head = await __cp.until(() => document.querySelector('.cp-page .cp-head'));
      const chip = head && head.querySelector('.cp-chip');
      const item = await __cp.item('latest');
      const detail = { chip: chip ? chip.dataset.state : null,
        button: !!(head && head.querySelector('.cp-ack')), acknowledged: item.acknowledged };
      return { ok: detail.chip === 'acknowledged' && !detail.button && !!item.acknowledged &&
        item.acknowledged.by === project.reviewer, detail };
    })()`);
    if (res.ok) {
      await go(cdp, '#/');
      const home = await evaluate(cdp, `(async () => {
        const item = await __cp.item('latest');
        const a = await __cp.until(() => document.querySelector('.activity a.act-title[href="#/' + item.address + '"]'));
        return { found: !!a, badge: !!(a && a.parentElement.querySelector('.act-badge')) };
      })()`);
      res.detail.home = home;
      res.ok = home.found && !home.badge;
    }
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkApprove(cdp, report) {
  const name = "(2c) Approve on \"Your turn\" moves a decision out of the reviewer's owes and into the agent's";
  try {
    await go(cdp, '#/');
    const setup = await evaluate(cdp, `(async () => {
      const project = await (await fetch('/api/project')).json();
      const agent = (project.people.find(p => p.role === 'agent') || {}).key;
      const latest = await __cp.item('latest');
      const href = '#/' + latest.address;
      const li = await __cp.until(() => [...document.querySelectorAll(
        '.status-card .owes-col[data-person="' + project.reviewer + '"] li[data-kind="decide"]')]
        .find(x => x.querySelector('a').getAttribute('href') === href && x.querySelector('.cp-approve')));
      if (!li || !agent) return { ok: false, detail: 'no decision with Approve on "Your turn", or no agent' };
      const n = li.dataset.n;
      const count = (person, kind) => __cp.owes(person).filter(o => o.kind === kind && o.n === n && o.href === href).length;
      const before = { reviewer: count(project.reviewer, 'decide'), agent: count(agent, 'apply') };
      document.body.dataset.ready = '';
      li.querySelector('.cp-approve').click();
      return { ok: true, n, href, reviewer: project.reviewer, agent, before };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await waitReady(cdp);
    const res = await evaluate(cdp, `(async () => {
      const n = ${JSON.stringify(setup.n)}, href = ${JSON.stringify(setup.href)};
      await __cp.until(() => document.querySelector('.home .status-card'));
      const count = (person, kind) => __cp.owes(person).filter(o => o.kind === kind && o.n === n && o.href === href).length;
      const item = await __cp.item('latest');
      const d = item.decisions.find(x => String(x.n) === n);
      return { detail: { reviewer: count(${JSON.stringify(setup.reviewer)}, 'decide'),
        agent: count(${JSON.stringify(setup.agent)}, 'apply'), state: d ? d.state : null } };
    })()`);
    res.detail.before = setup.before;
    res.ok = setup.before.reviewer === 1 && setup.before.agent === 0 &&
      res.detail.reviewer === 0 && res.detail.agent === 1 && res.detail.state === 'approved';
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkConflictToast(cdp, report) {
  const name = '(2h) a 409 on a checkpoint write shows the checkpoint toast and re-renders';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => i.id)`);
    await go(cdp, '#/checkpoints/' + latest);
    const res = await evaluate(cdp, `(async () => {
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-state="proposed"]'));
      if (!li) return { ok: false, detail: 'no proposed decision on the record page' };
      const n = li.dataset.n;
      // Answer every POST with a 409 (nothing is written); reads go through.
      const realFetch = window.fetch;
      let posts = 0;
      let rerendered = false;
      try {
        window.fetch = function (u, init) {
          if (init && init.method === 'POST') {
            posts++;
            return Promise.resolve({ status: 409, ok: false, json: () => Promise.resolve({}) });
          }
          return realFetch(u, init);
        };
        document.body.dataset.ready = '';
        li.querySelector('.cp-approve').click();
        rerendered = await __cp.until(() => document.body.dataset.ready === '1' && !li.isConnected);
      } finally {
        window.fetch = realFetch;
      }
      const toasts = [...document.querySelectorAll('.toast')].map(t => t.textContent);
      const again = document.querySelector('.cp-page li.cp-decision[data-n="' + n + '"]');
      const detail = { posts, rerendered: !!rerendered, toasts, state: again ? again.dataset.state : null };
      return { ok: posts === 1 && detail.rerendered && detail.state === 'proposed' &&
        toasts.includes('This checkpoint changed on disk — showing the current version.'), detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkReject(cdp, report) {
  const name = '(2d) Reject with a reason writes the reason';
  const REASON = 'keep it for now (check 2d)';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => i.id)`);
    await go(cdp, '#/checkpoints/' + latest);
    const setup = await evaluate(cdp, `(async () => {
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-state="proposed"]'));
      if (!li) return { ok: false, detail: 'no proposed decision left on the record page' };
      li.querySelector('.cp-reject').click();
      const input = await __cp.until(() => li.querySelector('.cp-reason-box input'));
      if (!input) return { ok: false, detail: 'Reject did not open a reason field' };
      input.value = ${JSON.stringify(REASON)};
      document.body.dataset.ready = '';
      li.querySelector('.cp-reject-confirm').click();
      return { ok: true, n: li.dataset.n };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await waitReady(cdp);
    const res = await evaluate(cdp, `(async () => {
      const n = ${JSON.stringify(setup.n)};
      const item = await __cp.item(${JSON.stringify(latest)});
      const d = item.decisions.find(x => String(x.n) === n);
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-n="' + n + '"][data-state="rejected"]'));
      const chip = li && li.querySelector('.cp-chip');
      const detail = { state: d && d.state, reason: d && d.reason, chip: chip ? chip.textContent : null };
      return { ok: detail.state === 'rejected' && detail.reason === ${JSON.stringify(REASON)} &&
        !!detail.chip && detail.chip.includes(${JSON.stringify(REASON)}), detail };
    })()`);
    report(name, res);
    await shot(cdp, '2d-record.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkDblclickComment(cdp, report) {
  const name = '(2e) a double-click comment on a record line lands in the thread file and the panel';
  const TEXT = 'a double-click comment on a record line (check 2e)';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => ({ id: i.id, address: i.address }))`);
    await go(cdp, '#/checkpoints/' + latest.id);
    const setup = await evaluate(cdp, `(async () => {
      const block = await __cp.until(() => document.querySelector('.cp-page section[data-section="next"] [data-pid]'));
      if (!block) return { ok: false, detail: 'no Next block on the record page' };
      block.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
      const draft = await __cp.until(() => document.querySelector('#thread-panel .thread.draft'));
      if (!draft) return { ok: false, detail: 'the double-click opened no draft' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TEXT)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, pid: block.dataset.pid, draftAddress: draft.dataset.address,
               draftPid: draft.dataset.targetPid };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    // Save writes the thread, then the panel reloads the page.
    await loadAndPrepare(cdp, () => evaluate(cdp,
      `(() => { document.querySelector('#thread-panel .thread.draft .save').click(); return true; })()`));
    const res = await evaluate(cdp, `(async () => {
      const data = await (await fetch('/api/threads?target=' + encodeURIComponent(${JSON.stringify(latest.address)}))).json();
      const onDisk = data.threads.filter(t => t.entries.length &&
        t.entries[t.entries.length - 1].text === ${JSON.stringify(TEXT)});
      const card = await __cp.until(() => [...document.querySelectorAll('#thread-panel .thread')]
        .find(c => c.textContent.includes(${JSON.stringify(TEXT)})));
      return { detail: { onDisk: onDisk.length, pid: onDisk.length ? onDisk[0].anchor.pid : null,
        file: onDisk.length ? onDisk[0].file : null, inPanel: !!card } };
    })()`);
    res.detail.expected = setup;
    res.ok = setup.draftAddress === latest.address && setup.draftPid === setup.pid &&
      res.detail.onDisk === 1 && res.detail.pid === setup.pid && res.detail.inPanel;
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkHistoryReadOnly(cdp, report) {
  const name = '(2f) a history item shows no buttons';
  try {
    const id = await evaluate(cdp, `fetch('/api/checkpoints/items').then(r => r.json())
      .then(items => (items.find(i => i.history) || {}).id || null)`);
    if (!id) { console.log('SKIP  ' + name + '  (this project has no history items)'); return; }
    await go(cdp, '#/checkpoints/' + id);
    const res = await evaluate(cdp, `(async () => {
      const rec = await __cp.until(() => document.querySelector('.cp-page article.cp-record'));
      const chip = rec && rec.querySelector('.cp-head .cp-chip');
      const detail = { id: rec ? rec.dataset.id : null,
        history: !!(rec && rec.classList.contains('history')),
        buttons: rec ? rec.querySelectorAll('button').length : -1,
        chip: chip ? chip.dataset.state : null };
      return { ok: detail.id === ${JSON.stringify(id)} && detail.history && detail.buttons === 0 &&
        detail.chip === 'history', detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkList(cdp, report) {
  const name = '(2g) the checkpoint list shows every item, newest first, with its status';
  try {
    await go(cdp, '#/checkpoints');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.cp-page .cp-list'));
      const items = await (await fetch('/api/checkpoints/items')).json();
      const rows = [...document.querySelectorAll('.cp-page .cp-list > li.cp-row')].map(li => ({
        id: li.dataset.id, chip: (li.querySelector('.cp-chip') || {}).textContent }));
      const ok = rows.length === items.length && rows.length > 0 &&
        rows.every((r, i) => r.id === items[i].id && r.chip === items[i].status);
      return { ok, detail: { rows: rows.map(r => r.id + ':' + r.chip) } };
    })()`);
    report(name, res);
    await shot(cdp, '2g-list.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* ------------------------------------------------------------------------- runs */

async function checkRunsList(cdp, report) {
  const name = '(11a) the runs list: one table per series, kept and key shown, the rest folded';
  try {
    await go(cdp, '#/runs');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.run-page'));
      const items = await (await fetch('/api/runs/items')).json();
      if (!items.length) return { skip: 'this project records no runs' };
      const series = [];
      for (const i of items) if (!series.includes(i.series)) series.push(i.series);
      const expected = series.filter(Boolean).concat(series.filter(s => !s));
      const sections = [...document.querySelectorAll('.run-page section.run-series')];
      const detail = { sections: sections.map(s => s.dataset.series), expected };
      let ok = JSON.stringify(detail.sections) === JSON.stringify(expected);
      const visible = (tr) => getComputedStyle(tr).display !== 'none';
      const rows = () => [...document.querySelectorAll('.run-page tr.run-row')];
      const kept = new Set(['kept', 'key']);
      detail.before = rows().filter(visible).map(tr => tr.dataset.id);
      ok = ok && JSON.stringify(detail.before) ===
        JSON.stringify(expected.flatMap(s => items.filter(i => i.series === s && kept.has(i.status)).map(i => i.id)));
      document.querySelectorAll('.run-page .run-more').forEach(b => b.click());
      detail.after = rows().filter(visible).length;
      ok = ok && detail.after === items.length;
      // every metric a run reports is a column of its series' table, up to three
      const metric = items.find(i => i.metrics.length);
      if (metric) {
        const sec = sections.find(s => s.dataset.series === metric.series);
        const heads = [...sec.querySelectorAll('th.run-metric')].map(th => th.textContent);
        detail.metricHeads = heads;
        ok = ok && heads.includes(metric.metrics[0][0]);
      }
      return { ok, detail };
    })()`);
    if (res.skip) { console.log('SKIP  ' + name + '  ' + res.skip); return; }
    report(name, res);
    await shot(cdp, '11a-runs.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkRunPage(cdp, report) {
  const name = "(11b) a run's page: block text, highlights, output images, the superseded link";
  try {
    const pick = await evaluate(cdp, `(async () => {
      const items = await (await fetch('/api/runs/items')).json();
      const full = await Promise.all(items.map(i => fetch('/api/runs/items/' + encodeURIComponent(i.id)).then(r => r.json())));
      const threads = await (await fetch('/api/threads')).json();
      const anchored = threads.threads.filter(t => t.address.startsWith('runs/') && t.anchor && t.state === 'open');
      const withImages = full.find(r => (r.lists.Outputs || []).some(e => e.refs.some(x => x.image)));
      const old = full.find(r => r.superseded_by);
      const target = anchored.length ? anchored[0].address.slice(5) : (withImages || full[0] || {}).id;
      return { target, images: withImages ? withImages.id : null, old: old ? old.id : null,
               replacedBy: old ? old.superseded_by.id : null };
    })()`);
    if (!pick.target) { console.log('SKIP  ' + name + '  this project records no runs'); return; }
    const detail = {};
    let ok = true;
    await go(cdp, '#/runs/' + pick.target);
    const page = await evaluate(cdp, `(async () => {
      const rec = await __cp.until(() => document.querySelector('.run-page article.run-record'));
      await __cp.until(() => document.querySelector('#thread-panel .thread'), 2000);
      const item = await (await fetch('/api/runs/items/' + encodeURIComponent(${JSON.stringify(pick.target)}))).json();
      const shown = rec.querySelectorAll('[data-pid]');
      const { blockText } = await import('/web/text.js');
      const mismatched = item.blocks.filter(b => {
        const el = rec.querySelector('[data-pid="' + b.pid + '"]');
        return !el || blockText(el).text !== b.text;
      }).map(b => b.pid);
      const threads = await (await fetch('/api/threads?target=' + encodeURIComponent(item.address))).json();
      const open = threads.threads.filter(t => t.state === 'open' && t.anchor);
      const highlighted = open.filter(t => {
        const el = rec.querySelector('[data-pid="' + t.anchor.pid + '"]');
        return el && el.querySelector('.hl');
      }).length;
      return { blocks: item.blocks.length, shown: shown.length, mismatched, open: open.length,
               highlighted, group: !!document.querySelector('#thread-panel .thread-group[data-address="' + item.address + '"]') };
    })()`);
    detail.page = page;
    ok = page.blocks > 0 && page.shown === page.blocks && !page.mismatched.length &&
      page.highlighted === page.open && page.group;
    if (pick.images) {
      await go(cdp, '#/runs/' + pick.images);
      const images = await evaluate(cdp, `(async () => {
        await __cp.until(() => document.querySelector('.run-record'));
        const imgs = [...document.querySelectorAll('.run-record .run-images img')];
        await __cp.until(() => imgs.every(i => i.complete), 3000);
        return { count: imgs.length, loaded: imgs.filter(i => i.naturalWidth > 0).length };
      })()`);
      detail.images = images;
      ok = ok && images.count > 0 && images.loaded === images.count;
    }
    if (pick.old) {
      await go(cdp, '#/runs/' + pick.old);
      const chain = await evaluate(cdp, `(async () => {
        const p = await __cp.until(() => document.querySelector('.run-record .run-chain[data-kind="superseded-by"] a'));
        return p ? p.getAttribute('href') : null;
      })()`);
      detail.chain = chain;
      ok = ok && chain === '#/runs/' + pick.replacedBy;
    }
    report(name, { ok, detail });
    await shot(cdp, '11b-run.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkRunComment(cdp, report) {
  const name = "(11c) a double-click comment on a run's line lands in the thread file and the panel";
  const TEXT = 'a double-click comment on a run line (check 11c)';
  try {
    const id = await evaluate(cdp, `fetch('/api/runs/items').then(r => r.json()).then(i => i.length ? i[0].id : null)`);
    if (!id) { console.log('SKIP  ' + name + '  this project records no runs'); return; }
    const address = 'runs/' + id;
    await go(cdp, '#/' + address);
    const setup = await evaluate(cdp, `(async () => {
      const blocks = await __cp.until(() => [...document.querySelectorAll('.run-record [data-pid]')]);
      const block = blocks[blocks.length - 1];
      if (!block) return { ok: false, detail: 'no block on the run page' };
      block.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
      const draft = await __cp.until(() => document.querySelector('#thread-panel .thread.draft'));
      if (!draft) return { ok: false, detail: 'the double-click opened no draft' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TEXT)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, pid: block.dataset.pid, draftAddress: draft.dataset.address,
               draftPid: draft.dataset.targetPid };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await loadAndPrepare(cdp, () => evaluate(cdp,
      `(() => { document.querySelector('#thread-panel .thread.draft .save').click(); return true; })()`));
    const res = await evaluate(cdp, `(async () => {
      const data = await (await fetch('/api/threads?target=' + encodeURIComponent(${JSON.stringify(address)}))).json();
      const onDisk = data.threads.filter(t => t.entries.length &&
        t.entries[t.entries.length - 1].text === ${JSON.stringify(TEXT)});
      const card = await __cp.until(() => [...document.querySelectorAll('#thread-panel .thread')]
        .find(c => c.textContent.includes(${JSON.stringify(TEXT)})));
      return { detail: { onDisk: onDisk.length, pid: onDisk.length ? onDisk[0].anchor.pid : null,
        inPanel: !!card } };
    })()`);
    res.detail.expected = setup;
    res.ok = setup.draftAddress === address && setup.draftPid === setup.pid &&
      res.detail.onDisk === 1 && res.detail.pid === setup.pid && res.detail.inPanel;
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkRunFreshness(cdp, report) {
  const name = '(11d) freshness: stale runs flagged and explained; a check approved from the page';
  try {
    const pick = await evaluate(cdp, `(async () => {
      const items = await (await fetch('/api/runs/items')).json();
      const stale = items.filter(i => i.fresh && ['stale', 'missing'].includes(i.fresh.state));
      const pending = items.find(i => i.fresh && i.fresh.pending);
      return { stale: stale.map(i => i.id), pending: pending ? pending.id : null };
    })()`);
    if (!pick.stale.length && !pick.pending) {
      console.log('SKIP  ' + name + '  no kept run is stale here');
      return;
    }
    const detail = { pick };
    await go(cdp, '#/runs');
    const list = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.run-page tr.run-row'));
      return [...document.querySelectorAll('.run-page tr.run-row')]
        .filter(tr => tr.querySelector('.run-fresh')).map(tr => tr.dataset.id);
    })()`);
    detail.flagged = list;
    let ok = pick.stale.every(id => list.includes(id));
    for (const id of pick.stale.filter(i => i !== pick.pending).slice(0, 1)) {
      await go(cdp, '#/runs/' + id);
      detail.page = await evaluate(cdp, `(async () => {
        const box = await __cp.until(() => document.querySelector('.run-record .run-freshness'));
        const item = await (await fetch('/api/runs/items/' + encodeURIComponent(${JSON.stringify(id)}))).json();
        return { state: box && box.dataset.state, rows: box ? box.querySelectorAll('.run-reason-row').length : -1,
                 expected: item.freshness.reasons.length, want: item.freshness.state };
      })()`);
      ok = ok && detail.page.state === detail.page.want && detail.page.rows === detail.page.expected;
    }
    if (pick.pending) {
      await go(cdp, '#/home');
      detail.home = await evaluate(cdp, `(async () => {
        const li = await __cp.until(() => document.querySelector('.owes-list li[data-kind="approve-check"]'), 3000);
        await __cp.until(() => li && li.querySelector('.run-approve'), 3000);
        return { entry: !!li, buttons: !!(li && li.querySelector('.run-approve') && li.querySelector('.run-reject')) };
      })()`);
      ok = ok && detail.home.entry && detail.home.buttons;
      await go(cdp, '#/runs/' + pick.pending);
      // Approving redraws the page in place (no reload): wait for the buttons to go.
      detail.approved = await evaluate(cdp, `(async () => {
        const b = await __cp.until(() => document.querySelector('.run-freshness .run-pending .run-approve'));
        if (!b) return { verdict: null, buttons: -1 };
        b.click();
        await __cp.until(() => !document.querySelector('.run-freshness .run-approve') &&
                               document.querySelector('.run-record'), 5000);
        const item = await (await fetch('/api/runs/items/' + encodeURIComponent(${JSON.stringify(pick.pending)}))).json();
        const box = document.querySelector('.run-record .run-freshness');
        return { verdict: item.checks[item.checks.length - 1].verdict, pending: item.freshness.pending,
                 shown: box ? box.dataset.state : null, state: item.freshness.state,
                 buttons: document.querySelectorAll('.run-freshness .run-approve').length };
      })()`);
      const a = detail.approved;
      ok = ok && a.verdict === 'approved' && !a.pending && a.buttons === 0 &&
        (a.shown === a.state || (a.shown === null && a.state === 'unchecked'));
    }
    report(name, { ok, detail });
    await shot(cdp, '11d-fresh.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkFigureRuns(cdp, report) {
  const name = "(11e) a figure made by a run links to it, with the run's staleness";
  try {
    const pick = await evaluate(cdp, `(async () => {
      const items = await (await fetch('/api/figures/items')).json();
      const f = items.find(i => i.runs && i.runs.length);
      return f ? { id: f.id, runs: f.runs } : null;
    })()`);
    if (!pick) { console.log('SKIP  ' + name + '  no figure links to a run here'); return; }
    await go(cdp, '#/figures/' + pick.id);
    const page = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.fig-item .fig-runs'));
      return [...document.querySelectorAll('.fig-item .fig-run')].map(a => ({
        href: a.getAttribute('href'), stale: !!(a.nextElementSibling && a.nextElementSibling.classList.contains('fig-stale')) }));
    })()`);
    const want = pick.runs.map(r => ({ href: '#/runs/' + encodeURIComponent(r.id),
                                       stale: r.state === 'stale' || r.state === 'missing' }));
    let ok = JSON.stringify(page) === JSON.stringify(want);
    const detail = { page, want };
    await go(cdp, '#/reviewer');
    detail.slot = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('figure.manifest'));
      const slot = document.querySelector('figure.manifest a.fig-id[href="#/figures/${encodeURIComponent(pick.id)}"]');
      const fig = slot && slot.closest('figure.manifest');
      return fig ? fig.querySelectorAll('.fig-run').length : null;
    })()`);
    ok = ok && (detail.slot === null || detail.slot === want.length);
    report(name, { ok, detail });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkMap(cdp, report) {
  const name = '(12a) the map: nodes in lanes, weight sliders, defaults, filter, click-through';
  try {
    await go(cdp, '#/map');
    const res = await evaluate(cdp, `(async () => {
      try { localStorage.removeItem('map-weights'); } catch (e) {}
      await __cp.until(() => document.querySelector('.map-svg .map-node'));
      const data = await (await fetch('/api/map/graph')).json();
      const nodes = [...document.querySelectorAll('.map-svg .map-node')];
      const detail = { nodes: nodes.length, expected: data.nodes.length,
                       panel: document.body.classList.contains('no-panel') };
      const lanesOk = data.nodes.every(n => {
        const el = document.querySelector('.map-node[data-id="' + CSS.escape(n.id) + '"]');
        return el && el.dataset.lane === n.lane;
      });
      detail.lanesOk = lanesOk;
      // the node that is most connected but has no attention or evidence grows when the
      // connections weight goes up and the others go to 0
      const r = (id) => parseFloat(document.querySelector('.map-node[data-id="' + CSS.escape(id) + '"] circle').getAttribute('r'));
      const all = () => Object.fromEntries(data.nodes.map(n => [n.id, r(n.id)]));
      const set = (measure, value) => {
        const input = document.querySelector('.map-weight[data-measure="' + measure + '"] input');
        input.value = String(value);
        input.dispatchEvent(new Event('input', { bubbles: true }));
      };
      const before = all();
      set('attention', 0); set('evidence', 0); set('connections', 3);
      const after = all();
      // with connections alone, a node's size is its lane-scaled connections: some nodes grow,
      // and a node with none shrinks to the smallest size
      detail.grown = data.nodes.filter(n => after[n.id] > before[n.id]).length;
      detail.unlinkedSmall = data.nodes.filter(n => n.measures.connections === 0)
        .every(n => after[n.id] === 5);
      const saved = JSON.parse(localStorage.getItem('map-weights') || 'null');
      detail.saved = saved;
      document.querySelector('.map-copy').click();
      const pre = await __cp.until(() => document.querySelector('.map-defaults pre'));
      detail.toml = pre ? pre.textContent : null;
      document.querySelector('.map-reset').click();
      detail.reset = [...document.querySelectorAll('.map-weight output')].map(o => o.textContent);
      detail.resetStored = localStorage.getItem('map-weights');
      const filter = document.querySelector('.map-filter');
      filter.value = 'no-evidence';
      filter.dispatchEvent(new Event('change', { bubbles: true }));
      detail.matches = document.querySelectorAll('.map-node.match').length;
      detail.expectedMatches = data.nodes.filter(n => ['reviewer', 'figures'].includes(n.lane) && n.measures.evidence === 0).length;
      detail.filtering = document.querySelector('.map-svg').classList.contains('filtering');
      const target = data.nodes.find(n => n.address && n.lane === 'figures') || data.nodes.find(n => n.address);
      document.querySelector('.map-node[data-id="' + CSS.escape(target.id) + '"]')
        .dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await __cp.until(() => location.hash === '#/' + target.address);
      detail.clicked = [location.hash, target.address];
      const d = detail;
      const ok = d.nodes === d.expected && d.lanesOk && d.panel && d.grown > 0 && d.unlinkedSmall &&
        saved && saved.connections === 3 && d.toml === ['[modules.map.weights]', 'connections = 3.0', 'attention = 0.0', 'evidence = 0.0', ''].join(String.fromCharCode(10)) &&
        d.reset.every(v => v === data.weights.connections.toFixed(1) || Object.values(data.weights).map(w => w.toFixed(1)).includes(v)) &&
        d.resetStored === null && d.filtering && d.matches === d.expectedMatches &&
        d.clicked[0] === '#/' + d.clicked[1];
      return { ok, detail };
    })()`);
    report(name, res);
    await go(cdp, '#/map');
    await evaluate(cdp, `__cp.until(() => document.querySelector('.map-svg .map-node'))`);
    await shot(cdp, '12a-map.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* ----------------------------------------------------------------------- figures
   These navigate by hash, same as the checkpoint checks above; go() re-renders in place when the
   route is already current. Only run when the project enables the figures module (see the
   main block below). */

async function checkFigureSlots(cdp, report) {
  const name = '(3a) a manifest slot shows both columns, the chip and the star; to-make tile';
  try {
    await go(cdp, '#/reviewer');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('figure.manifest'));
      const slots = [...document.querySelectorAll('figure.manifest')];
      const first = slots[0];
      const items = await (await fetch('/api/figures/items')).json();
      const byId = Object.fromEntries(items.map(s => [s.id, s]));
      // The to-make tile follows current.mode (the full item), not the summary's status:
      // a "final"/"candidate" entry whose only path is unresolved still shows the tile, and
      // status alone cannot tell the two apart.
      const fullById = Object.fromEntries(await Promise.all(slots.map(s =>
        fetch('/api/figures/items/' + encodeURIComponent(s.dataset.fid)).then(r => r.json())
          .then(full => [s.dataset.fid, full]))));
      const detail = slots.map(s => ({
        id: s.dataset.fid,
        cols: s.querySelectorAll('.fig-cols > .fig-col').length,
        chip: (s.querySelector('.fig-status') || {}).dataset ? s.querySelector('.fig-status').dataset.status : null,
        star: !!s.querySelector('.fig-key'),
        tomake: !!s.querySelector('.fig-tomake'),
      }));
      const ok = detail.length > 0 && detail.every(d => d.cols === 2 &&
        byId[d.id] && d.chip === (byId[d.id].status || 'none') && d.star === !!byId[d.id].key &&
        fullById[d.id] && d.tomake === (fullById[d.id].current.mode === 'to-make'));
      return { ok, detail };
    })()`);
    report(name, res);
    await shot(cdp, '3a-slots.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Every `.thread-group[data-address^="figures/"]` with no `.thread` child must be hidden by
   CSS (the same `:not(:has(.thread))` rule every thread-group gets), and the fixture must
   actually carry at least one such empty group (else the check is vacuous). Selects by the
   address prefix, never the `hide-empty` class. */
async function checkFigureGroupsHidden(cdp, report) {
  const name = '(3c) empty figure thread groups are hidden';
  try {
    await go(cdp, '#/reviewer');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.thread-group[data-address^="figures/"]'));
      const groups = [...document.querySelectorAll('.thread-group[data-address^="figures/"]')];
      const empties = groups.filter(g => !g.querySelector('.thread'));
      const detail = { total: groups.length, empty: empties.length,
        display: empties.map(g => getComputedStyle(g).display) };
      const ok = empties.length > 0 && detail.display.every(d => d === 'none');
      return { ok, detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Comment on the first manifest slot: the draft opens in that figure's own thread group (not
   the document's), Save writes reviews/figures/<id>.md (the base Module.thread_store()
   default -- nothing configures it), and after the reload the card sits beside the slot and
   the thread panel shows it. Modelled on checkDblclickComment (2e). */
async function checkFigureComment(cdp, report) {
  const name = "(3b) Comment on a figure: the draft opens in that figure's group; Save writes " +
    'reviews/figures/<id>.md and the card shows beside the slot after the reload';
  const TEXT = 'a figure comment (check 3b)';
  try {
    await go(cdp, '#/reviewer');
    const setup = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('figure.manifest'));
      const slot = document.querySelector('figure.manifest');
      slot.scrollIntoView({ block: 'center' });
      const btn = slot.querySelector('button.fig-comment');
      if (!btn) return { ok: false, detail: 'no Comment button on the manifest slot' };
      const address = btn.dataset.address;
      btn.click();
      const group = await __cp.until(() => document.querySelector(
        '#thread-panel .thread-group[data-address="' + CSS.escape(address) + '"]'));
      if (!group) return { ok: false, detail: 'no thread-group opened for ' + address };
      const draft = group.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'no draft in the figure group' };
      const groupVisible = getComputedStyle(group).display !== 'none';
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TEXT)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, address, groupVisible };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    if (!setup.groupVisible) {
      report(name, { ok: false, detail: 'the draft group is hidden: ' + JSON.stringify(setup) });
      return;
    }
    await loadAndPrepare(cdp, () => evaluate(cdp,
      `(() => { document.querySelector('#thread-panel .thread.draft .save').click(); return true; })()`));
    const address = setup.address;
    const fid = address.split('/')[1];
    const matching = await countThreadsWithText(cdp, address, TEXT);
    const res = await evaluate(cdp, `(async () => {
      const address = ${JSON.stringify(address)};
      const data = await (await fetch('/api/threads?target=' + encodeURIComponent(address))).json();
      const onDisk = data.threads.find(t => t.entries.length &&
        t.entries[t.entries.length - 1].text === ${JSON.stringify(TEXT)});
      const group = await __cp.until(() => document.querySelector(
        '#thread-panel .thread-group[data-address="' + CSS.escape(address) + '"]'));
      const card = group && [...group.querySelectorAll('.thread')]
        .find(c => c.textContent.includes(${JSON.stringify(TEXT)}));
      const slot = document.querySelector('figure.manifest[data-address="' + CSS.escape(address) + '"]');
      return { file: onDisk ? onDisk.file : null, inPanel: !!card, slotPresent: !!slot };
    })()`);
    const detail = Object.assign({ address, matching }, res);
    report(name, { ok: matching === 1 && res.file === 'reviews/figures/' + fid + '.md' &&
      res.inPanel && res.slotPresent, detail });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* The figures list (#/figures): cards in API order, split into placed/unplaced by used_in;
   the to-make filter narrows to that status alone; the unclaimed section's count matches
   /api/figures/unclaimed. Restores the status filter to "all" at the end -- it is kept in
   localStorage (ctx.storageKey("figures:filter")), not the URL, so a later check or a reload
   would otherwise still see "to-make". */
async function checkFiguresList(cdp, report) {
  const name = '(3d) the figures list: cards in API order, the to-make filter, the Unplaced ' +
    'list, the unclaimed images';
  try {
    await go(cdp, '#/figures');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('div.fig-page[data-view="list"]'));
      const items = await (await fetch('/api/figures/items')).json();
      const unclaimed = await (await fetch('/api/figures/unclaimed')).json();
      const placedIds = () => [...document.querySelectorAll('ol.fig-list.placed > li.fig-card')]
        .map(li => li.dataset.id);
      const unplacedIds = () => [...document.querySelectorAll('ol.fig-list.unplaced > li.fig-card')]
        .map(li => li.dataset.id);
      const expectedPlaced = items.filter(s => s.used_in.length > 0).map(s => s.id);
      const expectedUnplaced = items.filter(s => s.used_in.length === 0).map(s => s.id);
      const initialOk = JSON.stringify(placedIds()) === JSON.stringify(expectedPlaced) &&
        JSON.stringify(unplacedIds()) === JSON.stringify(expectedUnplaced);
      const btnToMake = document.querySelector('button.fig-filter[data-status="to-make"]');
      btnToMake.click();
      await __cp.until(() => btnToMake.classList.contains('on'));
      const allCards = () => [...document.querySelectorAll('li.fig-card')].map(li => li.dataset.id);
      const expectedToMake = items.filter(s => s.status === 'to-make').map(s => s.id);
      const toMakeOk = JSON.stringify(allCards()) === JSON.stringify(expectedToMake);
      const btnAll = document.querySelector('button.fig-filter[data-status="all"]');
      btnAll.click();
      await __cp.until(() => btnAll.classList.contains('on'));
      const restoredOk = JSON.stringify(placedIds()) === JSON.stringify(expectedPlaced) &&
        JSON.stringify(unplacedIds()) === JSON.stringify(expectedUnplaced);
      // The unclaimed section fills in after /api/figures/unclaimed resolves, separately from
      // the rest of the page; wait for its summary to move off the "…" placeholder before
      // reading it, instead of racing it.
      const expectedCount = unclaimed.groups.reduce((a, g) => a + g.images.length, 0);
      const expectedSummary = 'Unclaimed images (' + expectedCount + ')';
      await __cp.until(() => {
        const s = document.querySelector('details.fig-unclaimed summary');
        return s && s.textContent === expectedSummary;
      });
      const details = document.querySelector('details.fig-unclaimed');
      const summaryText = details ? details.querySelector('summary').textContent : '';
      const unclaimedOk = !!details && summaryText === expectedSummary;
      const detail = { expectedPlaced, expectedUnplaced, initialOk, expectedToMake,
        gotToMake: allCards(), toMakeOk, restoredOk, summaryText, expectedCount, unclaimedOk };
      return { ok: initialOk && toMakeOk && restoredOk && unclaimedOk, detail };
    })()`);
    report(name, res);
    await shot(cdp, '3d-list.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* One figure's own page (#/figures/<id>): two columns, and its own thread group in the panel
   (its threadTargets() returns only itself, per figures/static/view.js). */
async function checkFigurePage(cdp, report) {
  const name = "(3e) a figure's own page: columns, fields, its thread group";
  try {
    const items = await evaluate(cdp, `fetch('/api/figures/items').then(r => r.json())`);
    const placed = items.find(s => s.used_in.length > 0);
    if (!placed) { report(name, { ok: false, detail: 'no placed figure in the fixture' }); return; }
    await go(cdp, '#/figures/' + placed.id);
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('div.fig-page[data-view="item"]'));
      const fig = document.querySelector('figure.fig-item');
      const cols = fig ? fig.querySelectorAll('.fig-col').length : 0;
      const address = fig ? fig.dataset.address : null;
      const group = address ? await __cp.until(() => document.querySelector(
        '#thread-panel .thread-group[data-address="' + CSS.escape(address) + '"]')) : null;
      const detail = { id: ${JSON.stringify(placed.id)}, cols, address, hasGroup: !!group };
      const ok = !!fig && cols === 2 &&
        address === 'figures/' + ${JSON.stringify(placed.id)} && !!group;
      return { ok, detail };
    })()`);
    report(name, res);
    await shot(cdp, '3e-item.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* The home page's figures card: present, with at least one row (the fixture's
   counts -- Final/Candidate/To make/Unplaced/Key -- are never all zero). */
async function checkFiguresHomeCard(cdp, report) {
  const name = '(3f) the home page has the figures card';
  try {
    await go(cdp, '#/');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.home'));
      const card = document.querySelector('section.card[data-module="figures"]');
      const rows = card ? card.querySelectorAll('.card-rows li').length : 0;
      return { ok: !!card && rows > 0, detail: { present: !!card, rows } };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* ---- LaTeX documents ----
   Run when the reviewer's blocks carry source lines (a LaTeX reader). They open drafts and
   cancel them; they never save. */

/* (7a) Both formats: a caption is a block. A selection in it offers Comment, and
   the draft opens on that caption, with the header its label gives, in its figure's place. */
async function checkCaptionComment(cdp, report) {
  const name = '(7a) a selection in a figure caption comments on that caption';
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
  const res = await evaluate(cdp, `(async () => {
    const { gut, sleep } = __rc; __rc.reset(); await sleep(200);
    const cap = [...document.querySelectorAll('.figure span.caption-text[data-pid]')]
      .find(c => [...c.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim().length > 12));
    if (!cap) return { skip: 'no figure caption with plain text on this page' };
    cap.scrollIntoView({ block: 'center' }); await sleep(200);
    const tn = [...cap.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 12);
    const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 10);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    const btn = document.getElementById('comment-button');
    const btnShown = !btn.hidden;
    btn.click(); await sleep(600);
    const draft = gut.querySelector('.thread.draft');
    const sec = cap.closest('section.doc-item');
    const { defaultHeader } = await import('/web/anchors.js');
    const cards = draft ? [...draft.parentNode.querySelectorAll(':scope > .thread')] : [];
    const at = cards.indexOf(draft);
    const ordOf = c => { const a = __rc.anchorOf(c); return __rc.ord(a.pid); };
    const before = cards.slice(0, at).filter(c => !c.hidden && __rc.anchorOf(c).pid);
    const after = cards.slice(at + 1).filter(c => !c.hidden && __rc.anchorOf(c).pid);
    const mine = __rc.ord(cap.dataset.pid);
    const placed = before.every(c => ordOf(c) <= mine) && after.every(c => ordOf(c) >= mine);
    const detail = { btnShown, draft: !!draft, pid: draft && draft.dataset.targetPid,
                     want: cap.dataset.pid, address: draft && draft.dataset.address,
                     head: draft && draft.querySelector('.thread-head').textContent, placed };
    const wantHead = defaultHeader({ pid: cap.dataset.pid,
                                     quote: tn.nodeValue.slice(0, 10) });
    if (draft) draft.querySelector('.cancel').click();          // NEVER Save
    await sleep(100);
    return { ok: btnShown && !!draft && detail.pid === cap.dataset.pid &&
                 detail.address === sec.dataset.address && detail.head === wantHead && placed &&
                 !gut.querySelector('.thread.draft'),
             detail };
  })()`).catch(e => ({ ok: false, detail: String(e) }));
  if (res && res.skip) console.log('SKIP  ' + name + '  ' + res.skip);
  else report(name, res);
}

/* (8a) Both formats: one reference of each kind on the page -- LaTeX: a heading,
   an item, a figure, an equation, a table; markdown patterns: an item, a figure -- scrolls the
   document to its target, flashes it and puts its href in the URL; a reference into another
   item that is collapsed expands it first. Every link's target must exist. */
async function checkReferences(cdp, report) {
  const name = '(8a) every kind of reference scrolls to its target and flashes it';
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
  const res = await evaluate(cdp, `(async () => {
    const { doc, sleep, visibleIn } = __rc; __rc.reset(); await sleep(200);
    const links = [...document.querySelectorAll('.doc a.ref[href^="#/reviewer/"]')];
    if (!links.length) return { skip: 'no reference links on this page' };
    const secOf = a => __rc.sec(decodeURIComponent(a.getAttribute('href').split('/')[2]));
    const targetOf = a => {
      const sec = secOf(a);
      if (!sec) return null;
      if (a.dataset.targetPid) return sec.querySelector('[data-pid="' + CSS.escape(a.dataset.targetPid) + '"]');
      if (a.dataset.targetFid) return sec.querySelector('figure[data-fid="' + CSS.escape(a.dataset.targetFid) + '"]');
      return sec.querySelector('.item-head');
    };
    const kindOf = (a, t) => !t ? 'missing' : a.dataset.targetFid ? 'figure'
      : !a.dataset.targetPid ? 'item' : /^H[1-6]$/.test(t.tagName) ? 'heading'
      : t.classList.contains('equation') ? 'equation'
      : (t.classList.contains('tex-table') || t.tagName === 'TABLE') ? 'table' : 'block';
    const missing = links.filter(a => !targetOf(a)).map(a => a.getAttribute('href') + ' ' + a.textContent);
    const follow = async (a) => {
      const target = targetOf(a);
      const r = target.getBoundingClientRect(), p = doc.getBoundingClientRect();
      doc.scrollTop = (r.top - p.top + doc.scrollTop) > doc.scrollHeight / 2 ? 0 : doc.scrollHeight;
      await sleep(250);
      a.click(); await sleep(150);
      const flashed = target.classList.contains('flash');
      await __rc.settle(doc);
      return { flashed, visible: visibleIn(doc, target), hash: location.hash === a.getAttribute('href') };
    };
    const byKind = {};
    for (const a of links) { const k = kindOf(a, targetOf(a)); if (!byKind[k]) byKind[k] = a; }
    const results = {};
    for (const [kind, a] of Object.entries(byKind)) {
      if (kind === 'missing') continue;
      __rc.reset(); await sleep(150);
      results[kind] = await follow(a);
    }
    // Into a collapsed item: collapse the target's item (not the link's own), then follow.
    let collapsed = null;
    const cross = links.find(a => targetOf(a) && secOf(a) !== a.closest('section.doc-item'));
    if (cross) {
      __rc.reset(); await sleep(150);
      const sec = secOf(cross);
      sec.querySelector('.item-head').click(); await sleep(150);
      const wasCollapsed = sec.classList.contains('collapsed');
      const got = await follow(cross);
      collapsed = Object.assign({ wasCollapsed, expanded: !sec.classList.contains('collapsed') }, got);
      __rc.reset();
    }
    const good = r => r.flashed && r.visible && r.hash;
    const kinds = Object.keys(results);
    const detail = { kinds, results, collapsed, missing: missing.slice(0, 5) };
    return { ok: missing.length === 0 && kinds.length >= 2 && Object.values(results).every(good) &&
                 (!cross || (collapsed.wasCollapsed && collapsed.expanded && good(collapsed))),
             detail };
  })()`).catch(e => ({ ok: false, detail: String(e) }));
  if (res && res.skip) console.log('SKIP  ' + name + '  ' + res.skip);
  else report(name, res);
}

/* (6a) The figure viewer, on the reviewer page and on a figure's own page. */
async function checkViewer(cdp, report, withFigurePage) {
  const name = '(6a) the figure viewer opens, zooms, pans, steps and closes; no pane scrolls';
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
  const res = await evaluate(cdp, `(async () => {
    const { doc, gut, sleep } = __rc; __rc.reset(); await sleep(200);
    const groupOf = i => i.closest('figure.figure');
    const imgs = [...document.querySelectorAll('.doc .figure img')]
      .filter(i => i.complete && i.naturalWidth > 0);
    if (!imgs.length) return { skip: 'no figure image on this page' };
    const one = imgs[0];
    const multi = imgs.find(i => groupOf(i).querySelectorAll('.figure img, .fig-tile img').length > 1);
    groupOf(one).scrollIntoView({ block: 'center' }); await sleep(250);
    const scroll = () => [Math.round(doc.scrollTop), Math.round(gut.scrollTop)];
    const before = scroll();
    one.click(); await sleep(250);
    const dlg = document.querySelector('dialog.lightbox');
    if (!dlg || !dlg.open) return { ok: false, detail: 'no viewer after a plain click' };
    const shown = dlg.querySelector('.lb-img');
    await __cp.until(() => shown.complete && shown.naturalWidth > 0, 3000);
    await sleep(50);
    const stage = dlg.querySelector('.lb-stage');
    const r = stage.getBoundingClientRect();
    const sameSrc = shown.src === (one.currentSrc || one.src);
    stage.dispatchEvent(new WheelEvent('wheel', { deltaY: -600, clientX: r.left + r.width * 0.7,
      clientY: r.top + r.height * 0.4, bubbles: true, cancelable: true }));
    const zoomed = +dlg.dataset.scale;
    const t0 = shown.style.transform;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const ptr = (type, x, y, target) => (target || window).dispatchEvent(new PointerEvent(type,
      { clientX: x, clientY: y, button: 0, bubbles: true, cancelable: true, pointerId: 1 }));
    ptr('pointerdown', cx, cy, stage); ptr('pointermove', cx - 60, cy - 40); ptr('pointerup', cx - 60, cy - 40);
    const panned = shown.style.transform !== t0 && !!document.querySelector('dialog.lightbox');
    dlg.dispatchEvent(new KeyboardEvent('keydown', { key: '0', bubbles: true }));
    const fitAgain = +dlg.dataset.scale;
    await sleep(350);                                     // past the double-click grace
    ptr('pointerdown', cx, cy, stage); ptr('pointerup', cx, cy);
    await sleep(100);
    const closedByClick = !document.querySelector('dialog.lightbox');
    let step = null;
    if (multi) {
      multi.click(); await sleep(250);
      const d2 = document.querySelector('dialog.lightbox');
      const c0 = d2.querySelector('.lb-count').textContent;
      d2.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
      await sleep(100);
      const c1 = d2.querySelector('.lb-count').textContent;
      const commentable = d2.querySelectorAll('[data-pid], .hl, a').length;
      d2.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      await sleep(100);
      step = { c0, c1, commentable, closed: !document.querySelector('dialog.lightbox') };
    }
    let modifiedKeepsLink = null;
    const linked = document.querySelector('.doc a.fig-open img');
    if (linked) {
      const stop = e => e.preventDefault();       // no real new tab in the headless browser
      window.addEventListener('click', stop);
      linked.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true, button: 0 }));
      window.removeEventListener('click', stop);
      await sleep(100);
      modifiedKeepsLink = !document.querySelector('dialog.lightbox');
    }
    const after = scroll();
    const stepOk = !step || (/^1 \\/ \\d+$/.test(step.c0) && /^2 \\/ \\d+$/.test(step.c1) &&
                             step.commentable === 0 && step.closed);
    const detail = { sameSrc, zoomed, panned, fitAgain, closedByClick, step, modifiedKeepsLink,
                     before, after };
    return { ok: sameSrc && zoomed > 1 && panned && fitAgain === 1 && closedByClick && stepOk &&
                 modifiedKeepsLink !== false && JSON.stringify(before) === JSON.stringify(after),
             detail };
  })()`).catch(e => ({ ok: false, detail: String(e) }));
  if (res && res.skip) { console.log('SKIP  ' + name + '  ' + res.skip); return; }
  report(name, res);
  await evaluate(cdp, `(async () => {
    const img = [...document.querySelectorAll('.doc .figure img')].find(i => i.naturalWidth > 0);
    img.click(); await new Promise(r => setTimeout(r, 600)); return true;
  })()`);
  await shot(cdp, '6a-viewer.png');
  await evaluate(cdp, `(() => { const d = document.querySelector('dialog.lightbox');
    if (d) d.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); return true; })()`);
  if (!withFigurePage) return;
  const page = '(6a) the figure viewer opens on a figure\'s own page, captioned by its title';
  try {
    const id = await evaluate(cdp, `fetch('/api/figures/items').then(r => r.json()).then(list =>
      (list.find(f => f.thumb && f.thumb.current && f.thumb.current.src) || {}).id || null)`);
    if (!id) { console.log('SKIP  ' + page + '  no figure with an image'); return; }
    await go(cdp, '#/figures/' + encodeURIComponent(id));
    const got = await evaluate(cdp, `(async () => {
      const img = await __cp.until(() => [...document.querySelectorAll('.fig-item .fig-tile img')]
        .find(i => i.complete && i.naturalWidth > 0), 3000);
      if (!img) return { ok: false, detail: 'no loaded image on the figure page' };
      img.click(); await new Promise(r => setTimeout(r, 250));
      const dlg = document.querySelector('dialog.lightbox');
      const label = dlg && dlg.querySelector('.lb-label');
      const title = document.querySelector('.fig-item-title').textContent;
      const detail = { open: !!dlg, label: label && label.textContent, title };
      if (dlg) dlg.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      await new Promise(r => setTimeout(r, 100));
      detail.closed = !document.querySelector('dialog.lightbox');
      return { ok: detail.open && detail.label === title && detail.closed, detail };
    })()`);
    report(page, got);
  } catch (e) {
    report(page, { ok: false, detail: String(e) });
  }
}

/* (5a)-(5c) Resizable columns. Layout preferences live in localStorage, so each
   check starts and ends with none stored. */
const CLEAR_LAYOUT = `(() => {
  for (const k of Object.keys(localStorage)) if (k.includes(':layout:')) localStorage.removeItem(k);
  return true;
})()`;

async function dragReal(cdp, x0, y, x1) {
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: x0, y, button: 'none' });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: x0, y, button: 'left', buttons: 1, clickCount: 1 });
  for (let i = 1; i <= 6; i++) {
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: x0 + (x1 - x0) * i / 6, y, button: 'left', buttons: 1 });
  }
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: x1, y, button: 'left', buttons: 0, clickCount: 1 });
}

async function reloadReviewer(cdp) {
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
}

async function checkColumns(cdp, report) {
  const widths = `(() => {
    const r = el => el ? Math.round(el.getBoundingClientRect().width) : null;
    const wrap = document.querySelector('.reviewer');
    const h = document.getElementById('panel-splitter').getBoundingClientRect();
    return { panel: r(document.getElementById('thread-panel')), toc: r(document.querySelector('.reviewer .toc')),
             doc: r(document.querySelector('.reviewer .doc')), collapsed: wrap.classList.contains('toc-collapsed'),
             hx: h.left + h.width / 2, hy: h.top + h.height / 2 };
  })()`;
  // (5a) the panel handle: a real drag, a key, a reload, a double-click.
  let name = '(5a) dragging the panel handle resizes the panel, and the width survives a reload';
  try {
    await evaluate(cdp, CLEAR_LAYOUT);
    await reloadReviewer(cdp);
    const before = await evaluate(cdp, widths);
    await dragReal(cdp, before.hx, before.hy, before.hx - 120);
    await sleep(200);
    const dragged = await evaluate(cdp, widths);
    await evaluate(cdp, `(() => {
      const h = document.getElementById('panel-splitter'); h.focus();
      h.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }));
      return true;
    })()`);
    const keyed = await evaluate(cdp, widths);
    await ensureSettled(cdp);
    const reloaded = await evaluate(cdp, widths);
    await evaluate(cdp, `(() => { document.getElementById('panel-splitter')
      .dispatchEvent(new MouseEvent('dblclick', { bubbles: true })); return true; })()`);
    const reset = await evaluate(cdp, widths);
    const detail = { before: before.panel, dragged: dragged.panel, keyed: keyed.panel,
                     reloaded: reloaded.panel, reset: reset.panel };
    report(name, { ok: before.panel === 340 && dragged.panel === 460 && keyed.panel === 476 &&
                       reloaded.panel === 476 && reset.panel === 340, detail });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
  // (5b) the contents: the button, a reload, a drag past the minimum, a drag back out.
  name = '(5b) the contents collapse and reopen, by the button and by dragging';
  try {
    await evaluate(cdp, CLEAR_LAYOUT);
    await reloadReviewer(cdp);
    const open = await evaluate(cdp, widths);
    await evaluate(cdp, `(document.querySelector('.toc-toggle').click(), true)`);
    const clicked = await evaluate(cdp, widths);
    await ensureSettled(cdp);
    const kept = await evaluate(cdp, widths);
    await evaluate(cdp, `(document.querySelector('.toc-toggle').click(), true)`);
    const reopened = await evaluate(cdp, widths);
    const th = await evaluate(cdp, `(() => { const r = document.querySelector('.reviewer > .splitter').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
    await dragReal(cdp, th.x, th.y, th.x - 200);
    await sleep(150);
    const dragShut = await evaluate(cdp, widths);
    const th2 = await evaluate(cdp, `(() => { const r = document.querySelector('.reviewer > .splitter').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
    await dragReal(cdp, th2.x, th2.y, th2.x + 150);
    await sleep(150);
    const dragOpen = await evaluate(cdp, widths);
    const detail = { open: [open.toc, open.collapsed], clicked: [clicked.toc, clicked.collapsed],
                     kept: [kept.toc, kept.collapsed], reopened: [reopened.toc, reopened.collapsed],
                     dragShut: [dragShut.toc, dragShut.collapsed], dragOpen: [dragOpen.toc, dragOpen.collapsed] };
    report(name, { ok: open.toc === 220 && !open.collapsed && clicked.collapsed && clicked.toc === 30 &&
                       kept.collapsed && !reopened.collapsed && reopened.toc === 220 &&
                       dragShut.collapsed && !dragOpen.collapsed && dragOpen.toc === 250, detail });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
  await evaluate(cdp, CLEAR_LAYOUT);
}

/* (5c) Between 760 and 1100 px: still two columns (view | panel), and with no choice stored the
   contents start collapsed. Runs at a 1000 px window. */
const MID_CHECK = ['(5c) between 760 and 1100 px: two columns, the contents collapsed', `(async () => {
  const { sleep } = __rc; await sleep(200);
  const app = getComputedStyle(document.getElementById('app')).gridTemplateColumns.split(' ').length;
  const wrap = document.querySelector('.reviewer');
  const doc = Math.round(document.querySelector('.reviewer .doc').getBoundingClientRect().width);
  const detail = { appTracks: app, collapsed: wrap.classList.contains('toc-collapsed'), doc,
                   splitter: getComputedStyle(document.getElementById('panel-splitter')).display };
  return { ok: app === 3 && detail.collapsed && doc >= 360 && detail.splitter !== 'none', detail };
})()`, '5c-mid.png'];

/* Threads after revision rounds (tests/browser/revision_round.py), on a second copy of the
   example project served at roundUrl. roundFile is round.json plus, per thread, the pid and
   source of the block it should end on (expected_pid, expected_source; null for "unplaced").
   Every card is clicked: the block that flashes (or the item head) is where the page sends the
   reader. */
const NOTE_CHANGED = 'commented text was edited';
const NOTE_GUESS = 'text changed, best guess';

async function checkRound(cdp, report) {
  const round = JSON.parse(fs.readFileSync(roundFile, 'utf-8'));
  await loadAndPrepare(cdp, () => cdp.send('Page.navigate', { url: roundUrl }));
  const seen = await evaluate(cdp, `(async () => {
    const { sleep, hlsOf, reset } = __rc; reset(); await sleep(300);
    const out = [];
    for (const t of ${JSON.stringify(round.threads)}) {
      const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(t.thread_id) + '"]');
      if (!card) { out.push({ id: t.thread_id, missing: true }); continue; }
      const hls = hlsOf(card);
      document.querySelectorAll('.flash').forEach(e => e.classList.remove('flash', 'best-guess'));
      card.querySelector('.thread-head').click();
      await sleep(150);
      const flashed = document.querySelector('.doc .flash');
      const block = flashed && flashed.closest('[data-pid]');
      out.push({
        id: t.thread_id, expect: t.expect, want: t.expected_pid,
        note: card.dataset.note || null,
        shown: getComputedStyle(card.querySelector('.thread-head'), '::after').content,
        hlBlocks: [...new Set(hls.map(h => h.closest('[data-pid]').dataset.pid))],
        hlChanged: hls.some(h => h.classList.contains('changed')),
        target: block ? block.dataset.pid : (flashed && flashed.classList.contains('item-head')
                                             ? 'head' : null),
        guessFlash: !!(flashed && flashed.classList.contains('best-guess')),
        changes: !!card.querySelector('.show-changes'),
      });
    }
    return out;
  })()`);
  const judge = (s) => {
    if (s.missing) return false;
    if (s.expect === 'follows') return s.note === null && s.target === s.want;
    if (s.expect === 'changed') return s.note === NOTE_CHANGED && s.target === s.want;
    if (s.expect === 'rewritten') {
      return ([NOTE_CHANGED, NOTE_GUESS].includes(s.note) && s.target === s.want) ||
        (!!s.note && s.note.startsWith('text not found') && s.target === 'head');
    }
    return !!s.note && s.note !== NOTE_CHANGED;     // unplaced: never placed confidently
  };
  // A note is also what the card shows after its header.
  const wrong = seen.filter(s => !judge(s) || (s.note && !s.shown.includes(s.note)));
  report('(9a) after two revision rounds every thread points where its expectation says',
         { ok: seen.length === round.threads.length && wrong.length === 0,
           detail: { threads: seen.length, wrong } });
  const astray = seen.filter(s => s.hlBlocks.some(pid => pid !== s.want));
  report('(9b) no highlight sits in a block other than its thread\'s own',
         { ok: astray.length === 0, detail: astray });
  const guesses = seen.filter(s => s.note === NOTE_GUESS);
  const orphans = seen.filter(s => s.note && s.note.startsWith('text not found'));
  report('(9d) a best-guess card click flashes its candidate with the dashed outline',
         { ok: guesses.length > 0 && guesses.every(s => s.guessFlash && s.target),
           detail: guesses.length ? guesses : 'no best guess in this round: choose a round seed '
                                              + 'that leaves one (run_check.py ROUND_SEEDS)' });
  report('(9e) an orphan card click goes to the item head',
         { ok: orphans.length > 0 && orphans.every(s => s.target === 'head'), detail: orphans });

  const changed = round.threads.find(t => t.expect === 'changed');
  const res = await evaluate(cdp, `(async () => {
    const { sleep } = __rc;
    const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(${JSON.stringify(changed.thread_id)}) + '"]');
    const button = card && card.querySelector('.show-changes');
    if (!button) return { ok: false, detail: 'no Show changes on a changed thread' };
    button.click(); await sleep(100);
    const panel = card.querySelector('.changes');
    const ins = panel ? [...panel.querySelectorAll('.changes-text ins.diff-ins')].map(e => e.textContent) : [];
    const del = panel ? [...panel.querySelectorAll('.changes-text del.diff-del')].map(e => e.textContent) : [];
    const marked = panel ? panel.querySelectorAll('.diff-mark').length : 0;
    const expanded = button.getAttribute('aria-expanded');
    return { ok: !!panel && ins.some(t => t.includes(${JSON.stringify(round.replacement)})) &&
                 del.length > 0 && marked > 0 && expanded === 'true',
             detail: { ins, del, marked, expanded } };
  })()`);
  report('(9c) Show changes on a changed thread shows the replacement inserted', res);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });
  await sleep(300);
  await shot(cdp, '9-round.png');
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
  await sleep(300);
  await shot(cdp, '9-round-dark.png');
  await cdp.send('Emulation.setEmulatedMedia', { features: [] });

  const sources = await evaluate(cdp, `(async () => {
    const targets = [...new Set(${JSON.stringify(round.threads.map(t => t.address))})];
    const data = await (await fetch('/api/threads?' + targets.map(t => 'target=' + encodeURIComponent(t)).join('&'))).json();
    return data.threads.map(t => ({ id: t.thread_id, source: t.source }));
  })()`);
  const byId = new Map(sources.map(s => [s.id, s.source]));
  const off = round.threads.filter(t => t.expected_source).filter(t => {
    const s = byId.get(t.thread_id) || {};
    const e = t.expected_source;
    return t.expect !== 'rewritten' && !(s.path === e.path && s.line_start === e.line_start &&
                                         s.line_end === e.line_end);
  }).map(t => ({ id: t.thread_id, got: byId.get(t.thread_id), want: t.expected_source }));
  report('(9f) each thread\'s source lines are those of the block it should end on',
         { ok: off.length === 0, detail: off });
}

/* ---- editing: (10a)-(10j) on the round copy, which has editing on ---- */

function runLectern(args) {
  return new Promise((resolve, reject) => {
    const py = spawn('python', ['-m', 'lectern', ...args], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '', err = '';
    py.stdout.on('data', d => { out += d; });
    py.stderr.on('data', d => { err += d; });
    py.on('close', code => (code === 0 ? resolve(out.trim())
                                         : reject(new Error('lectern ' + args.join(' ') + ': ' + err))));
  });
}

/* loadAndPrepare, giving up after 20 s: a write that fails reloads nothing. */
function reloadOn(cdp, trigger) {
  return withTimeout(loadAndPrepare(cdp, trigger), 20000, 'the page to load again');
}

async function key(cdp, name, code, vk, modifiers = 0) {
  await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: name, code, windowsVirtualKeyCode: vk, modifiers });
  await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: name, code, windowsVirtualKeyCode: vk, modifiers });
}

/* A file's lines with lines a..b (1-based) replaced by `text`'s (the example files use "\n"). */
function withSpan(file, a, b, text) {
  const lines = file.split('\n');
  lines.splice(a - 1, b - a + 1, ...text.split('\n'));
  return lines.join('\n');
}

/* A word of a block's page text that its source holds exactly once as a word (never a control
   sequence's name): changing it changes the page and nothing else. */
function wordToChange(pageText, source) {
  for (const m of pageText.matchAll(/[A-Za-z]{4,}/g)) {
    const re = new RegExp('(?<![\\\\\\w])' + m[0] + '(?!\\w)', 'g');
    if ((source.match(re) || []).length === 1) return { word: m[0], re: re };
  }
  return null;
}

/* Hover a block with the real mouse, click the Edit button, and wait for the editor:
   {src, text} (the source the editor opened with, the block's page text), or null. */
async function openBlockEditor(cdp, pid) {
  const at = await evaluate(cdp, `(async () => {
    const { sleep, settle } = __rc;
    const el = document.querySelector('.doc [data-pid="' + CSS.escape(${JSON.stringify(pid)}) + '"]');
    if (!el) return null;
    el.closest('section.doc-item').classList.remove('collapsed');
    const pane = document.querySelector('.doc');
    const r = el.getBoundingClientRect(), p = pane.getBoundingClientRect();
    pane.scrollTop += r.top - p.top - p.height / 3;
    await settle(pane);
    const q = el.getBoundingClientRect();
    return { x: q.left + Math.min(30, q.width / 2), y: q.top + Math.min(6, q.height / 2) };
  })()`);
  if (!at) return null;
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: at.x, y: at.y });
  await sleep(150);
  const button = await evaluate(cdp, `(() => {
    const b = document.querySelector('.edit-button');
    if (!b || b.hidden) return null;
    const r = b.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  })()`);
  if (!button) return null;
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: button.x, y: button.y });
  await clickReal(cdp, button.x, button.y);
  return evaluate(cdp, `(async () => {
    const box = await __cp.until(() => document.querySelector('.block-editor textarea'));
    if (!box) return null;
    const { blockText } = await import('/web/text.js');
    const el = document.querySelector('.doc [data-pid="' + CSS.escape(${JSON.stringify(pid)}) + '"]');
    const src = await (await fetch('/api/reviewer/source?item=' +
      encodeURIComponent(el.closest('section.doc-item').dataset.item) + '&pid=' +
      encodeURIComponent(${JSON.stringify(pid)}))).json();
    return { src: src, text: blockText(el).text, value: box.value, focused: document.activeElement === box };
  })()`);
}

/* Replace the open editor's text by typing it, then save with Ctrl+Enter and wait for the
   reload the save makes. */
async function typeAndSave(cdp, text) {
  await evaluate(cdp, `(() => { const t = document.querySelector('.block-editor textarea');
    t.focus(); t.setSelectionRange(0, t.value.length); return true; })()`);
  await cdp.send('Input.insertText', { text });
  await reloadOn(cdp, () => key(cdp, 'Enter', 'Enter', 13, 2));
}

/* Edit a block through the page and compare its file with the expected bytes. */
async function editThroughPage(cdp, round, pid, change) {
  const opened = await openBlockEditor(cdp, pid);
  if (!opened) return { ok: false, detail: { pid, error: 'no editor opened' } };
  const file = path.join(round.project, opened.src.path);
  const before = fs.readFileSync(file, 'utf-8');
  const after = change(opened.src.text, opened.text);
  if (after === null) return { ok: false, detail: { pid, error: 'nothing to change' } };
  await typeAndSave(cdp, after);
  const now = fs.readFileSync(file, 'utf-8');
  const expected = withSpan(before, opened.src.line_start, opened.src.line_end, after);
  return { ok: opened.value === opened.src.text && opened.focused && now === expected,
           original: opened.src.text,
           detail: { pid, path: opened.src.path, lines: [opened.src.line_start, opened.src.line_end],
                     opened: opened.value === opened.src.text, focused: opened.focused,
                     file: now === expected } };
}

const upperWord = (src, text) => {
  const w = wordToChange(text, src);
  return w ? src.replace(w.re, w.word.toUpperCase()) : null;
};

/* What the page shows of the marks: every marked block with its text by the page's own text
   layer against the server's, and its marks. */
const MARKS_NOW = `(async () => {
  const { blockText } = await import('/web/text.js');
  const out = [];
  for (const sec of document.querySelectorAll('section.doc-item')) {
    const item = await (await fetch('/api/reviewer/items/' + encodeURIComponent(sec.dataset.item))).json();
    const server = new Map(item.blocks.map((b) => [b.pid, b.text]));
    for (const el of sec.querySelectorAll('.prose [data-edit-id]')) {
      out.push({ pid: el.dataset.pid, edit: el.dataset.editId, state: el.dataset.editState,
                 same: blockText(el).text === server.get(el.dataset.pid),
                 ins: [...el.querySelectorAll('ins.tc-ins')].map((e) => e.textContent),
                 del: [...el.querySelectorAll('del.tc-del')].map((e) => e.textContent),
                 math: el.querySelectorAll('.tc-math').length });
    }
  }
  return out;
})()`;

async function checkEditing(cdp, report) {
  const round = JSON.parse(fs.readFileSync(roundFile, 'utf-8'));
  // Navigating to the URL the page is on changes nothing and loads nothing: reload it.
  const here = await evaluate(cdp, 'location.href');
  await reloadOn(cdp, () => (here === roundUrl ? cdp.send('Page.reload')
                                              : cdp.send('Page.navigate', { url: roundUrl })));
  await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); return true; })()`);
  const [onThread, alone] = round.edits;
  const where = async (editId) => evaluate(cdp, `(async () => {
    const item = ${JSON.stringify(editId)}.split('/')[1].split('~')[0];
    const data = await (await fetch('/api/reviewer/items/' + encodeURIComponent(item))).json();
    const e = data.edits.find((x) => x.edit_id === ${JSON.stringify(editId)});
    return e ? { now: e.now, effective: e.effective, thread_now: e.thread_now } : null;
  })()`);

  // (10c) the round's two edits are marked, the text layer reads past the marks, and a
  // change bar opens its card.
  let marks = await evaluate(cdp, MARKS_NOW);
  const roundMarked = round.edits.map(e => marks.find(m => m.edit === e.edit_id));
  const barToCard = await evaluate(cdp, `(async () => {
    const { sleep, settle } = __rc;
    const el = document.querySelector('.prose [data-edit-id="' + CSS.escape(${JSON.stringify(alone.edit_id)}) + '"]');
    if (!el) return { ok: false, detail: 'no marked block' };
    const pane = document.querySelector('.doc');
    pane.scrollTop += el.getBoundingClientRect().top - pane.getBoundingClientRect().top - 200;
    await settle(pane);
    const r = el.getBoundingClientRect();
    return { x: r.left - 12, y: r.top + 6 };
  })()`);
  if (barToCard.x !== undefined) {
    await clickReal(cdp, barToCard.x, barToCard.y);
    await sleep(250);
  }
  const flashed = await evaluate(cdp, `!!document.querySelector('.edit-card.flash[data-edit-id="' + CSS.escape(${JSON.stringify(alone.edit_id)}) + '"]')`);
  report('(10c) the round\'s edits are marked; the text layer reads past the marks; a change bar opens its card',
         { ok: roundMarked.every(m => m && m.same && m.ins.some(t => t.includes(round.edited)) &&
                                     m.del.length > 0) && marks.every(m => m.same) && flashed,
           detail: { roundMarked, flashed } });

  // (10j) the thread on the edited paragraph still points at it.
  const placed = await evaluate(cdp, `(async () => {
    const { hlsOf } = __rc;
    const card = document.querySelector('.thread[data-thread-id="' + CSS.escape(${JSON.stringify(onThread.thread_id)}) + '"]');
    const block = document.querySelector('.prose [data-edit-id="' + CSS.escape(${JSON.stringify(onThread.edit_id)}) + '"]');
    if (!card || !block) return { ok: false, detail: { card: !!card, block: !!block } };
    const hls = hlsOf(card);
    const quoted = JSON.parse(card.dataset.anchor || '{}').quote;
    return { ok: !card.dataset.note && (!quoted || (hls.length > 0 && hls.every(h => block.contains(h)))),
             detail: { note: card.dataset.note || null, quoted: !!quoted, hls: hls.length, block: block.dataset.pid } };
  })()`);
  report('(10j) the threads on an edited block still point at it', placed);

  // (10a) a paragraph, through the page: the file holds the new text, and only that span.
  const para = await evaluate(cdp, `(() => {
    const el = [...document.querySelectorAll('.prose > p[data-pid]')].find((p) =>
      !p.dataset.editId && !p.querySelector('.hl, .math') && p.textContent.length > 60);
    return el ? el.dataset.pid : null;
  })()`);
  const a = await editThroughPage(cdp, round, para, upperWord);
  report('(10a) a paragraph edited through the page lands in its file, nothing else changed', a);

  // (10b) a heading, a caption and an equation.
  const picks = await evaluate(cdp, `(() => {
    const pid = (sel) => { const el = document.querySelector(sel); return el ? el.dataset.pid : null; };
    return { heading: pid('.prose > h2[data-pid], .prose > h3[data-pid], .prose > h4[data-pid]'),
             caption: pid('.prose figcaption [data-pid]'),
             equation: pid('.prose .equation[data-pid]') ||
               ([...document.querySelectorAll('.prose > p[data-pid]')].find((p) =>
                 p.querySelector('.math[data-display="1"]') && !p.dataset.editId) || {}).dataset?.pid || null };
  })()`);
  const b = [];
  for (const kind of ['heading', 'caption', 'equation']) {
    if (!picks[kind]) { b.push({ ok: false, detail: { kind, error: 'none on the page' } }); continue; }
    const change = kind === 'equation'
      ? (src) => (src.includes(' = ') ? src.replace(' = ', ' \\approx ') : null)
      : upperWord;
    const res = await editThroughPage(cdp, round, picks[kind], change);
    res.detail.kind = kind;
    b.push(res);
  }
  const shown = await evaluate(cdp, `(() => !!document.querySelector('.math[data-tex*="approx"]'))()`);
  report('(10b) a heading, a caption and an equation edited through the page',
         { ok: b.every(r => r.ok) && shown, detail: { edits: b.map(r => r.detail), approx: shown } });
  await shot(cdp, '10-edits.png');

  // (10d) unsaved text in the editor is offered back after a reload.
  const target = await evaluate(cdp, `(() => {
    const el = [...document.querySelectorAll('.prose > p[data-pid]')].find((p) =>
      !p.dataset.editId && !p.querySelector('.hl, .math') && p.textContent.length > 60);
    return el ? el.dataset.pid : null;
  })()`);
  const opened = await openBlockEditor(cdp, target);
  const typed = 'Unsaved words from a reload check. ';
  let d = { ok: false, detail: 'no editor' };
  if (opened) {
    await evaluate(cdp, `(() => { const t = document.querySelector('.block-editor textarea');
      t.focus(); t.setSelectionRange(0, 0); return true; })()`);
    await cdp.send('Input.insertText', { text: typed });
    d = await withDialogWatch(cdp, async () => {
      await reloadOn(cdp, () => cdp.send('Page.reload'));
      return evaluate(cdp, `(() => { const box = document.querySelector('.block-editor');
        return { open: !!box, value: box ? box.querySelector('textarea').value.slice(0, 40) : null,
                 restored: !!(box && box.querySelector('.restored')),
                 hidden: !!document.querySelector('.doc [data-pid="' + CSS.escape(${JSON.stringify(target)}) + '"][hidden]') }; })()`);
    });
    d = { ok: d.open && d.value.startsWith(typed.slice(0, 20)) && d.restored && d.hidden, detail: d };
  }
  report('(10d) unsaved text in the editor is offered back after a reload', d);

  // (10e) a change to the lines underneath: the save is a 409 with the server's message, and
  // the text stays in the editor and in storage.
  let e = { ok: false, detail: 'no editor' };
  const open = await evaluate(cdp, `(() => { const box = document.querySelector('.block-editor');
    return box ? box.dataset.editPid : null; })()`);
  if (open) {
    const src = await evaluate(cdp, `(async () => { const box = document.querySelector('.block-editor');
      const sec = box.closest('section.doc-item');
      return (await fetch('/api/reviewer/source?item=' + encodeURIComponent(sec.dataset.item) +
        '&pid=' + encodeURIComponent(box.dataset.editPid))).json(); })()`);
    const firstLine = src.text.split('\n')[0];
    await runThreadHelper(['replace-text', round.project, src.path, firstLine, firstLine + ' (agent)']);
    await evaluate(cdp, `(() => {
      document.querySelectorAll('.toast').forEach(t => t.remove());
      document.querySelector('.block-editor textarea').focus();
      return true; })()`);
    await key(cdp, 'Enter', 'Enter', 13, 2);
    e = await evaluate(cdp, `(async () => {
      const toast = await __cp.until(() => document.querySelector('.toast'));
      const box = document.querySelector('.block-editor');
      const stored = Object.keys(sessionStorage).some(k => k.includes(':edit:'));
      return { toast: toast ? toast.textContent : null, open: !!box,
               kept: !!box && box.querySelector('textarea').value.startsWith(${JSON.stringify(typed.slice(0, 20))}),
               stored: stored };
    })()`);
    e = { ok: !!e.toast && e.toast.includes('changed since the page loaded') && e.open && e.kept &&
               e.stored, detail: e };
    // Clean up: discard the text (the editor asks; the watch answers).
    await withDialogWatch(cdp, async () => evaluate(cdp, `(() => {
      document.querySelector('.block-editor .cancel').click(); return true; })()`));
  }
  report('(10e) a save over lines changed underneath is a 409 that keeps the text', e);

  // (10f) Revert an unreviewed edit: the file holds the old text again.
  const reverted = await evaluate(cdp, `(() => {
    const cards = [...document.querySelectorAll('.edit-card')].filter(c => c.querySelector('button.revert'));
    const mine = cards.find(c => JSON.parse(c.dataset.anchor || '{}').pid === ${JSON.stringify(para)});
    return mine ? mine.dataset.editId : null;
  })()`);
  let f = { ok: false, detail: 'no edit card with Revert for the paragraph' };
  if (reverted && a.detail.path) {
    const file = path.join(round.project, a.detail.path);
    await reloadOn(cdp, () => evaluate(cdp, `(() => {
      document.querySelector('.edit-card[data-edit-id="' + CSS.escape(${JSON.stringify(reverted)}) + '"] button.revert').click();
      return true; })()`));
    const span = fs.readFileSync(file, 'utf-8').split('\n')
      .slice(a.detail.lines[0] - 1, a.detail.lines[1]).join('\n');
    const state = await where(reverted);
    f = { ok: span === a.original && !!state && state.effective === 'reverted',
          detail: { edit: reverted, back: span === a.original, state } };
  }
  report('(10f) Revert puts an unreviewed edit\'s old text back', f);

  // (10g) accepted with the CLI: after a reload its marks are gone and its card is reviewed.
  await runLectern(['--root', round.project, 'edits', 'accept', alone.edit_id, '--as', 'AI']);
  await reloadOn(cdp, () => cdp.send('Page.reload'));
  const g = await evaluate(cdp, `(() => {
    const block = document.querySelector('.prose [data-edit-id="' + CSS.escape(${JSON.stringify(alone.edit_id)}) + '"]');
    const card = document.querySelector('.edit-card[data-edit-id="' + CSS.escape(${JSON.stringify(alone.edit_id)}) + '"]');
    return { marked: !!block, card: !!card, hidden: !!card && card.hidden };
  })()`);
  report('(10g) an edit accepted with the CLI shows no marks after a reload',
         { ok: !g.marked && g.card && g.hidden, detail: g });

  // (10h) flagged with the CLI: the thread waits on the reviewer, the card links it.
  const flagged = JSON.parse(await runLectern(['--root', round.project, 'edits', 'flag',
    onThread.edit_id, '--as', 'AI', '--text', 'Is this change meant? (browser check)', '--json']));
  await reloadOn(cdp, () => cdp.send('Page.reload'));
  const h = await evaluate(cdp, `(() => {
    const thread = document.querySelector('.thread[data-thread-id="' + CSS.escape(${JSON.stringify(flagged.thread_id)}) + '"]');
    const card = document.querySelector('.edit-card[data-edit-id="' + CSS.escape(${JSON.stringify(onThread.edit_id)}) + '"]');
    const block = document.querySelector('.prose [data-edit-id="' + CSS.escape(${JSON.stringify(onThread.edit_id)}) + '"]');
    return { waiting: thread ? (thread.querySelector('.waiting') || {}).textContent || null : null,
             link: card && card.querySelector('.edit-thread') ? card.querySelector('.edit-thread').textContent : null,
             bar: block ? block.dataset.editState : null };
  })()`);
  report('(10h) an edit flagged with the CLI opens a thread waiting on the reviewer, linked from its card',
         { ok: !!h.waiting && h.waiting.includes('AB') && !!h.link &&
               h.link.includes(flagged.thread_id) && h.bar === 'flagged', detail: h });

  // (10i) the "show edits" switch hides marks and bars, keeps the cards, and is remembered.
  const box = await evaluate(cdp, `(() => { const r = document.querySelector('#show-edits').getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await clickReal(cdp, box.x, box.y);
  await sleep(150);
  const off = await evaluate(cdp, `(() => ({
    hidden: document.querySelector('.reviewer').classList.contains('edits-hidden'),
    del: [...document.querySelectorAll('del.tc-del')].every(d => getComputedStyle(d).display === 'none'),
    bars: [...document.querySelectorAll('.prose [data-edit-state]')].every(b => getComputedStyle(b, '::after').display === 'none'),
    cards: document.querySelectorAll('.edit-card').length }))()`);
  await reloadOn(cdp, () => cdp.send('Page.reload'));
  const kept = await evaluate(cdp, `(() => ({ checked: document.querySelector('#show-edits').checked,
    hidden: document.querySelector('.reviewer').classList.contains('edits-hidden') }))()`);
  const box2 = await evaluate(cdp, `(() => { const r = document.querySelector('#show-edits').getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await clickReal(cdp, box2.x, box2.y);
  await sleep(150);
  const on = await evaluate(cdp, `!document.querySelector('.reviewer').classList.contains('edits-hidden')`);
  report('(10i) the show-edits switch hides the marks and bars, keeps the cards, and is remembered',
         { ok: off.hidden && off.del && off.bars && off.cards > 0 && !kept.checked && kept.hidden && on,
           detail: { off, kept, on } });
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
  await sleep(300);
  await shot(cdp, '10-edits-dark.png');
  await cdp.send('Emulation.setEmulatedMedia', { features: [] });
}

/* (10k) the main copy has editing off: no Edit button, and the route refuses. */
async function checkNoEditing(cdp, report) {
  const res = await evaluate(cdp, `(async () => {
    const { sleep } = __rc;
    const el = document.querySelector('.prose > p[data-pid]');
    el.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    await sleep(100);
    const r = await fetch('/api/reviewer/edits', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item: 'x', pid: 'x', path: 'x', line_start: 1, line_end: 1,
                             before: 'x', after: 'y' }) });
    const body = await r.json();
    return { ok: !document.querySelector('.edit-button') && !document.querySelector('#show-edits') &&
                 r.status === 400 && /editing/.test(body.error || ''),
             detail: { button: !!document.querySelector('.edit-button'), status: r.status, error: body.error } };
  })()`);
  report('(10k) with editing off: no Edit button, and the edit route refuses', res);
}

async function latexProject(cdp) {
  return evaluate(cdp, `(async () => {
    for (const s of await (await fetch('/api/reviewer/items')).json()) {
      const item = await (await fetch('/api/reviewer/items/' + encodeURIComponent(s.id))).json();
      if (item.source && item.source.endsWith('.tex')) return true;
    }
    return false;
  })()`);
}

async function checkLatex(cdp, report) {
  const checks = [
    ['(4a) every block\'s text on the page is the server\'s text', `(async () => {
      const { blockText } = await import('/web/text.js');
      const bad = []; let n = 0;
      for (const s of await (await fetch('/api/reviewer/items')).json()) {
        const item = await (await fetch('/api/reviewer/items/' + encodeURIComponent(s.id))).json();
        for (const b of item.blocks) {
          const el = document.querySelector('[data-pid="' + CSS.escape(b.pid) + '"]');
          if (!el) { bad.push({ pid: b.pid, missing: true }); continue; }
          n++;
          const got = blockText(el).text;
          if (got !== b.text) bad.push({ pid: b.pid, got: got.slice(0, 80), want: b.text.slice(0, 80) });
        }
      }
      return { ok: n >= 20 && bad.length === 0, detail: { blocks: n, bad: bad.slice(0, 5) } };
    })()`],
    ['(4c) a double-click on an equation opens a draft on that equation', `(async () => {
      const { gut, sleep } = __rc; __rc.reset(); await sleep(200);
      const eq = document.querySelector('.prose .equation[data-pid]');
      if (!eq) return { ok: false, detail: 'no display equation' };
      eq.scrollIntoView({ block: 'center' }); await sleep(200);
      eq.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
      const draft = await __cp.until(() => gut.querySelector('.thread.draft'));
      const detail = { draft: !!draft, pid: draft && draft.dataset.targetPid, want: eq.dataset.pid };
      if (draft) draft.querySelector('.cancel').click();          // NEVER Save
      await sleep(100);
      return { ok: !!draft && detail.pid === eq.dataset.pid, detail };
    })()`],
    ['(4e) subfigures show as lettered panels; note counts show in the contents', `(async () => {
      const panels = document.querySelector('figure.panels');
      if (!panels) return { ok: false, detail: 'no panels slot' };
      const sec = panels.closest('section.doc-item');
      const owner = await (await fetch('/api/reviewer/items/' + encodeURIComponent(sec.dataset.item))).json();
      const slot = owner.figures.find(f => f.fid === panels.dataset.fid);
      const tiles = panels.querySelectorAll('.panel').length;
      const letters = [...panels.querySelectorAll('.panel figcaption')]
        .map(c => (/^\\(([a-z])\\)/.exec(c.textContent) || [])[1]).filter(Boolean);
      const wantLetters = slot.panels.map(p => p.letter).filter(Boolean);
      const items = await (await fetch('/api/reviewer/items')).json();
      const want = items.map(s => (s.badges.find(b => b.kind === 'notes') || {}).count || 0);
      const got = items.map(s => {
        const n = document.querySelector('.toc a[data-item="' + s.id + '"] .count.notes');
        return n ? +n.textContent : 0;
      });
      const detail = { tiles, panels: slot.panels.length, letters, wantLetters, want, got };
      return { ok: tiles === slot.panels.length &&
                   JSON.stringify(letters) === JSON.stringify(wantLetters) &&
                   want.some(Boolean) && JSON.stringify(got) === JSON.stringify(want), detail };
    })()`],
  ];
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
  for (const [name, expr] of checks) {
    let res;
    try { res = await evaluate(cdp, expr); } catch (e) { res = { ok: false, detail: String(e) }; }
    report(name, res);
  }
  await shot(cdp, '4-latex.png');
  const name = '(4e) note counts show on the home page';
  try {
    await go(cdp, '#/');
    const res = await evaluate(cdp, `(async () => {
      const row = await __cp.until(() => document.querySelector('.card .count[data-kind="notes"]'));
      return { ok: !!row && row.title === 'notes', detail: { found: !!row } };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* Comments on bullets. A list is one block, so its highlights cross element boundaries: every
   way of picking text in one must quote what was picked, highlight exactly that after a
   reload, and leave the list laid out as it was. */
async function checkLists(cdp, report) {
  const names = {
    drag: '(13a) a comment across bullets highlights them and leaves the list as it was',
    triple: '(13b) a triple-click on a bullet (real mouse) comments on that bullet',
    double: '(13c) a double-click on a bullet (real mouse) comments on that bullet, not the list',
    marks: '(13d) tracked changes at a bullet boundary stay inside the bullets',
  };
  const SHAPE = `(() => [...document.querySelectorAll('.prose > ul, .prose > ol')].map(el => ({
    pid: el.dataset.pid,
    children: [...el.querySelectorAll('ul, ol'), el].every(
      l => [...l.children].every(c => c.tagName === 'LI')),
    items: [...el.querySelectorAll('li')].map(li => {
      const r = li.getBoundingClientRect(), t = el.getBoundingClientRect();
      return [li.textContent, Math.round(r.top - t.top), Math.round(r.height)]; }) })))()`;
  const mouse = async (at, clicks) => {
    for (let n = 1; n <= clicks; n++) {
      const ev = { x: at.x, y: at.y, button: 'left', clickCount: n };
      await cdp.send('Input.dispatchMouseEvent', { ...ev, type: 'mousePressed', buttons: 1 });
      await cdp.send('Input.dispatchMouseEvent', { ...ev, type: 'mouseReleased', buttons: 0 });
    }
    await sleep(300);
  };
  const save = async () => {
    const draft = await evaluate(cdp, `(() => {
      const d = document.querySelector('.thread.draft');
      if (!d) return false;
      const ta = d.querySelector('textarea');
      ta.value = 'a comment on a bullet'; ta.dispatchEvent(new Event('input', { bubbles: true }));
      return true; })()`);
    if (!draft) throw new Error('no draft opened');
    const before = await evaluate(cdp, IDS);
    await loadAndPrepare(cdp, () => evaluate(cdp,
      `(document.querySelector('.thread.draft .save').click(), true)`));
    return evaluate(cdp, `(async () => {
      const { threads } = await (await fetch('/api/threads')).json();
      const t = threads.find(x => !${JSON.stringify(before)}.includes(x.thread_id));
      if (!t) return null;
      const norm = s => s.replace(/\\s+/g, ' ').trim();
      const hls = [...document.querySelectorAll('.hl[data-thread-id="' +
        CSS.escape(t.thread_id) + '"]')];
      // Text inside math is not part of a quote.
      const text = hls.map(e => { const c = e.cloneNode(true);
        c.querySelectorAll('.math').forEach(m => m.remove()); return c.textContent; }).join(' ');
      return { id: t.thread_id, quote: norm(t.anchor.quote), text: norm(text), spans: hls.length };
    })()`);
  };
  const IDS = `fetch('/api/threads').then(r => r.json()).then(d => d.threads.map(t => t.thread_id))`;
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const squash = (s) => s.replace(/\s+/g, '');
  const point = (li) => `(() => {
    const el = document.querySelectorAll('.prose > ul, .prose > ol')[${li[0]}];
    const item = el.querySelectorAll('li')[${li[1]}];
    item.scrollIntoView({ block: 'center' });
    const w = document.createTreeWalker(item, NodeFilter.SHOW_TEXT);
    let n; while ((n = w.nextNode()) && !n.nodeValue.trim());
    const at = n.nodeValue.search(/\\S/) + 6;
    const r = document.createRange(); r.setStart(n, at); r.setEnd(n, at + 1);
    const b = r.getBoundingClientRect();
    return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()`;
  await go(cdp, '#/reviewer');
  await ensureSettled(cdp);
  const lists = await evaluate(cdp, SHAPE);
  if (!lists.length) { console.log('SKIP  (13a)-(13d) no list on the page'); return; }
  // Which [list, item] each way of picking is tried on.
  const picks = lists.flatMap((l, n) => l.items.map((_, i) => [n, i]));
  const attempt = async (name, tries) => {
    const detail = [];
    let ok = true;
    for (const [label, pick, want] of tries) {
      try {
        const before = await evaluate(cdp, SHAPE);
        await evaluate(cdp, `(__rc.reset(), true)`);
        await pick();
        const got = await save();
        const shape = same(before, await evaluate(cdp, SHAPE));
        const good = !!got && shape && got.spans > 0 && squash(got.text) === squash(got.quote) &&
          (!want || want(got.quote));
        ok = ok && good;
        detail.push(good ? label : { label, shape, got });
      } catch (e) { ok = false; detail.push({ label, error: String(e) }); }
    }
    report(name, { ok: ok && tries.length > 0, detail });
  };
  const button = async () => {
    const shown = await evaluate(cdp, `(async () => {
      const b = document.getElementById('comment-button');
      if (b.hidden) return false;
      b.click(); await __rc.sleep(200); return true; })()`);
    if (!shown) throw new Error('no Comment button');
  };
  const drag = (n, a, b) => async () => {
    await evaluate(cdp, `(() => {
      const items = document.querySelectorAll('.prose > ul, .prose > ol')[${n}].querySelectorAll('li');
      const texts = li => { const w = document.createTreeWalker(li, NodeFilter.SHOW_TEXT);
        const out = []; let t; while ((t = w.nextNode())) if (t.nodeValue.trim()) out.push(t);
        return out; };
      const from = texts(items[${a}])[0], to = texts(items[${b}])[0];
      const lead = to.nodeValue.search(/\\S/);
      getSelection().setBaseAndExtent(from, from.nodeValue.search(/\\S/) + 4, to, lead + 8);
      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true })); return true; })()`);
    await button();
  };
  const own = (n, i) => {
    const text = squash(lists[n].items[i][0]);
    return (q) => text.startsWith(squash(q).slice(0, 12)) &&
      !lists[n].items.some((it, j) => j !== i && !text.includes(squash(it[0])) &&
                           squash(q).includes(squash(it[0])));
  };
  const at = ([n, i], clicks) => async () => {
    const p = await evaluate(cdp, point([n, i]));
    await sleep(150);
    await mouse(p, clicks);
  };
  const last = (n) => lists[n].items.length - 1;
  await attempt(names.drag, lists.flatMap((_, n) => [
    ['list ' + n + ', first two bullets', drag(n, 0, 1)],
    ['list ' + n + ', first to last bullet', drag(n, 0, last(n))]]));
  await shot(cdp, '13-lists.png');
  // Text already highlighted takes no double-click comment: clear the slate between the two.
  const clear = () => evaluate(cdp, `(document.querySelectorAll('.prose li .hl').forEach(h =>
    h.replaceWith(...h.childNodes)), document.querySelectorAll('.prose li').forEach(li =>
    li.normalize()), true)`);
  await attempt(names.triple, picks.map((p) => ['bullet ' + p, async () => {
    await clear(); await at(p, 3)(); await button(); }, own(...p)]));
  await attempt(names.double, picks.map((p) => ['bullet ' + p, async () => {
    await clear(); await at(p, 2)(); }, own(...p)]));
  try {
    const res = await evaluate(cdp, `(async () => {
      const { paintMarks } = await import('/modules/reviewer/edit.js');
      const box = document.createElement('div');
      box.className = 'prose';
      document.querySelector('.doc').appendChild(box);
      const out = [];
      const text = '\\nOne here.\\nTwo here.\\nThree here.\\n';
      for (const at of [0, 1, 10, 11, 20, 21, 33, text.length]) {
        box.innerHTML = '<ul>\\n<li>One here.</li>\\n<li>Two here.</li>\\n<li>Three here.</li>\\n</ul>';
        const ul = box.firstChild;
        paintMarks(ul, { deletions: [[at, 'gone ']], ranges: [[0, text.length]] });
        out.push({ at, ok: [...ul.children].every(c => c.tagName === 'LI') &&
          ul.querySelectorAll('li').length === 3 && ul.querySelectorAll('li .tc-del').length === 1 &&
          ul.querySelectorAll('li .tc-ins').length === 3 });
      }
      box.remove();
      return { ok: out.every(o => o.ok), detail: out.filter(o => !o.ok) };
    })()`);
    report(names.marks, res);
  } catch (e) { report(names.marks, { ok: false, detail: String(e) }); }
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const { proc, profile, wsUrl } = await launch();
  let cdp, failures = 0;
  const pageErrors = [];
  const report = (name, res) => {
    console.log((res.ok ? 'PASS  ' : 'FAIL  ') + name + '  ' + JSON.stringify(res.detail));
    if (!res.ok) failures++;
  };
  const run = async ([name, expr, after]) => {
    let res;
    try { res = await evaluate(cdp, expr); } catch (e) { res = { ok: false, detail: String(e) }; }
    if (res && res.skip) { console.log('SKIP  ' + name + '  ' + res.skip); return; }
    report(name, res);
    if (after) await shot(cdp, after);
  };
  try {
    cdp = await connect(wsUrl);
    cdp.on('Runtime.exceptionThrown', p => pageErrors.push(
      (p.exceptionDetails.exception && p.exceptionDetails.exception.description) ||
      p.exceptionDetails.text));
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await loadAndPrepare(cdp, () => cdp.send('Page.navigate', { url }));
    await shot(cdp, 'initial.png');
    for (const c of CHECKS) await run(c);
    await checkNoEditing(cdp, report);
    await checkRealMouseComment(cdp, report);
    await checkRealMouseCardClick(cdp, report);
    await checkReload(cdp, report, '(i) pane positions survive a reload', false);
    await checkReload(cdp, report, '(i2) pane positions survive a reload with an item in the URL', true);
    await checkDraftPersistsAcrossReload(cdp, report);
    await checkReplyPersistsAcrossReload(cdp, report);
    await checkDraftSurvivesNavigatingAway(cdp, report);
    await checkTrustedSaveNoDialogNoDuplicate(cdp, report);
    await checkDoubleClickSaveWritesExactlyOnce(cdp, report);
    await checkCreateRetrySucceedsPostingExactlyOnce(cdp, report);
    await checkArchivedReplyBecomesUnsentThenDiscardable(cdp, report);
    await checkReplyCancelClearsStorage(cdp, report);

    // The home page for every project; the checkpoint views where the module is enabled.
    await checkHome(cdp, report);
    const modules = await evaluate(cdp,
      `fetch('/api/project').then(r => r.json()).then(p => p.modules.map(m => m.name))`);
    if (modules.includes('checkpoints')) {
      await checkAcknowledge(cdp, report);
      await checkApprove(cdp, report);
      await checkConflictToast(cdp, report);
      await checkReject(cdp, report);
      await checkDblclickComment(cdp, report);
      await checkHistoryReadOnly(cdp, report);
      await checkList(cdp, report);
    } else {
      console.log('SKIP  (2b)-(2h) the checkpoints module is not enabled in this project');
    }

    // The figures views, where the project enables the figures module.
    if (modules.includes('figures')) {
      await checkFigureSlots(cdp, report);
      await checkFigureGroupsHidden(cdp, report);
      await checkFigureComment(cdp, report);
      await checkFiguresList(cdp, report);
      await checkFigurePage(cdp, report);
      await checkFiguresHomeCard(cdp, report);
    } else {
      console.log('SKIP  (3a)-(3f) the figures module is not enabled in this project');
    }
    // The runs views, where the project enables the runs module.
    if (modules.includes('runs')) {
      await checkRunsList(cdp, report);
      await checkRunPage(cdp, report);
      await checkRunComment(cdp, report);
      await checkRunFreshness(cdp, report);
      if (modules.includes('figures')) await checkFigureRuns(cdp, report);
    } else {
      console.log('SKIP  (11a)-(11e) the runs module is not enabled in this project');
    }
    if (modules.includes('map')) {
      await checkMap(cdp, report);
    } else {
      console.log('SKIP  (12a) the map module is not enabled in this project');
    }
    // LaTeX documents, where the reviewer reads them.
    if (await latexProject(cdp)) {
      await checkLatex(cdp, report);
    } else {
      console.log('SKIP  (4a), (4c), (4e) the reviewer reads no LaTeX in this project');
    }
    // Captions, references, the figure viewer and the column handles, in both formats.
    await checkCaptionComment(cdp, report);
    await checkReferences(cdp, report);
    await checkViewer(cdp, report, modules.includes('figures'));
    await checkColumns(cdp, report);
    // Threads after revision rounds, and editing, on their own copy (the example projects only).
    if (roundUrl) {
      await checkRound(cdp, report);
      await checkEditing(cdp, report);
      await loadAndPrepare(cdp, () => cdp.send('Page.navigate', { url }));
    } else {
      console.log('SKIP  (9a)-(9f), (10a)-(10j) revision rounds and editing run on the example ' +
                  'projects only');
    }
    await checkLists(cdp, report);
    // Back to the reviewer, freshly loaded, for the dark screenshot and the narrow check.
    await go(cdp, '#/reviewer');
    await ensureSettled(cdp);

    await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
    await sleep(300);
    await shot(cdp, 'dark.png');
    await cdp.send('Emulation.setEmulatedMedia', { features: [] });

    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1000, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await evaluate(cdp, CLEAR_LAYOUT);
    await ensureSettled(cdp);
    await run(MID_CHECK);
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 700, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await run(NARROW_CHECK);

    report('(no uncaught page errors)', { ok: pageErrors.length === 0, detail: pageErrors });
  } finally {
    if (cdp) cdp.close();
    proc.kill();
    await sleep(500);
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) { /* Windows locks */ }
  }
  console.log(failures ? failures + ' FAILURE(S)' : 'OK');
  process.exit(failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
