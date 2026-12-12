"""Generate the local 0.5.2 example index from the reviewed files in this checkout."""
from pathlib import Path
import json,hashlib,zipfile,os,re,reference
root=Path(__file__).resolve().parents[1]
here=root/'content'
settings=json.loads((here/'settings.json').read_text())
base=os.getenv('SITE_BASE',settings['base'])
origin=os.getenv('SITE_ORIGIN',settings['origin']).rstrip('/')
assert re.fullmatch(r'/(?:[A-Za-z0-9_-]+/)*',base),base
assert origin==settings['origin'] or re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::\d+)?',origin),origin
if os.getenv('SITE_PUBLIC')=='1':
    origin=settings['publicOrigin']
    assert base=='/' and not os.getenv('SITE_ORIGIN'), 'Release builds use the dedicated domain root'
    settings['preview']=False
settings.update(base=base,origin=origin)
(root/'site.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
repo=root.parent
docs=root/'docs/public'
revision=json.loads((here/'release.json').read_text())
version=revision['version']
assert version==json.loads((root/'package.json').read_text())['version']
for file,sha in revision['sha256'].items():
    if hashlib.sha256((repo/file).read_bytes()).hexdigest()!=sha:
        raise ValueError(f'Source changed. Check the version and the excerpt ranges for {file}')

data=json.loads((here/'original.json').read_text())
groups=data['groups']
pairs=data['pairs']
app=next(item for item in groups if item[0]=='app')
app[1]='嵌入应用'
connect=app[2].pop(0)
connect[1:4]=['Python 接入 C++ 视图',connect[2],'fv.connect View ID view_id point_world set_transform list_objects']
groups.insert(groups.index(app),['together','Python 与 C++',[
  ['compare','Python 与 C++ 代码对照','按示例对照两种语言的数据结构、绘图调用和事件回调。','代码对比 对照 Python C++ 协同 协作 API','examples/README.md'],
  connect,
  ['handoff','C++ 接入 Python 视图','C++ 接入 Python 创建的视图，修改方块的颜色和位置。C++ 退出后，Python 仍能通过原句柄读取新的位置。','Viz::connect getDisplayState setColor get_transform 协同','packages/frameviz-cpp/include/frameviz/viz.hpp']]])
# Website-only examples. Never add these to the v0.5.2 release manifest.
debug_topics=[
    ['coordinate_mismatch','双臂检测中的坐标系偏差','两台机械臂检测桌面上的同一点，只有左臂命中。切换到俯视图，对照左右两侧的检测范围和实际桌面，检查输入位姿的参考坐标系。','坐标系 基座 转换 偏差 双臂 世界坐标 Python C++ connect get_display_state set_widget_value',''],
    ['collision_geometry','碰撞模型的简化与误判','小球与提手之间有明显间隙，程序却报告碰撞。选中 18 号位置，显示碰撞模型，比较封闭开口和保留开口时的检测结果。','碰撞几何 候选点 拾取 point_index collision detection',''],
    ['trajectory_error','计划与实测轨迹的偏差分析','起点和终点重合，不能说明整段运动都符合计划。逐点比较同步采样的两条轨迹，找出高度偏差最大的位置。','轨迹误差 偏差 采样 滑条 回调 continuous trajectory delta','']]
groups.insert(groups.index(app)+1,['debug','算法调试',debug_topics])
import ast
archive=docs/'downloads/frameviz-debugging-0.5.2.zip'
assert version=='0.5.2' and hashlib.sha256(archive.read_bytes()).hexdigest()=='200e2eac342fc5cce6c3441221fea18b4aa88aebc9e366eac8039673b40364a8'
with zipfile.ZipFile(archive) as z:
    def read(path):
        src=z.read(path).decode()
        if path.endswith('.py'):ast.parse(src,filename=path)
        return src
    cases={k:[read(f'examples/python/07_debugging/use_{k}.py'),read(f'examples/cpp/07_debugging/{k}/main.cpp')] for k,*_ in debug_topics}
    cases['inspector']=read('examples/python/07_debugging/inspect_coordinates.py')
(here/'debug-code.json').write_text(json.dumps(cases,ensure_ascii=False))
for g in groups:
    if g[0]=='api':g[1]='API 速查'
    for e in g[2]:
        if e[0] in ('python','cpp'):e[1]+=' 速查'
def source(fname):return (repo/fname).read_text()
spec={}
def example(key,py,cpp,cap,task,tip,labels='',result='',args=''):
    assert key in pairs
    paths=pairs[key]
    texts=[source(path) for path in paths]
    for content,items in zip(texts,[py,cpp]):
        for region in items.split(','):
            a,b=map(int,region.split('-'))
            assert 0<a<=b<=len(content.splitlines()),(key,a,b)
    pics=[[key+'0']]
    if labels:
        pics.append([key+{'colors_and_transparency':'40','scene_tree':'2'}.get(key,'1')])
    if key=='multi_view':pics=[[key+'0',key+'0b'],[key+'1',key+'1b']]
    for group in pics:
        for f in group:assert (docs/'results'/(f+'.png')).stat().st_size>1100,f
    spec[key]=dict(ranges=[py,cpp],src=texts,cap=cap,task=task,tip=tip,pics=pics,labels=labels.split('|') if labels else [],result=result,args=args)
example('hello_world','31-31,35-35,39-39,43-43,46-46,49-49','34-34,37-37,40-40,43-43,46-47',
'红色方块在原点上方，蓝球和绿色圆柱分居两侧。','把方块放在地面上','方块的高度是 1，位置指向方块中心。把中心放在 z = 0.5，下表面刚好落在 z = 0 的平面上。试着把中心高度改成 1，观察底面。')
example('pointcloud_mesh','23-38,43-69','24-42,45-67',
'外圈是 2,000 个彩色点，中间是四棱锥和一个橙色四边形。','点坐标和面索引分别怎么传？','外圈的点只需要坐标和颜色，两张表的第 i 行对应同一个点。中间的四棱锥用了 6 个三角形，橙色四边形只用了底部 4 个顶点。Python 用 counts 指明每个面有几个顶点，C++ 则把顶点数写在这组索引前面。')
example('lines_indices','53-53,58-65','36-36,41-44',
'绿色线段之间留了缺口，红线依次经过四个顶点。','用索引指定线段端点','传入 [[0, 1], [2, 3]] 时，每对索引定义一条独立线段。省略 indices 时，程序按数组顺序连接相邻顶点。要闭合折线，还需要将末点连回起点。')
example('pcd_pointcloud','342-348,350-357','174-184,187-190',
'原点在立方体的一角。越往上，点的颜色越接近红色。','为什么步长为 10 时只剩一个平面？','文件里连续的 10 行沿 X 轴排列。每 10 行取第一行，取到的点就全在 X = 0 的平面上。用 Python 运行时加上 --stride 10 --point-size 5 可以复现。换文件时，两种语言都可以用 --path 指定路径。C++ 示例只读 ASCII 格式，Python 还支持二进制 PCD。')
example('load_mesh_and_labels','11-15,42-42','18-24,41-41',
'方锥向右移动后，三维标签跟了过去，左上角的文字没有动。','让标签跟着模型走','模型句柄传给三维文字的 parent。屏幕文字用像素坐标，与相机和模型的位置无关。这里用示例包的小型 STL，换模型时请给浏览器能访问的 STL 或 DAE 地址。','加载完成|移动模型后')
example('colors_and_transparency','41-49,80-82','37-42,65-67',
'比较两帧，注意三块薄板相互覆盖的部分。','改颜色时保留透明度','RGB 分量取 0 到 1。第四个数是 alpha，越小越透明。两份程序对中间薄板的更新略有不同，Python 传三个分量，C++ 传四个分量。要精确控制透明度，请显式传 alpha。','第 1 次更新|第 41 次更新')
example('mesh_color_modes','8-13','11-19',
'两个方形的顶点和面索引相同。右侧的对角线来自两个三角形之间的色差。','给每个三角形单独上色','左边传一种颜色，右边给两个面各传一行 RGB。试着交换两行颜色，看看颜色跟随哪一个面。按顶点上色时，颜色行数要和顶点数相同。')
example('mesh_transparency','13-15,18-18','14-19,23-23',
'从左到右分别是不透明、半透明、半透明加边线。切换后，三个模型都只剩线。','区分物体的边线和整个视图的线框','创建网格时的 wireframe 只作用于当前网格。按一次 Enter 后调用视图的渲染模式接口，另外两个模型也会改变。','初始效果|视图线框')
example('mesh_smooth_shading','58-63,67-72','91-93,97-99',
'左球的三角面边界很明显，右球的亮度变化更平滑。','在相同的网格上切换着色方式','两个球使用相同的顶点和三角形。平滑着色改变了光照过渡，轮廓处的顶点数仍相同。可以减小经纬方向的分段数，再看球的外轮廓。')
example('scene_tree','26-28,31-33','37-39,42-44',
'先换父坐标系，方块留在原处。再给出新的局部位姿，方块才会移到右边。','为什么第一次按 Enter 看不出变化？','左、右两个原点的世界 X 分别为 −1 和 1。第一次换父节点时，方块的世界 X 仍是 −1，所以相对右侧原点的 X 变成了 −2。第二次指定局部 X 为 0，方块才移到世界 X = 1。蓝球与方块中心的高度差仍是 0.5。','保持世界位置|指定局部位姿','第一次换父节点\n局部位置   [-2, 0, 0.25]\n世界位置   [-1, 0, 0.25]\n第二次更新后\n蓝球的世界位置   [1, 0, 0.75]')
example('object_lifecycle','9-17','9-12,15-15,18-20',
'隐藏橙色原件后，蓝色副本仍在。','区分隐藏和删除','按两次 Enter 后，两个方块都看不见了。此时查询句柄，原件仍然存在，副本已经删除。第三次按 Enter 才会清空场景。','创建副本|隐藏原件','隐藏原件并删除副本后\n原件存在   True\n副本存在   False')
example('batch_transforms','9-10,13-16','9-16,19-19',
'一次更新后，三个蓝色方块的 Y 坐标都增加了 0.5。','在一次调用里传入多个位姿','每一项包含自己的句柄和目标位姿。三个方块可以单独隐藏或改色。如果要用一个句柄管理整批同类图元，可以看下一篇实例化绘制。','Y = 0|Y = 0.5')
example('instancing','9-12,19-21','12-15,19-20',
'前三个方块的位置和颜色一起更新，第四个方块用紫色标出。','用同一个句柄增加实例','创建时只返回一个句柄。更新后，位置数组和颜色数组都从三行变成四行。行号把每个方块的位置和颜色配在一起。','三个实例|四个实例')
example('camera_controls_fit_object','37-37,40-40,43-49','32-32,35-35,38-45',
'相机从全景切到红色方块的近景，绿色方块的位置没有变化。','让相机找到指定物体','保留红色方块的句柄，按 Enter 聚焦。继续按提示切换鼠标指向缩放，再试一次滚轮。最后一步会把垂直视场角设成 40 度。','查看全图|聚焦红色方块')
example('multi_view','8-26','23-32,39-39',
'左边斜看，右边俯视。两幅画面中的蓝色方块共用一个句柄。','转动一台相机，移动一个方块','先只在左边转动相机，右边仍会保持俯视。再到终端按 Enter，两个视图里的方块一起移动。本页的 Python 简化版优先使用同版本桌面 App，找不到时会打开浏览器。发行包中的双语言示例默认打开浏览器，可加 --app 尝试桌面窗口，或加 --independent 比较两个独立场景。','初始位置|沿 X 移动 0.7')
example('picking','11-18,29-29','28-28,32-33,35-47',
'点击九点阵的中心点，终端打印 Point 4。编号从 0 开始。','从点击事件查回原始数据','先检查回调里的句柄，确认点中了这片点云。用 point_index 查询输入数组，用 point_world 标出当前世界位置。如果绘图前做过抽样，记得保留原始行号。',args=' --points')
example('gizmo','12-13,16-24','32-32,34-40',
'方块中心的彩色箭头分别沿 X、Y、Z 轴移动。','程序怎么知道你拖动了哪个物体？','点中物体后，程序用 picked 事件里的句柄把操作轴绑到这个物体上。拖动时，程序从 transformed 事件的 world_transform 读取位置和朝向。图中的旋转用四元数表示，顺序为 x、y、z、w。本地示例默认平移，加 --mode rotate 可旋转，加 --mode both 可同时显示箭头和圆环。')
example('target_trajectory','16-23,27-31','21-32,35-39',
'拖动终点后，弧线的末端仍与坐标轴原点重合。','让程序重新计算轨迹','程序在起点和终点之间均匀取 96 个点，再给每个点的高度加一个正弦项。把系数 0.3 改成 0，弧线就会变直。下面的示例只开一个视图，文末的 Python 脚本可以复现上面的双视图。')
example('scene_slider','9-19','19-28',
'把 Box X 改为 1 后方块向右移动。点 Reset，数值和方块一起回到起点。','什么时候执行回调？','continuous 模式在滑块位置变化时触发回调，commit 模式在松开滑块时触发。本机示例每次运行一种模式。点击 Reset，滑块和方块一起回到起点。','初始值 0|输入 1 后')
example('widget_panel','15-22,26-27','25-35',
'把 X 改为 1，颜色选 Orange，再点 Apply。','一次提交多项修改','修改输入框后先别点 Apply，看看方块有没有动。Apply 的回调会一起读取位置、可见性、颜色和名称。点 Set X from code 时，只有第二次写入会触发 X 的回调。','修改前|点击 Apply 后')
example('save_png','20-28','10-14',
'示例实际保存的 scene.png，尺寸为 640 × 480。','只为这一张图指定相机','程序在当前目录保存一张 640 × 480 的 scene.png。截图用的相机有自己的位置、朝向和 35° 视场角，不会改变你正在看的视角。')
example('export_html','25-33','14-23',
'点 Play，方块沿矩形走一圈，四秒后回到起点。','给导出的三维图加上时间轴','方块用 4 秒绕矩形走一圈。每个关键帧都写明时间和方块在那一刻的局部位姿。走完第四条边时，方块回到了起点，所以一共要写 5 帧。只想让同事自由转动视角，导出时省略 animation 就行。')
assert set(pairs)==set(spec)
data['demos']={p.stem:p.read_text() for p in sorted((docs/'demos').glob('*.py'))}
data['slider']=json.loads((here/'slider-values.json').read_text())
spec['scene_tree'].update(pics=[['scene_tree'+str(i)] for i in range(3)],labels=['初始位置','换父节点','改局部位姿'],result='')
spec['scene_slider'].update(pics=[['continuous'+str(i),'commit'+str(i)] for i in range(3)],labels=['按住','拖动中','松手'])
data['examples']=spec
data['reverse']={n:(here/'handoff'/n).read_text() for n in ['owner.py','main.cpp','CMakeLists.txt']}
data['vue']=source('examples/vue/embedded_viewer.html').split("class:'stage'},mounted.value?")[1].split("):h('div'")[0]+')'
data['types']='\n'.join(source('packages/frameviz-vue/src/types/index.ts').splitlines()[2:39])
data['aliases']={'picking':'onEvent picked on_pick setPickConfig point_world point_index', 'cpp':'frameviz::Viz frameviz::Viz::open','connect':'View ID fv.list_views fv.connect','handoff':'frameviz::Viz::connect Python C++','compare':'并排 协作 协同 双语言','projection':'Orthographic Pinhole clipping reference_frame','lan':'get_lan_view_link','runtime':'runtime-info window_mode reuse_browser','coords':'xyzw'}
for key,item in spec.items():
    import re
    calls=set(re.findall(r'(?:viz\.|viz->|left\.|left->|fv\.|Viz::)(\w+)', '\n'.join(item['src'])))
    data['aliases'][key]=data['aliases'].get(key,'')+' '+' '.join(sorted(calls-{'hpp','open','close'}))
for k,words in {
    'runtime':'keep_running viz.close 退出 闪退 保持运行 没有窗口',
    'scene_slider':'连续 松手 回调 continuous commit update_mode on_widget_change',
    'target_trajectory':'双视图 共享场景 独立相机 share_scene update_instances on_transform 拖动终点',
    'multi_view':'双视角 共享视图 双窗口 share_scene scene_id',
    'scene_tree':'切换父节点 setParent set_parent 局部坐标 世界坐标',
    'instancing':'512 批量更新 update_instances updateInstances',
    'points':'点云 add_points', 'pointcloud_mesh':'稀疏 密集 2000',
    'projection':'内参 标定相机 针孔 正交 透视'
}.items():data['aliases'][k]=data['aliases'].get(k,'')+' '+words

# Each subject becomes a directory with an index.html. Generation is deterministic.
data['version']=version
(here/'lessons.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
with zipfile.ZipFile(docs/'downloads/handoff.zip','w') as z:
    for f,body in data['reverse'].items():
        z.writestr(zipfile.ZipInfo('handoff/'+f),body,compress_type=zipfile.ZIP_DEFLATED)
pages={}
def page(path,key,title,desc,**extra):
    if not extra.get('en'):path='zh/'+path if path else 'zh'
    meta=dict(topic=key,title=title,description=desc,**extra)
    if key=='home':meta['titleTemplate']=False
    pages[path]=meta
    p=root/'docs'/path/'index.md'
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text('---\n'+'\n'.join(k+': '+json.dumps(v,ensure_ascii=False) for k,v in meta.items())+'\n---\n')
page('','home','FrameViz · Python 和 C++ 交互式三维绘图库','用 Python 或 C++ 绘制和调试三维数据。画出点云、网格和轨迹，在多个视图中操作同一组数据。')
page('docs','browse','教程与示例','从第一张图到点云拾取、跨语言调试和嵌入自己的应用。')
for g in groups:
    for k,t,d,*_ in g[2]:
        page(f'docs/{k}',k,t,d)
        if k in spec:page(f'docs/compare/{k}','compare',t+' · Python 与 C++',d,pair=k)
for k,(_,t,d,_) in data['details'].items():
    page(f'docs/{k}',k,t,d)
import english
eng=english.build(data)
en=eng['topics']
page('','home','FrameViz · Interactive 3D graphics for Python and C++','Plot, inspect and debug 3D data in Python or C++. Work in the same view from two running programs.',en=True)
page('docs','browse','Tutorials and examples','Explore the examples, compare Python and C++ and try working in one view.',en=True)
for key,(name,about,*_) in en.items():
    page('docs/'+key,key,name,about,en=True)
    if key in spec:page('docs/compare/'+key,'compare',name+' · Python and C++',about,en=True,pair=key)
api=reference.build(data)
with zipfile.ZipFile(docs/'downloads/api-examples.zip','w') as z:
    for src in sorted((here/'snippets').iterdir()):
        if src.suffix in {'.cpp','.py','.txt'}:
            z.writestr(zipfile.ZipInfo('api-examples/'+src.name),src.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)

for i in range(2):
    page('api','reference',['API 参考','API reference'][i],['按名称、参数或事件查找 Python、C++ 和 Vue 接口。','Look up Python and C++ signatures, event fields and Vue bindings.'][i],en=bool(i))
    for key,item in api['items'].items():
        name=item['py']['name'] if item['py'] else item['cpp'][0]['name'] if item['cpp'] else item['tag']
        page('api/'+key,'reference',name+' · API',item['desc'][i],method=key,en=bool(i))
(root/'content/routes.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2))
print(f'FrameViz {version} · {len(pages)} routes, {len(spec)} pairs, {len(data["demos"])} downloads')
