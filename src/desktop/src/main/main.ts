import {chooseChatFiles,chatFiles,discardChatFile,openDraftFile,restoreChatFiles} from "./chatFiles";
import {loadAppearance,saveAppearance,windowColors,updateWindow,modes} from './appearance';
import {app,BrowserWindow,dialog,ipcMain,Tray,Menu,nativeTheme,nativeImage,shell} from 'electron';
import {join,basename,extname,isAbsolute} from 'node:path';
import {open,writeFile,stat} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {appOrigin,selectOriginal,serveReader} from './pdfProtocol';
import {createInterface} from 'node:readline';
import {connect} from 'node:net';
const bridge=connect({host:'127.0.0.1',port:Number(process.env.HORIZON_DESKTOP_PORT)},()=>{
  bridge.write(process.env.HORIZON_DESKTOP_TOKEN+'\n');
});
let quitting=false;
const quitNow=()=>{quitting=true;app.quit();};
bridge.on('error',quitNow);
let tray:Tray;
const requestExit=()=>bridge.write(JSON.stringify({action:'exit'})+'\n');
let win: BrowserWindow; let ready=false; const pending:unknown[]=[];
const send=(event:unknown)=>{if(ready)win.webContents.send('event',event);else pending.push(event);};
const documentTypes:Record<string,string>={
 pdf:'application/pdf',html:'text/html',htm:'text/html',xhtml:'application/xhtml+xml',
 png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp',
 bmp:'image/bmp',tif:'image/tiff',tiff:'image/tiff',avif:'image/avif',svg:'image/svg+xml',
};
async function saveHpediaExport(data: unknown) {
  try {
    const choice=await dialog.showSaveDialog(win,{defaultPath:'hpedia.json',filters:[{name:'百科 JSON',extensions:['json']}]});
    if(choice.canceled || !choice.filePath)return;
    await writeFile(choice.filePath,JSON.stringify(data,null,2),'utf8');
    send({kind:'hpedia_export_saved',data:(data as {blocked?:unknown[]}).blocked??[]});
  } catch {
    send({kind:'notice',data:'百科文件保存失败'});
  }
}
createInterface({input:bridge}).on('line',line=>{try {const e=JSON.parse(line); if(e.kind==='open_selected_chat_path'){void shell.openPath(e.data);return;} if(e.kind==='hpedia_export'){void saveHpediaExport(e.data);return;} if(e.kind==='private_pdf'){selectOriginal(e.data);return;} if(e.kind==='composer_draft'){
  const {workspace,task_id,files}=e.data;
  e.data.files=restoreChatFiles(files,JSON.stringify([workspace,task_id]));
} if(e.kind==='storage_upgrade_result'){loadAppearance();if(win)updateWindow(win);} if(e.kind==='exit_ready'){quitNow();}else if(e.kind==='activate'){win?.restore();win?.show();win?.focus();}else send(e);}catch{}}).on('close',quitNow);
function showWindow() {
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}
function optionsItems(): Electron.MenuItemConstructorOptions[] {
  return [
    {label:'模型设置',click:()=>{showWindow();send({kind:'open_settings'});}},
    {label:'导出诊断',click:()=>{showWindow();bridge.write(JSON.stringify({action:'export_diagnostics'})+'\n');}},
    {label:'退出Horizon',click:requestExit},
  ];
}
let selectedDocument:{id:string;path:string;sha256:string}|null=null;
ipcMain.on('command',async(event,value)=>{
 if(event.sender!==win.webContents||event.senderFrame!==win.webContents.mainFrame||value?.action==='source_register_file'||value?.action==='source_restore_file'||value?.action==='materials_pending_resolve'&&value?.decision==='supplement')return;
 if(value?.action==='open_devtools'){
   win.webContents.openDevTools({mode:'detach'});
   return;
 }
 if(value?.action==='choose_chat_files'){
   try{send({kind:'chat_files_selected',requestId:value.requestId,data:await chooseChatFiles(win,JSON.stringify([value.workspace,value.task_id]))});}
   catch(error){send({kind:'notice',data:String(error)});} return;
 }
 if(value?.action==='discard_chat_file'){discardChatFile(value.id);return;}
 if(value?.action==='open_draft_file'){void openDraftFile(value.id);return;}
 if(value?.action==='send'||value?.action==='save_composer_draft'){
   try{value={...value,files:chatFiles(value.attachmentIds??[],JSON.stringify([value.workspace,value.task_id]))}; delete value.attachmentIds;}
   catch(error){send({kind:'command_error',data:{operation_id:value.operation_id,message:String(error)}});return;}
 }
 if(value?.action==='appearance_get') {send({kind:'appearance',data:nativeTheme.themeSource});return;}
 if(value?.action==='appearance_set'){
   if(modes.includes(value.mode)){
     try {saveAppearance(value.mode);updateWindow(win);}
     catch {send({kind:'notice',data:'无法保存外观设置。'});}
     send({kind:'appearance',data:nativeTheme.themeSource});
   }
   return;
 }
 if(value?.action==='choose_pedia_merge'){
   try {
     const choice=await dialog.showOpenDialog(win,{properties:['openFile'],filters:[
       {name:'SQLite 知识库',extensions:['sqlite3','sqlite','db']},{name:'所有文件',extensions:['*']}]});
     if(!choice.canceled && choice.filePaths[0]){
       bridge.write(JSON.stringify({action:'pedia_merge_begin',owner:value.owner,path:choice.filePaths[0]})+'\n');
     }
   } catch {send({kind:'notice',data:'无法打开文件选择器。'});}
   return;
 }
 if(value?.action==='choose_workspace_directory'){
   try {
     const selected=await dialog.showOpenDialog(win,{properties:['openDirectory','createDirectory']});
     send({kind:'workspace_directory_result',data:{id:value.id,path:selected.filePaths[0]}});
   } catch {
     send({kind:'workspace_directory_result',data:{id:value.id,error:'无法打开目录选择器。'}});
   }
   return;
 }
 if(value?.action==='choose_storage_directory'||value?.action==='choose_workspace'){
   try {
     const selected=await dialog.showOpenDialog(win,{properties:['openDirectory','createDirectory']});
     if(!selected.canceled && value.action==='choose_workspace')send({kind:'workspace_selected',data:selected.filePaths[0]});
     else if(!selected.canceled)send({kind:'storage_directory_selected',data:{kind:value.kind,path:selected.filePaths[0]}});
   } catch {
     send({kind:'storage_location_error',data:'无法打开目录选择器。'});
   }
   return;
 }
 if(value?.action==='discard_document_selection'){
  if(selectedDocument?.id===value.selectionId)selectedDocument=null;
  return;
 }
 if(value?.action==='review_selected_document'){
  const selection=selectedDocument;
  if(!selection || selection.id!==value.selectionId){send({kind:'document_intake_error',data:'请重新选择本地原件。'});return;}
  selectedDocument=null;
  bridge.write(JSON.stringify({action:'source_register_file',operation_id:randomUUID(),
    judgment:value.judgment,path:selection.path,sha256:selection.sha256,title:value.title,summary:value.summary,source_address:value.source_address})+'\n');
  return;
 }
 if(value?.action==='choose_archive_source'||value?.action==='choose_archive_restore'){
  try{
   const selected=await dialog.showOpenDialog(win,{properties:['openFile'],filters:[{name:'源文档',extensions:Object.keys(documentTypes)}]});
   if(selected.canceled)return;
   const filePath=selected.filePaths[0];
   const mediaType=documentTypes[extname(filePath).slice(1).toLowerCase()];
   if(!mediaType)throw Error('Unsupported source file');
   const source=await open(filePath,'r');
   try{
    const status=await source.stat();
    if(!status.isFile()||status.size===0||status.size>10*1024*1024)throw Error('Invalid source file');
    const data=Buffer.alloc(status.size);
    let read=0;
    while(read<data.length){
     const {bytesRead}=await source.read(data,read,data.length-read,read);
     if(!bytesRead)throw Error('Source file changed');
     read+=bytesRead;
    }
    if((await source.stat()).size!==status.size)throw Error('Source file changed');
    if(value.action==='choose_archive_restore'){
     bridge.write(JSON.stringify({action:'source_restore_file',source_id:value.source_id,
       expected_version:value.expected_version,operation_id:randomUUID(),media_type:mediaType,
       local_path:filePath,original_base64:data.toString('base64')})+'\n');
    }else{
     selectedDocument={id:randomUUID(),path:filePath,sha256:createHash('sha256').update(data).digest('hex')};
     send({kind:'document_selected',data:{selectionId:selectedDocument.id,fileName:basename(filePath),filePath}});
    }
   }finally{await source.close();}
  }catch{send({kind:value.action==='choose_archive_source'?'document_intake_error':'notice',data:'请选择可读取且不超过 10 MiB 的源文档。'});}
  return;
 }
 if(value?.action==='choose_source_address'||value?.action==='open_source_address'){
  const {address,field}=value;
  if(typeof address!=='string'||typeof field!=='string')return;
  try{
   if(value.action==='choose_source_address'){
    const choice=await dialog.showOpenDialog(win,{properties:['openFile']});
    if(!choice.canceled)send({kind:'source_address_selected',data:{address,field,path:choice.filePaths[0]}});
   }else{
    const target=address.trim();
    if(/^https?:\/\//i.test(target)){
     const url=new URL(target);
     if(url.username||url.password)throw Error('Invalid address');
     await shell.openExternal(url.href);
    }else{
     if(!isAbsolute(target))throw Error('Invalid file path');
     const info=await stat(target);
     if(!info.isFile())throw Error('Expected a file');
     if(await shell.openPath(target))throw Error('Open failed');
    }
   }
  }catch(error){
   if((error as NodeJS.ErrnoException).code==='ENOENT')send({kind:'source_address_missing',data:{address,field}});
   else send({kind:'notice',data:'无法打开来源网页或文件。'});
  }
  return;
 }
 if(value?.action==='open_source_url'){
  try{
   const url=new URL(value.url);
   if((url.protocol==='https:'||url.protocol==='http:')&&!url.username&&!url.password)
    await shell.openExternal(url.href);
  }catch{send({kind:'notice',data:'无法打开原始来源链接。'});}
  return;
 }
 if(value?.action==='choose_pending_pdf'){
  const choice=await dialog.showOpenDialog(win,{properties:['openFile'],filters:[{name:'PDF',extensions:['pdf']}]});
  if(choice.canceled)return;
  try {
   const file=await open(choice.filePaths[0],'r');
   try {
    const stat=await file.stat();
    if(!stat.isFile()||stat.size>10*1024*1024)throw Error();
    const data=Buffer.alloc(stat.size);
    let read=0;
    while(read<data.length){const result=await file.read(data,read,data.length-read,read);if(!result.bytesRead)throw Error();read+=result.bytesRead;}
    const title=basename(choice.filePaths[0]);
    if (typeof value.pickerId === 'string') {
      send({kind:'desktop_pdf_selected',data:{pickerId:value.pickerId,fileName:title}});
    }
    value={action:'materials_pending_resolve',decision:'supplement',operation_id:randomUUID(),schema_version:1,
      material_id:value.material_id,expected_version:value.expected_version,pdf_base64:data.toString('base64')};
   }finally{await file.close();}
  }catch{send({kind:'notice',data:'请选择可读取且不超过 10 MiB 的 PDF 文件。'});return;}
 }
 bridge.write(JSON.stringify(value)+'\n');});
app.whenReady().then(()=>{loadAppearance();const colors=windowColors();serveReader();
const iconPath=join(__dirname,'assets','horizon.ico');
if(process.platform==='win32') app.setAppUserModelId('Horizon.Desktop');
win=new BrowserWindow({icon:iconPath,
  ...(process.platform === 'win32' ? {
    titleBarStyle: 'hidden' as const,
    titleBarOverlay: {color: colors.caption, symbolColor: colors.symbol, height: 44},
  } : {}),
  width:1440,height:940,minWidth:900,minHeight:620,backgroundColor:colors.backgroundColor,title:'Horizon',autoHideMenuBar:true,webPreferences:{preload:join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
const refreshWindowColors=()=>updateWindow(win);
nativeTheme.on('updated',refreshWindowColors);
win.once('closed',()=>nativeTheme.off('updated',refreshWindowColors));
if(process.platform==='win32') win.setAppDetails({appId:'Horizon.Desktop',appIconPath:iconPath,appIconIndex:0});
tray=new Tray(nativeImage.createFromPath(join(__dirname,'assets','tray.png')));tray.setToolTip('Horizon');tray.setContextMenu(Menu.buildFromTemplate([{label:'打开 Horizon',click:showWindow},{type:'separator'},...optionsItems()]));tray.on('double-click',()=>{win.show();win.focus();});
win.on('close',e=>{if(!quitting){e.preventDefault();win.hide();}});
win.webContents.setWindowOpenHandler(()=>({action:'deny'}));win.webContents.on('will-navigate',e=>e.preventDefault());
win.webContents.once('did-finish-load',()=>{ready=true;pending.splice(0).forEach(send);});
win.loadURL(appOrigin+'/index.html');});
app.on('before-quit',e=>{if(!quitting){e.preventDefault();requestExit();}});
app.on('window-all-closed',()=>{if(quitting)app.quit();});
