import {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {MainPanelDialog} from '../common/elements/FormElements';

type Item = {
  id:string;
  kind:'database'|'confirmations'|'config'|'workspace'|'pedia'|'registry'|'profile';
  source:string;
  target:string;
  status:'ready'|'complete'|'offline'|'failed';
  reason?:string;
  waiting_for?:string;
};
type Plan = {source:string;target:string;items:Item[];complete:boolean;confirmed:boolean;revision:string};
const kinds = {database:'会话与应用数据',confirmations:'知识库与资料库待确认事项',config:'应用设置',workspace:'工作区会话与待审稿',
  pedia:'知识库',registry:'登记信息',profile:'旧应用数据'};
const statuses = {ready:'待迁移',complete:'已核验',offline:'等待连接',failed:'失败'};

export function StorageUpgradeDialog({send}:{send:(message:object)=>void}) {
  const [plan,setPlan] = useState<Plan|null>(null);
  const [pending,setPending] = useState(false);
  const [error,setError] = useState('');
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='storage_upgrade_preview' || event.kind==='storage_upgrade_result'){
      setPlan(event.data);
      setPending(false);
    }else if(event.kind==='storage_upgrade_error'){
      setError(event.data);
      setPending(false);
    }
  }),[]);
  if(!plan)return null;
  const finish=()=>{
    if(pending)return;
    setPlan(null);
    send({action:'storage_upgrade_continue'});
    if(plan.confirmed)send({action:'ready'});
  };
  return <MainPanelDialog title="升级 Horizon 存储" onCancel={finish}>
    <p>核对旧版数据及其目标位置。确认后复制并校验，保留旧文件。</p>
    <p>应用数据目标 <strong>{plan.target}</strong></p>
    <ul>
      {plan.items.map(item=><li key={item.id}>
        <strong>{kinds[item.kind]} · {statuses[item.status]}</strong>
        <div>{item.source}</div><div>目标 {item.target}</div>
        {item.waiting_for&&<div>等待连接 {item.waiting_for}</div>}
        {item.reason&&<div>{item.reason}</div>}
      </li>)}
    </ul>
    {pending&&<p role="status">正在复制并校验，请等待迁移结果。</p>}
    {error&&<p role="alert">{error}</p>}
    <Button type="button" disabled={pending} onClick={finish}>{plan.confirmed?'进入 Horizon':'退出并稍后迁移'}</Button>
    {!plan.complete&&<>
      <Button type="button" disabled={pending} onClick={()=>{
        setPending(true);setError('');send({action:'storage_upgrade_refresh'});
      }}>刷新预览</Button>
      <Button type="button" variant="primary" disabled={pending || !plan.items.some(item=>item.status==='ready'||item.status==='failed')}
        onClick={()=>{
          setPending(true);setError('');send({action:'storage_upgrade_apply',revision:plan.revision});
        }}>{plan.confirmed?'重试未完成项':'确认迁移'}</Button>
    </>}
  </MainPanelDialog>;
}
