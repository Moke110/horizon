const {runScenario} = require('./smoke-dom.cjs');

const verifyPediaScopes = contents => runScenario(contents, exercisePediaScopes);

async function exercisePediaScopes(wait) {
  const locale = navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang;
  const knowledgeLabel = locale.toLowerCase().startsWith('en') ? 'Knowledge' : '知识库';
  (await wait(()=>document.querySelector('button[aria-label="' + knowledgeLabel + '"]'))).click();
  const heading=await wait(()=>document.querySelector('.hpedia-panel h1'));
  if(heading.textContent!==knowledgeLabel)throw Error('Unexpected Knowledge heading: '+heading.textContent);
  const search=await wait(()=>document.querySelector('.hpedia-panel [role=search]'));
  const scope=heading.parentElement.querySelector('.pedia-scope-trigger');
  if(!scope||!['所有知识库','All Knowledge collections'].includes(scope.textContent.trim()))
    throw Error('Missing all-collections switcher next to Knowledge heading');
  const optionsButton=heading.parentElement.querySelector('button[aria-label="知识库选项"]');
  if(!optionsButton?.querySelector('svg') || optionsButton.textContent.trim()) throw Error('Expected an icon-only Knowledge options button');
  optionsButton.click();
  const notice=await wait(()=>document.querySelector('dialog[aria-label="知识库选项"]'));
  if(!notice.textContent.includes('目前未选中知识库，请创建(选择)一个知识库')) throw Error('Missing collection selection notice');
  notice.querySelector('button[aria-label="关闭"]').click();
  const scopeStyle=getComputedStyle(scope);
  if(Math.abs(scope.getBoundingClientRect().left-heading.getBoundingClientRect().right-16)>1 ||
      parseFloat(scopeStyle.borderTopWidth)!==0 || scopeStyle.backgroundColor!=='rgba(0, 0, 0, 0)')
    throw Error('Expected a transparent, borderless switcher 16px from the heading');
  const query=search.querySelector('input[type=search]');
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(query,'Shared marker');
  query.dispatchEvent(new Event('input',{bubbles:true}));
  await new Promise(resolve=>setTimeout(resolve,0));
  search.requestSubmit();
  const cards=()=>[...document.querySelectorAll('.hpedia-panel [data-result]')].filter(card=>card.checkVisibility());
  const choose=async value=>{
    scope.click();
    const options=[...document.querySelectorAll('.pedia-scope-popup:popover-open button')];
    const target=options.find(button=>button.value===value);
    if(!target)throw Error('Missing collection selection '+value);
    target.click();
    await new Promise(resolve=>setTimeout(resolve,0));
  };
  const menu=()=>document.querySelector('button[aria-label="新建条目"]');
  const addBounds=menu().getBoundingClientRect();
  const panelBounds=menu().parentElement.getBoundingClientRect();
  if(!menu().querySelector('svg') || addBounds.width!==36 || addBounds.height!==36 || Math.abs(panelBounds.bottom-addBounds.bottom-36)>1 ||
      Math.abs((panelBounds.left+panelBounds.right)-(addBounds.left+addBounds.right))>2)
    throw Error('Expected a centered SVG add button 36px above the content bottom');
  menu().click();
  const addTerm=await wait(()=>document.querySelector('.pedia-create-popup:popover-open button[value=term]'));
  if(addTerm.closest('[popover]').getBoundingClientRect().bottom >= addBounds.top ||
      parseFloat(getComputedStyle(addTerm).borderTopWidth)!==0)
    throw Error('Add actions must open above the trigger with borderless items');
  addTerm.click();
  const picker=await wait(()=>document.querySelector('dialog[aria-label="选择目标知识库"],dialog[aria-label="Select destination Knowledge collection"]'));
  [...picker.querySelectorAll('button')].find(button=>button.textContent==='取消').click();
  await wait(()=>!picker.isConnected);
  if(document.querySelector('dialog[open]'))throw Error('Canceled Pedia selection opened a draft');
  await choose('other');
  if(!menu())throw Error('Selected second Pedia removed the Add entry menu');
  const reopenLocalTerm = async () => {
    search.querySelector('[aria-label="类型"] input[value=term]').click();
    await choose('local');
    cards()[0].click();
    const editor=await wait(()=>document.querySelector('dialog[aria-label="编辑术语"][open]'));
    editor.querySelector('button[aria-label="关闭"]').click();
    await wait(()=>!editor.isConnected);
  };
  for(const [kind,detail] of [['term','Second term detail'],['question','Second question detail'],['frontier','Second frontier detail']]){
    search.querySelector('[aria-label="类型"] input[value='+kind+']').click();
    await choose('');
    if(cards().length!==2||!cards().some(card=>card.textContent.includes('First Pedia'))||
        !cards().some(card=>card.textContent.includes('Second Pedia')))throw Error('Wrong all-scope results for '+kind);
    await choose('other');
    if(cards().length!==1||cards()[0].textContent.includes('local'))throw Error('Wrong single-Pedia results for '+kind);
    if(kind==='frontier'&&(!cards()[0].textContent.includes('关注中')||!cards()[0].querySelector('.library-test-tag')))
      throw Error('Foreign frontier lost its status or test tag');
    const ownerCard=cards()[0];
    ownerCard.focus();
    ownerCard.click();
    const titles={frontier:'前沿详情',term:'编辑术语',question:'编辑问答'};
    const host='dialog[aria-label="'+titles[kind]+'"][open]';
    const owned=await wait(()=>{
      const dialog=document.querySelector(host);
      return dialog&&(dialog.textContent.includes(detail)||
        [...dialog.querySelectorAll('textarea')].some(field=>field.value===detail))&&dialog;
    });
    if(kind==='frontier'&&!owned.textContent.includes('Second Pedia'))throw Error('Detail lost Pedia ownership');
    owned.querySelector('button[aria-label="'+(kind==='frontier'?'关闭详情':'关闭')+'"]').click();
    await wait(()=>!document.querySelector('dialog[open]'));
    if(kind==='frontier')await wait(()=>document.activeElement===ownerCard);
    else await reopenLocalTerm();
  }
  await choose('local');
  for(const [kind,field] of [['term','释义'],['question','题干'],['frontier','前沿题目']]){
    menu().click();
    (await wait(()=>document.querySelector('.pedia-create-popup:popover-open button[value='+kind+']'))).click();
    const editor=await wait(()=>{
      const host=kind==='term'?document.querySelector('dialog[aria-label="新建术语"][open]'):
        kind==='frontier'?document.querySelector('dialog[aria-label="新建前沿"][open]'):
        document.querySelector('dialog[aria-label="新建问答"][open]');
      return host&&[...host.querySelectorAll('form label')].some(label=>label.textContent===field)&&host;
    });
    if(document.querySelector('dialog[aria-label="选择目标知识库"][open],dialog[aria-label="Select destination Knowledge collection"][open]'))
      throw Error('Single collection prompted for a destination');
    editor.querySelector('button[aria-label="关闭"]').click();
    await wait(()=>!editor.isConnected);
    if(scope.textContent.trim()!=='First Pedia'||query.value!=='Shared marker')
      throw Error('Closing '+kind+' creation lost its search scope');
  }
  await choose('other');
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(query,'12345678-1234-4234-8234-123456789abc');
  query.dispatchEvent(new Event('input',{bubbles:true}));
  await new Promise(resolve=>setTimeout(resolve,0));
  search.requestSubmit();
  const found=await wait(()=>document.querySelector('dialog[aria-label="编辑术语"][open]')?.textContent.includes('Second term detail')&&
    document.querySelector('dialog[aria-label="编辑术语"][open]'));
  found.querySelector('button[aria-label="关闭"]').click();
  await wait(()=>!found.isConnected);
  await reopenLocalTerm();
  await choose('');
  menu().click();
  (await wait(()=>document.querySelector('.pedia-create-popup:popover-open button[value=question]'))).click();
  const destination=await wait(()=>document.querySelector('dialog[open]'));
  const destinationSelect=destination.querySelector('select');
  destinationSelect.value='other';
  destinationSelect.dispatchEvent(new Event('change',{bubbles:true}));
  await new Promise(resolve=>setTimeout(resolve,0));
  destination.querySelector('button[type=submit]').click();
  const editor=await wait(()=>document.querySelector('dialog[aria-label="新建问答"][open]'));
  editor.querySelector('button[aria-label="关闭"]').click();
  if(query.value!=='12345678-1234-4234-8234-123456789abc' ||
      !['所有知识库','All Knowledge collections'].includes(scope.textContent.trim()) ||
      search.querySelector('[aria-label="类型"] input:checked')?.value!=='term')
    throw Error('Returning from another collection lost the all-collections search');
}

const verifyEmptyPedia = contents => runScenario(contents, exerciseEmptyPedia);

async function exerciseEmptyPedia() {
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  const create=document.querySelector('.pedia-scope-trigger');
  if(!create||create.hasAttribute('popovertarget')||document.querySelector('.pedia-create-trigger,.hpedia-panel [data-result]'))
    throw Error('Empty catalog must expose collection creation only');
  create.click();
  await new Promise(resolve=>requestAnimationFrame(resolve));
  if(!document.querySelector('dialog[open] form input[required]'))throw Error('Missing new collection form');
}

module.exports = {verifyPediaScopes, verifyEmptyPedia};
