import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';
import React, {useState} from 'react';
import {MainPanelDialog, MultilineInput, TextInput} from '../common/elements/FormElements';

export type SourceInput = {material_id: string; locator: string; excerpt: string};
type SourceEdit = {kind: 'source'; index: number; value: SourceInput};
type RelationEdit = {kind: 'relation'; index: number; value: string};

function replace<T>(items: T[], index: number, value: T | null) {
  if (value === null) return items.filter((_, i) => i !== index);
  if (index === items.length) return [...items, value];
  return items.map((item, i) => i === index ? value : item);
}

export function TermLists({aliases, sources, relations, materials, terms, materialName, termName, onAliases, onSources, onRelations}: {
  aliases: string[];
  sources: SourceInput[];
  relations: string[];
  materials: {material_id: string; title: string}[];
  terms: {card_id: string; title: string; status: string}[];
  materialName: (id: string) => string;
  termName: (id: string) => string;
  onAliases: (items: string[]) => void;
  onSources: (items: SourceInput[]) => void;
  onRelations: (items: string[]) => void;
}) {
  const [alias, setAlias] = useState<{index: number; value: string} | null>(null);
  const [dialog, setDialog] = useState<SourceEdit | RelationEdit | null>(null);
  const [error, setError] = useState('');
  const saveAlias = () => {
    if (!alias) return;
    onAliases(replace(aliases, alias.index, alias.value.trim() || null));
    setAlias(null);
  };
  const openSource = (index: number) => {
    setError('');
    setDialog({kind: 'source', index, value: sources[index] ?? {material_id: '', locator: '', excerpt: ''}});
  };
  const openRelation = (index: number) => setDialog({kind: 'relation', index, value: relations[index] ?? ''});
  const itemPicker = (items:string[], index:number, open:(index:number)=>void, allowNew=true) =>
    <label>编辑项目<FixedSelect aria-label="编辑项目" value={index} onChange={event=>open(Number(event.target.value))}>
      {items.map((item,i)=><option key={i} value={i}>{item}</option>)}
      {allowNew && <option value={items.length}>新增项</option>}
    </FixedSelect></label>;
  return <>
    <div className="term-list-actions">
      <Button type="button" aria-label="编辑别名" onClick={()=>setAlias({index:0,value:aliases[0]||''})}>别名（{aliases.length}）</Button>
      <Button type="button" aria-label="编辑来源" onClick={()=>openSource(0)}>来源（{sources.length}）</Button>
      <Button type="button" aria-label="编辑关联术语" onClick={()=>openRelation(0)}>关联术语（{relations.length}）</Button>
    </div>
    {alias && <MainPanelDialog title="编辑别名" onCancel={()=>setAlias(null)} onSave={saveAlias} onOutsideClick={saveAlias}>
      {itemPicker(aliases,alias.index,index=>setAlias({index,value:aliases[index]||''}))}
      {alias.index<aliases.length && <Button type="button" aria-label="删除别名" onClick={()=>{onAliases(replace(aliases,alias.index,null));setAlias(null);}}>删除别名</Button>}
      <label>别名<TextInput aria-label="编辑别名" value={alias.value} onChange={event=>setAlias({...alias,value:event.target.value})}
        onKeyDown={event=>{if(event.key==='Enter' && !event.nativeEvent.isComposing){event.preventDefault();saveAlias();}}}/></label>
    </MainPanelDialog>}
    {dialog?.kind === 'source' && <MainPanelDialog title="编辑来源" onCancel={() => setDialog(null)} onSave={() => {
      const {material_id, locator, excerpt} = dialog.value;
      if (!material_id && (locator.trim() || excerpt.trim())) {
        setError('请选择资料。');
        return;
      }
      onSources(replace(sources, dialog.index, material_id ? dialog.value : null));
      setDialog(null);
    }}>
      {dialog.index<sources.length && <Button type="button" aria-label="删除来源" onClick={()=>{onSources(replace(sources,dialog.index,null));setDialog(null);}}>删除来源</Button>}
      {itemPicker(sources.map(source=>[materialName(source.material_id),source.locator].filter(Boolean).join(' · ')),dialog.index,openSource,sources.length<16)}
      <label>已保存的资料<FixedSelect aria-label="已保存的资料" value={dialog.value.material_id} onChange={event => {
        setDialog({...dialog, value: {...dialog.value, material_id: event.target.value}});
        setError('');
      }}>
        <option value="">选择资料</option>
        {dialog.value.material_id && !materials.some(material => material.material_id === dialog.value.material_id)
          && <option value={dialog.value.material_id}>{materialName(dialog.value.material_id)}</option>}
        {materials.map(material => <option key={material.material_id} value={material.material_id}>{material.title}</option>)}
      </FixedSelect></label>
      <label>定位<TextInput value={dialog.value.locator} onChange={event => setDialog({...dialog, value: {...dialog.value, locator: event.target.value}})}/></label>
      <label>原文摘录<MultilineInput value={dialog.value.excerpt} onChange={event => setDialog({...dialog, value: {...dialog.value, excerpt: event.target.value}})}/></label>
      {error && <p role="alert">{error}</p>}
    </MainPanelDialog>}
    {dialog?.kind === 'relation' && <MainPanelDialog title="编辑关联术语" onCancel={() => setDialog(null)} onSave={() => {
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
