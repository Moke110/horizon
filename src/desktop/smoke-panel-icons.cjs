const {nativeTheme} = require('electron');

// Exercise the application's protocol, navigation and compositor together. A
// nonempty mask-image URL and a correctly sized element can still paint nothing.
async function verifyPanelIcons(contents) {
  const originalTheme = nativeTheme.themeSource;
  const knowledgeLabel = await contents.executeJavaScript("/^(en)(-|$)/i.test(navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language)) || document.documentElement.lang) ? 'Knowledge' : '知识库'");
  const panels = [
    ['materials','资料库'], ['hpedia', knowledgeLabel],
    ['bulletin','白板'], ['retriever','信息源'], ['schedules','自动任务'],
    ['chat','Smoke'], ['feishu','飞书适配器'], ['test-cleanup','清理测试内容'],
  ];
  try {
    for (const theme of ['light','dark']) {
      nativeTheme.themeSource = theme;
      for (const [panel,label] of panels) {
        const regions = await contents.executeJavaScript('('+openPanel.toString()+')('+
          JSON.stringify({panel,label,theme})+')');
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

async function openPanel({panel,label,theme}) {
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
      if (panel === 'hpedia' && zone.querySelector('h1').textContent !== label)
        throw Error('Expected Knowledge heading matching its navigation label');
      const nav = opener.querySelector('.panel-icon');
      return nav?{navigation:rect(nav),heading:rect(heading)}:{heading:rect(heading)};
    }
    await new Promise(resolve=>setTimeout(resolve,20));
  }
  throw Error('Missing '+panel+' panel in '+theme+' theme');
}

module.exports = {verifyPanelIcons};
