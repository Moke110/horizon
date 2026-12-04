import {CopyEntryId} from './HpediaIdentity';
import {ResultCard,ResultCards} from '../common/ResultCards';
import {termLinkLabels} from './HpediaPanel';
import type {CardSummary} from './KnowledgeCardPanel';
import {MultilineInput} from '../common/elements/FormElements';
import {Checkbox} from '../common/elements/ChoiceElements';
import {TestTag} from '../library/TestCleanupPanel';
import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {KnowledgePanel,type Frontier,type FrontierCommandError,type FrontierSummary,type FrontierViewEvent} from './KnowledgePanel';
import type {ArchiveSource} from '../library/ArchiveSourcesPanel';
import type {ArchiveReport} from '../library/ArchiveReportsPanel';

type Progress={tags?:string[];progress_id:string;frontier_id:string;version:number;content:string;source_ids:string[];disconnected_source_ids?:string[]};
type Selection={kind:'create';nonce:string}|{kind:'open';nonce:string;id:string;version:number};
type Tracking={frontier_id:string;progress:Progress[]};

const statusText:Record<string,string>={following:'关注中',paused:'已暂停',resolved:'已解决',deleted:'已删除'};

export function FrontierResult({item,terms,deleted,ownerName,selected,onOpen}:{
  item:FrontierSummary;
  terms:CardSummary[];
  deleted?:Record<string,string>;
  ownerName?:string;
  selected:boolean;
  onOpen:()=>void;
}){
  return <ResultCard
    title={<>{termLinkLabels(item.question,terms,deleted)} <TestTag tags={item.tags}/></>}
    summary={termLinkLabels(item.description||'',terms,deleted)}
    entry={{tracked:item.tracked??(item.status==='following')}}
    status={[statusText[item.status],ownerName].filter(Boolean).join(' · ')}
    selected={selected} onOpen={onOpen}/>;
}

export function FrontierTracking({frontiers,terms,deleted={},matches,createRequest,sources,reports,frontier,viewEvent,error,detailHost,openDetail,
  send,openSource,openReport,lookup,boardFrontier,ownerName,detailOwner}:{
  lookup?:{id:string;version:number;nonce:string};
  boardFrontier?:FrontierSummary;
  ownerName?:string;
  detailOwner?:string;
  frontiers:FrontierSummary[];
  terms:CardSummary[];
  deleted?:Record<string,string>;
  matches:(text:string,status:string,ids:string[],tracked:boolean)=>boolean;
  createRequest:number;
  sources:ArchiveSource[];
  reports:ArchiveReport[];
  frontier:Frontier|null;
  viewEvent:FrontierViewEvent|null;
  error:FrontierCommandError|null;
  detailHost:HTMLElement|null;
  openDetail:()=>void;
  send:(command:Record<string,unknown>)=>void;
  openSource:(source:ArchiveSource)=>void;
  openReport:(reportId:string)=>void;
}){
  const [selection,setSelection]=useState<Selection|null>(()=>boardFrontier?{kind:'open',id:boardFrontier.frontier_id,version:boardFrontier.version,nonce:crypto.randomUUID()}:null);
  const [tracking,setTracking]=useState<Tracking|null>(null);
  const [draft,setDraft]=useState<Progress|'new'>('new');
  const selectedId=selection?.kind==='open'?selection.id:null;
  const requested=useRef<string|null>(null);
  const sending=useRef(send);
  sending.current=send;
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='frontier_tracking'&&event.data.frontier_id===requested.current){
      setTracking(event.data);
    }
    if(event.kind==='frontier_tracking_invalidated'&&requested.current&&event.data.includes(requested.current)){
      sending.current({action:'frontier_tracking',frontier_id:requested.current});
    }
  }),[]);
  useEffect(()=>{
    requested.current=selectedId;
    if(selectedId&&detailHost)sending.current({action:'frontier_tracking',frontier_id:selectedId});
  },[selectedId,detailHost]);
  const show=(next:Selection)=>{
    setSelection(next);
    setTracking(null);
    setDraft('new');
    openDetail();
  };
  useEffect(()=>{if(lookup)show({kind:"open",...lookup});},[lookup]);
  const lastCreate=useRef(createRequest);
  useEffect(()=>{
    if(lastCreate.current!==createRequest){
      lastCreate.current=createRequest;
      show({kind:'create',nonce:crypto.randomUUID()});
    }
  },[createRequest]);
  const selected=selection?.kind==='create'||frontier?.frontier_id===selectedId?frontier:null;
  const progress=tracking?.frontier_id===selectedId?tracking.progress:[];
  const visibleFrontiers=frontiers.filter(item=>{
    const text=termLinkLabels(item.question+' '+item.description,terms,deleted);
    return item.status!=='deleted' && matches(text,item.status,item.term_ids||[],item.tracked??(item.status==='following'));
  });
  return <section hidden={!!boardFrontier} className="frontier-tracking" aria-label="前沿">
    <h2>前沿</h2>
    <ResultCards label="前沿结果">{visibleFrontiers.map(item=><FrontierResult key={item.frontier_id} item={item} terms={terms} deleted={deleted}
      ownerName={ownerName} selected={!!detailHost && selectedId===item.frontier_id}
      onOpen={()=>show({kind:'open',nonce:crypto.randomUUID(),id:item.frontier_id,version:item.version})}/>)}</ResultCards>
    {detailHost&&selection&&createPortal(<div aria-label="前沿详情" className="frontier-detail">
      {detailOwner&&<p>{detailOwner}</p>}
      {selectedId&&<CopyEntryId id={selectedId}/>}
      <KnowledgePanel frontiers={frontiers} selected={selected} viewEvent={viewEvent} commandError={error}
        onCommand={send} embedded showList={false} openRequest={selection} titleOnly
        onCommitted={(id,version)=>setSelection(current=>current?{kind:'open',id,version,nonce:current.nonce}:current)}/>
      {selectedId&&tracking?.frontier_id===selectedId&&<section aria-label="前沿进展">
        <h3>进展</h3>
        {draft!=='new' && <button type="button" onClick={()=>setDraft('new')}>新增进展</button>}
        {selected?.status!=='deleted'&&<form key={draft==='new'?'new':draft.progress_id} onSubmit={event=>{
          event.preventDefault();
          const fields=new FormData(event.currentTarget);
          const checked=fields.getAll('source_ids').map(String);
          const previous=draft==='new'?[]:draft.source_ids;
          const sourceIds=[...new Set([...previous,...checked])].filter(id=>checked.includes(id));
          send({action:draft==='new'?'progress_create':'progress_update',schema_version:1,
            operation_id:crypto.randomUUID(),frontier_id:selectedId,
            ...(draft==='new'?{}:{progress_id:draft.progress_id,expected_version:draft.version}),
            content:fields.get('content'),source_ids:sourceIds});
          event.currentTarget.reset();
          setDraft('new');
        }}>
          <label>进展内容<MultilineInput name="content" required maxLength={12000} defaultValue={draft==='new'?'':draft.content}/></label>
          <fieldset><legend>文档和来源</legend>{sources.filter(source=>draft==='new'||!draft.disconnected_source_ids?.includes(source.source_id)).map(source=><Checkbox key={source.source_id} name="source_ids" value={source.source_id}
              defaultChecked={draft!=='new'&&draft.source_ids.includes(source.source_id)}>
            {source.title}
          </Checkbox>)}</fieldset>
          <fieldset><legend>报道</legend>{reports.filter(report=>draft==='new'||!draft.disconnected_source_ids?.includes(report.report_id)).map(report=><Checkbox key={report.report_id} name="source_ids" value={report.report_id}
              defaultChecked={draft!=='new'&&draft.source_ids.includes(report.report_id)}>
            {report.title}
          </Checkbox>)}{draft!=='new'&&draft.source_ids.filter(id=>id.startsWith('r-')&&!draft.disconnected_source_ids?.includes(id)&&
            !reports.some(report=>report.report_id===id)).map(id=><Checkbox key={id} name="source_ids" value={id} defaultChecked>
            报道已删除
          </Checkbox>)}</fieldset>
          {draft!=='new'&&draft.disconnected_source_ids?.map(id=><Checkbox key={id} name="source_ids" value={id} defaultChecked>
            来源库未连接 · {id}
          </Checkbox>)}
          <button type="submit">提交进展审核</button>
          <button type="reset" onClick={()=>setDraft('new')}>取消</button>
        </form>}
        {progress.length===0?<p>尚无进展。</p>:progress.map(item=><article key={item.progress_id}>
          <p>{item.content} <TestTag tags={item.tags}/></p>
          {item.source_ids.length>0&&<ul aria-label="进展来源">{item.source_ids.map(id=>{
            if(item.disconnected_source_ids?.includes(id))return <li key={id}>来源库未连接 · {id}</li>;
            if(id.startsWith('r-')){
              const report=reports.find(row=>row.report_id===id);
              return <li key={id}>{report?<button type="button" onClick={()=>openReport(id)}>报道 · {report.title}</button>:'报道已删除'}</li>;
            }
            const source=sources.find(row=>row.source_id===id);
            return <li key={id}>{source?<button type="button" onClick={()=>openSource(source)}>
              {id.startsWith('d-')?'文档 · ':''}{source.title}</button>:'来源已移除'}</li>;
          })}</ul>}
          {selected?.status!=='deleted'&&<>
            <button type="button" onClick={()=>setDraft(item)}>编辑进展</button>
            <button type="button" onClick={()=>send({action:'progress_delete',schema_version:1,
              frontier_id:selectedId,progress_id:item.progress_id,expected_version:item.version,
              operation_id:crypto.randomUUID()})}>删除进展</button>
          </>}
        </article>)}
      </section>}
    </div>,detailHost)}
  </section>;
}
