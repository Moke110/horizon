import React, {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {MultilineInput} from '../common/elements/FormElements';
import {Checkbox,FilePicker,FixedSelect} from '../common/elements/ChoiceElements';

type Mode = 'import'|'restore';
type Issue = {message:string;tokens?:number;limit?:number};
type Item = {id:string; kind:string; status:string; reason?:string; content:Record<string,unknown>;
  writing_issues?:Record<string,Issue>;
  diff?:Record<string,{local:unknown; incoming:unknown}>};
type Review = {operation_id:string; items:Item[]; status:string; mode?:Mode};
const labels:Record<string,string> = {restore:'条目已删除',create:'新增',skip:'内容相同，跳过',different:'版本不同',conflict:'身份冲突',blocked:'等待依赖',invalid:'需要修正'};
const display = (value:unknown) => typeof value==='string' ? value : JSON.stringify(value);
const fieldLabels:Record<string,string>={title:'标题',content:'释义',aliases:'别名',prompt:'题干',answer:'解答',
  term_ids:'关联术语 ID',legacy_sources:'历史资料来源',question:'关注问题',description:'前沿摘要'};
const itemText=(value:unknown)=>Array.isArray(value)?value.join('\n'):display(value)??'';
const listFields=new Set(['aliases','term_ids']);

function ImportReview({card,owner}:{card:Review;owner:string}){
  const [choices,setChoices] = useState<Record<string,string>>({});
  const [corrections,setCorrections] = useState<Record<string,Record<string,string>>>({});
  const needsCorrection=card.items.some(item=>item.status==='invalid');
  function reviewAgain(){
    const entries=card.items.map(item=>{
      const content={...item.content};
      for(const [field,value] of Object.entries(corrections[item.id]??{})){
        if(field==='legacy_sources'&&!value.trim()){delete content[field];continue;}
        content[field]=listFields.has(field)?value.split('\n').map(line=>line.trim()).filter(Boolean):value;
      }
      return {kind:item.kind,id:item.id,content};
    });
    decide(null);
    window.horizon.send({action:'hpedia_import',owner,operation_id:crypto.randomUUID(),
      package:{schema_version:1,mode:card.mode??'import',entries}});
  }
  const decide = (values:Record<string,string>|null) => window.horizon.send({
    action:'hpedia_import_decide', owner,operation_id:card.operation_id, choices:values
  });
  const restoring=card.mode==='restore';
  return <section aria-label="导入确认"><h3>{restoring?'恢复百科备份':'导入确认'}</h3>
    {restoring&&<p>恢复所选备份中的原文字段，保留原有内容。</p>}
    {card.items.map((item,index)=><div key={index}>
      <strong>{String(item.content.title??item.content.prompt??item.content.question??item.id)}</strong>
      <p>{item.id} · {labels[item.status]} {item.reason}</p>
      {item.diff && Object.entries(item.diff).map(([field,change])=><p key={field}>
        {field} · 本地：{display(change.local)} · 导入：{display(change.incoming)}</p>)}
      {Object.entries(item.writing_issues??{}).map(([field,issue])=><div key={field}>
        <p role="alert">{fieldLabels[field]??field}：{issue.message}</p>
        <label>修正{fieldLabels[field]??field}<MultilineInput
          value={corrections[item.id]?.[field]??itemText(item.content[field])}
          onChange={event=>{const value=event.target.value;setCorrections(previous=>({
            ...previous,[item.id]:{...previous[item.id],[field]:value},
          }));}}/></label>
      </div>)}
      {item.status==='restore'&&<Checkbox checked={choices[item.id]==='restore'}
        onChange={event=>setChoices({...choices,[item.id]:event.target.checked?'restore':'skip'})}>恢复此条目</Checkbox>}
      {item.status==='different' && <FixedSelect aria-label={item.id+' 保留版本'} value={choices[item.id]??''}
        onChange={event=>setChoices({...choices,[item.id]:event.target.value})}>
        <option value="">选择版本</option><option value="local">保留本地版本</option>
        <option value="incoming">采用导入版本</option></FixedSelect>}
    </div>)}
    {needsCorrection&&<Button disabled={!Object.keys(corrections).length}
      onClick={reviewAgain}>修正后重新预检</Button>}
    <Button disabled={needsCorrection||card.items.some(item=>item.status==='different'&&!choices[item.id])}
      onClick={()=>decide(choices)}>{restoring?'确认恢复':'确认导入'}</Button> <Button onClick={()=>decide(null)}>取消</Button>
  </section>;
}

export function HpediaTransfer({owner}:{owner:string}){
  const [reviews,setReviews] = useState<Review[]>([]);
  const [message,setMessage] = useState('');
  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
      if(event.kind==='hpedia_import_pending'&&event.data?.owner===owner) setReviews(event.data.reviews);
      if(event.kind==='hpedia_import_review'&&event.data?.owner===owner){
        const card:Review=event.data;
        setReviews(current=>[...current.filter(row=>row.operation_id!==card.operation_id),
          ...(card.status==='pending'?[card]:[])]);
        setMessage(({confirmed:'导入完成',rejected:'已取消导入',expired:'导入确认已过期'} as Record<string,string>)[card.status]??'');
      }
      if(event.kind==='hpedia_export_saved'){
        const blocked=(event.data??[]) as {id:string}[];
        setMessage(blocked.length?'百科文件已保存。待确认条目暂未导出：'+blocked.map(item=>item.id).join('、'):'百科文件已保存');
      }
    });
    window.horizon.send({action:'hpedia_import_pending',owner});
    return unsubscribe;
  },[owner]);
  async function openPackage(file:File|undefined,mode:Mode) {
    if(!file)return;
    try{
      const data=JSON.parse(await file.text());
      setMessage('');
      window.horizon.send({action:'hpedia_import',owner,operation_id:crypto.randomUUID(),package:{...data,mode}});
    }catch{
      setMessage('无法读取文件，请选择百科 JSON 文件');
    }
  }
  return <section aria-label="百科导入导出">
    <Button onClick={()=>window.horizon.send({action:'hpedia_export',owner})}>导出百科</Button>
    <label>导入百科文件
      <FilePicker aria-label="导入百科文件" accept=".json,application/json" onChange={event=>{
        void openPackage(event.currentTarget.files?.[0],'import');
        event.currentTarget.value='';
      }}/></label>
    <label>恢复百科备份
      <FilePicker aria-label="恢复百科备份" accept=".json,application/json" onChange={event=>{
        void openPackage(event.currentTarget.files?.[0],'restore');
        event.currentTarget.value='';
      }}/></label>
    {reviews.map(card=><ImportReview key={card.operation_id} card={card} owner={owner}/>)}
    <output>{message}</output>
  </section>;
}
