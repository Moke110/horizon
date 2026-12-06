const {runScenario} = require('./smoke-dom.cjs');

const verifySchedules = (contents) => runScenario(contents, exerciseSchedules);

async function exerciseSchedules(wait) {
  const go = async label => (await wait(() => document.querySelector('button[aria-label="' + label + '"]'))).click();
  const exact = (root, caption) => [...root.querySelectorAll('button')].find(button => button.textContent.trim() === caption);
  await go('信息源');
  const source = await wait(() => [...document.querySelectorAll('main article')].find(card => card.textContent.includes('Public source')));
  const snapshot = card => {
    const heading = getComputedStyle(card.querySelector('h3'));
    if (heading.fontSize !== '18px' || heading.fontWeight !== '700') throw Error('Configuration heading typography');
    const style = getComputedStyle(card);
    const control = card.querySelector('[role="switch"]').parentElement;
    return [card.getBoundingClientRect().width, style.paddingInlineStart, style.fontSize, style.backgroundColor,
      control.getBoundingClientRect().left, getComputedStyle(control).borderInlineStartWidth].join('/');
  };
  const sourceGeometry = snapshot(source);
  if (!source.textContent.includes('连接成功') || !document.querySelector('main').textContent.includes('尚未配置 API Key'))
    throw Error('Expected connected and missing-configuration source states');
  await go('自动任务');
  const card = title => [...document.querySelectorAll('main article')].find(row => row.querySelector('h3')?.textContent === title);
  const legacy = await wait(() => card('Legacy held'));
  if (snapshot(legacy) !== sourceGeometry) throw Error('Source and timer card geometry differs');
  if (['下次执行','上次触发','已覆盖至','放弃待复核执行'].some(label => legacy.textContent.includes(label)))
    throw Error('Removed actions and timestamps are still present');
  const toggle = title => card(title).querySelector('[role="switch"]');
  if (toggle('Legacy held').getAttribute('aria-checked') !== 'true' || toggle('Paused timer').getAttribute('aria-checked') !== 'false')
    throw Error('Expected enabled and paused timer states');
  toggle('Paused timer').click();
  await wait(() => toggle('Paused timer').getAttribute('aria-checked') === 'true');
  toggle('Paused timer').click();
  await wait(() => toggle('Paused timer').getAttribute('aria-checked') === 'false');
  exact(card('Paused timer'), '修改').click();
  const existing = await wait(() => document.querySelector('dialog[aria-label="编辑自动任务"][open]'));
  if(existing.querySelector('select').value!=='Saved workspace outside registry' || !existing.querySelector('form').checkValidity())
    throw Error('A saved workspace outside the registry prevented editing');
  existing.querySelector('[aria-label="关闭"]').click();
  await wait(() => !existing.isConnected);
  const set = (input, value) => {
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), 'value').set.call(input,value);
    input.dispatchEvent(new Event('input',{bubbles:true}));
  };
  exact(document, '新建自动任务').click();
  const create = await wait(() => document.querySelector('dialog[aria-label="新建自动任务"][open]'));
  const [name, scope, next, interval] = create.querySelectorAll('input, textarea');
  const selectedWorkspace = create.querySelector('select').value;
  const nextValue = next.value;
  if (!selectedWorkspace || !nextValue || create.querySelector('form').checkValidity()) throw Error('Unexpected initial fields or validation');
  set(name, 'New timer');
  set(scope, 'New prompt');
  set(interval, '15');
  exact(create,'保存修改').click();
  await wait(() => !create.isConnected && card('New timer'));
  exact(card('New timer'), '修改').click();
  const edit = await wait(() => document.querySelector('dialog[aria-label="编辑自动任务"][open]'));
  const values = [...edit.querySelectorAll('input, textarea')].map(input => input.value);
  if (values.join('/') !== ['New timer','New prompt',nextValue,'15'].join('/') || edit.querySelector('select').value !== selectedWorkspace)
    throw Error('Saved timer fields did not reload');
  const editName = edit.querySelector('input');
  set(editName, 'Rejected timer');
  exact(edit,'保存修改').click();
  await wait(() => edit.querySelector('[role="alert"]')?.textContent === 'Schedule changed');
  if (editName.disabled || editName.value !== 'Rejected timer') throw Error('Save failure lost or locked the timer draft');
  set(editName, 'Edited timer');
  exact(edit,'保存修改').click();
  await wait(() => !edit.isConnected && card('Edited timer'));
}

module.exports = {verifySchedules};
