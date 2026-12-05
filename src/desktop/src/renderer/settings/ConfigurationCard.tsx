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
      <button type="button" className="serious-switch" role="switch" aria-checked={enabled}
        aria-label={title+' 启用'} disabled={disabled} onClick={onToggle}>
        <span aria-hidden="true" className="serious-pill"><span/></span>
        <span>{enabled?'已启用':offLabel}</span>
      </button>
    </div>
  </article>;
}
