import {Button} from '../common/elements/Button';
import {ModuleHeading} from '../common/ModuleHeading';

export type PediaUpdate = {
  candidate_id: string;
  turn_id: string;
  digest: string;
  entry_id: string;
  version: number | null;
  title: string;
  original: string | null;
  proposed_content: string;
  reason: string;
  deliverable: string;
  approved: boolean;
  refreshed: boolean;
};

export const pediaUpdateKey = (card: PediaUpdate) => card.candidate_id + ':' + card.entry_id;

export function PediaUpdates({cards,back,decide}:{
  cards: PediaUpdate[];
  back: () => void;
  decide: (card: PediaUpdate, choice: 'approve'|'decline') => void;
}) {
  return <section aria-label="百科更新">
    <ModuleHeading icon="hpedia" title="百科更新"/>
    <Button onClick={back}>返回对话</Button>
    {cards.length ? cards.map(card=><article key={pediaUpdateKey(card)} className="child-result">
      <h3>{card.title}</h3>
      {card.refreshed && <p role="status">百科条目已修改。请核对更新后的预览。</p>}
      {card.version===null && <p role="status">当前百科无法读取此条目，可以退回此版本。</p>}
      <dl>
        <dt>当前内容</dt><dd className="hpedia-text">{card.original ?? '条目不可用'}</dd>
        <dt>拟修改为</dt><dd className="hpedia-text">{card.proposed_content}</dd>
        <dt>修改理由</dt><dd className="hpedia-text">{card.reason}</dd>
      </dl>
      <details><summary>关联交付物</summary><p className="hpedia-text">{card.deliverable}</p></details>
      {card.approved && <p role="status">已同意，等待其他必要更新的决定。</p>}
      <Button disabled={card.approved||card.version===null} onClick={()=>decide(card,'approve')}>同意更新</Button>
      <Button onClick={()=>decide(card,'decline')}>退回此版本</Button>
    </article>) : <p>暂无待确认的百科更新。</p>}
  </section>;
}
