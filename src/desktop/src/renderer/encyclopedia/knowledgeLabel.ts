export function knowledgeText(zh:string, en:string): string {
  const locale = navigator.languages.find(language => /^(zh|en)(-|$)/i.test(language))
    || document.documentElement.lang;
  return locale.toLowerCase().startsWith('en') ? en : zh;
}

export const knowledgeLabel = () => knowledgeText('知识库', 'Knowledge');
