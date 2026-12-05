import {Button} from '../common/elements/Button';
import React, {useId, useRef, useState} from 'react';
import {TextInput} from '../common/elements/FormElements';
import {FixedSelect} from '../common/elements/ChoiceElements';
import './dictionary-search.css';

type Term = {card_id: string; title: string; aliases?: string[]};

export function DictionarySearch<S extends string>({query, setQuery, onPasteQuery, scope, changeScope, cards, selected, changeSelected, submit, scopeOptions, scopeDisabled, beforeQuery, extraFilter, placeholder='搜索术语和释义'}: {
  onPasteQuery?:(query:string)=>void;
  scopeDisabled?:boolean; beforeQuery?: React.ReactNode; extraFilter?: React.ReactNode; scopeOptions?: Record<string,string>; placeholder?: string;
  query: string; setQuery: (value: string) => void; scope: S; changeScope: (value: S) => void;
  cards: Term[]; selected: string[]; changeSelected: (ids: string[]) => void; submit: () => void;
}) {
  return <form className="workbench-filters dictionary-search" role="search" aria-label="搜索导航栏"
    onSubmit={event => {event.preventDefault(); submit();}}>
    <div>
      <div className="dictionary-query-row">
        {beforeQuery}
        <div className="query-field"><label htmlFor="dictionary-query">搜索</label><TextInput id="dictionary-query" type="search" value={query} onPaste={event=>onPasteQuery?.(event.clipboardData.getData("text"))} onChange={e => setQuery(e.target.value)} placeholder={placeholder}/></div>
        <Button className="search-icon" type="submit" aria-label="搜索" title="搜索">
          <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg>
        </Button>
      </div>
    </div>
    <div className="dictionary-filter-row">
      <label>{scopeOptions ? '状态' : '范围'}<FixedSelect className="dictionary-scope" disabled={scopeDisabled} value={scopeDisabled?'na':scope} onChange={e => changeScope(e.target.value as S)}>
        {scopeDisabled&&<option value="na">不适用</option>}
        {!scopeDisabled&&Object.entries(scopeOptions || {active:'当前有效',inactive:'归档与停用',pending:'待确认'}).map(([value,label])=><option key={value} value={value}>{label}</option>)}
      </FixedSelect></label>
      {extraFilter}
      <TermPicker id="relation-term-input" cards={cards} selected={selected} onChange={changeSelected} disabled={scope==='pending'}/>
    </div>
  </form>;
}

export function TermPicker({id,cards,selected,onChange,disabled}:{
  id?:string; cards:Term[]; selected:string[]; onChange:(ids:string[])=>void; disabled?:boolean;
}) {
  const generatedId=useId();
  const inputId=id??generatedId;
  const optionsId=inputId+'-options';
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [activeIndex, setActiveIndex] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const needle = text.trim().normalize('NFKC').toLocaleLowerCase();
  const matches = cards.filter(term => !selected.includes(term.card_id) &&
    [term.title, ...(term.aliases || [])].some(name => name.normalize('NFKC').toLocaleLowerCase().includes(needle)));
  const choose = (term: Term) => {
    onChange([...selected, term.card_id]);
    setText('');
    setActiveIndex(-1);
    input.current?.focus();
    list.current?.scrollTo(0, 0);
  };
  return <div className="term-picker" onBlur={e => {if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);}}>
    <label htmlFor={inputId}>关联术语</label>
    <div className="term-field" onClick={event => {if (event.target === event.currentTarget && !disabled) input.current?.focus();}}>
      {selected.map(id => {
        const title = cards.find(term => term.card_id === id)?.title ?? id;
        return <Button type="button" className="term-chip chosen" key={id} disabled={disabled}
          aria-label={'移除' + title} onClick={() => onChange(selected.filter(value => value !== id))}>{title}<span aria-hidden="true">×</span></Button>;
      })}
      <TextInput ref={input} id={inputId} role="combobox" autoComplete="off" aria-autocomplete="list"
        aria-expanded={open} aria-controls={optionsId} disabled={disabled} value={text}
        placeholder="输入术语或同义词" aria-activedescendant={open && matches[activeIndex] ? optionsId + '-' + activeIndex : undefined}
        onFocus={() => setOpen(true)} onClick={() => setOpen(true)}
        onChange={e => {setText(e.target.value); setActiveIndex(-1); setOpen(true); list.current?.scrollTo(0, 0);}}
        onKeyDown={e => {
          if (e.nativeEvent.isComposing) return;
          if (e.key === 'Escape' && open) {e.preventDefault(); e.stopPropagation(); setOpen(false); return;}
          if (e.key === 'Enter' && open) {e.preventDefault(); if (matches[activeIndex < 0 ? 0 : activeIndex]) choose(matches[activeIndex < 0 ? 0 : activeIndex]);}
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault(); setOpen(true);
            const next = Math.min(matches.length - 1, Math.max(0, activeIndex + (e.key === 'ArrowDown' ? 1 : -1)));
            setActiveIndex(next);
            list.current?.children[next]?.scrollIntoView({block: 'nearest'});
          }
        }}/>
    </div>
    <div ref={list} className="term-options" id={optionsId} role="listbox" aria-label="候选术语" hidden={!open}>
      {matches.map((term, index) => <Button id={optionsId + '-' + index} key={term.card_id} role="option" aria-selected={index === activeIndex}
        className="term-chip" type="button" tabIndex={-1} onMouseDown={e => e.preventDefault()} onClick={() => choose(term)}>{term.title}</Button>)}
      {!matches.length && <span role="status">没有匹配的术语</span>}
    </div>
  </div>;
}
