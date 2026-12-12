<script setup>
import { ref,computed,onMounted,onBeforeUnmount,nextTick } from 'vue'
import { useRouter } from 'vitepress'
import * as zh from './lessons.js'
import * as english from './english.js'
import {refs,search,cppName,items} from './reference.js'
import LanguageLink from './LanguageLink.vue'
import LiveDemo from './LiveDemo.vue'
import FigureZoom from './FigureZoom.vue'
import OfflineDemo from './OfflineDemo.vue'
import LiveLinks from './LiveLinks.vue'
import DebugArticle from './DebugArticle.vue'
import FramePlayer from './FramePlayer.vue'
import {version} from '../../../package.json'
const props=defineProps({id:String,pair:String,en:Boolean})
const en=props.en
const {base,route,article,resolveLinks,rail,languagePanel,switchSteps,examples,keys,details,entries,steps}=en?english:zh
const home=base+(en?'':'zh/')
const id=props.id, pair=props.pair||'picking', router=useRouter()
const menu=ref(false),query=ref(''),lang=ref(0),step=ref(pair==='picking'?2:0)
const reading=ref(),toc=ref([]),side=ref()
// The original SDK images remain available as fallbacks if the live view fails to load.
const blocks=article(id,pair).flatMap(block=>{
  if(['wave','trajectory','projection','slider','layers'].includes(block.player?.key))return [{...block,live:true}]
  if(id==='connect' && block.html){
    const parts=block.html.split(/(<div class="pairshots">[\s\S]*?<\/div>)/)
    return parts.map((html,i)=>({html,live:i===1}))
  }
  if(!['picking','gizmo','pcd_pointcloud','lines_indices','export_html'].includes(id)||!block.html)return [block]
  const parts=block.html.split(/(<figure class="preview [^"]+">[\s\S]*?<\/figure>)/)
  return parts.map((html,i)=>({html,live:i===1 && id!=='export_html',offline:i===1 && id==='export_html'}))
})
const caseApi={
  coordinate_mismatch:['connect','get_display_state','set_widget_value','on_widget_change'],
  collision_geometry:['picked','set_visible','set_transform'],
  trajectory_error:['add_widget','on_widget_change','set_object_transforms']
}
const follow={
  connect:'coordinate_mismatch',scene_tree:'coordinate_mismatch',
  picking:'collision_geometry',gizmo:'collision_geometry',
  scene_slider:'trajectory_error',target_trajectory:'trajectory_error'
}[id]
const also=caseApi[id]?.map(key=>items[key])??refs(id==='compare'?pair:details[id]?.[0]??id)
const hasCode=Boolean(examples[id])||blocks.some(b=>b.component==='debug')
const wide=computed(()=>id==='compare'||(hasCode&&lang.value===2))
const navigation=computed(()=>search(query.value,base,en)+rail(details[id]?.[0]??id,query.value))
const panel=computed(()=>examples[id]?resolveLinks(languagePanel(id,lang.value)):'')
const paired=computed(()=>id==='compare'?resolveLinks(switchSteps(pair,step.value)):'')
function sync(){
  const params=new URLSearchParams(location.search)
  if(hasCode){
    let saved
    try{saved=localStorage.getItem('fv-example-lang')}catch{}
    const val=params.get('lang')||saved
    lang.value=Math.max(0,keys.indexOf(val))
    try{localStorage.setItem('fv-example-lang',keys[lang.value])}catch{}
  }
  if(id==='compare'){
    const n=Number(params.get('step'))
    step.value=params.has('step')&&Number.isInteger(n)&&steps[pair]?.[n]?n:pair==='picking'?2:0
  }
}
function selectPair(e){
  if(e.target.id==='pair'&&Object.hasOwn(examples,e.target.value))router.go(route('compare:'+e.target.value))
}
function refreshToc(){
  toc.value=[...reading.value.querySelectorAll('h2[id]')].map(el=>({id:el.id,name:el.textContent}))
}
async function click(e){
  const el=e.target.closest('button')
  if(!el)return
  const d=el.dataset
  if('lang' in d){
    const url=new URL(location.href),k=keys[+d.lang], origin=document.getElementById('panel').getBoundingClientRect().top
    url.searchParams.set('lang',k)
    if(location.href!==url.href)history.pushState({...history.state},'',url)
    sync()
    await nextTick()
    scrollBy(0,document.getElementById('panel').getBoundingClientRect().top-origin)
    document.getElementById('lang-'+k).focus({preventScroll:true})
  }else if('action' in d){
    const url=new URL(location.href)
    url.searchParams.set('step',d.action)
    history.replaceState(history.state,'',url)
    sync()
    await nextTick()
    reading.value.querySelector('[data-action][aria-pressed=true]')?.focus({preventScroll:true})
  }else if('frame' in d&&!el.closest('.lab')){
    const fig=el.closest('figure')
    fig.querySelectorAll('.visual').forEach((v,i)=>v.hidden=i!==Number(d.frame))
    fig.querySelectorAll('[data-frame]').forEach(a=>a.setAttribute('aria-pressed',String(a===el)))
  }else if(el.classList.contains('copy')){
    const pre=el.closest('.codebox').querySelector('pre')
    try{await navigator.clipboard.writeText(pre.textContent);el.textContent=en?'Copied':'已复制'}
    catch{
      const range=document.createRange(),sel=getSelection()
      range.selectNodeContents(pre)
      sel.removeAllRanges()
      sel.addRange(range)
      el.textContent=document.execCommand('copy')?(en?'Copied':'已复制'):(en?'Selected. Copy the text.':'已选中，请复制')
    }
    setTimeout(()=>{el.textContent=en?'Copy':'复制'},1600)
  }
}
function close(e){if(e.key==='Escape')menu.value=false}
function legacy(){
  if(id!=='browse')return false
  const [slug,s]=location.hash.slice(1).split('/')
  const [topic,p,n]=slug.split(':')
  if(!Object.hasOwn(entries,topic)&&!Object.hasOwn(details,topic))return false
  const key=topic==='compare'&&Object.hasOwn(examples,p)?'compare:'+p:topic
  const url=new URL(route(key+(s&&/^[a-z]+$/.test(s)?'/'+s:'')),location.origin)
  url.search=location.search
  if(n&&/^[0-9]$/.test(n))url.searchParams.set('step',n)
  location.replace(url.href)
  return true
}
onMounted(async()=>{
  if(legacy())return
  sync()
  window.addEventListener('keydown',close)
  window.addEventListener('popstate',sync)
  window.addEventListener('hashchange',legacy)
  await nextTick()
  if(!reading.value)return
  refreshToc()
  const item=side.value.querySelector('.current')
  if(item?.offsetParent && item.getBoundingClientRect().bottom>innerHeight)side.value.scrollTop+=item.getBoundingClientRect().top-160
  const anchor=document.getElementById(location.hash.slice(1))
  if(anchor&&reading.value.contains(anchor)){
    // Reserve the correct offset even when an earlier screenshot finishes loading late.
    await Promise.allSettled([...reading.value.querySelectorAll('img')].map(img=>img.decode()))
    if(anchor.isConnected && location.hash==='#'+anchor.id)anchor.scrollIntoView()
  }
})
onBeforeUnmount(()=>{
  window.removeEventListener('keydown',close)
  window.removeEventListener('popstate',sync)
  window.removeEventListener('hashchange',legacy)
})
</script>
<template>
<div class="reader">
  <div :class="{wide}">
    <header>
      <button id="menu" aria-controls="side" :aria-expanded="menu" @click="menu=!menu">{{en?'Menu':'目录'}}</button>
      <a class="logo" :href="home"><img :src="base+'media/brand.png'" alt="">FrameViz</a>
      <span class="v">{{ version }}</span>
      <small><a :href="route('browse')">{{en?'Tutorials':'教程'}}</a><a class="compare-top" :href="route('compare')">{{en?'Python and C++':'Python 与 C++'}}</a><a :href="home+'api/'">API</a><LanguageLink/></small>
      <a :href="'https://github.com/qqfly/frameviz/tree/v'+version" target="_blank" rel="noreferrer">GitHub ↗</a>
    </header>
    <aside ref="side" id="side" :class="{open:menu}">
      <input v-model="query" id="search" type="search" :aria-label="en?'Find examples or APIs':'搜索目录'" :placeholder="en?'Examples or APIs':'搜索示例或 API'" >
      <div id="groups" v-html="navigation" @click="$event.target.closest('a') && (menu=false)"></div>
    </aside>
    <main>
      <article id="page" ref="reading" @click="click" @change="selectPair">
        <template v-for="(block,i) in blocks" :key="i">
          <OfflineDemo v-if="block.offline" :en="en" :src="base+'downloads/lesson.html'"><div v-html="block.html"></div></OfflineDemo>
          <LiveDemo v-else-if="block.live" :kind="id==='connect'?'picking':id" :en="en">
            <FramePlayer v-if="block.player" :model="block.player"/>
            <div v-else v-html="block.html"></div>
          </LiveDemo>
          <FramePlayer v-else-if="block.player"  :model="block.player"/>
          <DebugArticle v-else-if="block.component==='debug'" :topic="id" :en="en" :lang="lang"/>
          <div v-else-if="block.component==='languages'" id="panel" v-html="panel"></div>
          <div v-else-if="block.component==='steps'" v-html="paired"></div>
          <div v-else-if="block.html" v-html="block.html"></div>
        </template>
        <p v-if="follow" class="case-link"><a :href="route(follow,keys[lang])">{{en?'Try it in 3D':'调试案例'}} · {{entries[follow][en?0:1]}} →</a></p>
        <LiveLinks v-if="id==='browse'"/>
        <section v-if="also.length" class="ref-chips">
          <a :href="home+'api/'">API →</a>
          <a v-for="a in also" :key="a.key" :href="home+'api/'+a.key+'/'">{{(lang===1||id==='cpp')&&cppName(a)?cppName(a):a.py?a.tag:cppName(a)||a.tag}}</a>
        </section>
      </article>
      <FigureZoom :en="en"/>
      <nav id="toc" :aria-label="en?'On this page':'本页内容'"><b>{{en?'On this page':'本页内容'}}</b><a v-for="item in toc" :key="item.id" :href="'#'+item.id">{{item.name}}</a></nav>
    </main>
  </div>
</div>
</template>
