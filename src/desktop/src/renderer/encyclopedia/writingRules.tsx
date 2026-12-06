import {useEffect,useId,useState} from 'react';

type WritingKind = 'term'|'qna'|'frontier';
type WritingResponse = {
  id:string;
  fields?:Record<string,string>;
  token_limits?:Record<string,number>;
  byte_limits?:Record<string,number>;
  item_limits?:Record<string,number>;
  counts?:Record<string,number>;
  error?:string;
};

export function useWritingRules(kind:WritingKind,field:string,value:string,active=true) {
  const id=useId();
  const [result,setResult]=useState<{value:string;response:WritingResponse}>();
  useEffect(()=>{
    if(!active)return;
    const requestId=crypto.randomUUID();
    const unsubscribe=window.horizon.subscribe(event=>{
      if(event.kind==='knowledge_writing'&&event.data.id===requestId){
        setResult({value,response:event.data as WritingResponse});
      }
    });
    const timer=setTimeout(()=>window.horizon.send({
      action:'knowledge_writing',id:requestId,kind,values:{[field]:value},
    }),100);
    return ()=>{clearTimeout(timer);unsubscribe();};
  },[active,field,kind,value]);
  const response=result?.response;
  const count=result?.value===value?response?.counts?.[field]:undefined;
  const limit=response?.token_limits?.[field];
  return {id,count,limit,fields:response?.fields??{},byteLimits:response?.byte_limits??{},
    itemLimits:response?.item_limits??{},field,error:response?.error,
    overLimit:count!==undefined&&limit!==undefined&&count>limit};
}

export function WritingCount({fieldLabel,status,unchanged=false}:{
  fieldLabel:string;status:ReturnType<typeof useWritingRules>;unchanged?:boolean;
}) {
  const {id,count,limit,fields,field,error,overLimit}=status;
  if (!fields[field] && limit === undefined && !error && !overLimit) return null;
  return <p id={id} role={overLimit&&!unchanged?'alert':'status'}>
    {fields[field]&&<small>{fields[field]} </small>}
    {limit!==undefined&&<small>{count??'…'} / {limit} tokens</small>}
    {overLimit&&<small> {unchanged?'旧内容超限；保持原样可编辑其他字段。':fieldLabel+'超限。'}</small>}
    {error&&<small> 无法计算长度：{error}</small>}
  </p>;
}
