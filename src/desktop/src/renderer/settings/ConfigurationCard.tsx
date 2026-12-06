import {PillSwitch} from '../common/elements/ChoiceElements';
import type {ReactNode} from 'react';
import './configuration-panels.css';

export function ConfigurationCard({title, enabled, disabled, offLabel, onToggle, children}: {
  title: string;
  enabled: boolean;
  disabled?: boolean;
  offLabel: string;
  onToggle: () => void;
  children: ReactNode;
}) {
  return <article className="card configuration-card">
    <div className="configuration-details">
      <h3>{title}</h3>
      {children}
    </div>
    <div className="configuration-control">
      <PillSwitch aria-checked={enabled}
        aria-label={title+' 启用'} disabled={disabled} onClick={onToggle}>
        {enabled?'已启用':offLabel}
      </PillSwitch>
    </div>
  </article>;
}
