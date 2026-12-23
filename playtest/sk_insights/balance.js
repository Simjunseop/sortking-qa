// SortKing balance test. Every card still belongs to the same 60–100 card deck.
// The open capacity can be reconstructed from the board alone, including after undo.
function incomingCount(cfg) {
  return Math.round(10 * cfg.cap * (1 - cfg.ratio));
}

function dealtCount(b, cfg) {
  return b.reduce((n, column) => n + column.length, 0) + incomingCount(cfg) - 10 * cfg.cap;
}

// The first N - 5 draws each unlock one reserved place, starting with column 1.
// With N = 15 the board starts with 5 free spaces and 10 marked draw spaces.
function laneLimit(cfg, column, used) {
  if (column >= 10) return 1;
  const held = Math.max(0, incomingCount(cfg) - 5);
  const count = (n) => Math.floor((n + 9 - column) / 10);
  return cfg.cap - count(held) + count(Math.min(held, Math.max(0, used)));
}

function legalTarget(b, cfg, used, target = 'auto') {
  if (used < 0 || used >= incomingCount(cfg)) return -1;
  const fits = (z) => z >= 0 && z < 10 && Number.isInteger(z) && b[z].length < laneLimit(cfg, z, used + 1);
  if (target !== 'auto') {
    if (target === null || target === '' || typeof target === 'boolean') return -1;
    return fits(Number(target)) ? Number(target) : -1;
  }
  // Deliberately independent of face, type, destination metadata and hint route.
  for (let step = 0; step < 10; step++) {
    const column = (used + step) % 10;
    if (fits(column)) return column;
  }
  return -1;
}

function addCard(b, g, used, target = 'auto') {
  if (!g.queue[used]) return -1;
  const z = legalTarget(b, g.cfg, used, target);
  if (z < 0) return -1;
  b[z].push({ t: g.queue[used].t, up: true });
  return z;
}

function canMove(b, cfg, a, z, k) {
  if (
    ![a, z, k].every(Number.isInteger) ||
    a === z ||
    a < 0 ||
    a >= 15 ||
    z < 0 ||
    z >= 15 ||
    k < 1 ||
    k > b[a].length ||
    b[a].slice(-k).some((c) => !c.up)
  )
    return false;
  return b[z].length + k <= laneLimit(cfg, z, dealtCount(b, cfg));
}

function generate(n, seed) {
  const cfg = config(n),
    random = rng(seed),
    count = incomingCount(cfg);
  const columns = Array.from({ length: 10 }, (_, i) => i);
  function mix(input) {
    const arr = input.slice();
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [arr[j], arr[i]] = [arr[i], arr[j]];
    }
    return arr;
  }
  const suit = n === 1 ? columns.slice() : mix(columns);
  const sorted = Array.from({ length: 15 }, (_, i) => (i < 10 ? Array(cfg.cap).fill(suit[i]) : []));
  const queue = [],
    lastDraw = [];
  for (let i = 0; i < count; i++) {
    const z = i % 10;
    queue.push({ t: sorted[z].pop() });
    lastDraw[z] = i;
  }
  // Compose a fixed deck before the first click. Last cards in paired lanes trade places.
  // The first lesson is a single swap (columns 1 and 6). Later levels use 2–5 pairs.
  const totalPairs = n === 1 ? 1 : Math.min(5, 2 + cfg.chapter);
  const left = n === 1 ? [0] : mix(columns.slice(0, 5));
  const right = n === 1 ? [5] : mix(columns.slice(5));
  const exchange = [];
  for (let p = 0; p < totalPairs; p++) {
    const a = left[p],
      z = right[p],
      u = lastDraw[a],
      v = lastDraw[z];
    [queue[u], queue[v]] = [queue[v], queue[u]];
    exchange.push({ a, z: 10, k: 1 }, { a: z, z: a, k: 1 }, { a: 10, z, k: 1 });
  }

  // Reverse legal single-card actions for a reachable initial layout.
  let b, reverse;
  const limits = columns.map((i) => laneLimit(cfg, i, 0));
  for (let trial = 0; trial < 120; trial++) {
    b = clone(sorted);
    reverse = [];
    let last = null;
    for (let step = 0; step < cfg.mix; step++) {
      const possible = [];
      let total = 0;
      for (const a of columns)
        if (b[a].length > 1) {
          for (const z of columns)
            if (z !== a && b[z].length < limits[z] && !(last && last.a === z && last.z === a)) {
              const w =
                (b[a].at(-1) !== b[z].at(-1) ? 3 : 1) +
                (b[a].length === limits[a] ? 2 : 0) +
                limits[z] -
                b[z].length;
              possible.push({ a, z, w });
              total += w;
            }
        }
      if (!possible.length) throw Error('No reverse move');
      let pick = random() * total;
      const mv = possible.find((m) => (pick -= m.w) < 0) || possible.at(-1);
      b[mv.z].push(b[mv.a].pop());
      reverse.push({ a: mv.z, z: mv.a, k: 1 });
      last = mv;
    }
    if (
      b.slice(0, 10).filter((p) => new Set(p).size > 1).length >= 8 &&
      columns.filter((i) => b[i].length < limits[i]).length >= 3
    )
      break;
    if (trial === 119) throw Error('Board generation failed');
  }
  const start = b.map((a) => a.map((t, j) => ({ t, up: j >= a.length - cfg.visible })));
  const path = reverse.reverse().concat(
    queue.map((_, i) => ({ add: true, z: i % 10 })),
    exchange,
  );
  const replay = clone(b),
    route = {};
  let used = 0;
  for (const m of path) {
    route[stateKey(replay, used)] = m;
    if (m.add) replay[m.z].push(queue[used++].t);
    else replay[m.z].push(...replay[m.a].splice(-m.k));
  }
  return { cfg, start, path, route, seed, queue };
}
