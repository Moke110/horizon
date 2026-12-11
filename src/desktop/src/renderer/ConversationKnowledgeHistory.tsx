import {useEffect,useRef} from 'react';
import {KnowledgeQuestionComparison,sameKnowledgeContent,sourceLabel,type KnowledgeComparison,type KnowledgeStep} from './KnowledgeQuestionComparison';

export type ConversationKnowledgeEntry = KnowledgeComparison & {
  owner:string; kind:string; id:string; title:string; steps:KnowledgeStep[]; round_ids:string[];
};

export const knowledgeEntryKey = (item:ConversationKnowledgeEntry) => JSON.stringify([item.owner,item.kind,item.id]);

export function ConversationKnowledgeHistory({entries, collections, highlightedEntry}: {
  entries:ConversationKnowledgeEntry[]; collections:{identity:string;name:string}[];
  highlightedEntry:string | null;
}) {
  const selected = useRef<HTMLElement | null>(null);
  const firstMatch = entries.findIndex(item=>knowledgeEntryKey(item) === highlightedEntry);
  useEffect(()=>{
    if (selected.current) {
      selected.current.scrollIntoView({block:'nearest'});
      selected.current.focus({preventScroll:true});
    }
  },[highlightedEntry,firstMatch]);

  return <section className={entries.length ? "conversation-knowledge-history" : "conversation-empty"} aria-label="知识库变更">
    {entries.length === 0 && <p>此会话尚无已执行的知识库变更。</p>}
    {entries.map((item,index)=>{
      const external = [...new Set(item.steps.filter(step=>step.source!=='session').map(sourceLabel))];
      return <article key={knowledgeEntryKey(item)} tabIndex={-1}
        ref={index===firstMatch ? selected : undefined}>
        <h3>{item.title}</h3>
        <p>{collections.find(collection=>collection.identity===item.owner)?.name ?? item.owner}</p>
        {!item.before && !item.after ? <p>本会话新建后删除了此条目。</p>
          : sameKnowledgeContent(item.before,item.after) ? <p>本会话曾修改此条目，最终内容无净差异。</p> : null}
        {external.length > 0 && <p className="knowledge-history-note">中性标记来源 · {external.join('、')}</p>}
        {item.steps.map((step,i)=>step.evidence && <p key={i}>{sourceLabel(step)} · {step.evidence.path} · <q>{step.evidence.quote}</q></p>)}
        <KnowledgeQuestionComparison comparison={item} steps={item.steps}/>
      </article>;
    })}
  </section>;
}
