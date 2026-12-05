import {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {MainPanelDialog} from '../common/elements/FormElements';

type Entry = {identity:string;name:string;path:string};
type RootPreview = {
  root:string;
  revision:string;
  discovered:Entry[];
  missing:Entry[];
  conflicts:{identity:string;current:Entry;found:Entry}[];
};
type Mode = 'migrate'|'connect';
type Decision = 'current'|'found';

export function PediaRootSettings({send,onClose}:{
  send:(command:object)=>void;
  onClose:()=>void;
}) {
  const [root,setRoot] = useState('');
  const [destination,setDestination] = useState<{mode:Mode;path:string}>();
  const [preview,setPreview] = useState<RootPreview>();
  const [choices,setChoices] = useState<Record<string,Decision>>({});
  const [pending,setPending] = useState(false);
  const [error,setError] = useState('');

  useEffect(()=>{
    const stop = window.horizon.subscribe(event=>{
      if(event.kind==='storage_directory_selected'){
        const {kind,path} = event.data;
        if(kind!=='pedia-root-connect' && kind!=='pedia-root-migrate')return;
        const mode = kind==='pedia-root-connect'?'connect':'migrate';
        setDestination({mode,path});
        setPreview(undefined);
        setChoices({});
        setError('');
        if(mode==='connect'){
          setPending(true);
          send({action:'pedia_root_preview',path});
        }
      }
      if(event.kind==='pedia_root'){
        setRoot(event.data.root);
        if(event.data.saved){
          setDestination(undefined);
          setPreview(undefined);
          setPending(false);
        }
      }
      if(event.kind==='pedia_root_preview'){
        setPreview(event.data);
        setDestination({mode:'connect',path:event.data.root});
        setPending(false);
      }
      if(event.kind==='pedia_root_error'){
        setError(event.data.message);
        setPending(false);
        if(event.data.code==='pedia_root_changed')setPreview(undefined);
      }
    });
    send({action:'pedia_root_get'});
    return stop;
  },[send]);

  const canConfirm = destination && (destination.mode==='migrate' ||
    (preview?.root===destination.path && preview.conflicts.every(item=>choices[item.identity])));

  function choose(mode:Mode) {
    if(pending)return;
    send({action:'choose_storage_directory',kind:'pedia-root-'+mode});
  }

  function confirm() {
    if(!canConfirm || !destination || pending)return;
    setError('');
    setPending(true);
    if(destination.mode==='migrate'){
      send({action:'pedia_root_migrate',path:destination.path});
    }else if(preview){
      send({action:'pedia_root_connect',path:destination.path,revision:preview.revision,choices});
    }
  }

  return <MainPanelDialog title="知识库存储" onCancel={()=>{if(!pending)onClose();}}>
    {root&&<p>当前根目录 <strong>{root}</strong></p>}
    <div>
      <Button type="button" disabled={pending} onClick={()=>choose('migrate')}>迁移知识库</Button>
      <Button type="button" disabled={pending} onClick={()=>choose('connect')}>连接已有知识库根目录</Button>
    </div>
    {destination&&<p>目标目录 <strong>{destination.path}</strong></p>}
    {destination?.mode==='migrate'&&<p>校验全部副本后切换根目录。原文件保留。</p>}
    {preview&&<>
      <p>发现 {preview.discovered.length} 个知识库</p>
      {preview.discovered.length>0&&<ul>{preview.discovered.map(item=><li key={item.identity}>{item.name}</li>)}</ul>}
      {preview.missing.length>0&&<>
        <p>此目录缺少以下知识库，将保留现有登记。</p>
        <ul>{preview.missing.map(item=><li key={item.identity}>{item.name}</li>)}</ul>
      </>}
      {preview.conflicts.map(({identity,current,found})=><fieldset key={identity}>
        <legend>同一知识库有不同内容：{current.name}</legend>
        <label><input type="radio" name={identity} checked={choices[identity]==='current'} disabled={pending}
          onChange={()=>setChoices(previous=>({...previous,[identity]:'current'}))}/>使用现有副本 {current.path}</label>
        <label><input type="radio" name={identity} checked={choices[identity]==='found'} disabled={pending}
          onChange={()=>setChoices(previous=>({...previous,[identity]:'found'}))}/>使用发现的副本 {found.path}</label>
      </fieldset>)}
    </>}
    {pending&&<p role="status">正在检查知识库目录…</p>}
    {error&&<p role="alert">{error}</p>}
    {destination&&<Button type="button" variant="primary" disabled={pending||!canConfirm} onClick={confirm}>
      {destination.mode==='migrate'?'确认迁移':'确认连接'}
    </Button>}
  </MainPanelDialog>;
}
