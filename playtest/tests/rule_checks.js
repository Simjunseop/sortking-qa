// Compare both versions in memory. A trial never calls the analytics API.
({ before }) => {
  const clone = (b) => JSON.parse(JSON.stringify(b));
  const after = window.__sortking;
  const original = new Function(
    'clone',
    before + ';return {generate,move,flip,revealDone,addCard,won,completed,verify,stateKey};',
  )(clone);
  const expect = (condition, label) => {
    if (!condition) throw Error(label);
  };
  function inventory(g, b, used) {
    const tally = Array(10).fill(0);
    for (const c of b.flat()) tally[c.t]++;
    for (const c of g.queue.slice(used)) tally[c.t]++;
    expect(
      tally.every((n) => n === g.cfg.cap),
      'Card missing or duplicated',
    );
    expect(
      b.slice(10).every((col) => col.length <= 1),
      'Buffer overflow',
    );
  }
  function prep(rule, n, seed) {
    const g = rule.generate(n, seed),
      b = clone(g.start);
    let count = 0;
    for (const m of g.path) {
      if (m.add) break;
      expect(m.a < 10 && m.z < 10, 'Unexpected use of buffer while preparing');
      if (!b[m.a].at(-1)?.up) rule.flip(b, m.a);
      expect(rule.move(b, g.cfg, m.a, m.z, m.k), 'Pre-sort move');
      rule.revealDone(b, g.cfg);
      count++;
    }
    expect(
      b.slice(0, 10).every((a) => a.length && a.every((c) => c.t === a[0].t)),
      'Unsorted',
    );
    inventory(g, b, 0);
    return { g, b, count };
  }
  function exercise(rule, n, seed, updated) {
    const { g, b } = prep(rule, n, seed),
      results = [];
    let used = 0;
    if (updated) {
      const blank = g.start.slice(0, 10).reduce((v, a, i) => v + laneLimit(g.cfg, i, 0) - a.length, 0);
      expect(blank === 5, 'start spaces');
      // Neither a hint route nor the face of the next card may pick a destination.
      const alternate = {
        ...g,
        route: new Proxy(
          {},
          {
            get() {
              throw Error('hint leak');
            },
          },
        ),
        queue: g.queue.map((q) => ({ t: (q.t + 3) % 10 })),
      };
      const copy = clone(b);
      for (let i = 0; i < alternate.queue.length; i++) {
        expect(rule.addCard(copy, alternate, i) === i % 10, 'face dependent draw');
      }
    }
    while (used < g.queue.length) {
      for (let i = 0; i < 10 && used < g.queue.length; i++) {
        const z = rule.addCard(b, g, used);
        expect(z >= 0 && (!updated || z === used % 10), 'deal order');
        used++;
        inventory(g, b, used);
      }
      rule.revealDone(b, g.cfg);
      results.push(rule.completed(b, g.cfg));
    }
    const bulkWin = rule.won(b, g.cfg);
    let deposits = 0;
    if (updated) {
      expect(!bulkWin, 'Auto win');
      const found = g.path.findIndex((x) => x.add);
      for (const m of g.path.slice(found + used)) {
        expect(rule.move(b, g.cfg, m.a, m.z, m.k), 'swap');
        if (m.z >= 10) deposits++;
        rule.revealDone(b, g.cfg);
        inventory(g, b, used);
      }
      expect(rule.won(b, g.cfg) && deposits > 0, 'unreachable end');
    }
    return { bulkWin, results, deposits };
  }
  const rows = [];
  for (let n = 1; n <= 60; n++) {
    const seed = 14029 + n * 7919;
    const a = exercise(original, n, seed, false),
      b = exercise(after, n, seed, true);
    rows.push({
      stage: n,
      before: a.results,
      after: b.results,
      buffer: b.deposits,
      oldWin: a.bulkWin,
      newWin: b.bulkWin,
    });
  }
  expect(rows.filter((r) => r.oldWin).length === 60, 'Unexpected original version');
  expect(rows.filter((r) => r.newWin).length === 0, 'Bulk regression');
  expect(rows[0].before.join(',') === '5,10' && rows[0].after.join(',') === '4,8', 'Stage 1 outcome');
  for (let n = 1; n <= 60; n++) {
    for (let i = 0; i < 10; i++) expect(after.verify(n, n * 18341 + i * 47924) > 0, 'Additional seed');
  }
  // A player deliberately choosing the destination can still solve with no buffer.
  const { g, b } = prep(after, 1, 21948);
  for (let i = 0; i < g.queue.length; i++) {
    expect(after.addCard(b, g, i, String(g.queue[i].t)) === g.queue[i].t, 'Manual draw');
    after.revealDone(b, g.cfg);
  }
  expect(after.won(b, g.cfg), 'Manual solution');
  // Random legal moves and early deals from actual mixed boards.
  let seed = 17;
  const rand = (n) => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed % n;
  };
  for (let n = 1; n <= 60; n++) {
    const g = after.generate(n, 14029 + n * 7919),
      b = clone(g.start);
    let used = 0;
    for (let k = 0; k < 100; k++) {
      if (used < g.queue.length && (rand(5) === 0 || k >= 75)) {
        let z = rand(10);
        const accepted = after.addCard(b, g, used, z);
        if (accepted < 0) expect(after.addCard(b, g, used) >= 0, 'No automatic target');
        used++;
      } else {
        const a = rand(15),
          z = rand(15);
        if (b[a].length && !b[a].at(-1).up) after.flip(b, a);
        else after.move(b, g.cfg, a, z, 1 + rand(2));
      }
      after.revealDone(b, g.cfg);
      expect(
        b.slice(0, 10).every((c, i) => c.length <= laneLimit(g.cfg, i, used)),
        'Reserved cell occupied',
      );
      inventory(g, b, used);
    }
    expect(used === g.queue.length, 'Unspent deck');
  }
  return rows;
};
