import { defineConfig } from 'vitepress'

export default defineConfig({
  base: '/horizon/',
  lang: 'zh-CN',
  title: 'Horizon',
  description: 'Horizon 产品指南',
  themeConfig: {
    sidebar: [
      { text: '认识 Horizon', link: '/' },
      { text: '快速开始', link: '/quick-start' },
      { text: '产品构成', link: '/components' },
      { text: '使用指南', link: '/using' },
      { text: '配置与常见问题', link: '/settings' }
    ]
  }
})
