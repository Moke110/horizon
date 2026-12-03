exports.verifyTurnActivity = async function (win, base) {
  const send = (kind, data) => win.webContents.send('event', {kind, data});
  const read = () => win.webContents.executeJavaScript("Array.from(document.querySelectorAll('.assistant .turn-activity'), row => row.innerText)");
  const expect = async wanted => {
    for (let i = 0; i < 50; i++) {
      if (JSON.stringify(await read()) === JSON.stringify(wanted)) return;
      await new Promise(resolve => setTimeout(resolve, 20));
    }
    throw Error('Expected turn activity ' + JSON.stringify(wanted) + ' got ' + JSON.stringify(await read()));
  };
  const ids = ['one','two','three'];
  const state = statuses => send('state', {...base, busy:statuses.includes('running'), current:0,
    turns:statuses.map((status,i)=>({turn_id:ids[i],text:ids[i],status})),
    chats:[{...base.chats[0],messages:statuses.flatMap((status,i)=>[
      {role:'You',text:ids[i],turn_id:ids[i]}, ...(status==='completed'?[{role:'Horizon',text:'answer',turn_id:ids[i]}]:[])
    ])}]});
  for(let i=0;i<100;i++){if(await win.webContents.executeJavaScript("document.querySelector('main h1,main h2')?.textContent.includes('Smoke') || !!document.querySelector('.welcome')")) break; await new Promise(resolve=>setTimeout(resolve,30));}
  await new Promise(resolve=>setTimeout(resolve,150));
  state(['running']);
  const event = (type, id) => send('agent', {type,turn_id:'one',toolCallId:id,name:id});
  for (const id of ['a','b','c','d']) event('tool_call',id);
  await expect(['调用 · b','调用 · c','调用 · d']);
  event('tool_result','c');
  await expect(['调用 · b','完成 · c','调用 · d']);
  send('agent',{type:'text',turn_id:'one',text:'answer'});
  await expect(['已完成']);
  state(['completed','cancelled','recovery_required']);
  await expect(['已完成','已停止','运行失败']);
  for(const id of ids){
    await win.webContents.executeJavaScript("document.querySelector('.turn-activity[data-turn-id="+id+"]').click()");
    if(!await win.webContents.executeJavaScript("document.activeElement.closest('.trajectory section')?.dataset.turnId==='"+id+"'"))
      throw Error('Chat status did not open trajectory for '+id);
    await win.webContents.executeJavaScript("document.querySelector('.tabs button').click()");
  }
  send('state',{...base, busy:false,turns:[{turn_id:'restored',status:'running',text:'old prompt'}],
    trace:['a','b','c','d'].map((name,i)=>({sequence:i+1,at:i,turn_id:'restored',type:'tool_call',name,toolCallId:name})),
    chats:[{...base.chats[0],messages:[{role:'You',turn_id:'restored',text:'old prompt'}]}]});
  await expect(['调用 · b','调用 · c','调用 · d']);
  state(['paused']);
  await expect(['已停止']);
  send('state',base);
};
