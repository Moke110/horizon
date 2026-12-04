import {Button} from '../common/elements/Button';
import {ModuleHeading} from '../common/ModuleHeading';

export type PediaSuggestion = {
  candidate_id: string;
  turn_id: string;
  term_key: string;
  title: string;
  certainty: 'open';
  revision: string;
  decision: 'pending'|'approved'|'skipped';
  proposed_content: string;
  quotes: string[];
  reason: string;
  destination: string;
  unavailable: boolean;
  original: string | null;
};

const suggestionKey = (card: PediaSuggestion) => card.candidate_id + ':' + card.term_key;

function termPattern(terms: string[]) {
  const alternatives = [...new Set(terms)].sort((a,b)=>b.length-a.length).map(term=>{
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    return (/^\w/.test(term)?'(?<!\\w)':'')+escaped+(/\w$/.test(term)?'(?!\\w)':'');
  });
  return new RegExp('('+alternatives.join('|')+')','giu');
}

type MarkdownNode = {type:string;value?:string;children?:MarkdownNode[];data?:{hName?:string}};

export function markSuggestedTerms(cards: PediaSuggestion[]) {
  return () => (root:MarkdownNode) => {
    const pattern = termPattern(cards.map(card=>card.title));
    function visit(node:MarkdownNode) {
      node.children = node.children?.flatMap(child=>{
        if (child.type!=='text' || !child.value) {
          if (child.children) visit(child);
          return [child];
        }
        return child.value.split(pattern).flatMap((value,index):MarkdownNode[]=>!value?[]:index%2
          ? [{type:'emphasis',data:{hName:'mark'},children:[{type:'text',value}]}]
          : [{type:'text',value}]);
      });
    }
    visit(root);
  };
}

function SuggestedQuote({quote,title}:{quote:string;title:string}) {
  return <blockquote>{quote.split(termPattern([title])).map((part,index)=>index%2
    ? <mark key={index}>{part}</mark>
    : part)}</blockquote>;
}

export function PediaSuggestionLinks({cards,open}:{cards:PediaSuggestion[];open:()=>void}) {
  const pending = cards.filter(card=>card.decision==='pending');
  return pending.length ? <div aria-label="新术语建议">
    {pending.map(card=><div key={suggestionKey(card)}>
      {card.destination && <SuggestedQuote quote={card.quotes[0]} title={card.title}/>}
      <Button onClick={open}>新增术语预览 · {card.title}</Button>
    </div>)}
  </div> : null;
}

export type PediaUpdate = {
  candidate_id: string;
  turn_id: string;
  digest: string;
  entry_id: string;
  version: number | null;
  title: string;
  original: string | null;
  proposed_content: string | null;
  reason: string;
  deliverable: string;
  approved: boolean;
  refreshed: boolean;
};

export const pediaUpdateKey = (card: PediaUpdate) => card.candidate_id + ':' + card.entry_id;

export function PediaUpdates({cards,suggestions,back,decide,decideSuggestion}:{
  cards: PediaUpdate[];
  suggestions: PediaSuggestion[];
  decideSuggestion: (card:PediaSuggestion,choice:'approve'|'skip')=>void;
  back: () => void;
  decide: (card: PediaUpdate, choice: 'approve'|'decline') => void;
}) {
  const pending = suggestions.filter(card=>card.decision==='pending');
  return <section aria-label="百科更新">
    <ModuleHeading icon="hpedia" title="百科更新"/>
    <Button onClick={back}>返回对话</Button>
    {cards.length ? cards.map(card=><article key={pediaUpdateKey(card)} className="child-result">
      <h3>{card.title}</h3>
      {card.refreshed && <p role="status">百科条目已修改。重新审核后会生成新的预览。</p>}
      {card.version===null && <p role="status">当前百科无法读取此条目，可以退回此版本。</p>}
      <dl>
        <dt>当前内容</dt><dd className="hpedia-text">{card.original ?? '条目不可用'}</dd>
        <dt>拟修改为</dt><dd className="hpedia-text">{card.proposed_content ?? '等待重新审核'}</dd>
        <dt>修改理由</dt><dd className="hpedia-text">{card.reason}</dd>
      </dl>
      <details><summary>关联交付物</summary><p className="hpedia-text">{card.deliverable}</p></details>
      {card.approved && <p role="status">已同意，等待其他必要更新的决定。</p>}
      <Button disabled={card.approved||card.version===null} onClick={()=>decide(card,'approve')}>{card.refreshed?'重新审核':'同意更新'}</Button>
      <Button onClick={()=>decide(card,'decline')}>退回此版本</Button>
    </article>) : null}
    {pending.map(card=><article key={suggestionKey(card)} className="child-result">
      <h3>新增术语 · {card.title}</h3>
      {card.unavailable && <p role="status">请切换回生成建议时的百科。</p>}
      {card.original!==null && <p role="status">百科已收录此名称。确认将保留当前内容。</p>}
      <dl>
        {card.original!==null && <><dt>当前内容</dt><dd className="hpedia-text">{card.original}</dd></>}
        <dt>建议释义</dt><dd className="hpedia-text">{card.proposed_content}</dd>
        <dt>确定性</dt><dd>开放</dd>
        <dt>建议理由</dt><dd className="hpedia-text">{card.reason}</dd>
      </dl>
      {card.quotes.map(quote=><SuggestedQuote key={quote} quote={quote} title={card.title}/>)}
      <Button disabled={card.unavailable} onClick={()=>decideSuggestion(card,'approve')}>{card.original===null?'收录术语':'确认保留'}</Button>
      <Button onClick={()=>decideSuggestion(card,'skip')}>跳过建议</Button>
    </article>)}
    {!cards.length && !pending.length && <p>暂无待确认的百科更新。</p>}
  </section>;
}
