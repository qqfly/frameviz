<script setup>
import { computed, ref } from 'vue'
import picks from '../../../content/picks.json'
import site from '../../../site.json'
const step=ref(0), first=ref(4), selected=ref(4)
const before=computed(()=>picks[0][first.value])
const after=computed(()=>picks[1][first.value])
const points=computed(()=>picks[step.value?1:0])
const active=computed(()=>points.value[selected.value])
const matched=computed(()=>step.value===2 && first.value===selected.value)
const hint=computed(()=>{
  if(!step.value)return '已选 '+first.value+' 号点，点蓝点可改选。'
  if(step.value===1)return '点云移动了。再点一次橙色的点。'
  if(matched.value)return '索引仍是 '+first.value+'，世界坐标 X 从 '+before.value.hit[0]+' 变成了 '+after.value.hit[0]+'。'
  return '这次选了点 '+selected.value+'。试试刚才的点 '+first.value+'。'
})
function reset(){first.value=selected.value=4;step.value=0}
function select(i){
  selected.value=i
  if(!step.value)first.value=i
  else step.value=2
}
function advance(){
  if(!step.value)step.value=1
  else if(matched.value)reset()
  else select(first.value)
}
const coords=p=>({left:p.x+'%',top:p.y+'%'})
</script>
<template>
<div class="workbench">
  <div class="bar"><strong><svg aria-hidden="true" viewBox="0 0 22 22"><path d="m11 2 8 4.5v9L11 20l-8-4.5v-9zM3 6.5l8 4.5 8-4.5M11 11v9"/></svg>C++ 画的点云，Python 接着调。</strong><span class="faint">实测回放</span><button id="reset" @click="reset"><span aria-hidden="true">↺</span> 重置</button></div>
  <div class="stage">
    <div id="cloud" aria-label="九点阵，点选任意蓝点" role="group" :class="{moved:step>0}">
      <img id="still" :src="site.base+'media/points0.png'" width="1120" height="696" alt="C++ 画出九个蓝点">
      <img id="shifted" :src="site.base+'media/points1.png'" width="1120" height="696" alt="">
      <svg id="path" viewBox="0 0 560 348" aria-hidden="true">
        <line id="trace" stroke="currentColor" stroke-width="2" stroke-dasharray="5 5" :x1="before.x*5.6" :y1="before.y*3.48" :x2="after.x*5.6" :y2="after.y*3.48"/>
        <circle r="9" fill="white" stroke="currentColor" stroke-width="2" id="was" :cx="before.x*5.6" :cy="before.y*3.48"/>
      </svg>
      <div id="dots"><button v-for="p in points" :key="p.i" :style="coords(p)" :aria-label="'点 '+p.i" :aria-pressed="p.i===selected" :title="'Point '+p.i+'  ['+p.hit.join(', ')+']'" @click="select(p.i)"></button></div>
      <span id="tag" :style="coords(active)" aria-hidden="true">{{ selected }}</span>
    </div>
    <div class="terminal">
      <section><div class="cap"><b>C++</b><span>第一次点选</span></div><code id="row0">Point {{ first }}<br>hit = [<i>{{ before.hit[0] }}</i>,{{ before.hit.slice(1).join(',') }}]</code></section>
      <section id="pylog" :class="{moving:step>0}"><div class="cap"><b>Python</b><span id="cmdtitle">{{ step?'整片点云已平移':'接入同一视图' }}</span></div><code>viz = fv.connect()</code><code class="shiftcmd">viz.set_transform(cloud,<br>    position=[<i>1</i>, 0, 0])</code></section>
      <section id="hit"><div class="cap"><b>C++</b><span>再次点选</span></div><code id="row1"><template v-if="step===2">Point {{ selected }}<br>hit = [<i>{{ active.hit[0] }}</i>,{{ active.hit.slice(1).join(',') }}]</template><span v-else class="pending">{{ step?'等待点选':'等待平移' }}…</span></code></section>
    </div>
  </div>
  <div class="control"><span id="hint" aria-live="polite">{{ hint }}</span><button class="advance" id="next" @click="advance">{{ !step?'用 Python 平移 →':matched?'再试一次 ↺':'点选 '+first+' 号点' }}</button></div>
</div>
</template>
