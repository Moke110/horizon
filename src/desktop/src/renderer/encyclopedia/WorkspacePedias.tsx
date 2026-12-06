import {knowledgeText} from './knowledgeLabel';
import {useId, useRef} from 'react';
import {Button} from '../common/elements/Button';
import type {PediaRecord} from './PediaCatalog';
import './workspace-pedias.css';

type Props = {
  workspace?: string;
  pedias: PediaRecord[];
  activeIds: string[];
  send: (message: object) => void;
};

export function WorkspacePedias({workspace, pedias, activeIds, send}: Props) {
  const id = useId();
  const popup = useRef<HTMLDivElement>(null);
  return <>
    <Button className="workspace-pedias-trigger" type="button" popoverTarget={id} disabled={!workspace} onClick={event => {
      const box = event.currentTarget.getBoundingClientRect();
      if (popup.current) {
        popup.current.style.bottom = (innerHeight - box.top + 4) + 'px';
        popup.current.style.setProperty('--trigger-left', box.left + 'px');
        popup.current.style.left = box.left + 'px';
      }
    }}>{knowledgeText(activeIds.length + ' 个知识库', 'Knowledge (' + activeIds.length + ')')}</Button>
    <div id={id} ref={popup} popover="auto" className="workspace-pedias" aria-label={knowledgeText('工作区知识库', 'Workspace Knowledge')}>
      {pedias.length === 0 && <p>{knowledgeText('暂无知识库', 'No Knowledge collections')}</p>}
      {pedias.map(pedia => {
        const active = activeIds.includes(pedia.identity);
        return <label key={pedia.identity} className="workspace-pedia-row">
          <span>{pedia.name}</span>
          <input type="checkbox" role="switch" checked={active} onChange={event =>
            send({action: 'pedia_set_active', workspace, identity: pedia.identity, active: event.target.checked})
          }/>
        </label>;
      })}
    </div>
  </>;
}
