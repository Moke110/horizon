import React, { useEffect, useState } from 'react';
import { FixedSelect } from './common/elements/ChoiceElements';

export type Precision = 'casual' | 'serious' | 'strict';

type Session = { task_id: string; operation_id?: string; precision?: Precision };
type ManualChange = { operation: string; id: string | null; crossesMode: boolean; precision: Precision; theme: string; dark: boolean };

export function usePrecision(
  chat: Session | undefined,
  theme: string,
  send: typeof window.horizon.send,
  draftPrecision: Precision = "serious",
) {
  const [change, setChange] = useState<ManualChange | null>(null);
  const id = chat?.task_id ?? null;
  const precision = chat ? chat.precision ?? "serious" : draftPrecision;
  const dark = matchMedia('(prefers-color-scheme:dark)').matches;
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme:dark)');
    const clear = () => setChange(null);
    media.addEventListener('change', clear);
    return () => media.removeEventListener('change', clear);
  }, []);
  useEffect(() => window.horizon.subscribe(event => {
    if (event.kind==='command_error') {
      setChange(previous=>previous?.operation===event.data.operation_id?null:previous);
    }
  }), []);
  const matchesSession = !!change && (change.id === id ||
    (change.id === null && chat?.operation_id === change.operation));
  useEffect(() => {
    if (!matchesSession) setChange(null);
  }, [matchesSession, id]);
  const manual = matchesSession && change.theme===theme && change.dark===dark;
  const active = precision !== "casual";
  const choose = (target: Precision) => {
    const operation=crypto.randomUUID();
    setChange({operation,id,crossesMode:active !== (target !== 'casual'),precision:target,theme,dark});
    send({action:'set_precision',operation_id:operation,task_id:id,precision:target});
  };
  useEffect(() => {
    if (!manual || change.precision !== precision) return;
    const timer = setTimeout(() => setChange(null), 510);
    return () => clearTimeout(timer);
  }, [change, precision, manual]);
  return { active, choose, precision, transition: manual && change.crossesMode ? (active ? 'enable' : 'disable') : undefined };
}

export function BrandMark({ active, transition }: { active: boolean; transition?: string }) {
  return (
    <span
      aria-hidden="true"
      className="session-mark"
      data-active={active}
      data-transition={transition}
    >
      <span className="mark-outline" />
      <span className="mark-active" />
    </span>
  );
}

export function PrecisionSelect({ precision, onChange }: { precision: Precision; onChange: (value: Precision) => void }) {
  const locale = navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang;
  const english = locale.toLowerCase().startsWith('en');
  return (
    <FixedSelect className="precision-select" aria-label={english ? 'Precision' : '精准度'} value={precision}
      onChange={event => onChange(event.currentTarget.value as Precision)}>
      <option value="casual">{english ? 'Casual' : '随意模式'}</option>
      <option value="serious">{english ? 'Serious' : '认真模式'}</option>
      <option value="strict">{english ? 'Strict' : '严格模式'}</option>
    </FixedSelect>
  );
}
