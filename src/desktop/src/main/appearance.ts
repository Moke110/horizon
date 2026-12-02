import palette from '../palette.json';
import {nativeTheme, app, BrowserWindow} from 'electron';
import {readFileSync, writeFileSync, renameSync} from 'node:fs';
import {join} from 'node:path';
export const modes = ['system','light','dark'] as const;
export type Mode = typeof modes[number];
const preference = () => join(app.getPath('userData'), 'appearance.json');
export function loadAppearance() {
  try {
    const value = JSON.parse(readFileSync(preference(), 'utf8'));
    if (modes.includes(value)) nativeTheme.themeSource = value;
  } catch { /* New profiles and invalid preferences follow the system. */ }
}
export function saveAppearance(value: Mode) {
  writeFileSync(preference()+'.tmp', JSON.stringify(value));
  renameSync(preference()+'.tmp', preference());
  nativeTheme.themeSource = value;
}
export function windowColors() {
  const colors = palette[nativeTheme.shouldUseDarkColors ? 'dark' : 'light'];
  return {backgroundColor:colors['surface-0'],caption:colors['surface-1'],symbol:colors['text-2'],theme:colors.theme};
}
export function updateWindow(win: BrowserWindow) {
  const colors = windowColors();
  win.setBackgroundColor(colors.backgroundColor);
  if (process.platform === 'win32') win.setTitleBarOverlay({color:colors.caption,symbolColor:colors.symbol,height:44});
}
