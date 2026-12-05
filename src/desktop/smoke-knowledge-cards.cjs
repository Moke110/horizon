const {runScenario} = require('./smoke-dom.cjs');

const verifyKnowledgeCards = (contents, width, columns) => runScenario(contents, exerciseKnowledgeCards, width, columns);

async function exerciseKnowledgeCards(wait, width, columns) {
  if (!document.querySelector('.hpedia-panel')) {
    (await wait(() => document.querySelector('button:is([aria-label="知识库"],[aria-label="Knowledge"])'))).click();
  }
  const panel = await wait(() => document.querySelector('.hpedia-panel'));
  const choose = kind => panel.querySelector('[aria-label="类型"] input[value="' + kind + '"]').click();
  const visibleCards = () => [...panel.querySelectorAll('[data-result]')].filter(card => card.checkVisibility());
  let questionWidth;
  for (const kind of ['question', 'frontier', 'term']) {
    choose(kind);
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const cards = await wait(() => visibleCards().length && visibleCards());
    for (const card of cards) {
      const title = card.querySelector('.workbench-result-title');
      const style = getComputedStyle(title);
      if (style.fontSize !== '18px' || style.fontWeight !== '700')
        throw Error(kind + ' title typography: ' + style.fontSize + ', ' + style.fontWeight);
    }
    if (kind === 'term') continue;
    const card = cards.find(candidate => candidate.textContent.includes('UnbrokenTitle'));
    const list = card.closest('ul');
    const inset = list.getBoundingClientRect().left - panel.getBoundingClientRect().left;
    if (Math.abs(inset - 18) > 1) throw Error(kind + ' inset ' + inset);
    const lefts = new Set(cards.map(candidate => Math.round(candidate.getBoundingClientRect().left)));
    if (lefts.size !== columns) throw Error(kind + ': expected ' + columns + ' columns at width ${width}, saw ' + lefts.size);
    const bounds = card.getBoundingClientRect();
    if (kind === 'question') questionWidth = bounds.width;
    else if (Math.abs(bounds.width - questionWidth) > 1) throw Error('Frontier and QnA card widths differ at ' + innerWidth + ': ' + bounds.width + ' vs ' + questionWidth + '; list width=' + list.clientWidth + '; panel width=' + panel.clientWidth + '; panel overflow=' + panel.scrollHeight + '/' + panel.clientHeight);
    const title = card.querySelector('.workbench-result-title');
    if (title.scrollWidth > title.clientWidth || title.getBoundingClientRect().height < parseFloat(getComputedStyle(title).lineHeight) * 2)
      throw Error('Long ' + kind + ' title did not wrap');
    if (!card.querySelector('.entry-tracking') || !card.textContent.includes('First Pedia'))
      throw Error('Missing tracking marker or owning Pedia');
    const summary = card.querySelector('.module-card-summary').getBoundingClientRect();
    const owner = card.querySelector('.workbench-result-meta').getBoundingClientRect();
    const state = card.querySelector('.entry-states').getBoundingClientRect();
    if (!(title.getBoundingClientRect().bottom <= summary.top && summary.bottom <= owner.top && owner.bottom <= state.top))
      throw Error('Unexpected ' + kind + ' card field order');
    card.focus();
    if (document.activeElement !== card) throw Error('Cannot focus ' + kind + ' card');
  }
}

module.exports = {verifyKnowledgeCards};
