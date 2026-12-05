const {app} = require('electron');
const {appendFileSync, writeFileSync} = require('node:fs');
const note = event => appendFileSync(process.env.HORIZON_ACCEPTANCE_RESULT + '.log', event + '\n');
note('Electron entry');

const verify = async phase => {
  async function wait(find) {
    for (let attempt = 0; attempt < 180; attempt++) {
      const result = find();
      if (result) return result;
      await new Promise(resolve => setTimeout(resolve, 40));
    }
    throw Error('Missing expected desktop state: ' + find + '\n' + document.body.innerText.slice(0, 850));
  }
  const button = (root, caption) => [...root.querySelectorAll('button')]
    .find(el => el.textContent.trim() === caption);
  const go = async label => (await wait(() => document.querySelector('button[aria-label="' + label + '"]'))).click();
  const modal = label => document.querySelector('dialog[open][aria-label="' + label + '"]');
  const close = root => root.querySelector('[aria-label="关闭"]').click();
  const result = (caption, selector = '[data-result]') => [...document.querySelectorAll(selector)]
    .find(el => el.textContent.includes(caption));
  const input = (field, value) => {
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), 'value').set.call(field, value);
    field.dispatchEvent(new Event('input', {bubbles: true}));
  };
  const choose = async kind => (await wait(() => document.querySelector('.hpedia-panel input[value=' + kind + ']'))).click();
  const reports = [];

  await go('资料库');
  (await wait(() => result('海岬站现场札记'))).click();
  const material = await wait(() => document.querySelector('dialog[open]:has([aria-label="文档条目"])'));
  if (!material.textContent.includes('海岬站现场札记')) throw Error('Wrong persisted Library material');
  reports.push('Library persisted original opened');
  material.querySelector('[aria-label="关闭详情"]').click();
  await go('知识库');
  const scope = await wait(() => document.querySelector('.pedia-scope-trigger'));
  const openCreate = async () => {
    scope.click();
    const options = [...document.querySelectorAll('.pedia-scope-popup:popover-open button')];
    options.at(-1).click();
    return wait(() => document.querySelector('dialog[open]'));
  };
  const create = await openCreate();
  const name = create.querySelector('input[required]');
  const closeCreate = create.querySelector('.gui-dialog-heading button');
  const confirm = create.querySelector('button[type=submit]');
  if (!closeCreate || getComputedStyle(closeCreate).borderTopWidth !== '0px' ||
      !confirm || create.querySelector('.gui-dialog-actions').children.length !== 1 ||
      getComputedStyle(create, '::backdrop').backgroundColor !== 'rgba(0, 0, 0, 0)')
    throw Error('Knowledge creation must use the shared undimmed dialog with just Confirm in its footer');
  closeCreate.focus({focusVisible:true});
  if (document.activeElement !== closeCreate || getComputedStyle(closeCreate).outlineStyle === 'none')
    throw Error('Dialog close lost its keyboard focus indicator');
  if ([...create.querySelectorAll('select')].some(select =>
      getComputedStyle(select).whiteSpace !== 'nowrap' ||
      getComputedStyle(select, '::picker-icon').display === 'none'))
    throw Error('Expected single-line native selects with a disclosure indicator');
  input(name, 'Discard this draft');
  create.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  await wait(() => !create.isConnected);
  const reopened = await openCreate();
  if (reopened.querySelector('input[required]').value) throw Error('Escape retained the draft');
  reopened.click();
  await wait(() => !reopened.isConnected);
  const closedFromHeading = await openCreate();
  closedFromHeading.querySelector('.gui-dialog-heading button').click();
  await wait(() => !closedFromHeading.isConnected);
  reports.push('Knowledge creation dialog kept backdrop bright, shared native selects and discarded drafts on dismissal');
  await choose('term');
  (await wait(() => [...document.querySelectorAll('[data-result]')]
    .find(el => el.querySelector('.workbench-result-title')?.textContent.trim() === '甲湾标尺'))).click();
  await wait(() => modal('编辑术语'));
  reports.push('Term opened from persisted Pedia');
  close(modal('编辑术语'));
  await choose('question');
  (await wait(() => result('甲湾读数怎样校准'))).click();
  const question = await wait(() => modal('编辑问答'));
  if (!question.textContent.includes('甲湾标尺')) throw Error('Persisted legacy question reference missing');
  reports.push('QnA legacy reference reloaded');
  close(question);

  await go('白板');
  const boardQuestion = await wait(() => result('甲湾读数怎样校准'));
  boardQuestion.focus();
  boardQuestion.click();
  const boardViewer = await wait(() => modal('问答详情')?.querySelector('.hpedia-term-link') && modal('问答详情'));
  button(boardViewer, '甲湾标尺').click();
  const linkedTerm = await wait(() => modal('术语详情'));
  if (!linkedTerm.textContent.includes('甲湾标尺')) throw Error('Board link lost the selected term');
  button(linkedTerm, '返回问题').click();
  (await wait(() => modal('问答详情'))).querySelector('[aria-label="关闭详情"]').click();
  await wait(() => document.activeElement === boardQuestion);
  (await wait(() => [...document.querySelectorAll('[data-result]')]
    .find(el => el.querySelector('.workbench-result-title')?.textContent.trim() === '甲湾标尺'))).click();
  close(await wait(() => modal('编辑术语')));
  reports.push('Board question, linked term and direct term reopened in centered dialogs');

  await go('知识库');
  await choose('frontier');
  (await wait(() => result('静潮窗会改变甲湾读数'))).click();
  const frontier = await wait(() => modal('前沿详情')?.textContent.includes('第一组读数已整理') && modal('前沿详情'));
  const progress = '隔离验收已记录第二组观测';
  if (phase === 'write') {
    button(frontier, '新增进展').click();
    const editor = await wait(() => modal('新增进展'));
    input(editor.querySelector('textarea'), progress);
    const source = [...editor.querySelectorAll('label')].find(label => label.textContent.includes('海岬站现场札记'));
    source.querySelector('input[type="checkbox"]').click();
    button(editor, '保存修改').click();
    (await wait(() => button(editor, '确认'))).click();
  }
  await wait(() => [...(modal('前沿详情')?.querySelectorAll('article') ?? [])]
    .some(row => row.textContent.includes(progress) && row.textContent.includes('海岬站现场札记')));
  reports.push('Frontier progress and Library reference read back');
  modal('前沿详情').querySelector('[aria-label="关闭详情"]').click();

  await go('自动任务');
  await wait(() => result('复核海岬站读数', 'main article'));
  const title = '隔离验收未来任务';
  if (phase === 'write') {
    button(document, '新建自动任务').click();
    const editor = await wait(() => modal('新建自动任务'));
    input(editor.querySelector('input'), title);
    input(editor.querySelector('textarea'), '仅验证界面保存');
    input(editor.querySelector('input[type="datetime-local"]'), '2099-01-01T12:00');
    input(editor.querySelector('input[type="number"]'), '75');
    button(editor, '保存修改').click();
  }
  const schedule = await wait(() => !modal('新建自动任务') && result(title, 'main article'));
  if (['下次执行','上次触发','已覆盖至','放弃待复核执行'].some(label => schedule.textContent.includes(label)))
    throw Error('Retired schedule metadata displayed');
  button(schedule, '修改').click();
  const editor = await wait(() => modal('编辑自动任务'));
  if (!editor.querySelector('select').value ||
      editor.querySelector('input[type="datetime-local"]').value !== '2099-01-01T12:00' ||
      editor.querySelector('input[type="number"]').value !== '75')
    throw Error('Saved schedule fields were not restored');
  reports.push('Schedule workspace, local date and interval read back');
  close(editor);
  const checkSwitch = (control, active) => {
    const pill = control.querySelector('.serious-pill');
    const track = pill.getBoundingClientRect();
    const thumb = pill.firstElementChild.getBoundingClientRect();
    const onRight = thumb.left + thumb.width / 2 > track.left + track.width / 2;
    const white = getComputedStyle(pill).backgroundColor === 'rgb(255, 255, 255)';
    if (onRight !== active || white === active)
      throw Error('Schedule switch capsule does not reflect its state');
  };
  const scheduleSwitch = schedule.querySelector('[role=switch]');
  if (phase === 'write' && scheduleSwitch.getAttribute('aria-checked') === 'true') {
    checkSwitch(scheduleSwitch, true);
    scheduleSwitch.click();
  }
  await wait(() => result(title, 'main article').querySelector('[role=switch]').getAttribute('aria-checked') === 'false');
  checkSwitch(result(title, 'main article').querySelector('[role=switch]'), false);
  reports.push('Schedule switch reflected active and paused states');
  return reports;
};

app.once('browser-window-created', (_event, window) => {
  note('Window created');
  window.webContents.on('did-fail-load', (_event, code, reason) => note(code + ': ' + reason));
  window.webContents.on('render-process-gone', (_event, details) => note(JSON.stringify(details)));
  window.webContents.once('did-finish-load', async () => {
    note('Renderer loaded');
    try {
      window.webContents.debugger.attach();
      await window.webContents.debugger.sendCommand('Emulation.setFocusEmulationEnabled', {enabled:true});
      const result = await window.webContents.executeJavaScript(
        '(' + verify.toString() + ')(' + JSON.stringify(process.env.HORIZON_ACCEPTANCE_PHASE) + ')');
      writeFileSync(process.env.HORIZON_ACCEPTANCE_RESULT, 'PASS\n' + result.join('\n') + '\n');
    } catch (error) {
      writeFileSync(process.env.HORIZON_ACCEPTANCE_RESULT, String(error.stack) + '\n');
    } finally {
      await window.webContents.executeJavaScript("window.horizon.send({action:'exit'})");
    }
  });
});
require(process.env.HORIZON_ACCEPTANCE_MAIN);
