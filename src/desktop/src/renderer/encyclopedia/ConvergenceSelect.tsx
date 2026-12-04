import {FixedSelect} from '../common/elements/ChoiceElements';
import React from 'react';

export type Convergence = 'resolved'|'unresolved'|'conflicted';

export const convergenceLabel = (value:Convergence,kind:'term'|'question') =>
  value==='resolved'?'有效 · 未追踪':value==='unresolved'?'有效 · 追踪中':'存疑 · 追踪中';

export type Certainty = 'definite'|'probable'|'open';
export type EntryState = {certainty:Certainty;tracked:boolean};

const certaintyLabels:Record<Certainty,string> = {
  definite:'完全确定', probable:'基本确定', open:'开放',
};

export function entryState(record?:{
  certainty?:Certainty;validity?:string;tracked?:boolean;convergence?:Convergence;questionable?:boolean;
}):EntryState {
  const questionable = record?.validity
    ? record.validity==='questionable'
    : record?.convergence==='conflicted'||Boolean(record?.questionable);
  return {
    certainty:record?.certainty??(questionable?'open':'probable'),
    tracked:record?.tracked??(questionable||record?.convergence==='unresolved'),
  };
}

export function entryStateLabel(value:EntryState) {
  return certaintyLabels[value.certainty]+' · '+(value.tracked?'追踪中':'未追踪');
}

export function ConvergenceSelect({value,onChange}:{value:EntryState;onChange:(value:EntryState)=>void}) {
  return <>
    <label className="validity-field">确定性<FixedSelect value={value.certainty}
      onChange={event=>onChange({...value,certainty:event.target.value as Certainty})}>
      {Object.entries(certaintyLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
    </FixedSelect></label>
    <label className="tracking-field"><input type="checkbox" role="switch" checked={value.tracked}
      onChange={event=>onChange({...value,tracked:event.target.checked})}/>追踪中</label>
  </>;
}
