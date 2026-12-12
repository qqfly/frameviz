<script setup>
import { computed,ref,onMounted } from 'vue'
import LanguageLink from './LanguageLink.vue'
import site from '../../../site.json'
import { items,groups,all,label,cppName,version,matches } from './reference.js'
import catalog from '../../../content/reference.json'
import examples from '../../../content/lessons.json'
import english from '../../../content/english.json'
const props=defineProps({method:String,en:Boolean})
const en=props.en,i=Number(en),home=site.base+(en?'':'zh/'),base=home+'api/',docs=home+'docs/'
const t=(z,e)=>en?e:z
const current=items[props.method]
const name=t('API 参考','API reference'), find=t('搜索方法、参数或事件','Find a method, argument or event')
const menu=ref(false),q=ref(''),side=ref(null)
const visible=computed(()=>Object.entries(groups).map(([k,title])=>[k,title[i],all.filter(item=>item.group===k&&matches(item,q.value))]).filter(g=>g[2].length))
const topic=current?.topic
const [pyLink,cppLink]=current?.direct||[]
const liveTopics=['picking','projection','instancing','target_trajectory','gizmo','pcd_pointcloud','lines_indices','pointcloud_mesh','scene_slider','export_html']
const fitsDemo=liveTopics.includes(topic)
const samples=(current?.snippets||[]).flatMap((key,id)=>key?[{
  name:key+(id?'.cpp':'.py'),code:catalog.snippets[key][id],lang:id?'C++':'Python'
}]:[])
const title=topic&&(en?english.topics[topic][0]:examples.groups.flatMap(g=>g[2]).find(e=>e[0]===topic)[1])
const source=x=>'https://github.com/qqfly/frameviz/blob/v'+version+'/'+x.path+'#L'+x.line
const using=(x)=>x.ts?'Vue':x.group==='event'?t('事件','Event'):[x.py?'Python':'',x.cpp.length?'C++':''].filter(Boolean).join(' · ')
const events={
 picked:['on_pick','point_index · point_world · handle','viz.on_pick(handler)','viz->onEvent("picked", handler);'],
 transformed:['on_transform','handle · world_transform.position','viz.on_transform(handler)','viz->onEvent("transformed", handler);'],
 widget_changed:['on_widget_change','value','viz.on_widget_change(widget_id, handler)','viz->onWidgetChange(widget_id, handler);'],
 viewer_status:['on_viewer_status','view_id · scene_id · ready','unsubscribe = viz.on_viewer_status(handler)','viz->onEvent("viewer_status", handler);']
}
const eventKey=Object.keys(events).find(k=>[k,events[k][0]].includes(props.method))
const event=events[eventKey]
const companion=eventKey===props.method?event?.[0]:eventKey
const related=all.filter(x=>x.key!==props.method && (x.topic===topic||x.key===companion||props.method==='on'&&x.group==='event'))
const sections=current?[
  [current.py?.prop?'Python · '+t('属性','property'):'Python',current.py?[current.py]:[]],
  ['C++',current.cpp],['Vue · TypeScript',current.ts?[current.ts]:[]]
].filter(s=>s[1].length):[]
onMounted(()=>{
  const el=side.value?.querySelector('a.current')
  if(el&&el.offsetParent&&el.getBoundingClientRect().bottom>innerHeight)side.value.scrollTop+=el.getBoundingClientRect().top-180
})
</script>
<template>
<div class="reader api-view" @keydown.esc="menu=false">
  <header>
    <button id="menu" aria-controls="side" :aria-expanded="menu" @click="menu=!menu">{{t('目录','Menu')}}</button>
    <a class="logo" :href="home"><img :src="site.base+'media/brand.png'" alt="">FrameViz</a>
    <span class="v">{{ version }}</span>
    <small><a :href="docs">{{t('教程','Tutorials')}}</a><a :href="base">API</a><LanguageLink/></small>
    <a href="https://github.com/qqfly/frameviz" target="_blank" rel="noreferrer">GitHub ↗</a>
  </header>
  <aside id="side" ref="side" :class="{open:menu}">
    <input v-model="q" id="search" type="search" :aria-label="find" :placeholder="t('查找 API','Search API')">
    <a class="top" :href="base">{{name}}</a>
    <div id="groups">
    <details v-for="[id,group,rows] in visible" :key="id" :open="!!q||id===(current?.group||'start')">
      <summary>{{group}}</summary>
      <a v-for="row in rows" :key="row.key" :class="{current:current===row}" :href="base+row.key+'/'">{{row.py?row.tag:cppName(row)||row.tag}}<span v-if="row.py&&cppName(row)&&row.tag!==cppName(row)"> · {{cppName(row)}}</span></a>
    </details>
    <p v-if="!visible.length">{{t('试试 onEvent 或 point_index。','Try onEvent or point_index.')}}</p>
    </div>
  </aside>
  <main>
    <article id="page" v-if="current">
      <div id="crumb"><a :href="base">{{name}}</a>　/　<a :href="base+'#group-'+current.group">{{groups[current.group][i]}}</a></div>
      <h1>{{label(current)}}</h1>
      <p class="intro">{{current.desc[i]}}</p>
      <div class="primary">
        <a v-if="pyLink" :href="docs+pyLink.topic+'/?lang=py'" :title="pyLink.method">{{t('Python 示例','Python example')}} →</a>
        <a v-if="cppLink" :href="docs+cppLink.topic+'/?lang=cpp'" :title="cppLink.method">{{t('C++ 示例','C++ example')}} →</a>
        <a v-if="pyLink && cppLink && pyLink.topic===cppLink.topic" :href="docs+'compare/'+pyLink.topic+'/'">{{t('并排对照','Compare')}} →</a>
        <a v-if="samples.length" href="#program">{{t('最小程序','Small program')}} ↓</a>
        <a v-if="fitsDemo" :href="docs+topic+'/#live'">{{t('动手试试','Try it in 3D')}} →</a>
        <a v-if="!pyLink&&!cppLink&&!fitsDemo" :href="docs+topic+'/'">{{t('相关教程','Related tutorial')}} →</a>
      </div>
      <template v-for="[section,declarations] in sections" :key="section">
        <h2 :id="section.split(' ')[0].replace('++','pp')">{{section}}</h2>
        <section v-for="x in declarations" :key="x.line" class="declaration">
          <div class="codebox">
            <div class="topline"><span>{{x.name||current.tag}}</span><a :href="source(x)" target="_blank" rel="noopener">{{t('源码','Source')}} ↗</a></div>
            <pre tabindex="0">{{x.sig}}</pre>
          </div>
          <p v-if="x.ret">{{x.prop?t('属性类型','Type'):t('返回值','Returns')}}　<code>{{x.ret}}</code></p>
        </section>
      </template>
      <template v-if="current.args.length">
        <h2 id="parameters">{{t('参数','Parameters')}}</h2>
        <dl class="args">
          <div v-for="(arg,n) in current.args" :key="n">
            <dt>
              <template v-if="arg.py.length"><small v-if="current.cpp.length && arg.py.join()!==arg.cpp.join()">Python </small><code>{{arg.py.join(', ')}}</code></template>
              <div v-if="arg.cpp.length && arg.py.join()!==arg.cpp.join()"><small v-if="current.py">C++ </small><code>{{arg.cpp.join(', ')}}</code></div>
            </dt>
            <dd>{{arg.desc[i]}}</dd>
          </div>
        </dl>
      </template>
      <template v-if="current.types.length">
        <h2 id="types">{{t('C++ 类型定义','C++ types')}}</h2>
        <details v-for="k in current.types" class="full" :key="k"><summary>{{k}}</summary><pre>{{catalog.types[k].sig}}</pre><a target="_blank" rel="noopener" :href="source(catalog.types[k])">{{t('查看定义','See definition')}} ↗</a></details>
      </template>
      <template v-if="event">
        <h2 id="event">{{eventKey}}</h2>
        <p>{{t('回调参数','Event fields')}}　<code>{{event[1]}}</code></p>
        <div class="codebox" v-for="n in [2,3]" :key="n">
          <div class="topline">{{n===2?'Python':'C++'}} · {{t('注册回调','Register a callback')}}</div>
          <pre>{{event[n]}}</pre>
        </div>
        <a :href="base+companion+'/'">{{label(items[companion])}} →</a>
      </template>
      <section v-if="samples.length">
        <h2 id="program">{{t('最小程序','Small program')}}</h2>
        <p>{{t('Python 文件可以直接运行。C++ 程序使用包里的 CMakeLists.txt 编译。操作完成后，在终端按 Enter 退出。','Run the Python file directly or build the C++ program with the included CMakeLists.txt. Press Enter in the terminal to finish.')}}</p>
        <a :href="site.base+'downloads/api-examples.zip'" download>{{t('下载示例与构建文件','Download source and build files')}} ↓</a>
        <details class="full" v-for="(sample,n) in samples" :key="sample.name" :open="n===0">
          <summary>{{sample.lang}} · {{sample.name}}</summary>
          <div class="codebox whole"><pre tabindex="0">{{sample.code}}</pre></div>
        </details>
      </section>
      <h2 id="tutorial">{{t('相关教程','Related tutorial')}}</h2>
      <p><a :href="docs+topic+'/'">{{title}} →</a></p>
      <div class="ref-chips"><a v-for="a in related" :key="a.key" :href="base+a.key+'/'">{{a.py?a.tag:cppName(a)||a.tag}}</a></div>
    </article>
    <article v-else id="page">
      <div id="crumb">FrameViz　/　{{version}}</div>
      <h1>{{name}}</h1>
      <p class="intro">{{t('输入 Python 或 C++ 里的名字。比如搜 addPoints，就能同时看到 Python 的 add_points 和 C++ 的两个重载。','Try addPoints to see both C++ overloads next to Python’s add_points. You can also search by parameter or event field.')}}</p>
      <input id="api-find" type="search" v-model="q" :placeholder="find" :aria-label="find">
      <div class="ref-chips"><button v-for="k in ['addPoints','point_index','onEvent','keep_running','FrameVizViewer']" :key="k" @click="q=k">{{k}}</button></div>
      <p v-if="!visible.length" role="status">{{t('没有匹配的接口。换个短一些的名字试试。','No matches. Try a shorter name.')}}</p>
      <section v-for="[id,group,rows] in visible" :key="id" class="api-rows">
        <h2 :id="'group-'+id">{{group}}</h2>
        <a v-for="row in rows" :key="row.key" :href="base+row.key+'/'">
          <b>{{label(row)}} <span v-if="row.py&&row.cpp.length"> / {{row.cpp[0].name}}</span></b>
          <small>{{using(row)}}</small>
          <span>{{row.desc[i]}}</span>
        </a>
      </section>
    </article>
  </main>
</div>
</template>
<style>
.api-view main{grid-template-columns:minmax(0,880px)}
.api-view :is(article,aside a,h1){overflow-wrap:anywhere}
.api-view h1{font-size:clamp(25px,3.2vw,40px)}
.api-view .topline a{color:#d3e4fc}
.api-view pre{white-space:pre-wrap;overflow-wrap:anywhere}
.api-view #api-find{padding:13px 15px;font:inherit;border:1px solid #a9b9c9;border-radius:8px;margin:15px 0 0;width:100%}
.api-view aside span{color:#5a708f;font-size:12px}
.api-rows>a{display:grid;grid-template-columns:1fr auto;gap:4px 12px;border-top:1px solid var(--line);padding:15px 0}
.api-rows>a>b{font:600 15px/1.5 ui-monospace,monospace}
.api-rows>a>span{grid-column:1/-1;color:#48586b;font-size:14px}
.api-rows>a>small{color:#536578}
.api-view .args>div{display:grid;grid-template-columns:minmax(165px,29%) 1fr;gap:20px;border-top:1px solid var(--line);padding:12px 0;font-size:15px}
.api-view .args dd{margin:0}
.api-view .args code{white-space:normal}
.api-view .args small{color:#536578}
@media(max-width:620px){.api-view .args>div{display:block}.api-view .args dt{margin-bottom:6px}}
</style>
