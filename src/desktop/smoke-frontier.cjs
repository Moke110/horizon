const {runScenario} = require('./smoke-dom.cjs');

const verifyFrontier = (contents) => runScenario(contents, exerciseFrontier);

async function exerciseFrontier(wait) {
  const named = (root, text) => [...root.querySelectorAll('button')].find(button => button.textContent.trim() === text);
  const modal = label => document.querySelector('dialog[open][aria-label="' + label + '"]');
  (await wait(() => document.querySelector('button:is([aria-label="知识库"],[aria-label="Knowledge"])'))).click();
  (await wait(() => document.querySelector('.hpedia-panel input[value=frontier]'))).click();
  (await wait(() => document.querySelector('.frontier-tracking button[data-result]'))).click();
  const details = await wait(() => modal('前沿详情'));
  await wait(() => details.textContent.includes('Board notes') && details.textContent.includes('版本 1') &&
    details.textContent.includes('Saved progress') && details.textContent.includes('Shared title'));
  named(details,'编辑前沿').click();
  const editor = await wait(() => modal('编辑前沿'));
  if (!editor.querySelector('[role="radiogroup"]') || !editor.querySelector('[role="switch"]'))
    throw Error('Missing status segments or tracking toggle');
  editor.querySelector('[aria-label="关闭"]').click();
  named(await wait(()=>modal('前沿详情')), '新增进展').click();
  const add = await wait(()=>modal('新增进展'));
  add.querySelector('textarea').value = 'Discarded progress';
  add.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
  named(await wait(()=>modal('前沿详情')), '新增进展').click();
  const retry = await wait(()=>modal('新增进展'));
  const draft = retry.querySelector('textarea');
  if(draft.value) throw Error('Closed progress draft was restored');
  draft.value = 'Conflict draft';
  named(retry,'保存修改').click();
  await wait(() => retry.querySelector('[role="alert"]')?.textContent.includes('Progress changed'));
  if(draft.value!=='Conflict draft') throw Error('Version conflict lost progress draft');
  draft.value = 'New progress';
  retry.querySelector('input[type=checkbox][value=d-html]').click();
  named(retry,'保存修改').click();
  (await wait(() => named(retry.querySelector('[aria-label="进展变更确认"]') ?? document.createElement('div'),'确认'))).click();
  const after = await wait(() => modal('前沿详情'));
  const created = await wait(() => [...after.querySelectorAll('article')].find(row => row.textContent.includes('New progress')));
  named(created,'编辑进展').click();
  const edit = await wait(()=>modal('编辑进展'));
  if(!edit.querySelector('input[type=checkbox][value=d-html]').checked) throw Error('Progress source was not reloaded');
  edit.querySelector('textarea').value='Edited progress';
  named(edit,'保存修改').click();
  (await wait(() => named(edit.querySelector('[aria-label="进展变更确认"]') ?? document.createElement('div'),'确认'))).click();
  await wait(() => modal('前沿详情')?.textContent.includes('Edited progress'));
}

module.exports = {verifyFrontier};
