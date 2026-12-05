import {useEffect, useRef, useState} from 'react';
import {BrandMark} from './SeriousMode';
import {Button} from './common/elements/Button';
import type {BulletinLink} from './encyclopedia/BulletinBoard';

function linkKey(link: BulletinLink) {
  return JSON.stringify([link.owner, link.kind, link.id]);
}

function sample(links: BulletinLink[]) {
  const pool = [...new Set(links.map(linkKey))];
  for (let i = 0; i < Math.min(4, pool.length); i++) {
    const j = i + Math.floor(Math.random() * (pool.length - i));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, 4);
}

export function ConversationHome({workspaceName, active, transition, links, add}: {
  workspaceName: string;
  active: boolean;
  transition?: string;
  links: BulletinLink[];
  add: (card: BulletinLink) => void;
}) {
  const [sampledKeys] = useState(() => sample(links));
  const current = new Map(links.map(link => [linkKey(link), link]));
  const cards = sampledKeys.flatMap(key => current.get(key) ?? []);
  const [selected, setSelected] = useState<BulletinLink | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (selected) dialog.current?.showModal();
  }, [selected]);
  return <section className="welcome">
    <BrandMark active={active} transition={transition}/>
    <h1>从知识库中来，回知识库中去</h1>
    <p>由Horizon维护 {workspaceName} 的知识库，或者在知识库指导下工作</p>
    {cards.length > 0 && <section className="home-board">
      <h2>你正在关注的问题：</h2>
      <div className="home-board-grid">{cards.map(card =>
        <div key={linkKey(card)}>
          <Button className="home-card" onClick={() => setSelected(card)}>{card.title}</Button>
          <button className="home-card-add" aria-label={'加入会话：'+card.title}
            onMouseDown={event=>event.preventDefault()} onClick={()=>add(card)}>+</button>
        </div>
      )}</div>
    </section>}
    <dialog className="home-preview" ref={dialog} aria-labelledby="home-preview-title"
      onClose={() => setSelected(null)} onClick={event => {
        if (event.target === event.currentTarget) dialog.current?.close();
      }}>
      {selected && <div><h2 id="home-preview-title">{selected.title}</h2>
        <p>{selected.summary}</p><Button onClick={() => dialog.current?.close()}>关闭</Button></div>}
    </dialog>
  </section>;
}
