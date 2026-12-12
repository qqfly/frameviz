<script setup>
import { useData } from 'vitepress'
import { defineAsyncComponent } from 'vue'
import site from '../../../site.json'
import Home from './Home.vue'
const HomeEn = defineAsyncComponent(() => import('./HomeEn.vue'))
const ApiPage = defineAsyncComponent(() => import('./ApiPage.vue'))
const Lessons = defineAsyncComponent(() => import('./Lessons.vue'))
const { page, frontmatter:meta } = useData()
</script>
<template>
  <div v-if="page.isNotFound" class="product"><h1>Page not found · 页面不存在</h1><a :href="site.base+'docs/'">Tutorials</a> · <a :href="site.base+'zh/docs/'">浏览教程</a></div>
  <ApiPage v-else-if="meta.topic==='reference'" :key="page.relativePath" :en="meta.en" :method="meta.method" />
  <HomeEn v-else-if="meta.topic==='home' && meta.en" />
  <Home v-else-if="meta.topic==='home'" />
  <Lessons v-else :key="page.relativePath" :en="meta.en" :id="meta.topic" :pair="meta.pair" />
  <div class="credits" :class="{reading:meta.topic!=='home'}">
    <a href="https://www.qqfly.net/" target="_self">QQFLY.NET</a>
    <a :href="site.base+'licenses/notices.txt'" target="_blank" rel="noopener">{{meta.en?'Licenses':'开源许可'}}</a>
    <a :href="site.icp.url" target="_blank" rel="noopener">{{ site.icp.text }}</a>
    <a :href="site.police.url" target="_blank" rel="noopener"><img :src="site.base+'media/beian-police.png'" width="16" height="16" alt=""> {{ site.police.text }}</a>
  </div>
</template>
<style>
*,*::before,*::after{box-sizing:border-box}
body{margin:0}
html{scroll-padding-top:78px}
body:has(dialog[open]){overflow:hidden}
.credits{display:flex;flex-wrap:wrap;gap:6px 22px;justify-content:center;align-items:center;font:12px/1.7 system-ui;padding:12px 16px 28px}
.credits a{color:#526579;text-decoration:none}.credits a:hover{text-decoration:underline}.credits img{vertical-align:middle}
@media(min-width:821px){.reading{margin-left:266px}}
</style>
