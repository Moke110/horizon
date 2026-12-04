export function knowledgeLabel(): string {
  const locale = navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language))
    || document.documentElement.lang;
  return locale.toLowerCase().startsWith('en') ? 'Knowledge' : '知识库';
}
