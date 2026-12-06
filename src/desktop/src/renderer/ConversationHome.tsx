import {Fragment,useState,type ReactNode} from 'react';
import {BrandMark} from './SeriousMode';
export type HomeSuggestion = {key:string;title:string;render:(action:ReactNode)=>ReactNode;add:()=>void};

function sample(cards:HomeSuggestion[]) {
  const pool = [...new Set(cards.map(card=>card.key))];
  for (let i = 0; i < Math.min(3, pool.length); i++) {
    const j = i + Math.floor(Math.random() * (pool.length - i));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, 3);
}

export function ConversationHome({workspaceName, active, transition, links}: {
  workspaceName: string;
  active: boolean;
  transition?: string;
  links: HomeSuggestion[];
}) {
  const [sampledKeys] = useState(() => sample(links));
  const current = new Map(links.map(link => [link.key, link]));
  const cards = sampledKeys.flatMap(key => current.get(key) ?? []);
  return <section className="welcome">
    <BrandMark active={active} transition={transition}/>
    <h1>从知识库中来，回知识库中去</h1>
    <p>由Horizon维护 {workspaceName} 的知识库，或者在知识库指导下工作</p>
    {cards.length > 0 && <section className="home-board">
      <h2>新会话建议</h2>
      <div className="module-card-container"><ul className="module-card-list home-board-grid">
        {cards.map(card=><Fragment key={card.key}>{card.render(
          <button className="home-card-add" aria-label={'加入会话：'+card.title}
            onMouseDown={event=>event.preventDefault()} onClick={card.add}><svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M8 2v12M2 8h12" stroke="currentColor" strokeWidth="1.5"/></svg></button>
        )}</Fragment>)}
      </ul></div>
    </section>}
  </section>;
}
