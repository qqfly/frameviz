import { defineConfig } from 'vitepress'
import { applyAppearance } from './theme/appearance.js'
import site from '../../site.json' with { type: 'json' }

const { base, origin } = site
export default defineConfig({
  base, lang:'en', title:'FrameViz', titleTemplate:':title · FrameViz',
  outDir:'../dist'+base, locales:{root:{label:'English',lang:'en'},zh:{label:'简体中文',lang:'zh-CN'}}, srcExclude:['**/README.md'],
  appearance:false, metaChunk:true, lastUpdated:false, cleanUrls:false,
  router:{prefetchLinks:false}, scrollOffset:78,
  head:[['script',{id:'fv-appearance'},'('+applyAppearance.toString()+')()'],['link',{rel:'icon',href:base+'media/brand.png'}]],
  transformHead({pageData: page}) {
    if(page.isNotFound) return [['meta',{name:'robots',content:'noindex'}]]
    const url=origin+base+page.relativePath.replace(/index\.md$/,'')
    const rel=page.relativePath.replace(/index\.md$/,'').replace(/^zh\//,'')
    return [
      ...(site.preview?[['meta',{name:'robots',content:'noindex'}]]:[]),
      ...['en','zh-CN'].map((hreflang,i)=>['link',{rel:'alternate',hreflang,href:origin+base+(i?'zh/':'')+rel}]),
      ['link',{rel:'canonical',href:url}],
      ['link',{rel:'alternate',hreflang:'x-default',href:origin+base+rel}],
      ...Object.entries({
        type:'website',url, title:page.frontmatter.titleTemplate===false?page.title:page.title+' · FrameViz',
        description:page.description, image:origin+base+'results/instances0.png'
      }).map(([k,content])=>['meta',{property:'og:'+k,content}])
    ]
  }
})
