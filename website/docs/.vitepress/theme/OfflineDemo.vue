<script setup>
import { ref, onMounted } from 'vue'
defineProps({src:String,en:Boolean})
const mounted=ref(false), failed=ref(false), ready=ref(false)
onMounted(()=>{mounted.value=true})
function check(e) {
  // The embedded document is the downloadable export, served from the same origin.
  ready.value=!!e.target.contentDocument?.querySelector('#viewer canvas')
  failed.value=!ready.value
}
</script>
<template>
<section id="live" class="fv-live" data-kind="export_html" :data-ready="ready">
  <div class="live-head">
    <strong>lesson.html</strong>
    <a :href="src" target="_blank" rel="noopener">{{en?'Open':'单独打开'}} ↗</a>
    <a :href="src" download>{{en?'Download':'下载'}} ↓</a>
  </div>
  <template v-if="!failed">
    <iframe v-if="mounted" class="fv-offline" :title="en?'Exported box animation':'导出的方块动画'" :src="src" loading="lazy" @load="check" @error="failed=true"/>
    <div v-else class="fv-offline"></div>
    <div class="live-note">{{en?'Press Play, then drag to a top view to trace the box’s path.':'点击 Play 播放动画，拖动视图至俯视角度，观察方块的运动轨迹。'}}</div>
  </template>
  <div v-else class="live-stills">
    <p role="status">{{en?'The animation could not load. Try opening the file in a new tab.':'动画加载失败，可单独打开文件查看。'}}</p>
    <slot/>
  </div>
</section>
</template>
<style>
.fv-live .fv-offline{display:block;width:100%;height:clamp(280px,39vw,420px);border:0;margin:0 0 12px}
.fv-live[data-kind=export_html] .live-head strong{margin-right:auto;font:600 13px ui-monospace,monospace}
.fv-live[data-kind=export_html] .live-head a{font-size:13px;margin-left:6px}
</style>
