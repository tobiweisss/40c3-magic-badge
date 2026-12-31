/* What the pointer does on the timeline: dragging blocks, their ends, looks and the playhead. */
import {edgeOf, endMoved, freeFrames, withLength} from './model.js';
import {ZOOMS, NORMAL_ZOOM, frameX, spanBox, boundaryNear, frameUnder, placeCss} from './track.js';
import {$, $$, ZOOM_KEY, blocks, edit, findSegment, fps, pushUndo, selIndices, selSegment, show, state} from './state.js';
import {togglePlay} from './preview.js';
import {addLook, addLookOver, attached, blockLabel, blockSpan, drag, drawPins, edgeText, endText, lookBox, lookFrames, markCovered, otherLooks, pinX, redraw, releaseRedraw, renderTimeline, selectFrame, setZoom, showTip, spans, stretcher, view, zoomBy} from './timeline.js';
import {closePicker, openPicker} from './picker.js';
import {clickBlock, deleteBlock, deleteSegment, moveTo, select} from './edit.js';
import {group} from './inspector.js';
import {changed} from './app.js';

export function setupTimeline() {
  const track = $('#track'), scroller = $('#trackScroll'), film = $('#filmstrip');
  let dragFrom = null, edge = 0; // edge: -1 or 1 while a block is held at the left or right end of the track
  const scrollAtEdge = () => {
    if (dragFrom === null) return;
    scroller.scrollLeft += edge * 12;
    requestAnimationFrame(scrollAtEdge);
  };
  document.addEventListener('pointerdown', e => { redraw.pressed = !!e.target.closest('button, select, .block, .film, .lane, .grip, .msg, .look-pin, #playhead') && e.button === 0; }, true);
  window.addEventListener('pointerup', () => setTimeout(releaseRedraw)); // after the click
  window.addEventListener('pointercancel', () => { if (dragFrom === null) releaseRedraw(); }); // also comes when a drag starts
  document.addEventListener('change', e => { // the list of a select may swallow the pointerup
    if (e.target.matches('select')) { redraw.pressed = false; setTimeout(releaseRedraw); }
  }, true);
  track.addEventListener('click', e => {
    if (drag.done) { drag.done = false; return; } // the end of dragging something
    const d = e.target.closest('[data-del]');
    if (d) { e.stopPropagation(); return deleteBlock(Number(d.dataset.del)); }
    const ins = e.target.closest('[data-insert]');
    if (ins) return openPicker(Number(ins.dataset.insert));
    if (e.target.closest('[data-cancel-pick]')) return closePicker();
    const add = e.target.closest('[data-lane-add]');
    if (add) return addLookOver(add.dataset.laneAdd, selIndices());
    const gone = e.target.closest('[data-look-del]');
    if (gone) return deleteSegment(gone.dataset.lookDel);
    const b = e.target.closest('[data-block]');
    if (b) clickBlock(Number(b.dataset.block), e);
  });

  /* Everything but the order of the blocks is dragged with pointer events. `drags` below turns a pointerdown into
   * {move(x, e), drop(), click(), cancel()}, all optional. A drag begins after a few pixels; before, it is a click. */
  const trackX = clientX => clientX - track.getBoundingClientRect().left;
  track.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('button') || drag.now) return;
    const x = trackX(e.clientX), g = drags.map(begin => begin(e, x)).find(Boolean);
    if (!g) return;
    e.preventDefault();
    track.setPointerCapture(e.pointerId);
    drag.now = Object.assign(g, {x0: x, clientX: e.clientX, whole: e.shiftKey, moved: false});
    if (g.atOnce) { g.moved = true; g.move(x, g); }
    requestAnimationFrame(scrollWhileDragging);
  });
  const dragTo = () => {
    const g = drag.now, x = trackX(g.clientX);
    if (!g.moved && Math.abs(x - g.x0) < 5) return;
    g.moved = true;
    g.move?.(x, g);
  };
  /** Scroll on while the pointer is held at the left or right end of the visible track. */
  const scrollWhileDragging = () => {
    const g = drag.now;
    if (!g) return;
    const box = scroller.getBoundingClientRect(), before = scroller.scrollLeft;
    if (g.moved) scroller.scrollLeft += g.clientX < box.left + 30 ? -10 : g.clientX > box.right - 30 ? 10 : 0;
    if (scroller.scrollLeft !== before) dragTo();
    requestAnimationFrame(scrollWhileDragging);
  };
  track.addEventListener('pointermove', e => {
    if (!drag.now) return;
    Object.assign(drag.now, {clientX: e.clientX, whole: e.shiftKey});
    dragTo();
  });
  drag.end = cancelled => {
    const g = drag.now;
    if (!g) return;
    drag.now = null;
    showTip(null);
    markCovered();
    drag.done = true;
    if (cancelled) { g.cancel?.(); releaseRedraw(); renderTimeline(); } else if (g.moved) g.drop?.(); else g.click?.();
    setTimeout(() => { drag.done = false; }); // only the click right after the drag is swallowed
  };
  for (const type of ['keydown', 'keyup']) { // Shift counts at once, not only when the pointer moves
    document.addEventListener(type, e => { if (e.key === 'Shift' && drag.now?.moved) { drag.now.whole = type === 'keydown'; dragTo(); } });
  }
  track.addEventListener('pointerup', () => drag.end(false));
  track.addEventListener('pointercancel', () => drag.end(true));

  /** The frame boundary for a dragged look end: the nearest one, or with Shift the nearest edge of a block. */
  const landingFrame = (at, where, x, whole) => {
    if (!whole) return boundaryNear(at, x);
    const away = f => Math.abs(frameX(at, f) - x);
    return [...where.map(s => s.start), at.frames.length].reduce((best, f) => (away(f) < away(best) ? f : best));
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const boxCss = (at, a, b) => placeCss(spanBox(at, a, b));
  const lengthText = n => `${n} frame${n === 1 ? '' : 's'}, ${(n / fps()).toFixed(1)} s`;

  const drags = [
    /** The playhead, or the badge messages above the blocks: move through the show, then go on if it was playing. */
    (e, x) => {
      const head = e.target.closest('#playhead');
      if (!head && !e.target.closest('.msg')) return null;
      const at = view.layout, wasPlaying = state.playing, grabbed = head ? x - view.playhead : 0;
      const go = () => { if (wasPlaying) togglePlay(); };
      return {atOnce: true, move: to => { const f = frameUnder(at, to - grabbed); if (state.playing || f !== state.pausedFrame) togglePlay(f); }, drop: go, cancel: go};
    },
    /** The right end of a block: change how long it lasts. */
    e => {
      const el = e.target.closest('.grip'), i = Number(el?.dataset.grip), seg = el && blockSpan(i);
      if (!seg) return null;
      const at = view.layout, b = blocks()[i], stretch = stretcher(i, at);
      let result = null;
      return {
        move: (x, g) => {
          const target = Math.max(1, seg.length + Math.round((x - g.x0) / at.fw));
          result = withLength(b, seg.length, target);
          const note = result.note || (result.frames > target ? 'not shorter' : result.frames < target ? 'not longer' : '');
          stretch((result.frames - seg.length) * at.fw);
          showTip(at.blocks[i].right + (result.frames - seg.length) * at.fw, (result.about ? 'About ' : '') + lengthText(result.frames) + (note && ` (${note})`));
        },
        click: () => select({kind: 'block', index: i}),
        drop: () => {
          if (result.frames === seg.length) return renderTimeline();
          pushUndo();
          Object.assign(b, result.changes);
          Object.assign(state, {sel: {kind: 'block', index: i}, picker: null});
          changed({timeline: false, delay: 0}); // the timeline keeps the stretched block until its frames are here
        },
      };
    },
    /** The pin of a look: let its end move with another block edge. The look itself stays where it is. */
    e => {
      const side = e.target.closest('.look-pin')?.dataset.pin, seg = side && selSegment(), span = seg && lookFrames(seg);
      if (!span) return null;
      const at = view.layout, {lane} = state.sel, frame = side === 'from' ? span.start : span.start + span.length;
      const edges = blocks().flatMap((b, i) => (blockSpan(i)?.length ? ['start', 'end'].map(edge => ({id: b.id, edge})) : []));
      let now = null;
      return {
        move: x => {
          const away = end => Math.abs(pinX(at, end, side) - x);
          now = attached(edges.reduce((best, end) => (away(end) < away(best) ? end : best)), side, frame);
          drawPins(lane, {...seg, [side]: now}, lookBox(seg, at));
          showTip(pinX(at, now, side), `Moves with ${edgeText(now, side)}`);
        },
        drop: () => { if (now.id === seg[side]?.id && now.edge === edgeOf(seg[side], side)) renderTimeline(); else edit(() => { seg[side] = now; }); },
      };
    },
    /** A look or one of its ends. */
    e => {
      const el = e.target.closest('.look'), seg = el && findSegment(el.dataset.seg);
      if (!seg) return null;
      const at = view.layout, list = blocks(), where = spans(), lane = el.dataset.lane, side = e.target.closest('.handle')?.dataset.side;
      const span = lookFrames(seg), click = () => select({kind: 'look', lane, id: seg.id});
      if (!span) return {click, drop: click};
      const old = [span.start, span.start + span.length], [lo, hi] = freeFrames(old[0], otherLooks(lane, seg), at.frames.length) || [0, at.frames.length];
      let now = old;
      return {
        click,
        move: (x, g) => {
          if (side) {
            const f = landingFrame(at, where, x, g.whole);
            now = side === 'from' ? [clamp(f, lo, Math.max(lo, old[1] - 1)), old[1]] : [old[0], clamp(f, Math.min(hi, old[0] + 1), hi)];
          } else {
            const by = landingFrame(at, where, frameX(at, old[0]) + x - g.x0, g.whole) - old[0];
            now = old.map(f => f + clamp(by, lo - old[0], Math.max(lo - old[0], hi - old[1])));
          }
          el.setAttribute('style', boxCss(at, ...now));
          markCovered(...now);
          const ended = ['from', 'to'].map((s, k) => (now[k] === old[k] ? seg[s] : endMoved(seg[s], s, list, where, now[k])));
          drawPins(lane, {from: ended[0], to: ended[1]}, spanBox(at, ...now));
          const text = k => endText(ended[k], k ? 'to' : 'from');
          const ends = side ? `${side === 'from' ? 'From' : 'To'} ${text(side === 'from' ? 0 : 1)}` : `From ${text(0)} to ${text(1)}`;
          showTip(side === 'to' ? frameX(at, now[1], true) : frameX(at, now[0]), `${ends} · ${lengthText(now[1] - now[0])}`);
        },
        drop: () => {
          if (now[0] === old[0] && now[1] === old[1]) return renderTimeline();
          edit(() => {
            if (now[0] !== old[0]) seg.from = endMoved(seg.from, 'from', list, where, now[0]);
            if (now[1] !== old[1]) seg.to = endMoved(seg.to, 'to', list, where, now[1]);
            state.sel = {kind: 'look', lane, id: seg.id};
          });
        },
      };
    },
    /** An empty spot in a lane: draw a new look. A click covers the block above. */
    (e, x) => {
      const lane = e.target.closest('.lane');
      if (!lane || e.target.closest('.lane-head') || !spans()) return null;
      const at = view.layout, where = spans(), name = lane.dataset.lane, under = frameUnder(at, x);
      const free = freeFrames(under, otherLooks(name), at.frames.length);
      if (!free) return null;
      const ghost = document.createElement('div'), i = where.findIndex(s => under >= s.start && under < s.start + s.length);
      const put = (a, b) => { ghost.setAttribute('style', boxCss(at, a, b)); markCovered(a, b); };
      ghost.className = 'look ghost';
      lane.append(ghost);
      put(Math.max(free[0], where[i].start), Math.min(free[1], where[i].start + where[i].length));
      const first = boundaryNear(at, x), blockOf = f => where.find(s => f >= s.start && f < s.start + s.length);
      let now = null;
      return {
        move: (to, g) => {
          const f = boundaryNear(at, to), here = frameUnder(at, to);
          let [a, b] = [Math.min(first, f), Math.max(first, f)].map(v => clamp(v, ...free));
          if (g.whole) { // the blocks that the pointer passed
            const [one, other] = [blockOf(Math.min(under, here)), blockOf(Math.max(under, here))];
            [a, b] = [one.start, other.start + other.length].map(v => clamp(v, ...free));
          }
          if (a === b) [a, b] = [Math.min(under, a), Math.max(under + 1, b)]; // at least the frame where it began
          put(...(now = [a, b]));
          showTip(to < x ? frameX(at, a) : frameX(at, b, true), `Frames ${a + 1} to ${b} · ${lengthText(b - a)}`);
        },
        click: () => { ghost.remove(); addLookOver(name, [i], under); },
        drop: () => { ghost.remove(); addLook(name, ...now); },
        cancel: () => ghost.remove(),
      };
    },
  ];

  // The track stops flying while the user points at it or scrolls it.
  const hold = ms => { view.holdUntil = Math.max(view.holdUntil, performance.now() + ms); };
  scroller.addEventListener('pointermove', () => hold(1200));
  scroller.addEventListener('scroll', () => { if (Math.abs(scroller.scrollLeft - view.scrolled) > 2) { view.scrolled = scroller.scrollLeft; hold(3000); } });
  scroller.addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    if (e.timeStamp - (view.wheeled || 0) > 150) { view.wheeled = e.timeStamp; zoomBy(-e.deltaY); }
  }, {passive: false});
  $('#zoomIn').addEventListener('click', () => zoomBy(1));
  $('#zoomOut').addEventListener('click', () => zoomBy(-1));
  $('#zoomFit').addEventListener('click', () => setZoom(view.zoom === 'fit' ? NORMAL_ZOOM : 'fit'));
  const saved = localStorage.getItem(ZOOM_KEY);
  view.zoom = saved === 'fit' ? saved : ZOOMS.includes(Number(saved)) ? Number(saved) : NORMAL_ZOOM;

  /** New position of the dragged block: that of the block under the mouse, or the gap between two blocks. */
  const landing = e => {
    const el = e.target.closest ? e.target : e.target.parentElement; // Firefox may report a text node
    const over = el.closest('[data-block]');
    if (over) return Number(over.dataset.block);
    const middle = c => { const r = c.getBoundingClientRect(); return r.left + r.width / 2; };
    const before = $$('.block', track).filter(c => middle(c) < e.clientX).length;
    return before > dragFrom ? before - 1 : before;
  };
  const mark = to => $$('.block', track).forEach((c, i) => {
    c.classList.toggle('drop-before', i === to && to < dragFrom);
    c.classList.toggle('drop-after', i === to && to > dragFrom);
  });
  track.addEventListener('dragstart', e => {
    const c = e.target.closest('[data-block]');
    if (!c) return;
    dragFrom = Number(c.dataset.block);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', blockLabel(blocks()[dragFrom])); // some browsers do not drag without data
    edge = 0;
    requestAnimationFrame(scrollAtEdge);
  });
  track.addEventListener('dragover', e => {
    if (dragFrom === null) return;
    e.preventDefault();
    mark(landing(e));
    const box = scroller.getBoundingClientRect();
    edge = e.clientX < box.left + 50 ? -1 : e.clientX > box.right - 50 ? 1 : 0;
  });
  track.addEventListener('dragleave', e => { if (!track.contains(e.relatedTarget)) { mark(-1); edge = 0; } });
  track.addEventListener('drop', e => {
    if (dragFrom === null) return;
    e.preventDefault();
    const from = dragFrom, to = landing(e);
    mark(-1);
    dragFrom = null;
    releaseRedraw();
    if (to === from) return;
    const group = selIndices().includes(from) ? selIndices() : [from];
    if (!group.includes(to)) edit(() => moveTo(group, to < from ? to : to + 1));
  });
  track.addEventListener('dragend', () => { mark(-1); dragFrom = null; releaseRedraw(); });

  // Click a frame to stop there, or drag along the frames to scrub.
  let scrubbed = -1;
  film.addEventListener('pointerdown', () => { scrubbed = -1; });
  film.addEventListener('pointermove', e => {
    const f = e.buttons === 1 && e.target.closest('.film[data-i]');
    if (!f || !redraw.pressed || Number(f.dataset.i) === (state.playing ? -1 : state.pausedFrame)) return;
    scrubbed = Number(f.dataset.i);
    togglePlay(scrubbed);
  });
  window.addEventListener('pointerup', () => { if (scrubbed >= 0) { selectFrame(scrubbed); scrubbed = -1; } });
  film.addEventListener('click', e => {
    const f = e.target.closest('.film');
    if (!f) return;
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      const i = (spans() || []).findIndex(s => f.dataset.i >= s.start && f.dataset.i < s.start + s.length);
      return i < 0 ? undefined : clickBlock(i, e);
    }
    togglePlay(Number(f.dataset.i));
    selectFrame(Number(f.dataset.i));
  });
}
