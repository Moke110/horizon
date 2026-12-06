const {nativeTheme} = require('electron');

// Exercise the application's protocol, navigation and compositor together. A
// nonempty mask-image URL and a correctly sized element can still paint nothing.
async function verifyPanelIcons(contents, checkConversationHome = false) {
  const originalTheme = nativeTheme.themeSource;
  const knowledgeLabel = await contents.executeJavaScript("/^(en)(-|$)/i.test(navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang) ? 'Knowledge' : '知识库'");
  const panels = [
    ['materials','资料库'], ['hpedia', knowledgeLabel],
    ['bulletin','白板'], ['retriever','信息源'], ['schedules','自动任务'],
    ['chat','Smoke'],
  ];
  try {
    await contents.executeJavaScript('('+verifyNavigationGeometry.toString()+')()');
    for (const theme of ['light','dark']) {
      nativeTheme.themeSource = theme;
      for (const [panel,label] of panels) {
        const regions = await contents.executeJavaScript('('+openPanel.toString()+')('+
          JSON.stringify({panel,label,theme,checkConversationHome})+')');
        for (const [placement,rect] of Object.entries(regions)) {
          if (rect.width < 1 || rect.height < 1) throw Error(theme+' '+panel+' '+placement+' has no bounds');
          const capture = await contents.capturePage(rect);
          const pixels = capture.toBitmap();
          let ink = 0;
          for (let i=0;i<pixels.length;i+=4) {
            if (Math.max(...[0,1,2].map(channel=>Math.abs(pixels[i+channel]-pixels[channel])))>=24) ink++;
          }
          if (ink < 12) throw Error(theme+' '+panel+' '+placement+' painted only '+ink+' contrasting pixels');
        }
      }
    }
  } finally {
    nativeTheme.themeSource = originalTheme;
  }
}

async function verifyNavigationGeometry() {
  const aside = document.getElementById('workspace-navigation');
  const toggle = document.querySelector('button[aria-controls="workspace-navigation"]');
  const measure = async expanded => {
    if ((toggle.getAttribute('aria-expanded') === 'true') !== expanded) toggle.click();
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const bounds = el => {
      const {x,y,width,height} = el.getBoundingClientRect();
      return [x + width / 2, y + height / 2, width, height];
    };
    return {
      toggle: bounds(toggle),
      asideWidth: aside.getBoundingClientRect().width,
      brand: bounds(aside.querySelector('.brand .session-mark')),
      icons: Array.from(aside.querySelectorAll(':is(.new,.nav button,.settings) .panel-icon'), bounds),
    };
  };
  const trigger = document.querySelector('.window-bar button[popovertarget]');
  if (!trigger || trigger.textContent !== '应用') throw Error('Application menu trigger missing');
  trigger.click();
  const menu = document.getElementById(trigger.getAttribute('popovertarget'));
  const items = [...menu.querySelectorAll('button')];
  if (!menu.matches(':popover-open') || items.map(item=>item.textContent).join('|') !== '关于Horizon|开发者工具' ||
      [trigger,...items].some(item=>getComputedStyle(item).borderTopWidth !== '0px'))
    throw Error('Application menu items or borders changed');
  items[0].click();
  await new Promise(resolve=>requestAnimationFrame(resolve));
  const about = document.querySelector('dialog[open][aria-label="Horizon版本"]');
  if (!about?.textContent.includes('版本号：v1.0.0-beta.1')) throw Error('Release version missing');
  about.querySelector('button[aria-label="关闭"]').click();
  const expanded = await measure(true);
  const collapsed = await measure(false);
  await measure(true);
  if (expanded.brand[2] !== 48 || expanded.brand[3] !== 48 ||
      collapsed.brand[2] !== 44 || collapsed.brand[3] !== 44 ||
      collapsed.brand[0] >= expanded.brand[0]) {
    throw Error('Unexpected brand dimensions or position '+JSON.stringify([expanded.brand, collapsed.brand]));
  }
  if (collapsed.asideWidth !== 64 || collapsed.toggle[0] !== 32 || collapsed.toggle[2] !== 36 ||
      collapsed.toggle[3] !== 36 || collapsed.toggle[0] !== collapsed.brand[0]) {
    throw Error('Collapsed toggle and brand geometry changed '+JSON.stringify(collapsed));
  }
  if (expanded.icons.length < 3 || expanded.icons.some((icon, i) =>
      icon.slice(2).some((size, dimension) => size !== collapsed.icons[i][dimension + 2]))) {
    throw Error('Navigation icons moved or resized '+JSON.stringify([expanded.icons, collapsed.icons]));
  }
}

async function openPanel({panel,label,theme,checkConversationHome}) {
  const aside = document.getElementById('workspace-navigation');
  const toggle = document.querySelector('button[aria-controls="workspace-navigation"]');
  const collapsed = toggle.getAttribute('aria-expanded') === 'false';
  // Session icons replace the session labels when the sidebar is collapsed.
  if (collapsed !== (panel==='chat')) toggle.click();
  let opener = Array.from(aside.querySelectorAll('button[aria-label]')).find(b=>b.getAttribute('aria-label')===label);
  if (!opener) {
    const menu = document.getElementById('horizon-options');
    if (!menu.matches(':popover-open')) aside.querySelector('button.settings').click();
    opener = Array.from(menu.querySelectorAll('button')).find(b=>b.textContent===label);
  }
  opener.click();
  for (let i=0;i<75;i++) {
    const zone = document.querySelector('.workzone');
    const heading = zone.querySelector('main header .panel-icon');
    if(zone.dataset.workspace===panel && heading && matchMedia('(prefers-color-scheme: '+theme+')').matches) {
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const rect = el=>{
        const {x,y,width,height}=el.getBoundingClientRect();
        return {x:Math.round(x),y:Math.round(y),width:Math.round(width),height:Math.round(height)};
      };
      if (panel === 'chat') {
        const bubble = aside.querySelector('.new .panel-icon');
        const gear = aside.querySelector('.settings .panel-icon');
        if (!bubble || getComputedStyle(bubble).maskImage !== getComputedStyle(heading).maskImage)
          throw Error('New conversation must use the chat bubble');
        if (!gear || Math.abs(rect(gear).x + rect(gear).width / 2 - rect(aside).width / 2) > 1)
          throw Error('Collapsed options gear must be centered '+JSON.stringify({gear:rect(gear),aside:rect(aside),button:rect(gear.parentElement)}));
      }
      if (checkConversationHome && panel === 'chat') {
        const welcome = zone.querySelector('.welcome');
        const mark = welcome?.querySelector('.session-mark');
        const sidebarMark = aside.querySelector('.session-mark');
        if (welcome?.querySelector('h1').textContent !== '从知识库中来，回知识库中去' ||
            !welcome.querySelector('p').textContent.includes('Smoke workspace') ||
            rect(mark).width !== 200 || rect(mark).height !== 200 ||
            mark.dataset.active !== sidebarMark.dataset.active ||
            getComputedStyle(mark.firstElementChild).backgroundImage !==
              getComputedStyle(sidebarMark.firstElementChild).backgroundImage) {
          throw Error('Welcome copy or brand state differs from the current workspace');
        }
        const send = zone.querySelector('.compose-footer .send');
        if (Math.abs(send.getBoundingClientRect().width - 28.8) > 0.05 ||
            rect(send.querySelector('svg')).width !== 16 ||
            [...zone.querySelectorAll('.compose-footer :is(button,select)')]
              .some(control => getComputedStyle(control).fontSize !== '14px')) {
          throw Error('Incorrect composer footer dimensions');
        }
        const tabs = [...zone.querySelectorAll('.tabs button')];
        if (getComputedStyle(tabs[0].parentElement).gap !== '24px') throw Error('Incorrect tab gap');
        const positions = [];
        for (const [index, tab] of tabs.entries()) {
          tab.click();
          await new Promise(resolve => requestAnimationFrame(resolve));
          if (!tab.matches('.active') || getComputedStyle(tab.querySelector('span'), '::after').height !== '2px') {
            throw Error('Conversation tab is missing its selection underline');
          }
          if (index) positions.push(rect(zone.querySelector('.conversation-empty p')));
        }
        if (positions[0].x !== positions[1].x || positions[0].y !== positions[1].y) {
          throw Error('Conversation empty states are misaligned');
        }
        tabs[0].click();
        await new Promise(resolve => requestAnimationFrame(resolve));
        const menuItems = Array.from(document.querySelectorAll('#horizon-options [role=menuitem]'),
          item => item.textContent);
        if (menuItems.join('|') !== '外观|模型设置|退出Horizon') throw Error('Unexpected Options entries');
      }
      if (panel === 'hpedia') {
        if (zone.querySelector('h1').textContent !== label)
          throw Error('Expected Knowledge heading matching its navigation label');
        const group = zone.querySelector('[role="radiogroup"][aria-label="类型"]');
        const checked = group?.querySelector('input:checked + span');
        if (!checked) throw Error('Knowledge type has no selected segment');
        const selectedStyle = getComputedStyle(checked);
        const primaryStyle = getComputedStyle(aside.querySelector('.new'));
        if (selectedStyle.backgroundColor !== primaryStyle.backgroundColor ||
            selectedStyle.color !== primaryStyle.color ||
            checked.getBoundingClientRect().height !== checked.parentElement.getBoundingClientRect().height ||
            Array.from(group.querySelectorAll('label span')).some(span => getComputedStyle(span).whiteSpace !== 'nowrap')) {
          throw Error('Expected full-height, single-line theme selection in '+theme+' mode');
        }
      }
      const nav = opener.querySelector('.panel-icon');
      return nav?{navigation:rect(nav),heading:rect(zone.querySelector('main header .panel-icon'))}:{heading:rect(zone.querySelector('main header .panel-icon'))};
    }
    await new Promise(resolve=>setTimeout(resolve,20));
  }
  throw Error('Missing '+panel+' panel in '+theme+' theme');
}

module.exports = {verifyPanelIcons};
