<script setup>
import {computed} from 'vue'
import DebugLab from './DebugLab.vue'
import code from '../../../content/debug-code.json'
import {base,mark,keys} from './lessons.js'
const props=defineProps({topic:String,en:Boolean,lang:Number})
const t=(zh,en)=>props.en?en:zh
const root=base+(props.en?'':'zh/')+'docs/'
const id=props.topic
const arm=id==='coordinate_mismatch', collision=id==='collision_geometry'
const related=arm?['scene_tree','connect']:collision?['picking','gizmo']:['scene_slider','target_trajectory']
const links={
  scene_tree:t('局部坐标与世界坐标','Local and world coordinates'),connect:t('Python 接入 C++ 视图','Connect Python to C++'),
  picking:t('拾取与拖动','Picking and dragging'),gizmo:t('移动和旋转物体','Move and rotate objects'),
  scene_slider:t('滑条与回调','Slider callbacks'),target_trajectory:t('拖动轨迹终点','Drag a path endpoint')
}
const langs=['Python','C++',t('并排对照','Side by side')]
const path=['examples/python/07_debugging/use_'+id+'.py','examples/cpp/07_debugging/'+id+'/main.cpp']
const commands=[
  'python -m pip install frameviz==0.5.2 numpy\npython '+path[0],
  'cmake -S examples/cpp -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=/path/to/sdk\ncmake --build build --config Release --target '+id+'\n./build/bin/07_debugging/'+id
]
const lines=arm?[[75,88],[90,105]]:collision?[[25,31],[27,42]]:[[33,46],[47,65]]
const columns=computed(()=>(props.lang===2?[0,1]:[props.lang]).map(n=>{
  const [start,end]=lines[n]
  return {n,start,end,snippet:code[id][n].split('\n').slice(start-1,end).join('\n')}
}))
const inspect='python examples/python/07_debugging/inspect_coordinates.py v_1'
const change=`import frameviz as fv

viz = fv.connect(view_id="v_1")
try:
    state = viz.get_display_state()
    for obj in state["objects"]:
        tags = obj["tags"]
        if tags.get("case") == "coordinate_mismatch":
            print(tags["source"], obj["world_transform"]["position"])
    choice = next(w for w in state["widgets"]
                  if w["label"] == "Convert from world")
    viz.set_widget_value(choice["id"], "Right", emit=True)
finally:
    viz.close()`
</script>
<template>
<DebugLab :topic="topic"/>
<div class="db-article">
  <template v-if="arm">
    <h2 id="test">{{t('核对输入坐标系','Check the input frames')}}</h2>
    <p>{{t('选择“不转换”并展开“测量偏差”。两侧程序都要求桌面位姿以各自的基座为参考。依次选择“仅左侧”和“仅右侧”，比较转换前后的偏差。每次计算都使用原始输入。','Choose Neither, then Measure errors. Each arm expects a table pose in its own base frame. What happens if one receives a world pose instead? Try Left, then Right. Each test starts with the original inputs.')}}</p>
    <details><summary>{{t('对照三次结果','Compare the three results')}}</summary>
      <p>{{t('左侧输入已经是基座坐标。重复转换会使蓝框的中心偏移 1,001.05 毫米，方向偏转 25°，两侧均漏检。','The gray table is the reference. The left input was already in base coordinates. Converting it again shifts the blue outline by 1,001.05 mm and rotates it by 25°. Both arms now miss the point.')}}</p>
      <p>{{t('右臂收到的还是世界坐标。它把桌面当成相对基座摆放，中心偏了 1,035.89 毫米，方向差了 35°。只转换右侧，两边都命中。切回斜视，可以看到两个框。为了看清重合的边，画框时垫高了几厘米，测量用的是原始坐标。','The right arm interpreted world coordinates as base coordinates, missing the center by 1,035.89 mm and the orientation by 35°. Convert only the right input and both tests pass. Switch back to the angled view to see both outlines. They sit just above the table for visibility. The measurements use the actual poses.')}}</p>
      <p>{{t('把桌面节点挂在基座下时，本地位姿应为','For a table node parented to the base, the local pose is')}} <code>T_base_table = inverse(T_world_base) × T_world_table</code>{{t('。红箭头指向桌面内部的测试点。程序把这个点换算到桌面坐标系，再检查它是否落在长方体内。','. The arrow points to a test point inside the table. The program transforms it into the table frame and checks it against the box bounds.')}}</p>
    </details>
  </template>
  <template v-else-if="collision">
    <h2 id="test">{{t('区分可视几何与碰撞几何','Visual geometry and collision geometry')}}</h2>
    <p>{{t('蓝色篮子表示物体的外形。勾选“显示碰撞模型”后，线框标出参与计算的包围盒，橙色标出简化模型额外覆盖的空间。隐藏线框不影响检测结果。选择“保留开口”会移除这部分碰撞几何，程序随即重新检测三个位置。','The blue basket shows the visible shape. Select Show collision model to outline the boxes used for testing. Orange marks the extra volume below the handle. Hiding the overlay leaves the results unchanged. Select Open to remove that volume and retest all three positions.')}}</p>
    <details><summary>{{t('三个位置的检测结果','Compare all three positions')}}</summary>
      <p>{{t('103 号在两种模型下均无碰撞。18 号只与简化模型多出的包围盒相交。72 号球心距右壁 4 厘米，小于 10 厘米的球半径，因此两种模型都报告碰撞。这里仅检测最终位置，未检查放入过程。','#103 was already clear. Only the extra box blocked #18. At #72 the center is 4 cm from the right wall and the radius is 10 cm, so the ball still overlaps the wall. These tests cover the final positions. Checking the path into the basket is a separate calculation.')}}</p>
    </details>
    <p>{{t('选择“点选候选位置”，再选取最右侧的点。点选时暂时隐藏篮子，避免透明侧壁遮挡候选点。返回的','Choose Pick a point, then click the rightmost dot. Hiding the basket keeps transparent walls from intercepting clicks. The returned')}} <code>point_index</code> {{t('是 2。它指向当前数组的第三行，对应的原始编号是 72。','is 2. That means the third row of the filtered array, which maps to the original ID 72.')}}</p>
  </template>
  <template v-else>
    <h2 id="test">{{t('对齐采样时间','Start with the timestamps')}}</h2>
    <p>{{t('两条线看起来靠得近，经过那里却未必是同一时刻。这里有 81 对同步采样，坐标系和单位也相同。换成自己的日志时，先核对时间戳和坐标系，再把测量值插值到计划的采样时刻。','Two paths can pass through the same spot at different times. These 81 pairs share timestamps, a coordinate frame and units. With your own logs, check the clocks and frames first, then interpolate the measurements at the planned sample times.')}}</p>
    <details><summary>{{t('核对峰值和两个端点','Check the peak and the endpoints')}}</summary>
      <p>{{t('第 0 和第 80 个采样点的高度差都是零。第 20 个点相差 50.6 毫米，第 40 个点相差 160 毫米。这里特意只改变了 Z 方向。要检查任意方向的位置偏差，可以改用两点的三维距离。','The height difference is zero at #0 and #80. It reaches 50.6 mm at #20 and peaks at 160 mm at #40. Only Z varies between these two tracks. For errors in any direction, compute the 3D distance between the two positions.')}}</p>
    </details>
  </template>
  <h2 id="run">{{t('在本机运行','Run it locally')}}</h2>
  <p>{{t('网页用合成数据在浏览器里重算，使用 FrameViz 绘制。下载后，计算由你选择的 Python 或 C++ 程序完成，FrameViz 负责显示、查询和交互。','This page runs the calculations in your browser on synthetic data and draws the result with FrameViz. In the download, your Python or C++ program does the math. FrameViz displays the scene and handles queries and interactions.')}}</p>
  <a class="db-kit" :href="base+'downloads/frameviz-debugging-0.5.2.zip'" download>{{t('下载三个调试案例','Download all three examples')}} · Python + C++ ↓</a>
  <p class="db-aside">{{t('适用于 FrameViz 0.5.2，单独提供。原版示例 ZIP 里没有这三个案例。解压后在根目录运行下面的命令。','These examples work with FrameViz 0.5.2 and ship separately from the original examples ZIP. Run the commands from the extracted folder.')}}</p>
  <div id="panel">
    <div class="switch" :aria-label="t('选择代码语言','Code language')">
      <button v-for="(name,n) in langs" class="lang" :key="n" :data-lang="n" :id="'lang-'+keys[n]" :aria-pressed="n===lang">{{name}}</button>
    </div>
    <div :class="{twocol:lang===2}" class="db-commands">
      <div v-for="{n} in columns" class="db-source" :key="n">
        <p v-if="n===0">{{t('激活 Python 虚拟环境后运行。','Activate your Python virtual environment first.')}}</p>
        <p v-else><a :href="root+'install/#s-cpp'">{{t('安装 C++ SDK 和运行时','Set up the C++ SDK and runtime')}}</a>{{t('，将 /path/to/sdk 换成 SDK 的绝对路径。',', then replace /path/to/sdk with the absolute SDK path.')}}</p>
        <div class="codebox"><div class="topline"><span>{{langs[n]}} · {{t('终端','Terminal')}}</span><button class="copy">{{t('复制','Copy')}}</button></div><pre tabindex="0" v-text="commands[n]"></pre></div>
      </div>
    </div>
    <p>{{arm?t('选择基座时，回调从原始输入重新计算命中结果，再更新两个桌面节点。','The callback tests the original inputs with the selected conversion and updates both table nodes.'):collision?t('对每个盒子，找出离球心最近的点。距离小于或等于半径就算碰撞。','Find the nearest point on each box. A distance at or below the radius counts as contact.'):t('本机程序从峰值开始。拖动 Sample 时，回调移动两个标记，按高度差调整红线的长度。','The local program starts at the peak. Drag Sample to move both markers and scale the red bar to the height difference.')}}</p>
    <div :class="{twocol:lang===2}" class="db-excerpts">
      <div v-for="{n,start,end,snippet} in columns" class="db-source" :key="n">
        <div class="codebox part"><div class="topline"><span>{{langs[n]}} · {{t('源码节选','Excerpt')}} L{{start}}–{{end}}</span></div><pre tabindex="0" v-html="mark(snippet)"></pre></div>
        <details><summary>{{t('查看完整源码','Full source')}} · {{langs[n]}}</summary><p><code>{{path[n]}}</code></p>
          <div class="codebox whole"><div class="topline"><span>{{langs[n]}}</span><button class="copy">{{t('复制','Copy')}}</button></div><pre tabindex="0" v-html="mark(code[id][n])"></pre></div>
        </details>
      </div>
    </div>
  </div>
  <template v-if="arm">
    <h2 id="inspect">{{t('用 Python 检查运行中的 C++ 程序','Leave C++ running and open Python')}}</h2>
    <p>{{t('先在 C++ 示例里把 Convert from world 设为 Neither。另开终端，进入同一个目录，激活 Python 环境。如果只装了 C++ SDK，先运行','Set Convert from world to Neither in the C++ window. In another terminal, open the same folder and activate your Python environment. If you only installed the C++ SDK, run')}} <code>python -m pip install frameviz==0.5.2</code>{{t('。以下两段代码里的',' first. In both snippets, replace')}} <code>v_1</code> {{t('都要换成 C++ 程序打印的 View ID。','with the View ID from C++.')}}</p>
    <div class="codebox"><div class="topline"><span>{{t('读取当前偏差','Measure the current error')}}</span><button class="copy">{{t('复制','Copy')}}</button></div><pre tabindex="0">{{inspect}}</pre></div>
    <p>{{t('右侧应显示 1035.89 mm 和 35.00 deg。在 Python 或 IPython 里读出三个带标签的节点，再把选项改成 Right。','Expect 1035.89 mm and 35.00 deg on the right. In Python or IPython, read the three tagged nodes and change the selection to Right.')}}</p>
    <div class="codebox"><div class="topline"><span>Python · {{t('修改输入','Change the input')}}</span><button class="copy">{{t('复制','Copy')}}</button></div><pre tabindex="0" v-html="mark(change)"></pre></div>
    <p><code>emit=True</code> {{t('会触发原程序的回调。等窗口里出现两个 HIT，再运行上面的测量命令，左右偏差应该都归零。关闭这个 Python 连接后，C++ 仍在运行。','triggers the original callback. Wait for both HIT labels, then run the measurement command again. Both errors should read zero. Closing this Python connection leaves C++ running.')}}</p>
  </template>
  <p v-else-if="collision">{{t('下载示例中的 Fill opening 控制碰撞模型是否封闭开口。网页额外提供独立的显示开关。本机点选前需打开 Pick points only。使用 0.5.2 时，刷新 Viewer 后需重新关闭并开启此选项。','In the download, Fill opening changes the collision geometry. The separate visibility toggle is specific to this page. Enable Pick points only before selecting a sample. With 0.5.2, toggle it off and on again after refreshing the Viewer.')}}</p>
  <p class="db-aside">{{t('按 Ctrl+C 结束本机示例，C++ 也可以按回车。','Press Ctrl+C to stop the local example. The C++ program also accepts Enter.')}}</p>
  <p class="db-more"><a v-for="k in related" :key="k" :href="root+k+'/?lang='+keys[lang]">{{links[k]}} →</a></p>
</div>
</template>
<style>
.db-article details{margin:14px 0;border:1px solid #dce5f1;border-radius:9px;padding:12px 16px}
.db-article summary{color:#1858a4;cursor:pointer;font-weight:550}
.db-article .db-aside{font-size:14px;color:#536982}
.db-source,.db-article{min-width:0;overflow-wrap:anywhere}
.db-article .db-more{display:flex;gap:18px;flex-wrap:wrap;font-size:14px}
.db-article .db-kit{display:inline-block;font-weight:600;background:#edf4ff;border:1px solid #cddef7;border-radius:8px;padding:10px 15px}
.db-article .db-source .codebox{margin:12px 0}
.db-commands .db-source{display:flex;flex-direction:column}
.db-commands .db-source .codebox{margin:auto 0 0}
.db-article .db-excerpts .part pre{white-space:pre;overflow:auto}
@media(min-width:961px){
 .db-article .db-excerpts.twocol .db-source{display:grid;grid-template-rows:1fr auto;align-items:start}
 .db-article .db-excerpts.twocol .part{align-self:stretch;margin:0}
 .db-article .twocol .db-source pre{font-size:12px;padding:15px}
}
</style>
