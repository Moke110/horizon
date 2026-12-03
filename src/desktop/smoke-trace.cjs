exports.verifyTrace = async function(win, base) {
  const turns = ['older','newer'].map(id=>({turn_id:id,status:'completed',text:id}));
  const messages = turns.flatMap(({turn_id,text},i)=>[
    {role:'You',text,...(i?{turn_id}:{})},
    {role:'Horizon',text:'answer '+text,...(i?{turn_id}:{})}
  ]);
  const trace = turns.flatMap(({turn_id},i)=>Array.from({length:15},(_,n)=>({
    turn_id,sequence:i*15+n,type:'tool_result',at:n,name:turn_id,output:'record '+n
  })));
  win.webContents.send('event',{kind:'state',data:{...base,turns,trace,chats:[{...base.chats[0],messages}]}});
  await win.webContents.executeJavaScript(`(async()=>{
    const wait=async f=>{for(let i=0;i<100;i++){if(f())return;await new Promise(r=>setTimeout(r,20));}throw Error('Inline trace assertion failed: '+f)};
    document.querySelector('button[aria-label="Smoke"]')?.click();
    const button=id=>document.querySelector('.turn-activity[data-turn-id="'+id+'"]');
    await wait(()=>button('older'));
    button('older').click();
    await wait(()=>button('older').ariaExpanded==='true');
    const region=button('older').nextElementSibling;
    if(region.children.length!==15 || region.innerText.includes('newer') || region.scrollHeight<=region.clientHeight)
      throw Error('Missing historic trace rows or scroll area');
    region.scrollTop=region.scrollHeight;
    if(region.scrollTop<=0 || !region.lastElementChild.innerText.includes('record 14'))throw Error('Final trace row unreachable');
    button('newer').click();
    await wait(()=>button('newer').ariaExpanded==='true' && button('older').ariaExpanded==='true');
    button('older').click();
    await wait(()=>button('newer').ariaExpanded==='true' && button('older').ariaExpanded==='false');
    if([...document.querySelectorAll('.tabs button')].some(b=>b.textContent==='轨迹'))throw Error('Separate trace tab still visible');
  })()`);
  win.webContents.send('event',{kind:'state',data:base});
};
