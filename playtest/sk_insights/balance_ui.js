// UI and telemetry for the revised draw rules.
function panelStatus() {
  const cfg = G.cfg,
    b = S.b,
    used = S.used,
    remaining = G.queue.length - used;
  const locked = Math.max(0, G.queue.length - 5 - used);
  const free = b.slice(0, 10).reduce((sum, a, i) => sum + laneLimit(cfg, i, used) - a.length, 0);
  const dest = legalTarget(b, cfg, used);
  const manual = $('target').value;
  const target = legalTarget(b, cfg, used, manual);
  $('supplyStatus').textContent = '이동 가능 ' + free + '칸 · 대기 전용 ' + locked + '칸';
  $('preview').textContent = remaining
    ? '다음 ' + ICON[G.queue[used].t] + ' → ' + ((target < 0 ? dest : target) + 1) + '열'
    : '공급 완료';
  $('bufferNote').textContent = '한 칸에 한 장 · 보관 ' + (S.bufferUses || 0) + '회';
  const controls = $('target');
  for (const op of controls.options) {
    op.disabled = op.value !== 'auto' && legalTarget(b, cfg, used, op.value) < 0;
    if (op.value === 'auto') op.textContent = '순서대로';
  }
  controls.value = target < 0 ? 'auto' : manual;
  $('add1').disabled = $('add10').disabled = controls.disabled = S.finished || dest < 0;
  const nodes = $('board').children;
  for (let i = 0; i < 10; i++) {
    const slots = nodes[i].querySelectorAll('.empty-card');
    const open = laneLimit(cfg, i, used) - b[i].length;
    slots.forEach((node, k) => {
      if (k >= open) {
        node.classList.add('reserved');
        node.textContent = '대기';
        node.title = '대기 카드를 받으면 열리는 자리';
      }
    });
  }
  if (S.finished || notice || sel) return;
  const question = b.findIndex((a) => a.length && !a.at(-1).up);
  if (question >= 0) {
    $('msg').textContent = question + 1 + '열 맨 위에 나온 ?를 누르면 한 장이 뒤집혀요.';
  } else if (!free) {
    $('msg').textContent = b.slice(10).some((a) => !a.length)
      ? '빈칸이 없어요. 맨 위 카드 한 장을 임시 보관함에 옮겨 자리를 만드세요.'
      : '맨 위 카드의 그림과 빈칸이 있는 열을 비교해 보세요.';
  } else if (S.n === 1) {
    $('msg').textContent = remaining
      ? '빈칸은 바로 쓸 수 있어요. ‘대기’ 자리는 카드를 받으면 열려요.'
      : '보관함의 카드와 같은 그림이 있는 열에 빈자리를 만들어 보세요.';
  }
}
function doAdd(count) {
  if (S.finished || ![1, 10].includes(count)) return 0;
  const target = count === 1 ? $('target').value : 'auto';
  if (legalTarget(S.b, G.cfg, S.used, target) < 0) {
    notice = S.used >= G.queue.length ? '대기 카드를 모두 받았어요.' : '해당 열에 넣을 공간이 없어요.';
    render();
    return 0;
  }
  snap();
  let added = 0;
  while (added < count && S.used < G.queue.length) {
    if (addCard(S.b, G, S.used, target) < 0) break;
    S.used++;
    added++;
  }
  if (!added) {
    S.history.pop();
    return 0;
  }
  S.lastOp = count === 10 ? 'batch' : 'single';
  if (count === 10) S.batchAdds = (S.batchAdds || 0) + 1;
  const full = S.used === G.queue.length && S.b.slice(10).every((a) => !a.length);
  notice = added + '장 추가했어요.' + (full ? ' 열이 가득 찼다면 임시 보관함에 한 장을 옮겨 보세요.' : '');
  sound(600);
  commit();
  return added;
}
function requestHint() {
  if (S.finished) return;
  S.hints++;
  sel = null;
  const m = G.route[stateKey(S.b, S.used)];
  const label = (i) => (i < 10 ? i + 1 + '번 열' : '보관함 ' + (i - 9) + '번');
  hint = m || null;
  if (m?.add) {
    $('target').value = 'auto';
    notice = '순서대로 +1장을 누르면 ' + label(m.z) + '에 들어가요. +10장도 사용할 수 있어요.';
  } else if (m) {
    notice = S.b[m.a].at(-1)?.up
      ? label(m.a) + ' 맨 위 한 장 → ' + label(m.z) + ' 이동'
      : label(m.a) + ' 맨 위의 물음표를 먼저 뒤집으세요.';
  } else {
    const full = S.b.slice(0, 10).every((a, i) => a.length === laneLimit(G.cfg, i, S.used));
    const index = S.b
      .slice(0, 10)
      .findIndex((a) => a.at(-1)?.up && a.length > 1 && a.at(-1).t !== a.at(-2).t && a.at(-2).up);
    if (full && index >= 0 && !S.b[10].length) {
      notice = label(index) + ' 맨 위 한 장을 임시 보관함에 두면 이동할 공간이 생겨요.';
    } else {
      notice = '그림이 섞인 열에서 맨 위 카드를 옮겨 보세요. 이전 풀이 경로는 되돌리기로 찾을 수 있어요.';
    }
  }
  persist();
  render();
}
