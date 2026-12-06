const {runScenario} = require('./smoke-dom.cjs');

const verifyQuestionEditor = contents => runScenario(contents, exerciseQuestionEditor);

async function exerciseQuestionEditor(wait) {
  const setInput=(element,value)=>{
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(element),'value').set.call(element,value);
    element.dispatchEvent(new Event('input',{bubbles:true}));
  };
  const locale=navigator.languages.find(language=>/^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang;
  const knowledge=locale.toLowerCase().startsWith('en')?'Knowledge':'知识库';
  (await wait(()=>document.querySelector('#workspace-navigation button[aria-label="'+knowledge+'"]'))).click();
  const edit=async()=>{
    (await wait(()=>[...document.querySelectorAll('.hpedia-panel [data-result]')]
      .find(card=>card.textContent.includes('Prompt Related term')))).click();
    return await wait(()=>document.querySelector('dialog[aria-label="编辑问答"][open]'));
  };
  let editor=await edit();
  const saveButton = editor.querySelector('button[type="submit"]');
  const remove = saveButton?.previousElementSibling;
  if (remove?.textContent !== '删除问答' || saveButton.textContent !== '保存修改' ||
      remove.getBoundingClientRect().width !== saveButton.getBoundingClientRect().width ||
      remove.getBoundingClientRect().bottom > saveButton.getBoundingClientRect().top)
    throw Error('问答 delete and save actions must stack at equal width');
  const chips=()=>[...editor.querySelectorAll('.term-chip.chosen')].map(chip=>chip.textContent.trim());
  const texts=()=>[...editor.querySelectorAll('textarea')].map(field=>field.value);
  if(chips().join()!=='Related term×,Legacy term×'||texts().join()!=='Prompt Related term,Explains Legacy term and Related term.')
    throw Error('Legacy question references were not merged as a whole-entry set');
  if(editor.textContent.includes('First Pedia')||editor.textContent.includes('返回详情')||
      !editor.querySelector('[role="radiogroup"][aria-label="确定性"]')||
      !editor.querySelector('button[role="switch"]'))
    throw Error('Unexpected question editor controls');
  editor.querySelector('[aria-label="关闭"]').click();
  await wait(()=>!editor.isConnected);
  editor=await edit();
  editor.querySelector('[aria-label="移除Legacy term"]').click();
  const termSearch=editor.querySelector('[role="combobox"]');
  termSearch.focus();
  setInput(termSearch,'different-word');
  (await wait(()=>{
    const options=[...editor.querySelectorAll('[role="option"]')];
    return options.length===1&&options[0].textContent==='Replacement term'&&options[0];
  })).click();
  await wait(()=>chips().join()==='Related term×,Replacement term×');
  editor.querySelector('button[role="switch"]').click();
  const save=editor.querySelector('button[type="submit"]');
  if(save.textContent!=='保存修改')throw Error('Question did not use the common save footer');
  save.click();
  const confirm=await wait(()=>[...document.querySelectorAll('article[aria-label*="确认"],article[aria-label*="confirmation"]')]
    .flatMap(card=>[...card.querySelectorAll('button')]).find(button=>button.textContent==='确认'));
  if(editor.isConnected)throw Error('The editor blocked access to business confirmation');
  confirm.click();
  await wait(()=>!confirm.isConnected);
  editor=await edit();
  if(chips().join()!=='Related term×,Replacement term×'||texts()[1]!=='Explains Legacy term and Related term.')
    throw Error('The saved question lost its text or references');
}

module.exports = {verifyQuestionEditor};
