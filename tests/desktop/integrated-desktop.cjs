const {app} = require('electron');
const {appendFileSync, writeFileSync} = require('node:fs');
const note = event => appendFileSync(process.env.HORIZON_ACCEPTANCE_RESULT + '.log', event + '\n');
note('Electron entry');

const verify = async (phase, missingPath) => {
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

  if(missingPath){
    if(phase==='write'){
      const dialog=await wait(()=>modal('警告'));
      if(!dialog.textContent.includes(missingPath)||!dialog.textContent.includes('数据库文件缺失'))throw Error(dialog.textContent);
      button(dialog,'移除此知识库').click();
    }else{
      await go('知识库');
    }
    const trigger=await wait(()=>document.querySelector('.pedia-scope-trigger')?.textContent.includes('所有知识库')&&document.querySelector('.pedia-scope-trigger'));
    trigger.click();
    const menu=await wait(()=>document.querySelector('.pedia-scope-popup:popover-open'));
    if(menu.textContent.includes('失效验收库')||!menu.textContent.includes('隔离验收知识库')||modal('警告'))throw Error('Unexpected catalog after recovery');
    return ['Missing registration cleared, other library retained, all libraries selected'];
  }
  await go('资料库');
  (await wait(() => result('海岬站现场札记'))).click();
  const material = await wait(() => document.querySelector('dialog[open][aria-label="编辑资料"]'));
  if (material.querySelector('input[name="title"]').value!=='海岬站现场札记') throw Error('Wrong persisted Library material');
  await wait(() => material.querySelector('[aria-label="文档原文"]')?.textContent.includes('甲湾潮位观测'));
  reports.push('Library managed HTML original and preview opened');
  material.querySelector('[aria-label="关闭"]').click();
  await go('知识库');
  const scope = await wait(() => document.querySelector('.pedia-scope-trigger'));
  const addEntry = await wait(() => document.querySelector('button[aria-label="新建条目"]'));
  const addSize = addEntry.getBoundingClientRect();
  if (addSize.width !== 36 || addSize.height !== 36 || addEntry.textContent.trim() ||
      addEntry.children.length !== 1 || addEntry.firstElementChild.localName !== 'svg' ||
      getComputedStyle(addEntry).borderRadius !== '50%')
    throw Error('Expected a circular 36px SVG Add Entry button');
  if (getComputedStyle(scope, '::after').content !== 'none' ||
      scope.querySelectorAll('.disclosure-indicator').length !== 1)
    throw Error('Expected one collection disclosure indicator');
  scope.click();
  const target = await wait(() => document.querySelector('.pedia-scope-popup:popover-open button[value]:not([value=""])'));
  target.click();
  await wait(() => scope.textContent.trim() === target.textContent.trim());
  const collectionOptions = document.querySelector('button[aria-label="知识库选项"]');
  collectionOptions.click();
  await wait(() => document.querySelector('.hpedia-panel [popover]:popover-open'));
  if (getComputedStyle(collectionOptions).borderTopWidth !== '0px')
    throw Error('Expected borderless collection options');
  const optionsMenu = document.querySelector('.pedia-options-popup:popover-open');
  for (const caption of ['重命名知识库','合并知识库','打开文件位置','删除知识库']) {
    const item = button(optionsMenu,caption);
    if (!item || getComputedStyle(item).borderTopWidth !== '0px') throw Error('Missing borderless ' + caption);
  }
  button(optionsMenu,'重命名知识库').click();
  const rename = await wait(() => modal('重命名知识库'));
  if (rename.querySelector('input').value !== scope.textContent.trim()) throw Error('Wrong rename target');
  close(rename);
  scope.click();
  const selector = document.querySelector('.pedia-scope-popup:popover-open');
  if (button(selector,'重命名知识库') || getComputedStyle(button(selector,'新建知识库')).textAlign !== 'center')
    throw Error('Unexpected collection selector actions');
  selector.querySelector('button[value=""]').click();
  reports.push('Verified collection options, borderless actions, rename dialog and centered creation');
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
  const primaryTerm = await wait(() => modal('编辑术语')?.querySelector('textarea') && modal('编辑术语'));
  const primaryContent = primaryTerm.querySelector('textarea');
  if (/(版本|保存理由|历史)/.test(primaryTerm.textContent))
    throw Error('Term editor exposed retired history controls');
  const cardId = primaryTerm.querySelector('code').textContent;
  const command = (payload, kind, filter = () => true) => {
    let matches;
    const unsubscribe = window.horizon.subscribe(event => {
      if (event.kind === kind && filter(event.data)) matches = event.data;
    });
    window.horizon.send({schema_version: 1, ...payload});
    return wait(() => matches).finally(unsubscribe);
  };
  const readHistory = async () => {
    const operation_id = crypto.randomUUID();
    const history = await command({action: 'knowledge_history', kind: 'card', id: cardId, operation_id},
      'knowledge_history', data => data.operation_id === operation_id);
    if (history.total !== 1 || history.entries[0].reason !== '历史术语保存理由' ||
        history.entries[0].can_preview || history.current_version !== history.entries[0].version)
      throw Error('Expected only read-only legacy Term history');
  };
  const savedTermContent = '正式桌面保存后的释义。';
  if (phase === 'write') {
    if (primaryContent.value !== 'Agent 审核后的释义。') throw Error('Agent-reviewed Term missing');
    await readHistory();
    const opened = crypto.randomUUID();
    const base = await command({action: 'card_open', card_id: cardId, operation_id: opened},
      'card_view', data => data.read_operation_id === opened);
    input(primaryContent, '本地未提交草稿。');
    const concurrent = crypto.randomUUID();
    const currentContent = '并发修改后的释义。';
    await command({action: 'card_update', card_id: cardId, operation_id: concurrent,
      expected_version: base.version, content: currentContent}, 'term_confirmation',
      data => data.operation_id === concurrent && data.status === 'pending');
    await command({action: 'card_confirm', operation_id: concurrent, choice: 'confirm'},
      'term_confirmation', data => data.operation_id === concurrent && data.status === 'confirmed');
    button(primaryTerm, '保存修改').click();
    await wait(() => button(primaryTerm, '重新载入术语'));
    if (primaryContent.value !== '本地未提交草稿。' || !primaryTerm.textContent.includes(currentContent))
      throw Error('Stale Term submission lost its draft or failed to show the current record');
    button(primaryTerm, '重新载入术语').click();
    await wait(() => primaryContent.value === currentContent);
    input(primaryContent, savedTermContent);
    button(primaryTerm, '保存修改').click();
    const review = await wait(() => document.querySelector('article[aria-label="术语变更确认"]'));
    button(review, '确认').click();
    await wait(() => !review.isConnected && !primaryTerm.isConnected);
  } else {
    if (primaryContent.value !== savedTermContent) throw Error('Term write did not survive restart');
    close(primaryTerm);
  }
  await readHistory();
  reports.push('Term preserved legacy history, retired new history and saving reasons, and rejected stale edits without losing drafts');
  await choose('question');
  (await wait(() => result('甲湾读数怎样校准'))).click();
  const question = await wait(() => modal('编辑问答'));
  if (!question.textContent.includes('甲湾标尺')) throw Error('Persisted legacy question reference missing');
  reports.push('QnA legacy reference reloaded');
  close(question);

  const aliasLabel = '验收用甲湾尺';
  const addAlias = async (editor, value, byEnter = false) => {
    button(editor, '新增别名').click();
    const field = await wait(() => editor.querySelector('input[aria-label="编辑别名"]'));
    field.focus();
    input(field, value);
    await new Promise(resolve => requestAnimationFrame(resolve));
    if (byEnter) field.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true}));
    else field.blur();
    await wait(() => button(editor, value));
  };
  await choose('term');
  const openTerm = async () => {
    (await wait(() => [...document.querySelectorAll('[data-result]')].find(el =>
      el.querySelector('.workbench-result-title')?.textContent.trim() === '甲湾标尺'))).click();
    return wait(() => modal('编辑术语')?.querySelector('.term-aliases') && modal('编辑术语'));
  };
  let aliasEditor = await openTerm();
  const comparison = aliasEditor.querySelector('[role="radiogroup"][aria-label="确定性"]');
  if (getComputedStyle(aliasEditor.querySelector('fieldset')).borderTopWidth !== '0px' ||
      Math.abs(comparison.getBoundingClientRect().height -
        comparison.querySelector('input:checked + span').getBoundingClientRect().height) > 2)
    throw Error('Term editor expected a borderless fieldset and full-height selected certainty segment');
  if (phase === 'write') {
    await addAlias(aliasEditor, '弃用验收别名');
    close(aliasEditor);
    aliasEditor = await openTerm();
    if (button(aliasEditor, '弃用验收别名')) throw Error('Parent dismissal retained alias');
    await addAlias(aliasEditor, '待编辑验收别名', true);
    button(aliasEditor, '待编辑验收别名').click();
    const alias = await wait(() => aliasEditor.querySelector('input[aria-label="编辑别名"]'));
    input(alias, aliasLabel);
    await new Promise(resolve => requestAnimationFrame(resolve));
    alias.blur();
    await wait(() => button(aliasEditor, aliasLabel));
    await addAlias(aliasEditor, '空白删除验收别名');
    button(aliasEditor, '空白删除验收别名').click();
    const blank = await wait(() => aliasEditor.querySelector('input[aria-label="编辑别名"]'));
    blank.focus();
    input(blank, '  ');
    await new Promise(resolve => requestAnimationFrame(resolve));
    blank.blur();
    await wait(() => !button(aliasEditor, '空白删除验收别名'));
    await addAlias(aliasEditor, '垃圾桶删除验收别名');
    aliasEditor.querySelector('[aria-label="删除别名 垃圾桶删除验收别名"]').click();
    await wait(() => !button(aliasEditor, '垃圾桶删除验收别名'));
    const picker = aliasEditor.querySelector('.term-picker');
    const search = picker.querySelector('input');
    for (const title of ['回流带','静潮窗']) {
      search.focus();
      input(search,title);
      (await wait(() => [...picker.querySelectorAll('[role=option]')].find(option =>
        option.textContent === title))).click();
      await wait(() => picker.querySelector('[aria-label="移除'+title+'"]'));
    }
    picker.querySelector('[aria-label="移除静潮窗"]').click();
    await wait(() => !picker.querySelector('[aria-label="移除静潮窗"]'));
    aliasEditor.querySelector('button[type=submit]').click();
    const review = await wait(() => document.querySelector('[aria-label="术语变更确认"]'));
    button(review, '确认').click();
    await wait(() => !review.isConnected);
    aliasEditor = await openTerm();
  }
  await wait(() => button(aliasEditor, aliasLabel));
  const termPicker = aliasEditor.querySelector('[role=combobox]');
  if (!termPicker || !aliasEditor.querySelector('[aria-label="移除回流带"]') || aliasEditor.querySelector('[aria-label="移除静潮窗"]'))
    throw Error('Term editor did not persist the shared selector choices');
  close(aliasEditor);
  const filter = await wait(() => document.querySelector('.dictionary-search [role=combobox]'));
  const before = getComputedStyle(filter.closest('.term-field')).backgroundColor;
  filter.focus();
  if (getComputedStyle(filter.closest('.term-field')).backgroundColor !== before) throw Error('Term field changed color on focus');
  input(filter,aliasLabel);
  (await wait(() => [...filter.closest('.term-picker').querySelectorAll('[role=option]')]
    .find(option => option.textContent === '甲湾标尺'))).click();
  (await wait(() => filter.closest('.term-picker').querySelector('[aria-label="移除甲湾标尺"]'))).click();
  reports.push('Inline Term aliases persisted and shared selector found a saved synonym');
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
  button(frontier,'由Horizon添加进展').click();
  await wait(() => frontier.querySelector('[role="alert"]') || frontier.textContent.includes('工作区 - '));
  reports.push('Frontier progress and workspace eligibility read back');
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

  await go('知识库');
  const reopenPrimary = async () => {
    await choose('term');
    (await wait(() => [...document.querySelectorAll('.hpedia-panel [data-result]')]
      .find(el => el.querySelector('.workbench-result-title')?.textContent.trim() === '甲湾标尺'))).click();
    close(await wait(() => modal('编辑术语')?.querySelector('input[required]')?.value === '甲湾标尺' && modal('编辑术语')));
  };
  const warning = (editor, caption) => {
    const control = button(editor, caption);
    if (!control || getComputedStyle(control).color !== getComputedStyle(control).borderTopColor ||
        !control.classList.contains('gui-button-warning'))
      throw Error('Missing shared warning treatment for ' + caption);
    return control;
  };
  const confirmation = label => document.querySelector('article[aria-label="' + label + '"]');
  if (phase === 'write') {
    await choose('term');
    const foreignTerm = await wait(() => result('外湾标尺原始释义'));
    if (!foreignTerm.textContent.includes('同义词 外湾尺')) throw Error('Term card omitted its synonym');
    foreignTerm.click();
    const termEditor = await wait(() => modal('编辑术语')?.querySelector('textarea')?.value === '外湾标尺原始释义。' && modal('编辑术语'));
    warning(termEditor, '删除术语').click();
    const termReview = await wait(() => confirmation('术语变更确认'));
    button(termReview, '取消').click();
    await wait(() => !confirmation('术语变更确认') && result('外湾标尺原始释义'));
    await reopenPrimary();

    await choose('question');
    const sourceOnly = await wait(() => result('外湾有没有补充记录'));
    if (sourceOnly.textContent.includes('example.invalid')) throw Error('Source-only card included sources');
    sourceOnly.click();
    const sourceOnlyEditor = await wait(() => modal('编辑问答'));
    if (sourceOnlyEditor.querySelectorAll('textarea')[1].value !== '' ||
        !sourceOnlyEditor.querySelector('[aria-label="资料来源"]')?.textContent.includes('https://example.invalid/tide'))
      throw Error('Leading source section did not stay outside the answer');
    input(sourceOnlyEditor.querySelector('textarea'), '外湾补充记录是什么？');
    button(sourceOnlyEditor, '保存修改').click();
    button(await wait(() => confirmation('知识库问题变更确认')), '确认').click();
    await wait(() => !confirmation('知识库问题变更确认') && !modal('编辑问答'));
    const foreignQuestion = await wait(() => result('外湾标尺怎样校准'));
    if (foreignQuestion.textContent.includes('外湾原始风浪记录')) throw Error('Question card included legacy sources');
    foreignQuestion.click();
    const foreignQnaEditor = await wait(() => modal('编辑问答'));
    if (foreignQnaEditor.querySelectorAll('textarea')[1].value !== '外湾校准正文。' ||
        !foreignQnaEditor.querySelector('[aria-label="资料来源"]')?.textContent.includes('外湾原始风浪记录'))
      throw Error('Legacy sources mixed with the answer field or became unavailable');
    warning(foreignQnaEditor, '删除问答').click();
    button(await wait(() => confirmation('知识库问题变更确认')), '确认').click();
    await wait(() => !result('外湾标尺怎样校准'));

    await choose('term');
    (await wait(() => result('外湾标尺原始释义'))).click();
    const deleteTerm = await wait(() => modal('编辑术语')?.querySelector('textarea')?.value === '外湾标尺原始释义。' && modal('编辑术语'));
    warning(deleteTerm, '删除术语').click();
    button(await wait(() => confirmation('术语变更确认')), '确认').click();
    await wait(() => !result('外湾标尺原始释义'));
    await reopenPrimary();

    await choose('frontier');
    (await wait(() => result('外湾风浪会改变读数'))).click();
    const foreignFrontier = await wait(() => modal('前沿详情')?.textContent.includes('外湾风浪会改变读数') && modal('前沿详情'));
    const description=foreignFrontier.querySelector('textarea');
    input(description,'已复核的外湾描述。');
    const tracking = foreignFrontier.querySelector('[role=switch]');
    const prior = tracking.getAttribute('aria-checked');
    tracking.click();
    button(await wait(() => confirmation('前沿变更确认')), '确认').click();
    await wait(() => tracking.getAttribute('aria-checked') !== prior);
    if (foreignFrontier.querySelector('textarea').value !== '已复核的外湾描述。')
      throw Error('Tracking toggle discarded the unsaved frontier description');
    button(foreignFrontier, '保存修改').click();
    button(await wait(() => confirmation('前沿变更确认')), '确认').click();
    await wait(() => modal('前沿详情')?.querySelector('textarea')?.value==='已复核的外湾描述。');
    close(foreignFrontier);
    await reopenPrimary();
  }
  for (const [kind, deletedEntry, existingEntry] of [
    ['term', '外湾标尺原始释义', '甲湾标尺'],
    ['question', '外湾标尺怎样校准', '甲湾读数怎样校准'],
  ]) {
    await choose(kind);
    await wait(() => result(existingEntry));
    if (result(deletedEntry)) throw Error('Foreign entry reappeared: ' + deletedEntry);
  }
  await choose('question');
  (await wait(() => result('外湾补充记录是什么'))).click();
  const savedSourceOnly = await wait(() => modal('编辑问答'));
  if (savedSourceOnly.querySelectorAll('textarea')[1].value !== '' ||
      !savedSourceOnly.querySelector('[aria-label="资料来源"]')?.textContent.includes('参考资料： https://example.invalid/tide'))
    throw Error('Saved source-only QnA lost its source text');
  close(savedSourceOnly);
  await reopenPrimary();
  reports.push('Foreign entry editors used the owning Pedia, preserved legacy sources and confirmed or canceled deletions');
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
        '(' + verify.toString() + ')(' + JSON.stringify(process.env.HORIZON_ACCEPTANCE_PHASE) + ',' + JSON.stringify(process.env.HORIZON_ACCEPTANCE_MISSING || '') + ')');
      writeFileSync(process.env.HORIZON_ACCEPTANCE_RESULT, 'PASS\n' + result.join('\n') + '\n');
    } catch (error) {
      writeFileSync(process.env.HORIZON_ACCEPTANCE_RESULT, String(error.stack) + '\n');
    } finally {
      await window.webContents.executeJavaScript("window.horizon.send({action:'exit'})");
    }
  });
});
require(process.env.HORIZON_ACCEPTANCE_MAIN);
