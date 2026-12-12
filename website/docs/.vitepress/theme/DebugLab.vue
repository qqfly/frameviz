<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {useData} from 'vitepress'
import site from '../../../site.json'
import {inspect,contact,candidates,samples,peak} from './debugMath.js'
import './debug.css'
const props=defineProps({topic:String})
const en=!!useData().frontmatter.value.en
const t=(z,e)=>en?e:z
const mini=!props.topic
const topics=['coordinate_mismatch','collision_geometry','trajectory_error']
const tabs=[t('坐标系','Frames'),t('碰撞检测','Collision'),t('轨迹误差','Trajectory')]
const questions=[
  t('双臂检测结果不一致','Table detection in two coordinate frames'),
  t('碰撞模型造成的误判','False positives in a collision model'),
  t('计划与实测轨迹的最大偏差','Peak tracking error')
]
const hints=[
  t('灰色为实际桌面，蓝框和橙框分别表示左臂和右臂的检测范围。','The outlines show where each arm expects the gray table.'),
  t('18 号位置存在间隙。显示碰撞模型，检查提手下方的检测范围。','Show the collision model to inspect the gap above position #18.'),
  t('拖动时间滑条，比较同一采样时刻的计划高度与实测高度。','Drag the slider to compare heights at the same instant.')
]
const pose=value=>position(value)+' / '+Math.round(value[3]*180/Math.PI)+'°'
const start=props.topic||topics[0]
const topic=ref(start),active=computed(()=>topics.indexOf(topic.value))
const arm=computed(()=>active.value===0),basket=computed(()=>active.value===1)
const base=site.base+(en?'':'zh/')
const label=[t('左臂','Left'),t('右臂','Right')]
const refViews=[t('俯视','Top'),t('正视','Front'),t('正视','Front')]
const convert=ref(-1),index=ref(1),filled=ref(true),overlay=ref(false),picking=ref(false),i=ref(20)
const alternate=ref(false),reading=ref(false)
const rows=computed(()=>inspect(convert.value))
const contacts=computed(()=>candidates.map(c=>contact(c[1],filled.value)))
const current=computed(()=>samples[i.value])
const state=computed(()=>({rows:rows.value,contacts:contacts.value,index:index.value,filled:filled.value,overlay:overlay.value,picking:picking.value,i:i.value}))
const mm=v=>(v*1000).toFixed(1)
const position=a=>'['+a.slice(0,3).map(x=>Number(x.toFixed(3))).join(', ')+']'
const reason=k=>({clear:t('无碰撞','Clear'),plug:t('开口处碰撞','Opening'),right:t('右壁碰撞','Right wall')})[k]
const verdict=hit=>hit?t('命中','Hit'):t('漏检','Miss')
const parameters=computed(()=>{
  const params=new URLSearchParams()
  if(arm.value){
    if(convert.value!==-1)params.set('convert',['left','right'][convert.value])
    if(reading.value)params.set('measure','1')
  }else if(basket.value){
    params.set('id',candidates[index.value][0])
    if(!filled.value)params.set('open','1')
    if(overlay.value)params.set('model','1')
  }else params.set('sample',i.value)
  return params
})
const detail=computed(()=>base+'docs/'+topic.value+'/'+(parameters.value.size?'?'+parameters.value:''))
// A lesson link carries the selected input through reloads and locale switches.
if(!mini)watch(parameters,params=>{
  const url=new URL(location.href)
  for(const key of ['convert','measure','id','open','model','sample'])url.searchParams.delete(key)
  for(const [key,value] of params)url.searchParams.set(key,value)
  if(url.href!==location.href)history.replaceState(history.state,'',url)
})
const panel=ref(),mount=ref(),ready=ref(false),failed=ref(false)
let renderer,observer,visible=false,version=0
function choose(id){index.value=id;picking.value=false}
function reset(){
  convert.value=-1;index.value=1;filled.value=true;overlay.value=false;picking.value=false
  i.value=20;alternate.value=false;reading.value=false
  renderer?.camera(false)
}
function camera(){alternate.value=!alternate.value;renderer?.camera(alternate.value)}
function cleanup(){
  version++
  renderer?.dispose()
  renderer=null
  ready.value=false
}
function fail(){
  cleanup()
  failed.value=true
  picking.value=false
}
async function load(){
  if(!visible||failed.value||!mount.value)return
  if(renderer){renderer.draw();return}
  const token=++version
  try{
    const {mountDebug}=await import('./debugScene.js')
    if(token!==version||!visible||!mount.value)return
    renderer=mountDebug(mount.value,topic.value,choose,fail)
    renderer.apply(state.value)
    ready.value=true
  }catch(err){console.warn('Debug view unavailable',err);fail()}
}
async function select(key){
  if(key===topic.value)return
  cleanup()
  topic.value=key
  failed.value=false
  reset()
  await nextTick()
  load()
}
watch(state,value=>renderer?.apply(value))
onMounted(()=>{
  if(!mini){
    const params=new URLSearchParams(location.search)
    convert.value=['left','right'].indexOf(params.get('convert'))
    reading.value=params.get('measure')==='1'
    const n=candidates.findIndex(c=>String(c[0])===params.get('id'))
    if(n>=0)index.value=n
    filled.value=params.get('open')!=='1'
    overlay.value=params.get('model')==='1'
    if(/^(?:[0-9]|[1-7][0-9]|80)$/.test(params.get('sample')))i.value=Number(params.get('sample'))
  }
  observer=new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting
    if(visible)load()
    else renderer?.stop()
  },{rootMargin:'100px'})
  observer.observe(panel.value)
})
onBeforeUnmount(()=>{observer?.disconnect();cleanup()})
</script>

<template>
<section class="lab-debug" :class="{compact:mini}" :data-case="topic" :data-ready="ready" ref="panel" :id="mini?'debug':'live'" :aria-label="t('算法调试示例','Debugging example')">
  <div class="db-top">
    <div v-if="mini" class="db-tabs">
      <button v-for="(item,n) in topics" :key="item" :data-case-tab="item" :aria-pressed="topic===item" @click="select(item)">{{tabs[n]}}</button>
    </div>
    <strong v-else>{{t('交互演示','Interactive example')}} <small>· {{t('合成数据，浏览器本地计算','Synthetic data, computed in your browser')}}</small></strong>
    <button data-case-reset @click="reset">↺ {{t('重置','Reset')}}</button>
  </div>
  <div class="db-stage">
    <div v-show="!failed" ref="mount" style="position:absolute" class="db-mount"></div>
    <div v-if="!ready" class="db-cover">
      <img :src="site.base+'results/debug-'+topic+'.png'" :alt="questions[active]">
    </div>
    <div v-if="mini" class="db-question">{{questions[active]}}<small>{{hints[active]}}</small></div>
    <div v-if="ready" class="db-view">
      <button data-camera @click="camera">{{alternate?t('斜视','Oblique'):refViews[active]}}</button>
    </div>
    <div v-else-if="failed" class="db-fallback">{{t('初始画面 · 下方数值仍可计算','Initial view · controls update the numbers below')}}</div>
  </div>
  <div class="db-interact">
    <template v-if="arm">
      <div class="db-values" aria-live="polite">
        <div v-for="(row,n) in rows" :key="n" :data-arm="n">
          <span :class="n?'db-orange':'db-blue'">{{label[n]}}</span>
          <b :class="row.hit?'db-good':'db-bad'">{{verdict(row.hit)}}</b>
          <small v-if="reading">{{row.mm.toFixed(2)}} mm · {{Math.round(row.degrees)}}°</small>
        </div>
        <button class="db-read" :aria-expanded="reading" data-measure @click="reading=!reading">{{reading?t('收起偏差','Hide'):t('测量偏差','Measure')}}</button>
      </div>
      <div class="db-actions">
        <span>{{t('世界坐标转基座坐标','Convert world to base for')}}</span>
        <div class="db-choice">
          <button v-for="(s,n) in [t('不转换','Neither'),t('仅左侧','Left'),t('仅右侧','Right')]" :key="s" :data-convert="n-1" :aria-pressed="convert===n-1" @click="convert=n-1">{{s}}</button>
        </div>
      </div>
      <div v-if="reading&&!mini" class="db-snapshot">
        <p>{{t('桌面中心（米）和绕 Z 轴的转角。参考桌面的世界位姿为','Table center in meters and yaw about Z. Reference pose in world coordinates')}} <code>[0, 0.2, 0.46] / 10°</code></p>
        <div v-for="(row,n) in rows" :key="n" class="db-pose">
          <b :class="n?'db-orange':'db-blue'">{{label[n]}}</b>
          <div><span>{{t('相对基座','In base frame')}}</span><code>{{pose(row.local)}}</code></div>
          <div><span>{{t('相对世界','In world frame')}}</span><code>{{pose(row.position)}}</code></div>
        </div>
      </div>
    </template>
    <template v-else-if="basket">
      <div class="db-candidates">
        <button v-for="([id],j) in candidates" :key="id" :aria-pressed="index===j" :data-candidate="id" @click="choose(j)">
          #{{id}} <b :class="contacts[j]==='clear'?'db-good':'db-bad'">{{reason(contacts[j])}}</b>
        </button>
      </div>
      <div class="db-actions db-models">
        <label><input type="checkbox" data-model v-model="overlay" :disabled="!ready||picking"> {{t('显示碰撞模型','Show collision model')}}</label>
        <div class="db-choice" role="group" :aria-label="t('提手下方的碰撞几何','Collision geometry under the handle')">
          <button v-for="(name,n) in [t('封闭开口','Closed'),t('保留开口','Open')]" :key="n" :data-geometry="n?'open':'closed'" :aria-pressed="filled===(n===0)" @click="filled=n===0;picking=false">{{name}}</button>
        </div>
        <button data-isolate :disabled="!ready" :aria-pressed="picking" @click="picking=!picking">{{picking?t('退出点选','Exit picking'):t('点选候选位置','Pick a point')}}</button>
      </div>
      <div v-if="overlay&&!picking&&ready" class="db-explain">{{filled?t('橙色区域为简化模型额外覆盖的空间。','Orange marks the extra volume in the closed model.'):t('碰撞模型保留了提手下方的开口。','The collision model leaves the opening clear.')}}</div>
      <div v-if="!mini" class="db-index" aria-live="polite">{{picking?t('选择一个候选点，查看对应的碰撞结果。','Select a candidate point to inspect its collision result.'):'point_index = '+index+'　→　ID '+candidates[index][0]+'　·　'+position(candidates[index][1])+' m'}}</div>
    </template>
    <template v-else>
      <div class="db-values">
        <div><span class="db-blue">{{t('计划','Plan')}}</span><b>{{mm(current.plan[2])}} mm</b></div>
        <div><span class="db-orange">{{t('测量','Measured')}}</span><b>{{mm(current.measured[2])}} mm</b></div>
        <output data-error>ΔZ +{{mm(current.delta)}} mm</output>
      </div>
      <div class="db-actions">
        <label for="debug-sample">{{t('采样点','Sample')}} #{{i}}</label>
        <input type="range" id="debug-sample" v-model.number="i" min="0" max="80" step="1">
        <button data-peak @click="i=peak.i">{{t('跳到峰值','Go to peak')}}</button>
      </div>
    </template>
  </div>
  <div class="db-foot">
    <small v-if="mini">{{t('合成数据 · 浏览器本地计算','Synthetic data · runs in your browser')}}</small>
    <a v-if="mini" :href="detail" data-detail>{{arm?t('用 Python 检查 C++ 场景','Inspect C++ from Python'):basket?t('检查碰撞模型','Inspect the model'):t('比较两条轨迹','Compare the paths')}} →</a>
    <small v-else-if="!failed">{{t('拖动画面转动视角，滚动鼠标滚轮或用双指缩放。','Drag to orbit. Scroll or pinch to zoom.')}}</small>
  </div>
</section>
</template>
