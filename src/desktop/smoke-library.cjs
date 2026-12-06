const {runScenario} = require('./smoke-dom.cjs');

const verifyLibrary = (contents) => runScenario(contents, exerciseLibrary);

async function exerciseLibrary(wait) {
  const byName = name => document.querySelector('button[aria-label="' + name + '"]');
  (await wait(() => byName('资料库'))).click();
  const card = await wait(() => [...document.querySelectorAll('[data-result]')]
    .find(row => row.textContent.includes('HTML document')));
  const heading = getComputedStyle(card.querySelector('.workbench-result-title'));
  if (heading.fontSize !== '18px' || heading.fontWeight !== '700') throw Error('Library heading typography');
  if (getComputedStyle(card.querySelector('.module-card-summary')).fontSize !== '14px') throw Error('Library summary typography');
  card.focus();

  for (const close of [
    dialog => dialog.querySelector('[aria-label="关闭"]').click(),
    dialog => dialog.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true})),
    dialog => dialog.click(),
  ]) {
    card.click();
    const viewer = await wait(() => document.querySelector('dialog[open]:has([aria-label="文档条目"])'));
    const bounds = viewer.getBoundingClientRect();
    if (Math.abs(bounds.width - Math.min(screen.width / 4, innerWidth * .6)) > 2 || Math.abs(bounds.left - (innerWidth - bounds.width) / 2) > 2 || bounds.height > innerHeight * .8)
      throw Error('Library detail is outside the allowed geometry');
    const editor = await wait(() => document.querySelector('dialog[aria-label="编辑资料"][open]'));
    const address = editor.querySelector('input[name="source_address"]');
    if (!address || address.value || ![...editor.querySelectorAll('button')].find(button=>button.textContent==='打开')?.disabled)
      throw Error('The empty source address should disable opening');
    const title = editor.querySelector('input[name="title"]');
    if (title.value !== 'Shared title') throw Error('Library editor did not reload the committed title');
    const save = editor.querySelector('button[type="submit"]');
    if (save.textContent !== '保存修改' || Math.abs(save.getBoundingClientRect().width - title.getBoundingClientRect().width) > 2)
      throw Error('Library save does not span the form');
    title.value = 'Discarded draft';
    close(editor);
    await wait(() => !editor.isConnected);
  }
  await wait(() => !document.querySelector('dialog[open]'));
  await wait(() => document.activeElement === card);
  const report = await wait(() => [...document.querySelectorAll('[data-result]')]
    .find(row => row.textContent.includes('Review')));
  report.click();
  const detail = await wait(() => document.querySelector('dialog[open]:has([aria-label="报道条目"])'));
  if (detail.querySelector('h2').textContent !== '资料详情' ||
      !detail.querySelector('h3')?.textContent.includes('Shared title') ||
      !detail.textContent.includes('Review') || !detail.textContent.includes('原文不可用'))
    throw Error('Report detail lost its title, summary or unavailable original status');
  detail.querySelector('li button').click();
  const linked = await wait(() => document.querySelector('dialog[open]:has([aria-label="文档条目"])'));
  linked.querySelector('[aria-label="关闭"]').click();
  await wait(() => !document.querySelector('dialog[open]'));
  const legacy = await wait(() => [...document.querySelectorAll('[data-result]')]
    .find(row => row.textContent.includes('Legacy archive package')));
  legacy.focus();
  legacy.click();
  const material = await wait(() => document.querySelector('dialog[open][aria-label="Legacy archive package"]'));
  if (!material.textContent.includes('Persisted package text')) throw Error('Lost material snapshot in the modal');
  material.querySelector('[aria-label="关闭详情"]').click();
  await wait(() => document.activeElement === legacy);
}

module.exports = {verifyLibrary};
