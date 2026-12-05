import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';
import React, {useState} from 'react';
import {MainPanelDialog, MultilineInput, TextInput} from '../common/elements/FormElements';

type RelationEdit = {index: number; value: string};

function replace<T>(items: T[], index: number, value: T | null) {
  if (value === null) return items.filter((_, i) => i !== index);
  if (index === items.length) return [...items, value];
  return items.map((item, i) => i === index ? value : item);
}

export function TermLists({aliases, relations, terms, termName, onAliases, onRelations}: {
  aliases: string[];
  relations: string[];
  terms: {card_id: string; title: string; status: string}[];
  termName: (id: string) => string;
  onAliases: (items: string[]) => void;
  onRelations: (items: string[]) => void;
}) {
  const [alias, setAlias] = useState<{index: number; value: string} | null>(null);
  const [dialog, setDialog] = useState<RelationEdit | null>(null);
  const saveAlias = () => {
    if (!alias) return;
    onAliases(replace(aliases, alias.index, alias.value.trim() || null));
    setAlias(null);
  };
  const openRelation = (index: number) => setDialog({index, value: relations[index] ?? ''});
  const itemPicker = (items:string[], index:number, open:(index:number)=>void) =>
    <label>编辑项目<FixedSelect aria-label="编辑项目" value={index} onChange={event=>open(Number(event.target.value))}>
      {items.map((item,i)=><option key={i} value={i}>{item}</option>)}
      <option value={items.length}>新增项</option>
    </FixedSelect></label>;
  return <>
    <div className="term-list-actions">
      <Button type="button" aria-label="编辑别名" onClick={()=>setAlias({index:0,value:aliases[0]||''})}>别名（{aliases.length}）</Button>
      <Button type="button" aria-label="编辑关联术语" onClick={()=>openRelation(0)}>关联术语（{relations.length}）</Button>
    </div>
    {alias && <MainPanelDialog title="编辑别名" onCancel={()=>setAlias(null)} onSave={saveAlias}>
      {itemPicker(aliases,alias.index,index=>setAlias({index,value:aliases[index]||''}))}
      {alias.index<aliases.length && <Button type="button" aria-label="删除别名" onClick={()=>{onAliases(replace(aliases,alias.index,null));setAlias(null);}}>删除别名</Button>}
      <label>别名<TextInput aria-label="编辑别名" value={alias.value} onChange={event=>setAlias({...alias,value:event.target.value})}
        onKeyDown={event=>{if(event.key==='Enter' && !event.nativeEvent.isComposing){event.preventDefault();saveAlias();}}}/></label>
    </MainPanelDialog>}
    {dialog && <MainPanelDialog title="编辑关联术语" onCancel={() => setDialog(null)} onSave={() => {
      onRelations(replace(relations, dialog.index, dialog.value || null));
      setDialog(null);
    }}>
      {dialog.index<relations.length && <Button type="button" aria-label="删除关联术语" onClick={()=>{onRelations(replace(relations,dialog.index,null));setDialog(null);}}>删除关联术语</Button>}
      {itemPicker(relations.map(termName),dialog.index,openRelation)}
      <label>关联术语<FixedSelect aria-label="关联术语" value={dialog.value} onChange={event => setDialog({...dialog, value: event.target.value})}>
        <option value="">选择术语</option>
        {dialog.value && !terms.some(term => term.card_id === dialog.value)
          && <option value={dialog.value}>{termName(dialog.value)}</option>}
        {terms.filter(term => term.card_id === dialog.value || !relations.includes(term.card_id))
          .map(term => <option key={term.card_id} value={term.card_id}>{term.title}{term.status === 'archived' ? '（已归档）' : ''}</option>)}
      </FixedSelect></label>
    </MainPanelDialog>}
  </>;
}
