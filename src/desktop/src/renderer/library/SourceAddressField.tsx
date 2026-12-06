import {useEffect,useId,useState} from 'react';
import {Button} from '../common/elements/Button';
import {TextInput} from '../common/elements/FormElements';

export function SourceAddressField({initial=''}:{initial?:string}){
  const id=useId();
  const [value,setValue]=useState(initial);
  const [missing,setMissing]=useState(false);
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.data?.field!==id||event.data?.address!==value)return;
    if(event.kind==='source_address_missing')setMissing(true);
    if(event.kind==='source_address_selected'){
      setValue(event.data.path);
      setMissing(false);
    }
  }),[id,value]);
  const act=(action:string)=>window.horizon.send({action,field:id,address:value});
  return <div className="source-address-field">
    <label htmlFor={id}>来源网页/文件地址</label>
    <div className="source-address-row">
      <TextInput id={id} name="source_address" value={value} maxLength={2000}
        onChange={event=>{setValue(event.target.value);setMissing(false);}}/>
      <Button type="button" disabled={!value.trim()} onClick={()=>act('open_source_address')}>打开</Button>
    </div>
    {missing&&<Button type="button" onClick={()=>act('choose_source_address')}>文件不存在，点击重新选择文件</Button>}
  </div>;
}
