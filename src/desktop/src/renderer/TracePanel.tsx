import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import './trace.css';

export type TraceEvent = {
  sequence: number;
  turn_id: string;
  at: number;
  type: string;
  toolCallId?: string;
  name?: string;
  input?: unknown;
  output?: unknown;
  parent?: string;
  isError?: boolean;
};
type Turn = {
  turn_id: string;
  status: string;
  text?: string;
  result?: string;
  error?: string;
  started_at?: number;
};
type Lane = '输入' | '模型' | '工具';
type Step = {
  id: string;
  turn: string;
  lane: Lane;
  name: string;
  start: number;
  end?: number;
  input: string;
  output: string;
  status: string;
  parent?: string;
};
const lanes: Lane[] = ['输入', '模型', '工具'];
const display = (value: unknown) =>
  typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value, null, 2);
const statusLabel = (status: string) =>
  ({
    completed: '已完成',
    running: '进行中',
    paused: '已停止',
    cancelled: '已停止',
    failed: '运行失败',
    recovery_required: '运行失败',
  })[status] || status;

function buildSteps(turns: Turn[], events: TraceEvent[]): Step[] {
  const steps: Step[] = [];
  const active = new Map<string, Step>();
  const byTurn = new Map<string, TraceEvent[]>();
  for (const event of events) {
    if (!byTurn.has(event.turn_id)) byTurn.set(event.turn_id, []);
    byTurn.get(event.turn_id)!.push(event);
  }
  for (const turn of turns) {
    const rows = byTurn.get(turn.turn_id) || [];
    const at = turn.started_at ?? rows[0]?.at ?? 0;
    steps.push({
      id: turn.turn_id + '/input',
      turn: turn.turn_id,
      lane: '输入',
      name: '用户输入',
      start: at,
      end: at,
      input: turn.text || '',
      output: '',
      status: '已完成',
    });
    for (const row of rows) {
      const key = turn.turn_id + '/' + (row.parent || '') + '/' + (row.toolCallId || row.sequence);
      const finished = row.type === 'tool_result' || row.type === 'model_end';
      let step = finished ? active.get(key) : undefined;
      if (!step) {
        step = {
          id: String(row.sequence),
          turn: turn.turn_id,
          lane: row.type.startsWith('model') ? '模型' : '工具',
          name: row.name || '模型',
          start: row.at,
          input: display(row.input),
          output: '',
          status: '进行中',
          parent: row.parent ? active.get(turn.turn_id + '//' + row.parent)?.id : undefined,
        };
        steps.push(step);
        active.set(key, step);
      }
      if (finished) {
        step.end = row.at;
        step.output = display(row.output);
        step.status = row.isError ? '运行失败' : '已完成';
      } else if (turn.status !== 'running') step.status = statusLabel(turn.status);
    }
    if (!rows.some((row) => row.type === 'model_end') && (turn.result || turn.error))
      steps.push({
        id: turn.turn_id + '/answer',
        turn: turn.turn_id,
        lane: '模型',
        name: '回答',
        start: rows.at(-1)?.at ?? at,
        input: '',
        output: turn.error || turn.result || '',
        status: statusLabel(turn.status),
      });
  }
  return steps;
}

export function TracePanel({
  turns,
  events,
  focusTurnId,
}: {
  turns: Turn[];
  events: TraceEvent[];
  focusTurnId?: string | null;
}) {
  const steps = useMemo(() => buildSteps(turns, events), [turns, events]);
  const [query, setQuery] = useState('');
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const [selected, setSelected] = useState('');
  const [expandedStep, setExpandedStep] = useState('');
  const [range, setRange] = useState<[number, number] | null>(null);
  const drag = useRef<number | null>(null);
  const follow = useRef(!focusTurnId);
  const list = useRef<HTMLDivElement>(null);
  const last = steps.at(-1);
  const firstTime = steps.reduce(
    (min, s) => (s.start > 0 ? Math.min(min, s.start) : min),
    Infinity,
  );
  const finalTime = steps.reduce((max, s) => Math.max(max, s.end ?? s.start), firstTime + 1);
  const fraction = (at: number) =>
    Number.isFinite(firstTime) ? Math.max(0, (at - firstTime) / (finalTime - firstTime)) : 0;
  const visible = steps.filter(
    (s) =>
      (!range ||
        ((s.end ?? (s.status === '进行中' ? finalTime : s.start)) >= range[0] &&
          s.start <= range[1])) &&
      [s.name, s.input, s.output, s.status].join(' ').toLowerCase().includes(query.toLowerCase()),
  );
  const shown = new Set(visible.map((s) => s.id));
  const filtering = !!query || !!range;
  if (filtering) for (const step of visible) if (step.parent) shown.add(step.parent);
  const roots = new Map<string, Step[]>();
  const descendants = new Map<string, Step[]>();
  for (const step of steps) {
    if (!shown.has(step.id)) continue;
    const group = step.parent ? descendants : roots;
    const key = step.parent || step.turn;
    const entries = group.get(key);
    if (entries) entries.push(step);
    else group.set(key, [step]);
  }
  const inspected = steps.find((s) => s.id === selected);
  function toggle(id: string) {
    setCollapsed((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  function reveal(step: Step) {
    setSelected(step.id);
    setCollapsed((previous) => {
      const next = new Set(previous);
      next.delete(step.turn);
      if (step.parent) next.delete(step.parent);
      return next;
    });
    requestAnimationFrame(() =>
      list.current
        ?.querySelector('[data-step="' + CSS.escape(step.id) + '"]')
        ?.scrollIntoView({ block: 'nearest' }),
    );
  }
  useLayoutEffect(() => {
    if (follow.current && !filtering && last && list.current)
      list.current.scrollTop = list.current.scrollHeight;
  }, [last?.id, last?.end, filtering]);
  useEffect(() => {
    if (!focusTurnId) return;
    follow.current = false;
    const target = list.current?.querySelector('[data-turn-id="' + CSS.escape(focusTurnId) + '"]');
    target?.scrollIntoView({ block: 'start' });
    target?.querySelector('button')?.focus({ preventScroll: true });
  }, [focusTurnId]);
  function timeAt(event: React.PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    return (
      firstTime +
      Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * (finalTime - firstTime)
    );
  }
  function row(step: Step) {
    const children = descendants.get(step.id) || [];
    const closed = children.length
      ? collapsed.has(step.id) && !filtering
      : expandedStep !== step.id;
    return (
      <li key={step.id} data-step={step.id}>
        <div className="trace-line">
          {
            <button
              aria-label={'折叠或展开 ' + step.name}
              aria-expanded={!closed}
              onClick={() =>
                children.length ? toggle(step.id) : setExpandedStep(closed ? step.id : '')
              }
            >
              {closed ? '▸' : '▾'}
            </button>
          }
          <button
            className="trace-preview"
            aria-pressed={selected === step.id}
            onClick={() => {
              follow.current = false;
              setSelected(step.id);
            }}
          >
            {step.name} · {step.input} {step.output && '→ ' + step.output}
          </button>
        </div>
        {!children.length && !closed && <pre>{step.output || step.input || step.status}</pre>}
        {!!children.length && !closed && <ul>{children.map(row)}</ul>}
      </li>
    );
  }
  return (
    <section className="trajectory" aria-label="轨迹">
      <h2>运行记录</h2>
      {!last ? (
        <p>当前会话还没有运行记录。</p>
      ) : (
        <>
          <input
            aria-label="搜索轨迹"
            placeholder="搜索轨迹"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <div className="trace-timeline">
            {lanes.map((lane) => (
              <div className="trace-lane" key={lane}>
                <span>{lane}</span>
                <div
                  className="trace-track"
                  onPointerDown={(e) => {
                    if (e.target !== e.currentTarget) return;
                    drag.current = timeAt(e);
                    e.currentTarget.setPointerCapture(e.pointerId);
                  }}
                  onPointerUp={(e) => {
                    if (drag.current === null) return;
                    const start = drag.current,
                      end = timeAt(e);
                    drag.current = null;
                    if (Math.abs(end - start) < 1) {
                      setRange(null);
                      return;
                    }
                    follow.current = false;
                    setRange([Math.min(start, end), Math.max(start, end)]);
                    if (list.current) list.current.scrollTop = 0;
                  }}
                >
                  {steps
                    .filter((s) => s.lane === lane)
                    .map((s) => (
                      <button
                        key={s.id}
                        aria-label={s.name + ' ' + s.status}
                        title={s.name}
                        style={{
                          left: fraction(s.start) * 99 + '%',
                          width: s.end
                            ? Math.max(0.7, (fraction(s.end) - fraction(s.start)) * 99) + '%'
                            : undefined,
                        }}
                        onClick={() => {
                          follow.current = false;
                          setQuery('');
                          setRange(null);
                          reveal(s);
                        }}
                      />
                    ))}
                </div>
              </div>
            ))}
          </div>
          {range && <button onClick={() => setRange(null)}>清除时间范围</button>}
          <div
            className="trace-list"
            ref={list}
            onScroll={(e) => {
              const el = e.currentTarget;
              follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 4;
            }}
          >
            {turns.map((turn, index) => {
              const items = roots.get(turn.turn_id) || [];
              if (!items.length) return null;
              const closed = collapsed.has(turn.turn_id) && !filtering;
              return (
                <section key={turn.turn_id} data-turn-id={turn.turn_id}>
                  <button aria-expanded={!closed} onClick={() => toggle(turn.turn_id)}>
                    {closed ? '▸' : '▾'} 第 {index + 1} 轮 · {statusLabel(turn.status)}
                  </button>
                  {!closed && <ul>{items.map(row)}</ul>}
                </section>
              );
            })}
            {!visible.length && <p>没有匹配记录。</p>}
          </div>
          {inspected && (
            <section className="trace-inspector" aria-label="记录详情">
              <button onClick={() => setSelected('')}>关闭详情</button>
              <h3>{inspected.name}</h3>
              <p>
                {inspected.status}
                {inspected.end !== undefined
                  ? ' · ' + (inspected.end - inspected.start) + ' ms'
                  : ''}
              </p>
              <h4>输入</h4>
              <pre>{inspected.input || '—'}</pre>
              <h4>输出</h4>
              <pre>{inspected.output || '—'}</pre>
            </section>
          )}
        </>
      )}
    </section>
  );
}
