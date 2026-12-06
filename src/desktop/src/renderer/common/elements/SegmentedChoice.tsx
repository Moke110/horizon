import {useId} from 'react';

export function SegmentedChoice<T extends string>({label,value,options,onChange,fullHeight}:{
  fullHeight?:boolean;label:string;value:T;options:readonly (readonly [T,string])[];onChange:(value:T)=>void
}) {
  const name=useId();
  return <div className={fullHeight ? "segmented-field segmented-field-full" : "segmented-field"}><span className="segmented-label">{label}</span>
    <div className="segmented-options" role="radiogroup" aria-label={label}>{options.map(([id,text])=>
      <label key={id}><input type="radio" name={name} value={id} checked={value===id} onChange={()=>onChange(id)}/><span>{text}</span></label>)}</div></div>;
}
