// Classic script loaded after SortKing v3.3, which declares its active state as S.
// It never reads game account fields, login tokens or the card layout.
(() => {
  'use strict';
  const toggle = document.getElementById('sk-measure');
  const status = document.getElementById('sk-measure-status');
  const storage = 'sortking:metrics:v3:outbox';
  let epoch = null,
    pending = [],
    busy = false,
    timer,
    initialized = false;
  const seen = new WeakSet();
  const say = (message, error = false) => {
    status.textContent = message;
    status.dataset.error = error ? 'yes' : 'no';
  };
  const save = () => {
    try {
      if (pending.length && epoch) sessionStorage.setItem(storage, JSON.stringify({ epoch, pending }));
      else sessionStorage.removeItem(storage);
    } catch {} // Memory-only operation is OK when storage is unavailable.
  };
  function configure(data) {
    epoch = data.enabled ? data.epoch : null;
    toggle.checked = !!epoch;
    toggle.disabled = false;
    pending = [];
    if (epoch) {
      try {
        const cached = JSON.parse(sessionStorage.getItem(storage));
        if (cached?.epoch === epoch && Array.isArray(cached.pending)) {
          pending = cached.pending
            .filter(
              (item) =>
                item &&
                typeof item.id === 'string' &&
                /^[a-f0-9-]{36}$/i.test(item.id) &&
                item.body &&
                typeof item.body === 'object',
            )
            .slice(-120);
        }
      } catch {}
    }
    save();
    say(epoch ? '참여 중 · 스테이지에서 카드 조작 시 기록해요.' : '참여하지 않아도 게임을 즐길 수 있어요.');
    initialized = true;
    if (epoch) flush();
  }
  function schedule(wait) {
    clearTimeout(timer);
    timer = setTimeout(flush, wait);
  }
  // The request order is preserved even if the first move and restart are very close.
  async function flush() {
    if (busy || !epoch || !pending.length) return;
    busy = true;
    let retry = 0;
    try {
      while (epoch && pending.length) {
        const item = pending[0];
        const url = '/analytics/attempts' + (item.finish ? '/' + item.id + '/finish' : '');
        const response = await fetch(url, {
          method: item.finish ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(item.body),
          keepalive: true,
          signal: AbortSignal.timeout(5000),
        });
        if (pending[0] !== item) continue;
        if (response.status === 403) {
          configure({ enabled: false });
          say('분석 참여가 만료됐어요. 다시 선택할 수 있어요.');
          break;
        }
        if (response.status === 429 || response.status >= 500) {
          retry = response.status === 429 ? 60000 : 6000;
          break;
        }
        pending.shift();
        save();
        if (!response.ok) say('분석 기록을 저장하지 못했어요. 게임은 계속할 수 있어요.', true);
        else if (item.finish) say('참여 중 · 결과를 저장했어요.');
        else say('참여 중 · 이번 스테이지를 기록하고 있어요.');
      }
    } catch {
      retry = 6000;
    } finally {
      busy = false;
      if (epoch && pending.length) {
        say('분석 기록 전송 대기 중 · 게임은 계속할 수 있어요.');
        schedule(retry || 500);
      }
    }
  }
  function enqueue(item) {
    if (!pending.some((p) => p.id === item.id && p.finish === item.finish)) {
      if (pending.length >= 120) {
        say('분석 전송 대기열이 가득 찼어요. 게임은 계속할 수 있어요.', true);
        return;
      }
      pending.push(item);
      save();
    }
    flush();
  }
  const active = (s) => !!epoch && s && s.mode === 'stage' && s.n >= 1 && s.n <= 60;
  const count = (n) => Math.min(1000000, Math.max(0, Math.trunc(n || 0)));
  // The ID travels with the puzzle through SortKing's own save/restore cycle.
  function startIfNeeded(s) {
    if (!active(s) || s.finished) return;
    if (s._skPlay?.epoch !== epoch) {
      s._skPlay = {
        epoch,
        id: crypto.randomUUID(),
        since: s.elapsed,
        initialHints: s.hints,
        initialUndos: s.undos,
        // The first sk:action is emitted after the move has been applied.
        priorBuffers: count(s.bufferUses) - (s.lastOp === 'buffer' ? 1 : 0),
        priorBatches: count(s.batchAdds) - (s.lastOp === 'batch' ? 1 : 0),
      };
    }
    ensureStart(s);
  }
  function ensureStart(s) {
    const a = s._skPlay;
    if (seen.has(a)) return;
    seen.add(a);
    enqueue({ id: a.id, finish: false, body: { attempt_id: a.id, stage: s.n } });
  }
  function finish(s, outcome) {
    if (!active(s) || s._skPlay?.epoch !== epoch || (s.finished && outcome !== 'clear')) return;
    ensureStart(s);
    const a = s._skPlay;
    enqueue({
      id: a.id,
      finish: true,
      body: {
        outcome,
        seconds: Math.min(604800, count(s.elapsed - a.since)),
        moves: count(s.moves),
        hints: count(s.hints - a.initialHints),
        undos: count(s.undos - a.initialUndos),
        buffer_uses: count(s.bufferUses - a.priorBuffers),
        batch_adds: count(s.batchAdds - a.priorBatches),
        batch_clear: outcome === 'clear' && s.lastOp === 'batch',
      },
    });
  }
  window.addEventListener('sk:action', () => startIfNeeded(S));
  window.addEventListener('sk:restart', () => finish(S, 'restart'));
  window.addEventListener('sk:switch', () => finish(S, 'switch'));
  window.addEventListener('sortking:stage-cleared', () => finish(S, 'clear'));
  window.addEventListener('online', flush);
  // Closing the tab is deliberately not a failure or a restart.
  toggle.addEventListener('change', async () => {
    const on = toggle.checked;
    if (
      !on &&
      !confirm('이 브라우저의 분석 기록을 모두 삭제하고 참여를 중단할까요? 게임 기록은 유지됩니다.')
    ) {
      toggle.checked = true;
      return;
    }
    toggle.disabled = true;
    try {
      const response = await fetch('/analytics/consent', {
        method: on ? 'POST' : 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: on ? '{"agreed":true}' : undefined,
        signal: AbortSignal.timeout(6000),
      });
      if (!response.ok) throw Error();
      configure(await response.json());
      if (!on) {
        if (S && S._skPlay) {
          delete S._skPlay;
          persist();
        }
        say('참여를 중단하고 분석 기록을 삭제했어요.');
      }
    } catch {
      toggle.disabled = false;
      toggle.checked = !!epoch;
      say('설정 변경을 확인하지 못했어요. 새로고침 후 다시 확인해 주세요.', true);
    }
  });
  async function check() {
    if (!crypto.randomUUID) {
      say('분석은 HTTPS 또는 이 PC의 로컬 주소에서 사용할 수 있어요.');
      return;
    }
    try {
      const r = await fetch('/analytics/consent', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
      if (!r.ok) throw Error();
      configure(await r.json());
    } catch {
      say('분석 연결을 확인할 수 없어요. 게임은 계속할 수 있어요.');
      if (!initialized) setTimeout(check, 12000);
    }
  }
  check();
})();
