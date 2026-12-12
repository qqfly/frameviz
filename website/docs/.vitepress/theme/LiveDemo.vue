<script setup>
import { ref, reactive, onMounted, onBeforeUnmount } from 'vue'
const props=defineProps({kind:String,en:Boolean,home:Boolean})
const tr=(zh,en)=>props.en?en:zh
const kind=props.kind
const pose=x=>({pos:[x,0,.3],quat:[0,0,0,1]})
const initial=()=>({
  poses:{box:pose(-.6),sphere:pose(.6)},selected:'box',rotate:false,
  layer:'all',stride:1,size:5,count:1000,joined:false,slider:0,committed:0,
  boxPosition:[0,0,.5],yaw:0,color:'#ff6b6b',phase:0,playing:false,offset:0,pick:null,mode:'perspective',cx:525,end:[1,1,.5]})
const state=reactive(initial())
const panel=ref(), first=ref(), second=ref(), ready=ref(false), failed=ref(false)
const slider=kind==='scene_slider'
const pairs=kind==='target_trajectory'||slider
const axes=['X','Y','Z']
function axisChange(field,n,value){
  const next=[...state[field]]
  next[n]=Number(value)
  change({[field]:next})
}
const layers=[['all',tr('全部','All')],['sparse',tr('50 个点','50 points')],['dense',tr('2,000 个点','2,000 points')],['mesh',tr('只看网格','Meshes')]]
const hints={
  gizmo:tr('点方块或球，再拖动箭头。切换到旋转后，沿圆环拖动。','Select a shape and drag an arrow. Switch to Rotate and drag a ring.'),
  pcd_pointcloud:tr('颜色表示高度，蓝色最低，红色最高。将采样步长设为 10，观察点云的形状。','Blue marks the lowest points and red the highest. Set the stride to 10 and look at the shape of the cloud.'),
  pointcloud_mesh:tr('把点数从 50 增加到 2,000，再放大外圈。看似连成了线，其实没有画一条线段。','Switch from 50 to 2,000 points, then zoom in. The ring looks solid even though no lines connect the samples.'),
  scene_slider:tr('拖动滑块并停住，观察两个方块的位置。松手后，橙色方块才会跟上。','Drag the slider and pause before releasing it. When does the orange box catch up?'),
  picking:tr('点选一个蓝点，沿 X 轴平移点云，再次选中同一个点。','Pick a point, move the cloud along X, then pick the same point again.'),
  target_trajectory:tr('沿 Z 轴移动终点。斜视图里的轨迹随高度变化，俯视图里的投影保持不变。','Move the endpoint along Z. The curve changes height in the oblique view while its top projection stays fixed.'),
  instancing:tr('调整相位，观察方块从波峰到波谷的位置和颜色变化。','Scrub through the wave. At π the peaks become valleys.'),
  projection:tr('两个方块一样大。切换投影，比较它们在画面中的宽度。','Both cubes are the same size. Compare their widths as you change the projection.')
}
const choices=[['perspective',tr('透视','Perspective')],['orthographic',tr('正交','Orthographic')],['pinhole',tr('针孔内参','Pinhole')]]
const fmt=n=>Number(n.toFixed(2)).toString()
const vec=values=>'['+values.map(fmt).join(', ')+']'
let renderer,observer,visible=false,destroyed=false,pending=false
function cleanup(){
  renderer?.dispose()
  renderer=undefined
}
function fail(){
  if(destroyed)return
  failed.value=true
  ready.value=false
  cleanup()
}
async function load(){
  if(renderer){renderer.draw();return}
  if(!visible||pending||failed.value)return
  pending=true
  try{
    const {mountScene}=await import('./live.js')
    if(destroyed||!visible||!first.value)return
    renderer=mountScene(kind,pairs?[first.value,second.value]:[first.value],state,fail)
    ready.value=true
  }catch(error){console.warn("FrameViz 3D unavailable",error);fail()}
  finally{pending=false}
}
function change(values){
  Object.assign(state,values)
  renderer?.apply()
}
function reset(){
  Object.assign(state,initial())
  renderer?.reset()
}
function pause(){
  if(document.hidden)renderer?.stop()
}
onMounted(()=>{
  observer=new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting
    if(visible)load()
    else renderer?.stop()
  },{rootMargin:'120px'})
  observer.observe(panel.value)
  document.addEventListener('visibilitychange',pause)
})
onBeforeUnmount(()=>{
  destroyed=true
  observer?.disconnect()
  document.removeEventListener('visibilitychange',pause)
  cleanup()
})
</script>
<template>
<section :id="home?'home-'+kind:'live'" ref="panel"  class="fv-live" :data-kind="kind" :data-ready="ready" :aria-label="tr('交互式三维示例','Interactive 3D example')">
  <template v-if="!failed">
    <div class="live-head">
      <strong v-if="home">{{kind==='app_box'?tr('方块位姿与颜色','Box pose and color'):tr('轨迹终点','Path endpoint')}}</strong>
      <span v-else class="gesture-note">{{tr('拖动空白处旋转 · 滚轮或双指缩放','Drag to orbit · Scroll to zoom')}}</span>
      <button data-reset type="button" :disabled="!ready" @click="reset">↺ {{tr('重置','Reset')}}</button>
    </div>
    <div class="live-views" :class="{pairedViews:pairs}">
      <div class="live-surface"><div ref="first" class="mount"></div>
        <span v-if="pairs">{{slider?tr('连续更新','Continuous')+' · X = '+fmt(state.slider):tr('斜视图 · 拖动箭头','Side · drag an arrow')}}</span>
      </div>
      <div v-if="pairs" class="live-surface"><div ref="second" class="mount"></div><span>{{slider?tr('松手更新','On release')+' · X = '+fmt(state.committed):tr('俯视图','Top')}}</span></div>
      <div v-if="!ready" class="waiting" role="status">{{tr('载入三维图…','Loading 3D view…')}}</div>
    </div>
    <fieldset :disabled="!ready" class="live-tools" :class="{'axis-tools':kind==='target_trajectory'||kind==='app_box'}">
      <template v-if="kind==='picking'">
        <button data-shift @click="change({offset:1-state.offset})">{{state.offset?tr('移回原位','Move back'):tr('沿 X 平移 1','Move +1 on X')}}</button>
        <output class="live-data" aria-live="polite" v-if="state.pick">
          <b>#{{state.pick.index}}</b>　{{tr('输入坐标','Input')}} {{vec(state.pick.input)}}　{{tr('世界坐标','World')}} {{vec(state.pick.hit)}}
          <span v-if="state.pick.offset!==state.offset"> · {{tr('上次点选','last pick')}}</span>
        </output>
        <output v-else>{{tr('点云偏移','Cloud offset')}}　X = {{state.offset}}</output>
      </template>
      <template v-else-if="kind==='gizmo'">
        <div class="live-tabs">
          <button v-for="obj in ['box','sphere']" :key="obj" :data-object="obj" :aria-pressed="state.selected===obj" @click="change({selected:obj})">{{obj==='box'?tr('方块','Box'):tr('球','Sphere')}}</button>
        </div>
        <div class="live-tabs">
          <button data-translate :aria-pressed="!state.rotate" @click="change({rotate:false})">{{tr('平移','Move')}}</button>
          <button data-rotate :aria-pressed="state.rotate" @click="change({rotate:true})">{{tr('旋转','Rotate')}}</button>
        </div>
        <output class="live-data">{{tr('位置','Position')}} {{vec(state.poses[state.selected].pos)}}<span v-if="state.rotate"> · xyzw {{vec(state.poses[state.selected].quat)}}</span></output>
      </template>
      <template v-else-if="kind==='pcd_pointcloud'">
        <label for="stride">{{tr('采样步长','Stride')}}</label>
        <select id="stride" :value="state.stride" @change="change({stride:+$event.target.value})"><option v-for="v in [1,2,4,10]" :key="v">{{v}}</option></select>
        <output>{{state.count}}{{tr(' 个点',' points')}}</output>
        <label for="dot-size">{{tr('点大小','Point size')}}</label>
        <input id="dot-size" type="range" min="2" max="10" :value="state.size" @input="change({size:+$event.target.value})"><output>{{state.size}} px</output>
      </template>
      <template v-else-if="kind==='pointcloud_mesh'">
        <button v-for="[key,label] in layers" :key="key" :data-layer="key" :aria-pressed="key===state.layer" @click="change({layer:key})">{{label}}</button>
      </template>
      <template v-else-if="kind==='lines_indices'">
        <button data-join type="button" @click="change({joined:!state.joined})">{{state.joined?tr('断开 1–2','Remove 1–2'):tr('连接 1–2','Connect 1–2')}}</button>
        <output class="live-data">{{tr('绿色','Green')}} · {{state.joined?tr('省略 indices','indices omitted'):'indices = [[0, 1], [2, 3]]'}}</output>
      </template>
      <template v-else-if="slider">
        <label for="slider-x">Box X</label>
        <input id="slider-x" type="range" min="-2" max="2" step=".01" :value="state.slider" @input="change({slider:+$event.target.value})" @change="change({committed:+$event.target.value})">
        <output class="live-data">{{state.slider.toFixed(2)}}</output>
      </template>
      <template v-else-if="kind==='target_trajectory'">
        <label v-for="(axis,n) in axes" :key="axis" class="axis">
          <b>{{axis}}</b>
          <input :id="'move-'+axis.toLowerCase()" type="range" :min="Math.min([.2,0,0][n],state.end[n])" :max="Math.max([1.8,1.45,1][n],state.end[n])" step=".01" :value="state.end[n]" @input="axisChange('end',n,$event.target.value)">
          <span>{{state.end[n].toFixed(2)}}</span>
        </label>
        <output class="live-data">{{vec(state.end)}}</output>
      </template>
      <template v-else-if="kind==='app_box'">
        <label v-for="(axis,n) in axes" :key="axis" class="axis">
          <b>{{axis}}</b>
          <input :id="'box-'+axis.toLowerCase()" type="range" :min="n===2?0:-3" max="3" step=".1" :value="state.boxPosition[n]" @input="axisChange('boxPosition',n,$event.target.value)">
          <span>{{state.boxPosition[n].toFixed(1)}}</span>
        </label>
        <label class="axis yaw">{{tr('绕 Z 轴旋转','Rotate about Z')}}<input id="box-yaw" type="range" min="-180" max="180" step="5" :value="state.yaw" @input="change({yaw:+$event.target.value})"><span>{{state.yaw}}°</span></label>
        <label class="box-color">{{tr('颜色','Color')}}<input id="box-color" type="color" :value="state.color" @input="change({color:$event.target.value})"></label>
      </template>
      <template v-else-if="kind==='instancing'">
        <button data-animate :aria-pressed="state.playing" @click="state.playing=!state.playing;renderer?.draw()">{{state.playing?tr('暂停','Pause'):tr('播放','Play')}}</button>
        <label for="phase">{{tr('相位','Phase')}}</label>
        <input id="phase" type="range" min="0" max="2" step=".01" :value="state.phase" @input="change({phase:+$event.target.value,playing:false})">
        <output class="live-data">{{state.phase.toFixed(2)}}π</output>
      </template>
      <template v-else>
        <button v-for="[id,label] in choices" :key="id" :data-projection="id" :aria-pressed="id===state.mode" @click="change({mode:id})">{{label}}</button>
        <template v-if="state.mode==='pinhole'">
          <label for="principal">cx</label>
          <input id="principal" type="range" min="375" max="525" step="1" :value="state.cx" @input="change({cx:+$event.target.value})">
          <output class="live-data">{{state.cx}} px</output>
        </template>
        <output v-else class="live-data">{{state.mode==='perspective'?'fov = 38°':'ortho_height = 2.7'}}</output>
      </template>
    </fieldset>
    <div class="live-note">
      <span v-if="home" class="gesture-note">{{tr('拖动空白处旋转视角，用滚轮或双指缩放。','Drag the background to orbit. Scroll or pinch to zoom.')}}</span>
      <span v-else-if="kind==='lines_indices'" aria-live="polite">{{state.joined
        ?tr('两组点都按 0 → 1 → 2 → 3 连线。现在绿线也跨过了采样缺口。','Both paths now run from 0 → 1 → 2 → 3, drawing a line across the gap.')
        :tr('左侧的绿线只连接 0–1 和 2–3，保留了采样缺口。红线按顺序连接全部四个点。','The green path skips 1–2. The red path connects all four vertices, bridging the gap.')}}</span>
      <span v-else-if="kind==='pcd_pointcloud' && state.stride===10">{{tr('保留的 100 个点都在 X = 0 的平面内。旋转视角，从侧面观察。','All 100 remaining points lie in the X = 0 plane. Orbit to see it edge-on.')}}</span>
      <span v-else-if="kind==='picking' && state.pick">{{state.pick.offset!==state.offset
        ?tr('再次选中同一个点，对比它的索引和世界坐标。','Pick the same point again to compare its index and world coordinates.')
        :tr('索引从 0 开始。选中的点对应输入数组的第 ','Indices start at 0. This point is in row ')+(state.pick.index+1)+tr(' 行。',' of the input array.')}}</span>
      <span v-else>{{hints[kind]}}</span>
    </div>
  </template>
  <div v-else class="live-stills">
    <p role="status">{{tr('当前浏览器无法加载三维视图，以下为示例截图。','The 3D view is unavailable. Showing screenshots from the example.')}}</p>
    <slot/>
  </div>
</section>
</template>
<style>
.reader .fv-live,.product .fv-live{--ink:#1d3656;scroll-margin-top:8px;margin:22px 0;border:1px solid #d8e2ec;overflow:hidden;border-radius:11px;background:white;color:var(--ink);font-size:14px}
.product .fv-live{min-width:0;margin:0}
.product .fv-live .live-stills img{max-width:100%;display:block}
.product .fv-live .live-surface{height:clamp(245px,20vw,305px)}
.product .fv-live .live-head{padding:7px 12px}
.product .fv-live .live-head strong{font-size:14px}
.fv-live .live-tools.axis-tools{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px 22px}
.axis-tools .axis,.axis-tools .box-color{display:flex;align-items:center;gap:9px;font-size:13px}
.axis-tools .axis b{font-size:14px}
.axis-tools .axis:nth-child(1) b{color:#b7372a}
.axis-tools .axis:nth-child(2) b{color:#087955}
.axis-tools .axis:nth-child(3) b{color:#165ec4}
.fv-live .axis-tools .axis input{min-width:30px;width:100%;height:24px}
.axis-tools .axis span{min-width:4ch;text-align:right;font:13px ui-monospace,monospace}
.axis-tools .yaw{grid-column:span 2;white-space:nowrap}
.axis-tools .box-color{justify-content:flex-end}
.axis-tools #box-color{height:28px;width:55%;border:1px solid #dee6ee;cursor:pointer;border-radius:4px;background:white}
.fv-live .axis-tools output{grid-column:1/-1}
.product .fv-live .axis-tools output{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
@media(max-width:650px){
 .fv-live .live-tools.axis-tools{grid-template-columns:minmax(0,1fr);gap:5px}
 .axis-tools .yaw{grid-column:auto}
 .axis-tools .box-color{justify-content:flex-start}
 .axis-tools #box-color{width:64px}
 .product .fv-live .pairedViews .live-surface{height:220px}
}
.fv-live .live-head,.fv-live .live-tools,.fv-live .live-tabs{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.fv-live .live-head{justify-content:space-between;padding:10px 13px;border-bottom:1px solid #dfe8f1}
.fv-live .live-tools{min-width:0;margin:0;padding:12px 16px;border:0;border-top:1px solid #dfe8f1;gap:10px}
.fv-live button{background:#edf3f9;color:#194773;border:1px solid transparent;padding:6px 11px;font:600 13px/1.4 system-ui;cursor:pointer;border-radius:6px}
.fv-live button[aria-pressed=true],.fv-live [data-shift],.fv-live [data-animate],.fv-live [data-join]{color:#fff;background:#1559c8}
.fv-live button:hover{border-color:#598adb}
.fv-live button:disabled{opacity:.55}
.fv-live [data-reset]{color:#445f79;background:transparent}
.fv-live .live-views,.fv-live .live-surface{position:relative;background:#f7fafc}
.fv-live .live-views.pairedViews{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1px;background:#dbe5ef}
.fv-live .live-surface{height:clamp(255px,35vw,388px);overflow:hidden;isolation:isolate}
.fv-live .pairedViews .live-surface{height:clamp(209px,24vw,314px)}
.fv-live[data-kind=projection] .live-surface{aspect-ratio:900/410;height:auto}
.fv-live[data-kind=lines_indices] .live-surface{height:clamp(135px,19vw,236px)}
.fv-live[data-kind=scene_slider] .live-surface{height:clamp(158px,17vw,220px)}
.fv-live select{border:1px solid #abc0d4;border-radius:5px;background:white;color:inherit;padding:5px 10px;appearance:auto}
.fv-live[data-kind=gizmo] .live-tabs+.live-tabs{border-left:1px solid #c5d3e1;padding-left:10px}
.fv-live .live-views .live-surface>span{font-variant-numeric:tabular-nums}
.fv-live .mount{position:relative;width:100%;height:100%;touch-action:none}
.fv-live .mount [hidden]{display:none!important}
.fv-live .mount canvas{touch-action:none;cursor:grab}
.fv-live .mount canvas:active{cursor:grabbing}
.fv-live[data-kind=picking] .mount canvas{cursor:crosshair}
.fv-live .live-surface>span{position:absolute;top:7px;left:10px;font-size:12px;pointer-events:none;padding:2px 7px;background:#ffffffda;border-radius:5px}
.fv-live .waiting{position:absolute;inset:0;display:grid;place-items:center;background:#f7fafc}
.fv-live input[type=range]{min-width:95px;flex:1;accent-color:#1757c1;cursor:pointer;margin:0}
.fv-live .live-data{font:13px/1.7 ui-monospace,monospace;overflow-wrap:anywhere}
.fv-live .gesture-note{display:block;font-size:12px;color:#54697e;margin-top:3px}
.fv-live .live-data b{color:#1657bc}
.fv-live .live-note,.fv-live .live-stills>p{color:#52677c;padding:0 16px 13px;line-height:1.6}
.fv-live .live-stills>p{margin:0;padding:12px 16px}
.fv-live .live-head .gesture-note{margin:0;flex:1;min-width:0;line-height:1.5}
.fv-live[data-kind=lines_indices] .mount .label{pointer-events:none;font-weight:600;line-height:1}
.fv-live[data-kind=lines_indices] [data-join]{min-width:98px}
@media(max-width:445px){.fv-live[data-kind=lines_indices] output{flex-basis:100%}}
.fv-live .live-stills figure.preview{margin:0;border:none;border-radius:0}
.fv-live .live-stills .preview>figcaption{margin:0;padding:10px 16px}
.fv-live .live-stills .preview .visual{border-radius:0}
@media(max-width:620px){.fv-live .live-views.pairedViews{grid-template-columns:1fr}.fv-live .live-tools,.fv-live .live-head{padding:9px;gap:6px}.fv-live .live-tabs{gap:5px}.fv-live button{padding:7px;font-size:12px}.fv-live .live-note{font-size:13px;padding:2px 10px 12px}.fv-live .live-data{font-size:12px}}
</style>
