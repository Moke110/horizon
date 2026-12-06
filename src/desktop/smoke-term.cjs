const {runScenario} = require('./smoke-dom.cjs');

const verifyTermEditor = contents => runScenario(contents, exerciseTermEditor);

async function exerciseTermEditor(wait) {
  const dialog = title => document.querySelector('dialog[aria-label="'+title+'"][open]');
  const setField = (element,value) => {
    const prototype=Object.getPrototypeOf(element);
    Object.getOwnPropertyDescriptor(prototype,'value').set.call(element,value);
    element.dispatchEvent(new Event(element instanceof HTMLSelectElement?'change':'input',{bubbles:true}));
  };
  const aliasInput=()=>dialog('编辑术语')?.querySelector('input[aria-label="编辑别名"]');
  const optionButton=(root,name)=>root.querySelector('button[aria-label="'+name+'"]');
  const locale=navigator.languages.find(language=>/^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang;
  const name=locale.toLowerCase().startsWith('en')?'Knowledge':'知识库';
  (await wait(()=>document.querySelector('#workspace-navigation button[aria-label="'+name+'"]'))).click();
  (await wait(()=>document.querySelector('[aria-label="类型"] input[value="term"]'))).click();
  const edit=async()=>{
    (await wait(()=>[...document.querySelectorAll('.hpedia-panel [data-result]')]
      .find(button=>button.textContent.includes('Related term')))).click();
    return await wait(()=>dialog('编辑术语')?.querySelector('form') && dialog('编辑术语'));
  };
  let editor=await edit();
  const save = editor.querySelector('button[type="submit"]');
  const remove = save?.previousElementSibling;
  if (remove?.textContent !== '删除术语' || save.textContent !== '保存修改' ||
      remove.getBoundingClientRect().width !== save.getBoundingClientRect().width ||
      remove.getBoundingClientRect().bottom > save.getBoundingClientRect().top)
    throw Error('术语 delete and save actions must stack at equal width');
  if(editor.textContent.includes('First Pedia')||editor.textContent.includes('Retired source fixture')||optionButton(editor,'编辑来源'))
    throw Error('Term editor exposed its collection or a retired citation');
  if(!editor.querySelector('[role="radiogroup"][aria-label="确定性"] input:checked')||!editor.querySelector('button[role="switch"]'))
    throw Error('Term editor did not expose certainty and tracking controls');
  const addAlias=async value=>{
    optionButton(editor,'新增别名').click();
    const alias=await wait(aliasInput);
    setField(alias,value);
    return alias;
  };
  let alias=await addAlias('discard this alias');
  alias.blur();
  optionButton(editor,'关闭').click();
  editor=await edit();
  if(editor.textContent.includes('discard this alias'))throw Error('Closing the parent retained a draft alias');
  alias=await addAlias('saved alias');
  alias.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,key:'Enter'}));
  const saved=await wait(()=>[...editor.querySelectorAll('.term-alias-row button')].find(button=>button.textContent==='saved alias'));
  saved.click();
  alias=await wait(aliasInput);
  setField(alias,'saved alias edited');
  alias.blur();
  const relation=editor.querySelector('[role="combobox"]');
  relation.focus();
  setField(relation,'other nickname');
  (await wait(()=>[...editor.querySelectorAll('[role="option"]')].find(option=>option.textContent==='Another term'))).click();
  await wait(()=>optionButton(editor,'移除Another term'));
  editor.querySelector('button[type="submit"]').click();
  const confirm=await wait(()=>Array.from(document.querySelectorAll('article[aria-label="术语变更确认"] button'))
    .find(button=>button.textContent==='确认'));
  if(dialog('编辑术语'))throw Error('Term editor prevented access to the business confirmation');
  confirm.click();
  await wait(()=>!confirm.isConnected);
  editor=await edit();
  if(!editor.textContent.includes('saved alias edited'))throw Error('Confirmed alias did not persist');
  if(!optionButton(editor,'移除Another term'))throw Error('Confirmed relation did not persist');
}

module.exports = {verifyTermEditor};