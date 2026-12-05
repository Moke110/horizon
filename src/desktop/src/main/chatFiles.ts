import {dialog,shell,type BrowserWindow} from 'electron';
import {open} from 'node:fs/promises';
import {extname,basename} from 'node:path';
import {randomUUID} from 'node:crypto';

const types:Record<string,string>={pdf:'application/pdf',html:'text/html',htm:'text/html',txt:'text/plain',
  md:'text/markdown',csv:'text/csv',json:'application/json',png:'image/png',jpeg:'image/jpeg',jpg:'image/jpeg',webp:'image/webp'};
type File={id:string;name:string;path:string;mime:string;data:string};
const selected=new Map<string,File & {owner:string;restored?:boolean}>();

function describe({id,name,mime,data}:File){
  return {id,name,preview:mime.startsWith('image/')?'data:'+mime+';base64,'+data:null};
}

export function restoreChatFiles(files:File[],owner:string){
  const restored:File[]=[];
  for(const file of files){
    if(!file || !/^[0-9a-f-]{36}$/.test(file.id) || typeof file.path!=='string' ||
       typeof file.data!=='string' || file.mime!==types[extname(file.path).slice(1).toLowerCase()])continue;
    const chosen=selected.get(file.id);
    const entry=chosen?.owner===owner && chosen.path===file.path && chosen.data===file.data
      ? chosen
      : {...file,name:basename(file.path),owner,restored:true};
    selected.set(entry.id,entry);
    restored.push(entry);
  }
  return restored.map(describe);
}

export async function chooseChatFiles(win:BrowserWindow,owner:string){
  const picks=await dialog.showOpenDialog(win,{properties:['openFile','multiSelections'],
    filters:[{name:'文档或静态图片',extensions:Object.keys(types)}]});
  if(picks.canceled)return [];
  const added:File[]=[];
  let size=[...selected.values()].reduce((sum,file)=>sum+Buffer.byteLength(file.data,'base64'),0);
  if(picks.filePaths.length+selected.size>32)throw Error('一次最多可选 32 个文件');
  for(const path of picks.filePaths){
    const mime=types[extname(path).slice(1).toLowerCase()];
    if(!mime)throw Error('不支持此文件类型');
    const file=await open(path,'r');
    try{
      const stat=await file.stat();
      if(!stat.isFile()||!stat.size||(size+=stat.size)>24*1024*1024)throw Error('请选择总计不超过 24 MiB 的文件');
      const bytes=Buffer.alloc(stat.size);
      let offset=0;
      while(offset<bytes.length){const {bytesRead}=await file.read(bytes,offset,bytes.length-offset,offset);if(!bytesRead)throw Error('文件已变更');offset+=bytesRead;}
      added.push({id:randomUUID(),name:basename(path),path,mime,data:bytes.toString('base64')});
    }finally{await file.close();}
  }
  for(const item of added)selected.set(item.id,{...item,owner});
  return added.map(describe);
}
export function chatFiles(ids:string[],owner:string){return ids.map(id=>{const file=selected.get(id);if(!file || file.owner!==owner)throw Error('请在当前会话重新选择文件');return file;});}
export function discardChatFile(id:string){selected.delete(id);}
export function openDraftFile(id:string){const file=selected.get(id);if(file && !file.restored)return shell.openPath(file.path);}
