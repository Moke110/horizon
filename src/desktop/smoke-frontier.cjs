const {runScenario} = require('./smoke-dom.cjs');

const verifyFrontier = (contents) => runScenario(contents, exerciseFrontier);

async function exerciseFrontier(wait) {
  const named = (root, text) => [...root.querySelectorAll('button')].find(button => button.textContent.trim() === text);
  const modal = label => document.querySelector('dialog[open][aria-label="' + label + '"]');
  (await wait(() => document.querySelector('button:is([aria-label="知识库"],[aria-label="Knowledge"])'))).click();
  (await wait(() => document.querySelector('.hpedia-panel input[value=frontier]'))).click();
  (await wait(() => document.querySelector('.frontier-tracking button[data-result]'))).click();
  const details = await wait(() => modal('前沿详情'));
  await wait(() => details.querySelector('textarea')?.value==='Board notes' &&
    details.textContent.includes('Saved progress') && details.textContent.includes('Shared title'));
  const save = details.querySelector('button[type="submit"]');
  const remove = save?.previousElementSibling;
  if (remove?.textContent !== '删除前沿' || save.textContent !== '保存修改' ||
      remove.getBoundingClientRect().width !== save.getBoundingClientRect().width ||
      remove.getBoundingClientRect().bottom > save.getBoundingClientRect().top)
    throw Error('前沿 delete and save actions must stack at equal width');
  named(details,'由Horizon添加进展').click();
  await wait(() => details.querySelector('[role="alert"]') || details.textContent.includes('工作区 - '));
  if(named(details,'新增进展') || named(details,'编辑前沿'))throw Error('Manual frontier actions remain');
}

module.exports = {verifyFrontier};
