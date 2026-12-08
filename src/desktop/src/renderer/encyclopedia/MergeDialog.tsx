import React, {useState} from 'react';
import {Button} from '../common/elements/Button';
import {MainPanelDialog} from '../common/elements/FormElements';

type Side = 'target'|'source';
type Kind = 'term'|'question'|'frontier';
type Data = Record<string,unknown>;
export type MergeView = {
  owner:string; imported:number; remaining:number; confirmed:number;
  pair?:Record<Side,{kind:Kind;data:Data}>; previews:Record<string,Data>;
};
const fields = {
  term:{label:'术语',title:'title',body:'content'},
  question:{label:'问答',title:'prompt',body:'answer'},
  frontier:{label:'前沿',title:'question',body:'description'}
};

export function MergeDialog({view,close,send}:{view:MergeView;close:()=>void;send:(c:unknown)=>void}) {
  const [choices,setChoices]=useState<Side[]>([]);
  const [edits,setEdits]=useState<Data>({});
  const [leaving,setLeaving]=useState(false);
  const pair=view.pair;
  const dirty=Object.keys(edits).length>0;
  const preview={...view.previews?.[choices.join(',')],...edits};
  const kind=pair && choices.length ? pair[choices[0]].kind:undefined;
  const cancel=()=>pair?setLeaving(true):close();
  if(leaving)return <MainPanelDialog title="放弃剩余合并？" onCancel={()=>setLeaving(false)}>
    <p>已确认 {view.confirmed} 对，剩余 {view.remaining} 对。</p>
    <Button type="button" onClick={()=>setLeaving(false)}>继续处理</Button>
    <Button type="button" onClick={()=>{send({action:'pedia_merge_abandon',owner:view.owner});close();}}>放弃剩余合并</Button>
  </MainPanelDialog>;
  return <MainPanelDialog title="合并知识库" onCancel={cancel}>
    <p>已导入 {view.imported} 张无冲突卡片，已确认 {view.confirmed} 对，待处理冲突 {view.remaining} 对。</p>
    {pair && (['target','source'] as const).map(side=>{
      const {kind,data}=pair[side];
      const {label,title,body}=fields[kind];
      return <section key={side}><h3>{side==='target'?'当前库':'源库'} · {label}</h3>
        <strong>{String(data[title])}</strong><p>{String(data[body])}</p>
        {Array.isArray(data.aliases)&&<p>{data.aliases.join('、')}</p>}
        <Button type="button" disabled={dirty} aria-pressed={choices.includes(side)} onClick={()=>{
          if(choices.includes(side))setChoices(choices.filter(s=>s!==side));
          else setChoices(pair.target.kind===pair.source.kind?[...choices,side]:[side]);
        }}>{side==='target'?'选择当前库卡片':'选择源库卡片'}</Button>
      </section>;
    })}
    {kind&&<section><h3>合并预览</h3>{[
      {field:fields[kind].title,label:'标题'},
      {field:'aliases',label:'别名（每行一个）'},
      {field:fields[kind].body,label:'正文'}
    ].map(({field,label})=>
      <label key={field}>{label}
        <textarea value={Array.isArray(preview[field])?(preview[field] as string[]).join('\n'):String(preview[field]??'')}
          onChange={e=>setEdits({...edits,[field]:field==='aliases'?e.target.value.split('\n'):e.target.value})}/>
      </label>)}<Button type="button" onClick={()=>setEdits({})}>重置预览</Button></section>}
    {pair&&<Button type="button" disabled={!choices.length} onClick={()=>send({action:'pedia_merge_confirm',
      owner:view.owner,confirmed:view.confirmed,choices,edits})}>确认合并</Button>}
  </MainPanelDialog>;
}
