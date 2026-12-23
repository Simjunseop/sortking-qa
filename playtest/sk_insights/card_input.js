// The local comparison and the full game use the same pointer and click handling.
// The view is not rebuilt during a drag. The original card retains pointer capture.
function connectSortKingCards(areas, api) {
  let drag = null,
    swallowed = false,
    frame = 0;
  const owns = (node) => !!node && areas.some((root) => root.contains(node));
  function destinationAt(x, y) {
    const node = document.elementFromPoint(x, y);
    if (node?.closest('.reserved')) return null;
    const hit = node?.closest('[data-dest]');
    return owns(hit) ? hit : null;
  }
  function dragPaint(d) {
    // The picture is centred on the pointer, so the player aims with the point that is judged.
    d.ghost.style.transform = 'translate3d(' + d.x + 'px,' + d.y + 'px,0) translate(-50%,-50%)';
    const hit = destinationAt(d.x, d.y);
    if (d.hovered !== hit) {
      d.hovered?.classList.remove('sk-hover', 'sk-reject');
      d.hovered = hit;
      if (hit && +hit.dataset.dest !== d.a)
        hit.classList.add(api.allowed(d.a, +hit.dataset.dest, d.k) ? 'sk-hover' : 'sk-reject');
    }
  }
  function autoScroll() {
    if (!drag?.active) return;
    const d = drag;
    const dy = d.y < 36 ? -10 : d.y > innerHeight - 36 ? 10 : 0;
    if (dy) {
      const before = scrollY;
      scrollBy(0, dy);
      if (before !== scrollY) dragPaint(d);
    }
    frame = requestAnimationFrame(autoScroll);
  }
  function detach() {
    const d = drag;
    drag = null;
    if (!d) return;
    cancelAnimationFrame(frame);
    if (d.tile.hasPointerCapture?.(d.id)) d.tile.releasePointerCapture(d.id);
    d.ghost?.remove();
    if (d.active) {
      for (const root of areas) {
        root.classList.remove('sk-dragging');
        root
          .querySelectorAll('.sk-held,.sk-drop,.sk-hover,.sk-reject')
          .forEach((t) => t.classList.remove('sk-held', 'sk-drop', 'sk-hover', 'sk-reject'));
      }
    }
  }
  function cancel() {
    if (!drag) return;
    const active = drag.active;
    detach();
    if (active) {
      swallowed = true;
      api.clear();
    }
  }
  function begin(e) {
    if (!e.isPrimary || e.button !== 0 || api.finished()) return;
    if (drag) cancel();
    const tile = e.target.closest('[data-a][data-j]');
    if (!tile || !owns(tile)) return;
    const a = +tile.dataset.a,
      j = +tile.dataset.j,
      source = api.board()[a];
    if (!source?.[j]) return;
    const run = source.slice(j);
    drag = {
      id: e.pointerId,
      x0: e.clientX,
      y0: e.clientY,
      x: e.clientX,
      y: e.clientY,
      tile,
      a,
      j,
      k: run.length,
      active: false,
      up: run.every((c) => c.up),
      threshold: e.pointerType === 'touch' ? 8 : 5,
    };
    try {
      tile.setPointerCapture(e.pointerId);
    } catch {}
  }
  function update(e) {
    const d = drag;
    if (!d || e.pointerId !== d.id) return;
    if (!d.tile.isConnected || api.finished()) return cancel();
    d.x = e.clientX;
    d.y = e.clientY;
    if (!d.active && Math.hypot(d.x - d.x0, d.y - d.y0) < d.threshold) return;
    if (!d.up) {
      // A face-down card only reacts to an intentional tap.
      swallowed = true;
      detach();
      return;
    }
    e.preventDefault();
    if (!d.active) {
      d.active = true;
      d.ghost = document.createElement('div');
      d.ghost.className = 'sk-hand';
      d.ghost.setAttribute('aria-hidden', 'true');
      const stack = api.board()[d.a].slice(-d.k).reverse();
      for (const card of stack) {
        const item = document.createElement('span');
        item.style.background = api.color(card.t);
        item.textContent = api.icon(card.t);
        d.ghost.append(item);
      }
      document.body.appendChild(d.ghost);
      for (const root of areas) {
        root.classList.add('sk-dragging');
        root.querySelectorAll('[data-a][data-j]').forEach((t) => {
          if (+t.dataset.a === d.a && +t.dataset.j >= d.j) t.classList.add('sk-held');
        });
        root.querySelectorAll('[data-dest]').forEach((t) => {
          if (api.allowed(d.a, +t.dataset.dest, d.k)) t.classList.add('sk-drop');
        });
      }
      api.dragging(d.k);
      frame = requestAnimationFrame(autoScroll);
    }
    dragPaint(d);
  }
  function finish(e) {
    const d = drag;
    if (!d || e.pointerId !== d.id) return;
    if (!d.active) {
      detach();
      return;
    }
    // Judge the drop at the same coordinates that place the picture and highlight the lane.
    d.x = e.clientX;
    d.y = e.clientY;
    const dest = destinationAt(d.x, d.y);
    const blocked = document.elementFromPoint(d.x, d.y)?.closest('.reserved');
    const canFinish = d.tile.isConnected && !api.finished();
    swallowed = true;
    detach();
    if (canFinish && owns(blocked)) {
      api.reserved();
      return;
    }
    if (!canFinish || !dest || +dest.dataset.dest === d.a) {
      api.clear();
      return;
    }
    api.move(d.a, +dest.dataset.dest, d.k);
  }
  function click(e) {
    if (suppressDragClick(e)) return;
    if (api.finished()) return;
    const target = e.target.closest('[data-dest]');
    if (!owns(target)) return;
    if (e.target.closest('.reserved')) {
      api.reserved();
      return;
    }
    const hit = e.target.closest('[data-a][data-j]');
    const a = +target.dataset.dest;
    const j = hit ? +hit.dataset.j : null;
    const lane = api.board()[a];
    // An exposed question mark is always flippable, even with full storage or a selection.
    if (j !== null && j === lane.length - 1 && !lane[j].up) {
      api.flip(a);
      for (const root of areas)
        root.querySelector('[data-a="' + a + '"].top')?.classList.add('sk-revealed');
      return;
    }
    api.tap(a, j);
  }
  function suppressDragClick(e) {
    // Suppress only the compatibility click for this drag. A new pointerdown clears it,
    // so immediately tapping a newly exposed question mark works.
    if (!swallowed || e.detail === 0) return false;
    swallowed = false;
    e.preventDefault();
    e.stopImmediatePropagation();
    return true;
  }
  for (const root of areas) {
    root.addEventListener('dragstart', (e) => e.preventDefault());
    // A fast finger drag can start a native fling and consume the very next tap.
    // Consume movement only on cards. Empty space remains available for scrolling.
    root.addEventListener(
      'touchmove',
      (e) => {
        if (e.touches.length === 1 && e.cancelable && e.target.closest('[data-a][data-j]'))
          e.preventDefault();
      },
      { passive: false },
    );
    root.addEventListener('pointerdown', begin);
    root.addEventListener('click', click);
    root.addEventListener('lostpointercapture', (e) => {
      if (drag?.id === e.pointerId) cancel();
    });
  }
  document.addEventListener(
    'pointerdown',
    (e) => {
      if (e.isPrimary) {
        swallowed = false;
        if (drag) cancel();
      }
    },
    true,
  );
  document.addEventListener('pointermove', update, { passive: false });
  document.addEventListener('pointerup', finish);
  document.addEventListener('pointercancel', (e) => {
    if (e.pointerId === drag?.id) cancel();
  });
  window.addEventListener('blur', cancel);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) cancel();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (drag) cancel();
      else if (api.selected()) api.clear();
    }
  });
  return cancel;
}
