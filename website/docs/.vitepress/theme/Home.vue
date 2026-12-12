<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useData } from 'vitepress'
import HomeExport from './HomeExport.vue'
import LiveDemo from './LiveDemo.vue'
import LiveLinks from './LiveLinks.vue'
import LanguageLink from './LanguageLink.vue'
import DebugLab from './DebugLab.vue'
import PointPicker from './PointPicker.vue'
import DualView from './DualView.vue'
import site from '../../../site.json'
const en=!!useData().frontmatter.value.en
const dialog=ref(null),active=ref('')
const titles={python:'Python 快速开始',cpp:'C++ 快速开始',reproduce:'在本机复现两次点选'}
function sync(){
  const id=location.hash.slice(1)
  if(!Object.hasOwn(titles,id)){dialog.value?.close();return}
  active.value=id
  if(!dialog.value.open)dialog.value.showModal()
  dialog.value.scrollTop=0
}
function open(id){
  // Update the URL once. A queued hashchange can otherwise reopen a just-dismissed dialog.
  if(location.hash!=='#'+id)history.pushState(history.state,'','#'+id)
  sync()
}
function dismiss(){
  dialog.value.close()
  closed()
}
function closed(){
  if(dialog.value?.open)return
  active.value=''
  if(Object.hasOwn(titles,location.hash.slice(1)))history.replaceState(history.state,'',location.pathname+location.search)
}
function outside(e){
  const b=dialog.value.getBoundingClientRect()
  if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dismiss()
}
onMounted(()=>{sync();window.addEventListener('hashchange',sync)})
onBeforeUnmount(()=>window.removeEventListener('hashchange',sync))
</script>
<template><div class="product">
<header id="home"><div class="wrap nav">
<a class="brand" href="#home"><img :src="site.base+'media/brand.png'" alt="">FrameViz</a>
<a class="version" href="https://github.com/qqfly/frameviz/releases/tag/v0.5.2">v0.5.2</a>
<nav aria-label="主导航">
<a href="#draw">绘图对象</a><a :href="site.base+'zh/docs/'">教程与示例</a><a class="duo" :href="site.base+'zh/docs/#group-debug'">调试案例</a><a class="api" :href="site.base+'zh/api/'">API</a>
<a class="git" href="https://github.com/qqfly/frameviz">GitHub ↗</a>
<LanguageLink /></nav></div></header>
<main>
<section class="hero wrap">
<div class="intro">
<div class="eyebrow">FrameViz 交互式三维绘图库</div>
<h1>用 Python 或 C++<br><em>绘制和调试三维数据</em></h1>
<p>用几行代码绘制点云、坐标系和轨迹。调试 C++ 程序时，可从 Python 接入同一场景，查询对象位姿、调整输入，观察程序重新计算的结果。</p>
<div class="actions"><a class="button primary" href="#python" target="_self" @click.prevent="open('python')">Python 快速开始 <span>→</span></a><a class="button" href="#cpp" target="_self" @click.prevent="open('cpp')">C++ 快速开始 <span>→</span></a></div>
<p class="note">支持桌面窗口、浏览器和 Vue 应用。</p>
</div>
<div class="demo"><DebugLab /></div>
</section>

<section class="wrap catalog" id="draw">
<div class="subhead"><h2>三维绘图对象</h2><div class="bylang"><a :href="site.base+'zh/docs/compare/'">Python 与 C++ 对照</a><a :href="site.base+'zh/docs/'">全部示例 →</a></div></div>
<svg width="0" height="0" aria-hidden="true" style="position:absolute">
  <filter x="0" y="0" width="100%" height="100%" id="gallery-cutout" color-interpolation-filters="sRGB">
    <feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -1 -1 -1 3 0"/>
  </filter>
</svg>
<div class="objects">
<a :href="site.base+'zh/docs/axes/'"><img :src="site.base+'media/axes.png'" alt=""><b>坐标系与箭头</b><small>位姿、方向、法线</small></a>
<a :href="site.base+'zh/docs/points/'"><img :src="site.base+'media/points.png'" alt=""><b>点与点云</b><small>坐标、逐点颜色</small></a>
<a :href="site.base+'zh/docs/lines/'"><img :src="site.base+'media/lines.png'" alt=""><b>线段与折线</b><small>轨迹、索引连线</small></a>
<a :href="site.base+'zh/docs/basic/'"><img :src="site.base+'media/basic.png'" alt=""><b>基本几何体</b><small>长方体、球、圆柱<br>圆锥、平面</small></a>
<a :href="site.base+'zh/docs/mesh/'"><img :src="site.base+'media/mesh.png'" alt=""><b>网格</b><small>三角形、多边形</small></a>
<a :href="site.base+'zh/docs/model/'"><img :src="site.base+'media/model.png'" alt=""><b>模型</b><small>STL、DAE</small></a>
<a :href="site.base+'zh/docs/text/'"><img :src="site.base+'media/text.png'" alt=""><b>文字标注</b><small>三维文字、屏幕文字</small></a>
<a :href="site.base+'zh/docs/instancing/#s-wave'"><img :src="site.base+'media/instances.png'" alt=""><b>批量实例</b><small>512 个方块的波浪</small></a>
</div>
<LiveLinks/>
</section>
<section class="band" id="drag">
<div class="wrap feature">
<div class="copy"><h2>多视图轨迹调试</h2>
<p>两个视图共用一条轨迹，各自控制相机。在斜视图中沿 X、Y 或 Z 轴拖动终点，两个视图同步更新全部 96 个采样点。</p>
<p>只改变终点高度时，俯视图中的轨迹投影保持不变。从斜视图可以观察到高度的变化。</p>
<div class="links"><a :href="site.base+'zh/docs/target_trajectory/#s-dual'">双视图示例源码 →</a><a :href="site.base+'zh/docs/multi_view/'">场景共享与相机控制 →</a></div></div>
<DualView :en="en" /></div>
</section>
<section class="wrap feature share" id="share">
<div class="copy"><h2>离线三维图与动画</h2>
<p>轨迹上的位置连续，坐标系的朝向却可能发生突变。旋转视角，可以看到第五个坐标系的 Z 轴与相邻两帧方向相反。</p>
<p>将场景和动画导出为单个 HTML 文件。接收者只需浏览器即可离线查看、缩放和播放，无需安装 FrameViz。</p>
<div class="links"><a class="button primary" :href="site.base+'downloads/play.html'" download="frameviz-trajectory.html">下载三维图 ↓</a><a :href="site.base+'downloads/trajectory.py'" download>生成脚本 ↓</a></div>
<a class="minor" :href="site.base+'zh/docs/export_html/'">HTML 导出教程 →</a></div>
<HomeExport :en="en"/></section>
<section class="band" id="vue">
<div class="wrap feature">
<div class="copy"><h2>Vue 应用集成</h2>
<p>在 Vue 页面中嵌入三维视图，用应用自己的控件调整物体的位置、朝向和颜色。</p>
<p>此处由浏览器直接更新场景。完整示例将控件与 Python 或 C++ 后端连接，由后端处理参数变化并更新视图。</p>
<div class="links"><a :href="site.base+'zh/docs/vue/'">Vue 组件接入 →</a><a :href="site.base+'zh/docs/slider_app/'">完整应用示例 →</a></div>
</div>
<LiveDemo home kind="app_box" :en="en"><img :src="site.base+'media/vue.png'" alt="Vue 应用界面"></LiveDemo>
</div></section>
</main>
<footer class="wrap"><span>FrameViz 0.5.2</span><a :href="site.base+'zh/docs/'">教程与示例</a><a href="https://github.com/qqfly/frameviz/releases/tag/v0.5.2">发行包 ↗</a><a href="#home">回到顶部 ↑</a></footer>

<dialog ref="dialog" id="guide" @cancel.prevent="dismiss" @close="closed" @click.self="outside" aria-labelledby="dialogtitle">
<div class="dialoghead"><strong id="dialogtitle">{{ titles[active] }}</strong><button type="button" id="close" @click="dismiss" aria-label="关闭">×</button></div>
<div class="paper">
<div class="demo" v-if="active==='reproduce'"><PointPicker /><p class="note">回放来自本机运行的 Python 和 C++ 程序。</p></div>
<p class="sys">以下命令适用于 Apple 芯片的 Mac 和 Ubuntu 22.04 / 24.04 x86-64。<a href="https://github.com/qqfly/frameviz/blob/v0.5.2/docs/INSTALLATION.md" target="_blank" rel="noreferrer">其他环境与安装说明 ↗</a></p>
<section class="python reproduce" v-show="'python reproduce'.split(' ').includes(active)"><h3>安装 Python 包</h3><p>在已激活的虚拟环境中运行。</p><pre>python -m pip install frameviz==0.5.2</pre></section>
<section class="python" v-show="'python'.split(' ').includes(active)"><h3>画一个方块</h3><p>启动 Python 或 IPython，逐行输入。</p><pre>import frameviz as fv
viz = fv.open()
viz.add_box()</pre>
<p>装有同版本桌面应用时会打开窗口，否则会打开浏览器。画完输入 <code>viz.close()</code>。如果存成脚本，在画完后加 <code>viz.keep_running()</code>，用 Ctrl+C 结束。</p>
<a :href="site.base+'zh/docs/picking/?lang=py'">点云拾取示例 →</a></section>
<section class="cpp reproduce" v-show="'cpp reproduce'.split(' ').includes(active)"><h3>准备 C++ SDK 和示例</h3>
<p class="links"><a href="https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-cpp-sdk-macos-arm64.tar.gz">macOS SDK ↓</a><a href="https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-cpp-sdk-linux-x86_64.tar.gz">Linux SDK ↓</a><a href="https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-examples.zip">示例 ZIP ↓</a></p>
<p>下载并解压对应平台的 SDK 和示例包。在 SDK 目录运行 <code>./install-runtime.sh</code>。进入示例包根目录，把下面的路径换成 SDK 解压后的绝对路径。</p>
<pre>cmake -S examples/cpp -B .cache/cpp-examples \
  "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK" \
  -DCMAKE_BUILD_TYPE=Release</pre>
</section>
<section class="cpp" v-show="'cpp'.split(' ').includes(active)"><h3>运行绘图示例</h3>
<pre>cmake --build .cache/cpp-examples --target hello_world
./.cache/cpp-examples/bin/01_basic_primitives/hello_world</pre>
<p>窗口里会出现一个方块、一个球和一组坐标轴。回到终端按 Enter 结束。</p><a :href="site.base+'zh/docs/picking/?lang=cpp'">点云拾取示例 →</a></section>
<section class="reproduce" v-show="'reproduce'.split(' ').includes(active)">
<h3>终端 A　让 C++ 画九个点</h3>
<pre>cmake --build .cache/cpp-examples --target picking
./.cache/cpp-examples/bin/03_interaction/picking --points</pre>
<p>点击方阵中心的点。等终端 A 打印下面这一行后，保持程序运行。</p>
<pre>Point 4: input=[0.0,0.0,0.25], hit=[0,0,0.25]</pre>
<h3>终端 B　用 Python 平移点云</h3>
<p>在同一台电脑、同一用户下，进入装有 FrameViz 的 Python 交互环境。只有这一个视图时直接运行下面的代码。若有多个视图，用 <code>fv.list_views()</code> 查找，再给 <code>fv.connect(view_id=…)</code> 指定目标视图。</p>
<pre>import frameviz as fv
viz = fv.connect()
cloud = next(o["handle"] for o in viz.list_objects()
             if o["type"] == "points")
viz.set_transform(cloud, position=[1, 0, 0])</pre>
<p>再点平移后方阵的中心，查看终端 A。</p>
<pre>Point 4: input=[0.0,0.0,0.25], hit=[1,0,0.25]</pre>
<p>这里的 4 是从零开始的数组索引。<code>input</code> 来自原数组，<code>hit</code> 是当前的世界坐标。这个示例的初始位移是零，<code>set_transform</code> 给出的是新的位置。</p>
<p>在 Python 输入 <code>viz.close()</code> 断开，再回终端 A 按 Enter 退出。首页回放加了固定参照网格，调整过相机，坐标最多保留两位小数。</p>
<a :href="site.base+'zh/docs/picking/?lang=cpp'">看 C++ 怎么处理 picked 事件 →</a></section>
</div>
</dialog>
</div></template>
