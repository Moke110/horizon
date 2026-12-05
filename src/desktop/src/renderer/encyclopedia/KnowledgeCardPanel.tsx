import {CopyEntryId} from './HpediaIdentity';
import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';
import React,{useEffect,useRef,useState} from 'react';
import {MainPanelDialog, MultilineInput, TextInput} from '../common/elements/FormElements';
import {InlineAliases} from './TermLists';
import {TermPicker} from './DictionarySearch';
import {TestTag} from '../library/TestCleanupPanel';

import {ConvergenceSelect,entryState,entryStateLabel,type Certainty,type Convergence,type EntryState} from './ConvergenceSelect';

export type CardSummary={content?:string;aliases?:string[];tags?:string[];card_id:string;version:number;title:string;status:string;questionable?:boolean;certainty?:Certainty;validity?:"valid"|"questionable";tracked?:boolean;convergence?:Convergence;updated_at:number};
export type KnowledgeCard={tags?:string[];schema_version:number;operation_id:string;read_operation_id?:string;card_id:string;version:number;title:string;content:string;aliases:string[];relations:string[];questionable:boolean;certainty?:Certainty;validity?:"valid"|"questionable";tracked?:boolean;convergence?:Convergence;known:boolean;status:string;created_at:number;updated_at:number};
export type CardConflictDetails={expected_version?:number;current_version?:number;current?:KnowledgeCard;submitted?:Record<string,unknown>;changed?:string[]};
export type CardViewEvent={source:'view';operation_id?:string;nonce:string};
export type CardCommandError={operation_id?:string;code?:string;message?:string;details?:CardConflictDetails};

type CardDraft={title:string;content:string;aliases:string;relations:string[];convergence:EntryState};
export type CardDiffRow={field:string;label:string;mine:string;theirs:string};

const statusLabel:Record<string,string>={active:'有效',archived:'已归档'};
const lines=(s:string)=>s.split('\n').map(v=>v.trim()).filter(Boolean);
const draftFrom=(card:KnowledgeCard):CardDraft=>({
  title:card.title,content:card.content,aliases:card.aliases.join('\n'),
  relations:card.relations,convergence:entryState(card),
});
const draftFields=(draft:CardDraft,cardName:(id:string)=>string) => [
  {field:'title',label:'标题',mine:draft.title,raw:draft.title},
  {field:'content',label:'内容',mine:draft.content,raw:draft.content},
  {field:'aliases',label:'别名',mine:lines(draft.aliases).join('\n'),raw:lines(draft.aliases)},
  {field:'relations',label:'关系',mine:draft.relations.map(cardName).join('、'),raw:draft.relations},
  {field:'convergence',label:'状态与追踪',mine:entryStateLabel(draft.convergence),raw:draft.convergence},
];
const sameValue=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b);
/** Field-by-field difference between a local draft and the latest committed card. */
const cardDiff=(draft:CardDraft,committed:KnowledgeCard,cardName:(id:string)=>string):CardDiffRow[]=>{
  const latest=draftFields(draftFrom(committed),cardName);
  return draftFields(draft,cardName).flatMap((row,index)=>{
    const other=latest[index];
    return sameValue(row.raw,other.raw)?[]:[{field:row.field,label:row.label,mine:row.mine||'（空）',theirs:other.mine||'（空）'}];
  });
};

const isFullCard=(value:KnowledgeCard|null|undefined):value is KnowledgeCard=>!!value&&typeof value.card_id==='string'&&Array.isArray(value.aliases)&&Array.isArray(value.relations);

type Pending={kind:'load';card_id:string;operation_id:string}|{kind:'save'|'delete';operation_id:string;card_id?:string}|{kind:'conflict';card_id:string;operation_id:string};
type OpenRequest={kind:'create';nonce:string}|{kind:'open';nonce:string;id:string;version:number};

export function KnowledgeCardPanel({cards,selected,viewEvent,commandError,onCommand,embedded=false,showList=true,openRequest=null,onCommitted,termMode=false,onDismiss}:{cards:CardSummary[];selected:KnowledgeCard|null;viewEvent:CardViewEvent|null;commandError:CardCommandError|null;onCommand:(c:unknown)=>void;embedded?:boolean;showList?:boolean;openRequest?:OpenRequest|null;termMode?:boolean;onDismiss?:()=>void;onCommitted?:(card_id:string,version:number)=>void}){
  const [title,setTitle]=useState(''),[content,setContent]=useState(''),[aliases,setAliases]=useState('');
  const [relations,setRelations]=useState<string[]>([]),[convergence,setConvergence]=useState<EntryState>(()=>entryState());
  const [editing,setEditing]=useState<{card_id:string;version:number}|null>(null);
  const [latest,setLatest]=useState<KnowledgeCard|null>(null);
  const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false),[message,setMessage]=useState('');
  const [reason,setReason]=useState('');
  const pending=useRef<Pending|null>(null);
  const committed=useRef(onCommitted);
  committed.current=onCommitted;
  const dismiss=useRef(onDismiss);
  dismiss.current=onDismiss;
  const send=(operation_id:string,action:string,extra:object={})=>onCommand({action,schema_version:1,operation_id,...extra});
  const draft=():CardDraft=>({title,content,aliases,relations,convergence});
  const clearDraft=()=>{setEditing(null);setLatest(null);setTitle('');setContent('');setAliases('');setRelations([]);setConvergence(entryState());setReason('');};
  const populate=(card:KnowledgeCard)=>{const next=draftFrom(card);setEditing({card_id:card.card_id,version:card.version});setTitle(next.title);setContent(next.content);setAliases(next.aliases);setRelations(next.relations);setConvergence(next.convergence);setLatest(null);};
  const load=(card:Pick<CardSummary,'card_id'>)=>{
    const operation_id=crypto.randomUUID();
    pending.current={kind:'load',card_id:card.card_id,operation_id};
    setLoading(true);setSaving(false);setLatest(null);setMessage('正在读取完整已提交版本…');
    send(operation_id,'card_open',{card_id:card.card_id});
  };
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind!=='term_confirmation')return;
    const card=event.data as {operation_id:string;status:string};
    if(card.operation_id!==pending.current?.operation_id)return;
    if(card.status==='pending'&&dismiss.current){
      dismiss.current();
      return;
    }
    if(card.status!=='rejected'&&card.status!=='expired')return;
    pending.current=null;
    setSaving(false);
    setMessage(card.status==='expired'?'确认已过期。':'已取消修改。');
  }),[]);
  const openId=openRequest?.kind==='open'?openRequest.id:'';
  const creating=openRequest?.kind==='create';
  const staleDraft=!!openId&&editing?.card_id!==openId;
  const save=()=>{
    if(loading||saving||latest)return;
    if(staleDraft){setMessage('当前草稿属于另一条知识卡片；请重新载入本记录后再保存。');return;}
    const payload={title,content,aliases:lines(aliases),relations,...convergence,...(reason.trim()?{reason:reason.trim()}:{})};
    const operation_id=crypto.randomUUID();
    pending.current={kind:'save',operation_id,card_id:editing?.card_id};
    setSaving(true);setLatest(null);
    setMessage(editing?`正在审核修改（基于版本 ${editing.version}）…`:'正在审核新增术语…');
    if(editing){send(operation_id,'card_update',{card_id:editing.card_id,expected_version:editing.version,...payload});}
    else{send(operation_id,'card_create',payload);}
  };
  useEffect(()=>{
    if(!viewEvent||viewEvent.source!=='view'||!isFullCard(selected))return;
    const work=pending.current;
    if(!work)return;
    if(work.kind==='load'){
      if(work.card_id!==selected.card_id||work.operation_id!==selected.read_operation_id)return;
      pending.current=null;setLoading(false);setSaving(false);
      if(selected.status==='archived'){setEditing(null);setLatest(null);setMessage('已归档的知识卡片为只读。');return;}
      populate(selected);
      setMessage(`已载入版本 ${selected.version}，保存将按该版本校验。`);
      return;
    }
    if(work.kind==='conflict'){
      if(work.card_id!==selected.card_id||work.operation_id!==selected.read_operation_id)return;
      pending.current=null;setLoading(false);setSaving(false);setLatest(selected);
      setMessage(`保存未提交：该卡片已更新到版本 ${selected.version}。下方显示草稿与当前已提交内容的差异；不会自动覆盖，草稿已保留。`);
      return;
    }
    if(viewEvent.operation_id!==work.operation_id||selected.operation_id!==work.operation_id)return;
    if(work.card_id&&work.card_id!==selected.card_id)return;
    pending.current=null;setSaving(false);setLatest(null);
    setEditing({card_id:selected.card_id,version:selected.version});
    setReason('');
    setMessage(work.card_id?`已保存为版本 ${selected.version}。`:`已创建为版本 ${selected.version}。`);
    committed.current?.(selected.card_id,selected.version);
  },[viewEvent,selected]);

  useEffect(()=>{
    if(!commandError?.operation_id)return;
    const work=pending.current;
    if(work&&commandError.operation_id===work.operation_id){
      if(work.kind==='save'&&commandError.code==='version_conflict'){
        const current=commandError.details?.current;
        if(isFullCard(current)){
          pending.current=null;setSaving(false);setLoading(false);setLatest(current);
          setMessage(`保存未提交：该卡片已更新到版本 ${current.version}。下方显示草稿与当前已提交内容的差异；不会自动覆盖，草稿已保留。`);
          return;
        }
        if(work.card_id){
          const operation_id=crypto.randomUUID();
          pending.current={kind:'conflict',card_id:work.card_id,operation_id};
          setSaving(false);setLoading(true);
          setMessage('保存未提交：内容已被更新，正在读取最新版本以显示差异…');
          send(operation_id,'card_open',{card_id:work.card_id});
          return;
        }
      }
      pending.current=null;setLoading(false);setSaving(false);
      setMessage(`${work.kind==='load'?'读取':work.kind==='conflict'?'读取最新版本':work.kind==='delete'?'删除':'保存'}未完成：${commandError.message||commandError.code||'请检查后重试'}${work.kind==='save'?'；草稿已保留。':'。'}`);
      return;
    }
  },[commandError]);
  useEffect(()=>{
    if(!openRequest)return;
    if(openRequest.kind==='create'){
      pending.current=null;setLoading(false);setSaving(false);setLatest(null);clearDraft();
      setMessage('填写标题和内容后创建知识卡片；提交后需要确认。');
      return;
    }
    load({card_id:openRequest.id});
  },[openRequest?.nonce]);
  const cardName=(id:string)=>cards.find(c=>c.card_id===id)?.title||id;
  const conflict=latest?cardDiff(draft(),latest,cardName):[];
  const locked=!creating&&isFullCard(selected)&&selected.status==='archived'&&!editing;
  const fields=<fieldset className={termMode?"term-editor-fields":undefined} disabled={loading||saving}>
  {termMode?<><label>标题<TextInput required value={title} onChange={e=>setTitle(e.target.value)}/></label>
  <InlineAliases aliases={lines(aliases)} onChange={values=>setAliases(values.join('\n'))}/>
  <label>释义<MultilineInput required value={content} onChange={e=>setContent(e.target.value)}/></label>
  <TermPicker cards={cards.filter(card=>card.card_id!==editing?.card_id)}
    selected={relations} onChange={setRelations} disabled={loading||saving}/>
  </>:<>
  <label>标题<TextInput required disabled={loading} value={title} onChange={e=>setTitle(e.target.value)}/></label>
  <label>{termMode?'释义':'内容'}<MultilineInput required disabled={loading} value={content} onChange={e=>setContent(e.target.value)}/></label>
  <label>别名（每行一个）<MultilineInput disabled={loading} value={aliases} onChange={e=>setAliases(e.target.value)}/></label>
  <label>{termMode?'关联术语':'关联知识卡片'}<FixedSelect multiple value={relations} onChange={e=>setRelations(Array.from(e.target.selectedOptions,option=>option.value))}>
    {cards.filter(card=>card.card_id!==editing?.card_id).map(card=><option key={card.card_id} value={card.card_id}>{card.title}{card.status==='archived'?'（已归档）':''}</option>)}
  </FixedSelect></label>
  </>}
  <ConvergenceSelect value={convergence} onChange={setConvergence}/>
  <label>本次保存理由（可选）<TextInput maxLength={500} value={reason} onChange={e=>setReason(e.target.value)} placeholder="例如：补充别名"/></label>
  <p>理由会写入版本历史。</p>
  </fieldset>;
  const status=<>
  {locked&&<p>已归档的知识卡片以只读方式显示；不会创建或覆盖任何记录。</p>}
  {message&&<p role="status">{message}</p>}
  {latest&&<section className="child-result" role="alert"><h3>版本冲突：草稿与当前已提交版本 {latest.version} 的差异</h3>
  <p>你的保存没有覆盖他人已提交的内容。逐项核对后再决定：采用最新版本作为基线会保留你的草稿文字，但提交时会写入一个新的版本。</p>
  {conflict.length===0?<p>当前草稿与已提交内容一致；可直接重新保存。</p>:<ul>{conflict.map(row=><li key={row.field}><strong>{row.label}</strong><br/>你的草稿：{row.mine}<br/>已提交（v{latest.version}）：{row.theirs}</li>)}</ul>}
  <Button type="button" disabled={loading||saving||latest.status==='archived'} onClick={()=>{setEditing({card_id:latest.card_id,version:latest.version});setLatest(null);setMessage(`已把草稿改为基于最新版本 ${latest.version}；请核对后保存。`);}}>保留草稿，基于最新版本重试</Button>
  <Button type="button" disabled={loading||saving} onClick={()=>{if(latest.status==='archived'){clearDraft();setMessage('该卡片已归档，已放弃草稿。');}else{populate(latest);setMessage(`已放弃草稿并载入版本 ${latest.version}。`);}}}>放弃草稿</Button>
  </section>}
  {!creating&&isFullCard(selected)&&(!openId||selected.card_id===openId)&&<section className="child-result"><h3>当前已提交版本</h3>
  <CopyEntryId id={selected.card_id}/>
  <p>{selected.title} <TestTag tags={selected.tags}/> · {statusLabel[selected.status]} · 版本 {selected.version}</p><p>{selected.content}</p>
  <p>别名：{selected.aliases.join('、')||'无'} · 关联：{selected.relations.map(cardName).join('、')||'无'}</p>
  <p>{entryStateLabel(entryState(selected))} · {selected.known?'已知':'未计入已知'}</p>
  {termMode&&selected.status!=='deleted'&&<Button variant="warning" type="button" disabled={loading||saving} onClick={()=>{
    const operation_id=crypto.randomUUID();
    pending.current={kind:'delete',operation_id,card_id:selected.card_id};
    setSaving(true);
    send(operation_id,'card_delete',{card_id:selected.card_id,expected_version:selected.version});
  }}>删除术语</Button>}
  </section>}
  </>;
  const canSave=!locked&&!staleDraft;
  if(termMode&&onDismiss)return <MainPanelDialog title={creating?'新建术语':'编辑术语'}
    onCancel={onDismiss} onSave={canSave?()=>save():undefined}
    saveDisabled={loading||saving||!!latest}>
    <div className="term-editor">{canSave&&fields}{status}</div>
  </MainPanelDialog>;
  return <div className={`trace${termMode?" term-editor":""}${embedded?' workbench-panel':''}`}>
  {!embedded&&<h2>知识卡片</h2>}
  {canSave&&<form onSubmit={e=>{e.preventDefault();save();}}>
    {fields}
    <Button type="submit" disabled={loading||saving||!!latest}>{editing?'保存修改':'创建知识卡片'}</Button>
    {editing&&<Button type="button" disabled={saving} onClick={()=>load(editing)}>取消修改并重新读取</Button>}
  </form>}
  {status}
  {showList&&<><h3>知识卡片列表</h3><p>列表摘要不用于编辑；编辑会读取完整已提交版本。</p>{cards.length===0&&<p>尚无知识卡片。填写上方表单创建第一张卡片。</p>}
  {cards.map(card=><section className="child-result" key={card.card_id}><h3>{card.title}</h3><p>{entryStateLabel(entryState(card))} · {statusLabel[card.status]||card.status} · 版本 {card.version}</p>
  <Button disabled={loading||saving} onClick={()=>load(card)}>{card.status==='archived'?'查看完整版本（只读）':'编辑（读取完整版本）'}</Button>
  </section>)}</>}
  </div>;
}
