import {SectionHeading} from "../common/SectionHeading";
import {ResultCard,ResultCards} from '../common/ResultCards';
import {ModuleHeading} from '../common/ModuleHeading';
import {TestTag} from '../library/TestCleanupPanel';
import {termLinkLabels} from './HpediaPanel';
import type {CardSummary} from './KnowledgeCardPanel';

export type BoardKind = 'term'|'question'|'frontier';
export type BulletinLink = {
  owner?:string; kind:BoardKind; id:string; title:string; summary:string; term_ids:string[];
  validity?:'valid'|'questionable'; tags?:string[];
};

export function BulletinBoard({links,terms,deleted={},selected,onOpen}:{
  deleted?:Record<string,string>;links:BulletinLink[]; terms:CardSummary[];
  selected:BulletinLink|null; onOpen:(link:BulletinLink)=>void;
}) {
  return <section className="bulletin-panel" aria-label="白板">
    <ModuleHeading icon="bulletin" title="白板"/>
    {([['frontier','前沿'],['question','问答'],['term','术语']] as const).map(([kind,title])=>{
      const visible=links.filter(link=>link.kind===kind);
      return <section className="tracked-section" key={kind}><SectionHeading title={title}/>
        {visible.length?<ResultCards wide={kind!=='term'} label={title+'结果'}>{visible.map(link=><ResultCard key={JSON.stringify([link.owner, link.kind, link.id])}
      title={<>{termLinkLabels(link.title,terms,deleted)} <TestTag tags={link.tags}/></>}
      summary={termLinkLabels(link.summary||'',terms,deleted)} entry={{tracked:true,validity:link.kind==='frontier'?undefined:link.validity||'valid'}}
      selected={selected?.kind===link.kind&&selected.id===link.id&&selected.owner===link.owner} onOpen={()=>onOpen(link)}/>)}</ResultCards>:<p>无追踪中{title}</p>}</section>;
    })}
  </section>;
}
