import {useEffect,useId,useRef,useState} from 'react';
import {MainPanelDialog,TextInput} from '../common/elements/FormElements';
import {Button} from '../common/elements/Button';
import {SegmentedChoice} from '../common/elements/SegmentedChoice';

type Service = {provider:string;url:string};
type Provider = {id:string;label:string;url:string};

function ServiceCard({services,providers,busy,close}:{services:Service[];providers:Provider[];busy:boolean;close:()=>void}) {
  const [provider,setProvider]=useState('');
  const [url,setUrl]=useState('');
  const [key,setKey]=useState('');
  const [status,setStatus]=useState('未测试');
  const [saving,setSaving]=useState(false);
  const request=useRef('');
  const list=useId();
  const saved=services.find(item=>item.provider===provider.trim());
  const canSubmit=!!provider.trim()&&!!url.trim()&&(!!key.trim()||saved?.url.replace(/\/$/,'')===url.trim().replace(/\/$/,''));
  const catalog=new Map(providers.map(item=>[item.id,item]));
  for(const item of services){
    catalog.set(item.provider,{id:item.provider,label:catalog.get(item.provider)?.label||item.provider,url:item.url});
  }
  useEffect(()=>window.horizon.subscribe(event=>{
    if(!request.current||event.data?.request!==request.current)return;
    if(event.kind==='model_service_result'){
      setSaving(false);
      setStatus(event.data.status==='连接成功'?'已连接':'连接失败');
    }
    if(event.kind==='configuration_saved')close();
  }),[close]);
  const update=()=>{request.current='';setStatus('未测试');};
  const submit=(action:'configure'|'test_model_service')=>{
    if(!canSubmit||saving)return;
    request.current=crypto.randomUUID();
    setSaving(action==='configure');
    window.horizon.send({action,provider:provider.trim(),url:url.trim(),key,request:request.current});
  };
  return <fieldset className="model-service-fields" disabled={saving}>
    <label>选择服务商<TextInput value={provider} list={list} onChange={event=>{
      update();const name=event.target.value;setProvider(name);setKey('');
      setUrl(catalog.get(name)?.url||'');
    }}/></label>
    <datalist id={list}>{Array.from(catalog.values()).map(item=><option key={item.id} value={item.id}>{item.label}</option>)}</datalist>
    <label>API地址<TextInput type="url" value={url} onChange={event=>{update();setUrl(event.target.value);}}/></label>
    <label>API KEY<TextInput type="password" autoComplete="off" value={key} placeholder={saved&&saved.url.replace(/\/$/,'')!==url.trim().replace(/\/$/,'')?'更换 API 地址需重新输入密钥':saved?'已保存':''}
      onChange={event=>{update();setKey(event.target.value);}}/></label>
    <div className="model-service-actions"><Button disabled={busy||!canSubmit} onClick={()=>submit('test_model_service')}>测试连接</Button>
      <span role="status">{status}</span></div>
    <Button onClick={close}>取消编辑</Button>
    <Button variant="primary" disabled={busy||!canSubmit} onClick={()=>submit('configure')}>保存配置</Button>
  </fieldset>;
}

export function ModelServices({active,appearance,providers,services,busy,close}:{
  active:string;appearance:string;providers:Provider[];services:Service[];busy:boolean;close:()=>void;
}) {
  const [editing,setEditing]=useState(false);
  const ordered=[...services].sort((a,b)=>Number(b.provider===active)-Number(a.provider===active));
  return <MainPanelDialog title="选项" onCancel={close}>
    <SegmentedChoice fullHeight label="外观" value={appearance} options={[['system','跟随系统'],['light','浅色'],['dark','深色']]}
      onChange={mode=>window.horizon.send({action:'appearance_set',mode})}/>
    <section className="model-config"><label>配置模型<select className="gui-select" disabled={busy}
      value={editing?'new':ordered[0]?'saved:'+ordered[0].provider:''} onChange={event=>{
        const value=event.target.value;
        setEditing(value==='new');
        if(value.startsWith('saved:'))window.horizon.send({action:'select_service',provider:value.slice(6)});
      }}>
      {!ordered.length&&<option value="" hidden>选择服务商</option>}
      {ordered.map(item=><option key={item.provider} value={'saved:'+item.provider}>{item.provider}</option>)}
      <option value="new">配置新服务商</option>
    </select></label>
    {editing&&<ServiceCard services={services} providers={providers} busy={busy} close={()=>setEditing(false)}/>}</section>
  </MainPanelDialog>;
}
