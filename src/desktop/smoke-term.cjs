async function verifyTermEditor(contents) {
  await contents.executeJavaScript('('+exerciseTermEditor.toString()+')()');
}

async function exerciseTermEditor() {
  const wait = async find => {
    for (let attempt=0;attempt<80;attempt++) {
      const result=find();
      if(result)return result;
      await new Promise(resolve=>setTimeout(resolve,20));
    }
    throw Error('Missing term editor UI: '+find);
  };
  const dialog = title => document.querySelector('dialog[aria-label="'+title+'"][open]');
  const setField = (element,value) => {
    const prototype=Object.getPrototypeOf(element);
    Object.getOwnPropertyDescriptor(prototype,'value').set.call(element,value);
    element.dispatchEvent(new Event(element instanceof HTMLSelectElement?'change':'input',{bubbles:true}));
  };
  const aliasInput=()=>dialog('编辑别名')?.querySelector('input[aria-label="编辑别名"]');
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
  if(editor.textContent.includes('First Pedia')||editor.textContent.includes('Retired source fixture')||optionButton(editor,'编辑来源'))
    throw Error('Term editor exposed its collection or a retired citation');
  if(!editor.querySelector('[role="radiogroup"][aria-label="确定性"] input:checked')||!editor.querySelector('input[role="switch"]'))
    throw Error('Term editor did not expose certainty and tracking controls');
  optionButton(editor,'编辑别名').click();
  let alias=await wait(aliasInput);
  const original=alias.value;
  setField(alias,'discard this alias');
  optionButton(dialog('编辑别名'),'关闭').click();
  optionButton(editor,'编辑别名').click();
  alias=await wait(aliasInput);
  if(alias.value!==original)throw Error('Closing alias editor retained an unsaved draft');
  setField(alias,'saved alias');
  dialog('编辑别名').querySelector('button[type="submit"]').click();
  optionButton(editor,'编辑关联术语').click();
  const relation=await wait(()=>dialog('编辑关联术语'));
  setField(relation.querySelector('select[aria-label="关联术语"]'),'another-term');
  await new Promise(resolve=>requestAnimationFrame(resolve));
  relation.querySelector('button[type="submit"]').click();
  await wait(()=>optionButton(editor,'编辑关联术语').textContent.includes('1'));
  editor.querySelector('button[type="submit"]').click();
  const confirm=await wait(()=>Array.from(document.querySelectorAll('article[aria-label="术语变更确认"] button'))
    .find(button=>button.textContent==='确认'));
  if(dialog('编辑术语'))throw Error('Term editor prevented access to the business confirmation');
  confirm.click();
  await wait(()=>!confirm.isConnected);
  editor=await edit();
  optionButton(editor,'编辑别名').click();
  if((await wait(aliasInput)).value!=='saved alias')throw Error('Confirmed alias did not persist');
  optionButton(dialog('编辑别名'),'关闭').click();
  optionButton(editor,'编辑关联术语').click();
  if((await wait(()=>dialog('编辑关联术语'))).querySelector('select[aria-label="关联术语"]').value!=='another-term')
    throw Error('Confirmed term relation did not persist');
}

module.exports = {verifyTermEditor};
