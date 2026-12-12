<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import site from '../../../site.json'
const props=defineProps({en:Boolean})
const container=ref(),frame=ref(),active=ref(false),failed=ref(false),key=ref(0)
const src=site.base+'downloads/play.html'
let observer,watcher,inView=false,button,started=false,resume=false
// Use the exported page's own controls. Never start a second animation clock.
function sync(){
  if(!button||!button.isConnected)return
  const playing=button.textContent==='Pause'
  if(!inView||document.hidden){
    if(playing){button.click();resume=true}
    return
  }
  if((!started||resume)&&!playing&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches)button.click()
  started=true
  resume=false
}
function check(event){
  watcher?.disconnect()
  const doc=event.target.contentDocument
  const player=doc?.getElementById('player')
  button=doc?.getElementById('play')
  if(!button||!player||!doc.querySelector('#viewer canvas')){failed.value=true;return}
  function run(){
    if(player.hidden)return
    watcher?.disconnect()
    sync()
  }
  if(player.hidden){
    watcher=new MutationObserver(run)
    watcher.observe(player,{attributes:true,attributeFilter:['hidden']})
  }else run()
}
function reset(){
  watcher?.disconnect()
  button=null
  resume=false
  started=true
  failed.value=false
  key.value++
}
onMounted(()=>{
  observer=new IntersectionObserver(([entry])=>{
    inView=entry.isIntersecting&&entry.intersectionRatio>=.18
    if(entry.isIntersecting)active.value=true
    sync()
  },{threshold:[0,.18]})
  observer.observe(container.value)
  document.addEventListener('visibilitychange',sync)
})
onBeforeUnmount(()=>{
  observer?.disconnect()
  watcher?.disconnect()
  document.removeEventListener('visibilitychange',sync)
})
</script>
<template>
<figure class="offline" ref="container">
  <div id="playerBox">
    <iframe v-if="active&&!failed" :key="key" :src="src" @load="check" @error="failed=true"
      :title="en?'Trajectory and coordinate frames':'轨迹与坐标系动画'"></iframe>
    <img v-else :src="site.base+'media/trajectory.png'" :alt="en?'The fifth Z axis points down':'第五个坐标系的 Z 轴朝下'">
  </div>
  <figcaption>
    <span id="status">{{failed?(en?'Static preview':'静态预览'):(en?'Drag to orbit · Scroll to zoom':'拖动旋转 · 滚轮缩放')}}</span>
    <button id="reload" @click="reset">{{en?'Reset':'重置'}}</button>
    <a :href="src" target="_blank" rel="noopener">{{en?'Open separately':'单独打开'}} ↗</a>
  </figcaption>
</figure>
</template>
<style>
#playerBox img{display:block;width:100%;object-fit:contain;aspect-ratio:1.55;min-height:255px}
</style>
