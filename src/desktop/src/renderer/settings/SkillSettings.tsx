import {useEffect,useRef,useState} from 'react';
import {Button} from '../common/elements/Button';
import {MainPanelDialog} from '../common/elements/FormElements';

type Skill = {name:string;description:string};
export type SkillRegistryState = {
  root:string;
  registered:Skill[];
  available:Skill[];
  conflicts:string[];
  unavailable:string[];
  error:string;
};

export function SkillSettings({registry,send,onClose}:{
  registry?:SkillRegistryState;
  send:(command:unknown)=>void;
  onClose:()=>void;
}) {
  const picker=useRef('');
  const [error,setError]=useState('');
  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
      if(event.kind==='workspace_directory_result'&&event.data.id===picker.current){
        picker.current='';
        if(event.data.error)setError(event.data.error);
        else if(event.data.path)send({action:'skills_switch',path:event.data.path});
      }
      if(event.kind==='skill_registry_error')setError(event.data);
      if(event.kind==='skill_registry')setError('');
    });
    send({action:'skills_get'});
    return unsubscribe;
  },[send]);

  return <MainPanelDialog title="技能设置" onCancel={onClose}>
    {registry&&<p>技能根目录 <strong>{registry.root}</strong></p>}
    <Button type="button" onClick={()=>{
      picker.current=crypto.randomUUID();
      send({action:'choose_workspace_directory',id:picker.current});
    }}>更换技能根目录</Button>
    <Button type="button" onClick={()=>send({action:'skills_get'})}>重新发现</Button>
    {!!registry?.available.length&&<section aria-label="可登记技能"><h3>可登记技能</h3><ul>
      {registry.available.map(skill=><li key={skill.name}>
        <strong>/{skill.name}</strong> {skill.description}{' '}
        <Button type="button" onClick={()=>send({action:'skills_register',name:skill.name})}>登记 {skill.name}</Button>
      </li>)}
    </ul></section>}
    {!!registry?.registered.length&&<section aria-label="已登记技能"><h3>已登记技能</h3><ul>
      {registry.registered.map(skill=><li key={skill.name}><strong>/{skill.name}</strong> {skill.description}</li>)}
    </ul></section>}
    {!!registry?.conflicts.length&&<p role="alert">技能重名：{registry.conflicts.join('、')}</p>}
    {!!registry?.unavailable.length&&<p role="alert">无法加载：{registry.unavailable.join('、')}</p>}
    {(error||registry?.error)&&<p role="alert">{error||registry?.error}</p>}
  </MainPanelDialog>;
}
