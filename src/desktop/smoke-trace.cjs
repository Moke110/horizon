exports.verifyTrace = async function(win, base) {
  const task = base.chats[0].task_id;
  const turns = Array.from({length:20}, (_,i)=>({turn_id:'turn'+i,started_at:100+i*100,status:i===19?'running':'completed',text:'prompt '+i,result:i===19?'':'answer '+i}));
  const trace = [
    {type:'tool_call',toolCallId:'parent',name:'delegate',input:'assignment',at:2101},
    {type:'tool_call',toolCallId:'child',parent:'parent',name:'search',input:'quartz',at:2105},
    {type:'tool_result',toolCallId:'child',parent:'parent',name:'search',output:'found',at:2120},
    {type:'tool_result',toolCallId:'parent',name:'delegate',output:'done',at:2123}
    ,{type:'tool_call',toolCallId:'ongoing',name:'ongoing',at:2025}
  ].map((row,i)=>({...row,sequence:i+1,turn_id:'turn19'}));
  win.webContents.send('event',{kind:'state',data:{...base,turns,trace}});
  await win.webContents.executeJavaScript(`(async()=>{
    const wait=async f=>{for(let i=0;i<80;i++){const r=f();if(r)return r;await new Promise(resolve=>setTimeout(resolve,20));}throw Error('Trace assertion timed out: '+f)};
    document.querySelector('button[aria-label="Smoke"]')?.click();
    (await wait(()=>[...document.querySelectorAll('.tabs button')].find(b=>b.textContent==='轨迹'))).click();
    const list=await wait(()=>document.querySelector('.trace-list'));
    await wait(()=>list.scrollTop>0 && list.scrollHeight-list.clientHeight-list.scrollTop<4);
    if(document.querySelectorAll('.trace-lane').length!==3)throw Error('Expected three time lanes');
    document.querySelector('button[aria-label="折叠或展开 delegate"]').click();
    await wait(()=>!document.querySelector('[data-step="2"]'));
    const input=document.querySelector('[aria-label="搜索轨迹"]');
    const setInput=value=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,value);input.dispatchEvent(new Event('input',{bubbles:true}));};
    setInput('quartz');
    (await wait(()=>document.querySelector('[data-step="2"] .trace-preview'))).click();
    await wait(()=>document.querySelector('.trace-inspector')?.innerText.includes('15 ms'));
    if(!document.querySelector('.trace-inspector').innerText.includes('found'))throw Error('Missing child result');
    setInput('');document.querySelector('.trace-inspector button').click();

    return true;
  })()`);
  const box=await win.webContents.executeJavaScript("(()=>{const b=document.querySelector('.trace-track').getBoundingClientRect();return {x:Math.round(b.x),y:Math.round(b.y+b.height/2),w:Math.round(b.width)}})()");
  for(const [type,part] of [['mouseDown',.12],['mouseMove',.33],['mouseUp',.33]])
    win.webContents.sendInputEvent({type,button:'left',x:box.x+Math.round(part*box.w),y:box.y,clickCount:1});
  await new Promise(r=>setTimeout(r,150));
  const filtered=await win.webContents.executeJavaScript("document.querySelectorAll('.trace-list [data-turn-id]').length");
  if(filtered<1||filtered>=20)throw Error('Time selection did not narrow the event list: '+filtered);
  await win.webContents.executeJavaScript("[...document.querySelectorAll('.trajectory button')].find(b=>b.textContent==='清除时间范围').click()");
  // This range starts after the running call and intersects its still-active interval.
  for(const [type,part] of [['mouseDown',.96],['mouseMove',.99],['mouseUp',.99]])
    win.webContents.sendInputEvent({type,button:'left',x:box.x+Math.round(part*box.w),y:box.y,clickCount:1});
  await new Promise(r=>setTimeout(r,100));
  if(!await win.webContents.executeJavaScript("!!document.querySelector('[data-step=\"5\"]') && document.querySelectorAll('.trace-list [data-turn-id]').length<20"))throw Error('Running activity excluded from selected interval');
  await win.webContents.executeJavaScript("[...document.querySelectorAll('.trajectory button')].find(b=>b.textContent==='清除时间范围').click()");
  await win.webContents.executeJavaScript("document.querySelector('.trace-list').scrollTo(0,0)");
  await new Promise(r=>setTimeout(r,100));
  win.webContents.send('event',{kind:'trace',data:{task_id:task,turn_id:'turn19',sequence:6,type:'tool_call',name:'live',toolCallId:'live',at:2400}});
  await new Promise(r=>setTimeout(r,100));
  if(!await win.webContents.executeJavaScript("document.querySelector('.trace-list').scrollTop===0 && !!document.querySelector('[data-step=\"6\"]')"))throw Error('Live update moved reading position or lost record');
  await win.webContents.executeJavaScript("[...document.querySelectorAll('.tabs button')].find(b=>b.textContent==='对话').click()");
  win.webContents.send('event',{kind:'state',data:base});
};
