import React, { useEffect, useState } from 'react';

type Session = { task_id: string; operation_id?: string; serious_mode?: boolean };
type ManualChange = { operation: string; id: string | null; enabled: boolean; theme: string; dark: boolean };

export function useSeriousMode(
  chat: Session | undefined,
  theme: string,
  send: typeof window.horizon.send,
  draftEnabled = false,
) {
  const [change, setChange] = useState<ManualChange | null>(null);
  const id = chat?.task_id ?? null;
  const enabled = chat ? !!chat.serious_mode : draftEnabled;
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
  const active = enabled;
  const toggle = () => {
    const operation=crypto.randomUUID();
    const target=!(manual ? change.enabled : enabled);
    setChange({operation,id,enabled:target,theme,dark});
    send({action:'set_serious_mode',operation_id:operation,task_id:id,enabled:target});
  };
  useEffect(() => {
    if (!manual || change.enabled !== enabled) return;
    const timer = setTimeout(() => setChange(null), 230);
    return () => clearTimeout(timer);
  }, [change, enabled, manual, active]);
  return { active, toggle, transition: manual && change.enabled===enabled ? (active ? 'enable' : 'disable') : undefined };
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

export function SeriousSwitch({ active, onToggle }: { active: boolean; onToggle: () => void }) {
  const language =
    navigator.languages.find((locale) => /^(zh|en)(-|$)/i.test(locale)) ||
    document.documentElement.lang;
  const label = language.toLowerCase().startsWith('en') ? 'Serious Mode' : '严格模式';
  return (
    <button
      type="button"
      role="switch"
      aria-checked={active}
      className="serious-switch"
      onClick={onToggle}
    >
      {label}
      <span aria-hidden="true" className="serious-pill">
        <span />
      </span>
    </button>
  );
}
