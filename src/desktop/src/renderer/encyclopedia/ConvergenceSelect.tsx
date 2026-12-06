import {SegmentedChoice} from '../common/elements/SegmentedChoice';
import {PillSwitch} from '../common/elements/ChoiceElements';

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
    <SegmentedChoice fullHeight label="确定性" value={value.certainty}
      options={Object.entries(certaintyLabels)}
      onChange={certainty=>onChange({...value,certainty:certainty as Certainty})}/>
    <PillSwitch aria-checked={value.tracked} onClick={()=>onChange({...value,tracked:!value.tracked})}>追踪中</PillSwitch>
  </>;
}
