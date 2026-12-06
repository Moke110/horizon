import {useEffect,useId,useRef,useState} from 'react';
import {MainPanelDialog,TextInput,VariableList} from '../common/elements/FormElements';
import {Button} from '../common/elements/Button';
import {SegmentedChoice} from '../common/elements/SegmentedChoice';

type Service = {provider:string;url:string};
type Provider = {id:string;label:string;url:string};

function ServiceCard({saved,providers,busy,onSaved}:{saved?:Service;providers:Provider[];busy:boolean;onSaved:()=>void}) {
  const [provider,setProvider]=useState(saved?.provider||'');
  const [url,setUrl]=useState(saved?.url||'');
  const [key,setKey]=useState('');
  const [status,setStatus]=useState('');
  const request=useRef('');
  const list=useId();
  useEffect(()=>window.horizon.subscribe(event=>{
    if(!request.current||event.data?.request!==request.current)return;
    if(event.kind==='model_service_result')setStatus(event.data.status);
    if(event.kind==='configuration_saved'){
      setKey('');setStatus('已保存');
      onSaved();
    }
  }),[onSaved]);
  const update=()=>{request.current='';setStatus('');};
  const submit=(action:'configure'|'test_model_service')=>{
    if(!provider.trim()||!url.trim()||(!key&&!saved))return;
    request.current=crypto.randomUUID();
    setStatus(action==='configure'?'正在保存…':'正在测试…');
    window.horizon.send({action,provider:provider.trim(),url:url.trim(),key,request:request.current});
  };
  return <div className="model-service-fields">
      <label>提供商<TextInput value={provider} list={list} readOnly={!!saved} onChange={event=>{
        update();const name=event.target.value;setProvider(name);
        const match=providers.find(p=>p.id===name);
        if(match?.url)setUrl(match.url);
      }}/></label>
      <datalist id={list}>{providers.filter(p=>p.id!=='custom').map(p=><option key={p.id} value={p.id}>{p.label}</option>)}</datalist>
      <label>API 地址<TextInput type="url" value={url} onChange={event=>{update();setUrl(event.target.value);}}/></label>
      <label>API Key<TextInput type="password" autoComplete="off" value={key} placeholder={saved?'已保存':''}
        onChange={event=>{update();setKey(event.target.value);}}
        onKeyDown={event=>{if(event.key==='Enter'){event.preventDefault();event.currentTarget.blur();}}}
        onBlur={()=>submit('test_model_service')}/></label>
      <div className="model-service-actions"><Button disabled={busy} onClick={()=>submit('test_model_service')}>测试</Button>
        <span role="status">{status}</span><Button disabled={busy||!provider.trim()||!url.trim()||(!key&&!saved)} onClick={()=>submit('configure')}>保存</Button></div>
  </div>;
}

export function ModelServices({appearance,providers,services,busy,close}:{
  appearance:string;providers:Provider[];services:Service[];busy:boolean;close:()=>void;
}) {
  const [editing,setEditing]=useState<number|null>(null);
  const [saved,setSaved]=useState(false);
  const edit=(index:number)=>{setSaved(false);setEditing(index);};
  return <MainPanelDialog title="选项" onCancel={close}>
    <SegmentedChoice fullHeight label="外观" value={appearance} options={[['system','跟随系统'],['light','浅色'],['dark','深色']]}
      onChange={mode=>window.horizon.send({action:'appearance_set',mode})}/>
    <VariableList label="模型服务" items={services.map(item=>item.provider)} onEdit={edit} onAdd={()=>edit(-1)}
      editing={editing!==null && editing>=0 ? editing : undefined} adding={editing===-1}
      onOutside={()=>setEditing(null)} editor={editing!==null&&<ServiceCard key={editing} providers={providers}
        saved={services[editing]} busy={busy} onSaved={()=>{setEditing(null);setSaved(true);}}/>}/>
    {saved&&<p role="status">已保存</p>}
  </MainPanelDialog>;
}
