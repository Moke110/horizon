import {useState} from 'react';
import {Button} from '../common/elements/Button';
import {TextInput} from '../common/elements/FormElements';

export function InlineAliases({aliases,onChange}:{aliases:string[];onChange:(aliases:string[])=>void}) {
  const [edit,setEdit]=useState<{index:number;value:string}|null>(null);
  function commit() {
    if (!edit) return;
    const value=edit.value.trim();
    const next=[...aliases];
    next.splice(edit.index,1,...(value ? [value] : []));
    onChange(next);
    setEdit(null);
  }
  function remove(index:number) {
    const next=[...aliases];
    next.splice(index,1);
    if(edit && edit.index!==index) {
      const editedIndex=edit.index-(edit.index>index ? 1 : 0);
      const value=edit.value.trim();
      next.splice(editedIndex,1,...(value ? [value] : []));
    }
    onChange(next);
    setEdit(null);
  }
  const editor=<TextInput autoFocus aria-label="编辑别名" value={edit?.value ?? ''}
    onChange={event=>{if(edit)setEdit({...edit,value:event.target.value});}}
    onBlur={commit}
    onKeyDown={event=>{
      if(event.key==='Enter'&&!event.nativeEvent.isComposing){
        event.preventDefault();
        event.currentTarget.blur();
      }
    }}/>;
  return <div className="term-aliases" role="group" aria-label="别名">
    {aliases.map((value,index)=><div className="term-alias-row" key={index}>
      {edit?.index===index ? editor :
        <Button type="button" onClick={()=>setEdit({index,value})}>{value}</Button>}
      <Button type="button" className="term-alias-remove" aria-label={'删除别名 '+value}
        onMouseDown={event=>event.preventDefault()}
        onClick={()=>remove(index)}>
        <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 10v7m4-7v7"/>
        </svg>
      </Button>
    </div>)}
    {edit?.index===aliases.length ? editor :
      <Button type="button" className="term-alias-add" aria-label="新增别名" onClick={()=>setEdit({index:aliases.length,value:''})}>
        <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M12 5v14M5 12h14"/></svg>
        新增别名
      </Button>}
  </div>;
}
