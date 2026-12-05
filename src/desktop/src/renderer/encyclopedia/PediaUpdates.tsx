import {FixedSelect} from '../common/elements/ChoiceElements';
import {useState} from 'react';
import {Button} from '../common/elements/Button';

type PediaTarget = {identity:string;name:string;revision:string;original:string|null};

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
  targets: PediaTarget[];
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

type DecideSuggestion = (card:PediaSuggestion, choice:'approve'|'skip', target?:PediaTarget)=>void;

function SuggestionPreview({card, decide}:{card:PediaSuggestion;decide:DecideSuggestion}) {
  const [selection, setSelection] = useState('');
  const target = card.targets.length===1 ? card.targets[0] : card.targets.find(item=>item.identity===selection);
  const original = target?.original ?? null;
  return <article className="child-result">
    <h3>新增术语 · {card.title}</h3>
    {card.targets.length===0 && <p role="status">请先激活一本百科。</p>}
    {card.targets.length>0 && <label>目标百科 <FixedSelect value={target?.identity||''} onChange={event=>setSelection(event.target.value)}>
      {card.targets.length>1 && <option value="">请选择百科</option>}
      {card.targets.map(item=><option key={item.identity} value={item.identity}>{item.name}</option>)}
    </FixedSelect></label>}
    {original!==null && <p role="status">目标百科已收录此名称。确认将保留当前内容。</p>}
    <dl>
      {original!==null && <><dt>当前内容</dt><dd className="hpedia-text">{original}</dd></>}
      <dt>建议释义</dt><dd className="hpedia-text">{card.proposed_content}</dd>
      <dt>确定性</dt><dd>开放</dd>
      <dt>建议理由</dt><dd className="hpedia-text">{card.reason}</dd>
    </dl>
    {card.quotes.map(quote=><SuggestedQuote key={quote} quote={quote} title={card.title}/>)}
    <Button disabled={!target} onClick={()=>decide(card,'approve',target)}>{original===null?'收录术语':'确认保留'}</Button>
    <Button onClick={()=>decide(card,'skip')}>跳过建议</Button>
  </article>;
}

export function PediaUpdates({cards,suggestions,decide,decideSuggestion}:{
  cards: PediaUpdate[];
  suggestions: PediaSuggestion[];
  decideSuggestion: DecideSuggestion;
  decide: (card: PediaUpdate, choice: 'approve'|'decline') => void;
}) {
  const pending = suggestions.filter(card=>card.decision==='pending');
  return <section aria-label="百科变更">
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
    {pending.map(card=><SuggestionPreview key={suggestionKey(card)} card={card} decide={decideSuggestion}/>)}
    {!cards.length && !pending.length && <p>暂无待确认的百科更新。</p>}
  </section>;
}
