<script setup>
import { useData } from 'vitepress'
import ThemeSwitch from './ThemeSwitch.vue'
import { computed } from 'vue'
import site from '../../../site.json'
const { page,frontmatter }=useData()
const en=computed(()=>frontmatter.value.en)
const href=computed(()=>site.base+(en.value?'zh/':'')+page.value.relativePath.replace(/^zh\//,'').replace(/index\.md$/,''))
function follow(e){
  if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
  e.preventDefault()
  const hash=location.hash
  location.assign(href.value+location.search+hash)
}
</script>
<template><a class="locale" :href="href" target="_self" @click="follow" :lang="en?'zh-CN':'en'" :hreflang="en?'zh-CN':'en'">{{en?'中文':'English'}}</a><ThemeSwitch :en="en"/></template>
<style>
.locale{font-weight:600;white-space:nowrap}
.product .nav .locale{color:#095da5}
@media(max-width:900px){.product .nav .git{display:none}}
@media(max-width:620px){.product .nav nav a:first-child,.product .nav .version{display:none}.product .nav nav{gap:14px}}
@media(max-width:500px){.reader header small{gap:10px}.reader .logo img{width:25px}.reader .logo{font-size:18px;gap:5px}.reader header{gap:10px;padding:0 11px}}
@media(max-width:370px){.reader .logo img{display:none}.reader header{font-size:12px}.reader header small{gap:8px}}
:lang(en).product h1,.product:lang(en) h1{font-size:clamp(31px,3.05vw,42px);line-height:1.1;letter-spacing:-.045em}
.product:lang(en) .objects b{font-size:16px}
@media(max-width:650px){.product:lang(en) .bar .faint{display:none}.product:lang(en) .actions{gap:8px}.product:lang(en) .actions .button{padding-inline:12px;font-size:14px}.product:lang(en) .intro h1{font-size:clamp(28px,8.2vw,40px)}}
</style>
