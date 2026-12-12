import guideData from '../../../content/lessons.json'
import site from '../../../site.json'
export const {base}=site
export function route(key,lang=''){
    const [name,section]=key.split('/')
    const [slug,pair]=name.split(':')
    const path=slug==='browse'||slug.startsWith('group-')?'':slug+'/'+(pair?pair+'/':'')
    return base+'zh/docs/'+path+(lang?'?lang='+lang:'')+(section?'#s-'+section:slug.startsWith('group-')?'#'+slug:'')
}
// All HTML below comes from the pinned lesson catalog. Never use URL/user input as markup.
export function resolveLinks(html){
    return html.replace(/(href|src)="([^"]+)"/g,(match,attr,path)=>{
        if (path.startsWith('#'))return 'href="'+route(path.slice(1))+'"'
        if (path.startsWith('../index.html'))path='zh/'+path.slice(13)
        else if (path.startsWith('../assets/'))path='media/'+path.slice(10)
        else if (path==='../docs/trajectory.png')path='media/trajectory.png'
        else if (['lesson.html','trajectory.html','play.html','trajectory.py','handoff.zip'].includes(path))path='downloads/'+path
        else if(!/^(demos|results)\//.test(path))return match
        return attr+'="'+base+path+'"'
    })
}

const {groups,pairs,examples,aliases,details,reverse}=guideData;
const flat=groups.flatMap(g=>g[2]),entries=Object.fromEntries(flat.map(e=>[e[0],e]));
const topics=flat.map(e=>e[0]),languages=['Python','C++'],keys=['py','cpp','both'];
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const repo='https://github.com/qqfly/frameviz/blob/v'+guideData.version+'/';
const release='https://github.com/qqfly/frameviz/releases/download/v'+guideData.version+'/FrameViz-'+guideData.version+'-';
const zip=release+'examples.zip';
const link=(p,t)=>'<a href="'+repo+p+'" target="_blank" rel="noreferrer">'+t+' ↗</a>';
const go=(id,text)=>'<a href="#'+id+'">'+(text||entries[id][1])+'</a>';
const title=(id,t)=>'<h2 id="s-'+id+'">'+t+'</h2>';
const prose=t=>'<p>'+t+'</p>';
const output=t=>'<pre class="output">'+esc(t)+'</pre>';
const normal=s=>s.toLowerCase().replace(/[_\s:.-]/g,'');
function mark(text){
    const rx=/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\/\/[^\n]*|#(?!include)[^\n]*)|\b(auto|const|float|return|std|if|void|try|finally|for|in|def|from|import|as|True|False|None|class|int|new|else|while|bool|constexpr|true|false)\b|\b([A-Za-z_]\w*)(?=\()|\b(\d+(?:\.\d+)?f?)\b/g;
    let start=0,html='';
    for(const m of text.matchAll(rx)){
        html+=esc(text.slice(start,m.index))+'<span class="t'+m.slice(1).findIndex(Boolean)+'">'+esc(m[0])+'</span>';start=m.index+m[0].length;
    }
    return html+esc(text.slice(start));
}
function block(label,body,id='',style=''){
    const action=style==='part'?'<small>源码节选</small>':'<button type="button" class="copy">复制</button>';
    return '<div class="codebox '+style+'"><div class="topline"><span>'+esc(label)+'</span>'+action+'</div><pre tabindex="0" '+(id?'id="'+id+'"':'')+'>'+mark(body)+'</pre></div>';
}
function table(head,rows){
    return '<div class="table"><table><thead><tr>'+head.map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(s=>'<td>'+s+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
const photo=(src,alt,cls='')=>'<figure class="shot '+cls+'"><img src="'+src+'" alt="'+alt+'"><figcaption>'+alt+'</figcaption></figure>';
function pictures(key){
    if(key==='scene_tree')return '<!--player:tree-->';
    if(key==='target_trajectory')return '<!--player:trajectory-->';
    if(key==='scene_slider')return '<!--player:slider-->';
    if(key==='pointcloud_mesh')return '<!--player:layers-->';
    const e=examples[key],multi=e.labels.length;
    const buttons=multi?'<div class="viewsteps">'+e.labels.map((t,i)=>'<button type="button" data-frame="'+i+'" aria-pressed="'+(i===0)+'">'+t+'</button>').join('')+'</div>':'';
    return '<figure class="preview '+key+'">'+buttons+e.pics.map((set,i)=>'<div class="visual '+(set.length>1?'two':'')+'" '+(i?'hidden':'')+'>'+set.map((name,j)=>'<img src="results/'+name+'.png" alt="'+esc(entries[key][1]+(multi?' · '+e.labels[i]:'')+(set.length>1?(j?' · 俯视图':' · 斜视图'):''))+'">').join('')+'</div>').join('')+'<figcaption>'+e.cap+'</figcaption></figure>';
}
function rail(id,query){
    const f=normal(query);
    let h='<a class="top" href="../index.html">产品首页</a><a class="top '+(id==='browse'?'current':'')+'" href="#browse">全部教程与示例</a>',n=0;
    for(const [key,name,items] of groups){
        const show=items.filter(e=>!f||normal([name,...e.slice(0,4),aliases[e[0]]||''].join(' ')).includes(f));
        if(!show.length)continue;
        n+=show.length;
        const opened=f||show.some(e=>e[0]===id)||(id==='browse'&&['start','draw'].includes(key));
        if(key==='api'||key==='start')h+='<div class="label">'+(key==='api'?'参考资料':'教程')+'</div>';
        h+='<details '+(opened?'open':'')+'><summary>'+name+'</summary>'+show.map(([k,t])=>'<a href="#'+k+'" '+(id===k?'class="current" aria-current="page"':'')+'>'+t+'</a>').join('')+'</details>';
    }
    return resolveLinks(h+(n?'':'<p class="muted">没有找到。试试点云、onEvent 或 View ID。</p>'));
}
function browse(){
    return '<h1 id="browse">教程与示例</h1><p class="intro">从绘制三维对象开始，逐步学习坐标变换、相机控制和事件回调。最后通过三个算法调试案例，练习检查输入和验证计算结果。</p><div class="primary">'+go('hello_world','基础绘图')+go('compare','Python 与 C++ 对照')+go('group-debug','算法调试案例')+'</div>'+groups.map(([key,t,items])=>'<h2 id="group-'+key+'">'+t+'</h2>'+items.map(([k,name,desc])=>'<a class="row" href="#'+k+'"><div><b>'+name+'</b><span>'+desc+'</span></div><i>→</i></a>').join('')).join('');
}
function pager(id,ids){
    const i=ids.indexOf(id);
    const cell=(key,back)=>key?'<a href="#'+key+'"><small>'+(back?'← 上一篇':'下一篇 →')+'</small><strong>'+(entries[key]?.[1]||details[key][1])+'</strong></a>':'<span></span>';
    return '<div class="pager">'+cell(ids[i-1],true)+cell(ids[i+1],false)+'</div>';
}
function excerpt(str,selection){
    return selection.split(',').map(range=>{
        const [a,b]=range.split('-').map(Number);
        const lines=str.split('\n').slice(a-1,b);
        const n=Math.min(...lines.filter(t=>t.trim()).map(t=>t.search(/\S/)));
        return lines.map(line=>line.slice(n)).join('\n');
    }).join('\n\n').trim();
}
function extract(key,i,from){
    if(key==='multi_view'&&i===0)return block('Python · 可直接运行的双视图示例',guideData.demos.two_views,'','runnable');
    const e=examples[key],segments=from||e.ranges[i];
    return block(languages[i]+'  ·  '+'第 '+segments.split(',').map(x=>{const [a,b]=x.split('-');return a===b?a:a+'–'+b}).join('、')+' 行',excerpt(e.src[i],segments),'','part');
}
const cmake='cmake -S examples/cpp -B .cache/cpp-examples \\\n  "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK" \\\n  -DCMAKE_BUILD_TYPE=Release';
const installCapture='python -m pip install "frameviz[capture]==0.5.2" numpy\npython -m playwright install chromium';
function cmd(key,i){
    const e=examples[key],p=pairs[key];
    const bin='./.cache/cpp-examples/bin/'+p[1].split('/')[2]+'/'+key;
    let command=i?'cmake --build .cache/cpp-examples --target '+key+'\n'+(key==='load_mesh_and_labels'?'python3 examples/python/01_basic_primitives/serve_sample_mesh.py --run \\\n  ':'')+bin:'python '+p[0];
    if(['save_png','export_html'].includes(key)&&i)command='export FRAMEVIZ_PYTHON="$(python -c \'import sys; print(sys.executable)\')"\n'+command;
    return command+e.args;
}
function ending(key,i){
    if(key==='colors_and_transparency')return '循环结束后自动退出，也可按 Ctrl+C 提前结束。';
    if(key==='save_png'||key==='export_html')return '写入当前目录后程序自动退出。建议在新解压的示例目录中运行。';
    if(!i&&['scene_slider','picking','gizmo','target_trajectory','widget_panel'].includes(key))return '回到终端按 Ctrl+C 结束。';
    return '按终端提示用 Enter 继续或退出。';
}
function commands(key,i){
    const setup=i?'<details class="setup"><summary>第一次编译时配置 CMake</summary><p>在解压的 SDK 目录运行 <code>./install-runtime.sh</code>，再回示例包根目录，用实际 SDK 路径替换下方路径。</p>'+block('终端',cmake)+'</details>':'';
    if(key==='scene_slider'){
        const command=cmd(key,i), bin=command.split('\n').pop();
        return setup+block(languages[i]+' · 连续更新',command+' --mode continuous','cmd'+(i?'Cpp':'Py'))+
            prose(ending(key,i)+'接着运行第二条命令，把滑块拖到同一位置。')+
            block(languages[i]+' · 松手更新',bin+' --mode commit')+'<p class="muted">'+ending(key,i)+'</p>';
    }
    return setup+block(i?'C++ · 构建和运行':'Python · 运行',cmd(key,i),'cmd'+(i?'Cpp':'Py'))+'<p class="muted">'+ending(key,i)+'</p>';
}
function source(key,i){
    const path=pairs[key][i];
    return '<details class="full"><summary>'+languages[i]+' 完整源码　<span>'+path.split('/').pop()+'</span></summary>'+block(path,examples[key].src[i],'src'+i,'whole')+link(path,'在 GitHub 上查看')+'</details>';
}
function languagePanel(key,n){
    const list=n===2?[0,1]:[n],e=examples[key];
    const tabs='<div class="switch" aria-label="选择代码语言">'+['Python','C++','并排对照'].map((lang,i)=>'<button class="lang" id="lang-'+keys[i]+'" data-lang="'+i+'" aria-pressed="'+(i===n)+'">'+lang+'</button>').join('')+'</div>';
    const setup='<p>先'+go('install','安装 SDK')+'，再解压 <a href="'+zip+'">0.5.2 示例包 ↓</a>。在终端进入示例包的根目录，运行下面的命令。'+(n===2?'两套程序任选一套即可。':'')+'</p>';
    const extras=(['save_png','export_html'].includes(key)?'<p>即使用 C++ 导出，也需要 Python 和 Chromium。激活虚拟环境后，先安装这两个依赖。</p>'+block('终端',installCapture):'')+
        (key==='load_mesh_and_labels'&&n!==0?prose('C++ 例子需要一个模型 URL。下面用包里的 Python 辅助脚本在本机提供 STL 文件，并把 URL 传给可执行程序。'):'');
    const cxx=n!==0?'<p class="muted">C++ 编译请保留整个示例包。部分入口文件还会引用包内的 example_interrupt.hpp。</p>':'';
    return tabs+'<div class="'+(n===2?'twocol':'')+'">'+list.map(i=>extract(key,i)).join('')+'</div>'+
        '<div class="muted short">'+go('compare:'+key,'对照 Python 和 C++ →')+'</div>'+
        title('run','在本机运行')+setup+extras+list.map(i=>commands(key,i)).join('')+
        title('source','完整源码')+cxx+list.map(i=>source(key,i)).join('');
}
function example(key){
    const e=examples[key];
    let extra='';
    if(key==='picking')extra=prose('平移前后，中心点都对应数组的第 5 行，变的是世界坐标。本机运行步骤见'+go('connect','用 Python 接入 C++ 程序')+'。下面的单语言示例只演示拾取。');
    if(key==='target_trajectory'||key==='multi_view')extra=prose(go('target_trajectory/dual','双视图轨迹示例源码 →')+(key==='multi_view'?'　'+go('multi_view/simple','下载简化版 Python 脚本 →'):''));
    if(key==='instancing')extra=prose(go('instancing/wave','批量更新 512 个方块 →')+'　'+go('instances','批量实例的最小示例 →'));
    if(key==='pointcloud_mesh')extra=prose(go('pointcloud_mesh/layers','下载分步绘图脚本 →')+'　单独绘制'+go('points','彩色点云')+'或'+go('mesh','曲面网格')+'，或查看'+go('picking','点云拾取')+'。');
    return pictures(key)+(e.result?output(e.result):'')+extra+title('code',e.task)+prose(e.tip)+'<!--languages-->'+extraLab(key)+
        (key==='export_html'?title('path','检查轨迹中的姿态变化')+prose('从侧面观察轨迹，第五个坐标系的 Z 轴与相邻两帧方向相反。在空目录中运行 trajectory.py 可生成同一份动画。')+block('终端','python trajectory.py')+'<div class="primary"><a href="play.html" target="_blank" rel="noreferrer">转动和播放 ↗</a><a href="trajectory.py" download>下载生成脚本 ↓</a><a href="play.html" download>下载动画 ↓</a><a href="trajectory.html" target="_blank" rel="noreferrer">静态版本 ↗</a></div>':'');
}
function mini(key){
    const [topic,name,desc,src]=details[key];
    return '<h1>'+name+'</h1><p class="intro">'+desc+'</p>'+photo('../assets/'+key+'.png',name,'mini')+title('code','画出上图')+prose(go('install','安装 Python 包')+' 和 NumPy 后，'+(key==='model'?'先在解压后的示例包里进入 <code>examples/python/01_basic_primitives</code>，这样才能导入同目录的 serve_sample_mesh。':'')+'在 Python 交互环境运行。看完输入 <code>v.close()</code> 结束。')+block('Python',src)+prose('查看'+go(topic,'相应的双语言示例')+'。仓库例子的参数与上图不同。')+(key==='points'?prose(go('picking','点中一个点，读出原始行号 →')):key==='instances'?prose(go('instancing/wave','一次更新 512 个方块 →')):'');
}

const sdkLinks='<div class="primary"><a href="'+release+'cpp-sdk-macos-arm64.tar.gz">macOS SDK ↓</a><a href="'+release+'cpp-sdk-linux-x86_64.tar.gz">Linux SDK ↓</a><a href="'+zip+'">示例 ZIP ↓</a></div>';
const first='import frameviz as fv\nviz = fv.open()\nbox = viz.add_box(color="orange")';
const firstCpp='#include <frameviz/viz.hpp>\n#include <iostream>\n\nint main() {\n    auto viz = frameviz::Viz::open();\n    auto box = viz->addBox();\n    viz->setColor(box, {1, 0.65f, 0});\n    std::cin.get();\n    viz->close();\n}';
const compareTips={
    picking:'Python 用 on_pick 注册回调。C++ 用 onEvent 订阅 picked 事件。拿到 point_index 后，两边都用它查输入数组，再从 point_world 读出世界坐标。',
    lines_indices:'两段线的索引在 Python 里写成两行，在 C++ 里展开成四个整数。省略索引就会依次连线。',
    pointcloud_mesh:'Python 用 N × 3 数组装坐标，C++ 依次放入 x、y、z。传多边形时，注意顶点数 4 在两种写法中的位置。',
    scene_slider:'两边的回调都从 value 读新位置。C++ 这里还传了单位四元数，表示保持初始朝向。',
    target_trajectory:'两边都从 world_transform 取终点。Python 用数组一次算出 96 个位置，C++ 用循环依次放进浮点数组。'
};
const steps={
    picking:[['画九个点','11-12','17-20,22-28'],['开启点拾取','13-13','32-33'],['读索引和坐标','15-18,29-29','35-47']],
    pointcloud_mesh:[['传入点云','23-38','24-42'],['三角形','43-66','45-64'],['多边形','43-52,67-69','45-51,61-61,63-63,65-67']],
    scene_slider:[['创建滑条','9-11','19-21'],['移动方块','12-13','22-24'],['重置','15-19','25-28']],
    target_trajectory:[['收到拖动事件','27-31','35-39'],['计算轨迹','16-18','21-26'],['更新原对象','19-23','27-32']]
};
function twoCodes(key,idx){
    const modes=steps[key];
    const mode=modes?.[idx];
    return '<div class="twocol">'+extract(key,0,mode?.[1])+extract(key,1,mode?.[2])+'</div>';
}
function switchSteps(key,selected){
    const modes=steps[key];

    const active=Number.isInteger(selected)&&modes?.[selected]?selected:key==='picking'?2:0;
    const heads=modes?'<div class="viewsteps steps">'+modes.map(([t],i)=>'<button data-pair="'+key+'" data-action="'+i+'" aria-pressed="'+(active===i)+'">'+t+'</button>').join('')+'</div>':'';
    return heads+'<div id="duocode">'+twoCodes(key,active)+'</div>';
}
function compare(key){
    if(!own(examples,key))key='picking';
    const e=examples[key];
    const select='<label class="picklist">选择示例<select id="pair">'+groups.filter(g=>g[2].some(t=>own(examples,t[0]))).map(([id,title,rows])=>'<optgroup label="'+title+'">'+rows.filter(t=>own(examples,t[0])).map(([id,t])=>'<option value="'+id+'" '+(key===id?'selected':'')+'>'+t+'</option>').join('')+'</optgroup>').join('')+'</select></label>';
    const opts=['picking','pointcloud_mesh','scene_slider','target_trajectory'].map(id=>go('compare:'+id,({picking:'点云拾取',pointcloud_mesh:'点与面',scene_slider:'滑条',target_trajectory:'轨迹更新'})[id])).join('');
    return '<div class="comparebar">'+select+'<div>'+opts+'</div></div>'+
        '<div class="comparelead"><img alt="'+entries[key][1]+'" src="results/'+key+'0.png"><div><b>'+e.task+'</b><p>'+(compareTips[key]||e.tip)+'</p></div></div>'+
        '<!--steps-->'+
        '<p class="muted">下面收录了发行包里的两个完整程序，任选一种语言即可。'+go(key,'查看示例和运行命令 →')+'</p>'+
        title('source','完整源码')+source(key,0)+source(key,1)+
        title('work','跨语言协作')+'<p>两个示例分别介绍如何接入另一种语言已创建的视图。</p><div class="primary">'+go('connect','C++ 画点云，Python 接入')+go('handoff','Python 画方块，C++ 接入')+'</div>';
}
function beforeAfter(a,b,x,y){
    return '<div class="pairshots"><figure><img src="'+a+'" alt="'+x+'"><figcaption>'+x+'</figcaption></figure><figure><img src="'+b+'" alt="'+y+'"><figcaption>'+y+'</figcaption></figure></div>';
}
function connect(){
    return beforeAfter('../assets/points0.png','../assets/points1.png','第一次点中心点，X = 0','平移后再点中心点，X = 1')+
    table(['C++ 收到的事件','数组索引','输入坐标','世界坐标'],[['第一次点选','4','[0, 0, 0.25]','[0, 0, 0.25]'],['Python 平移后','4','[0, 0, 0.25]','<b>[1, 0, 0.25]</b>']])+
    prose('网页演示在浏览器中运行。表格记录了本机运行以下示例时，C++ 两次收到的拾取事件。')+
    prose('<a href="../index.html#reproduce" target="_self">查看九点拾取实录和运行步骤 →</a>')+
    title('prepare','准备两个终端')+prose('用同一台机器、同一用户运行两个程序。先按'+go('install','安装说明')+'装好两种 SDK，在终端 A 进入解压的示例包根目录。')+
    title('create','终端 A　画九个点')+prose('把 CMAKE_PREFIX_PATH 换成 SDK 所在的目录。程序运行后，点击方阵中心的点，保留这个窗口。')+block('C++ · 终端 A',cmake+'\n'+cmd('picking',1))+
    output('Point 4: input=[0.0,0.0,0.25], hit=[0,0,0.25]')+
    title('move','终端 B　平移点云')+prose('在终端 B 进入安装了 FrameViz 的 Python 交互环境。只有一个视图时可直接连接。若有多个视图，先用 <code>fv.list_views()</code> 查看，再把连接语句换成 <code>viz = fv.connect(view_id="实际的视图 ID")</code>。')+
    block('Python · 终端 B','import frameviz as fv\nviz = fv.connect()\ncloud = next(o["handle"] for o in viz.list_objects()\n             if o["type"] == "points")\nviz.set_transform(cloud, position=[1, 0, 0])')+
    prose('这个示例只有一片点云，初始位置为零。这里传入绝对位置，重复执行同一句不会再向前走一个单位。')+
    title('read','回到终端 A　再读一次')+prose('在图里点击移动后的中心点。C++ 会打印第二行。')+
    output('Point 4: input=[0.0,0.0,0.25], hit=[1,0,0.25]')+
    prose('在 Python 中输入 <code>viz.close()</code>，再点一次，C++ 仍会收到事件。最后在终端 A 按 Enter 结束。')+
    prose(go('compare:picking','对照 on_pick 和 onEvent 的用法 →'));
}
function handoff(){
    return beforeAfter('results/handoff0.png','results/handoff1.png','Python 新建蓝色方块','C++ 移动方块并改为橙色')+
    prose('Python 保留绘图返回的句柄。C++ 接入同一视图，按名称查找并移动方块。待 C++ 程序退出后，用原句柄查询新位置。')+
    '<div class="primary"><a href="handoff.zip" download>下载这个例子的 3 个源文件 ↓</a>'+go('install','准备 Python 和 C++ SDK')+'</div>'+
    title('build','先编译 C++ 程序')+
    prose('这是教程附带的小例子。解压上面的 ZIP，两个终端都进入 handoff 目录。先在终端 B 替换 SDK 路径并编译。')+
    block('终端 B','cmake -S . -B build "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK" -DCMAKE_BUILD_TYPE=Release\ncmake --build build --target move_box')+
    '<details class="full"><summary>CMakeLists.txt</summary>'+block('CMake',reverse['CMakeLists.txt'])+'</details>'+
    title('open','终端 A　用 Python 画方块')+
    prose('本例按只有一个视图的情况编写。先确认两个终端在同一台机器、同一用户下。运行后保留窗口，暂时不要按 Enter。')+
    block('终端 A','python owner.py')+block('owner.py',reverse['owner.py'])+
    title('edit','终端 B　修改方块')+prose('运行下面的命令。C++ 检查场景中是否恰好有一个名为 handoff-box 的对象，以免误改其他对象。')+
    block('终端 B','./build/move_box')+block('main.cpp',reverse['main.cpp'])+
    title('check','终端 A　读回结果')+prose('等 C++ 退出后，在终端 A 按 Enter。方块的世界位置应该是下面这三个数。再按一次 Enter 关闭视图。')+
    output('[1.0, 0.0, 0.25]')+prose('这次持有视图的是 Python。C++ 的 connect 只接入已有视图，关闭这个连接后，Python 仍然可以继续操作。');
}
const methodPairs=[
    ['新建视图','fv.open','Viz::open','hello_world'],['接入已有视图','fv.connect','Viz::connect','connect'],
    ['画点云','add_points','addPoints','pointcloud_mesh'],['按索引连线','add_lines','addLines','lines_indices'],
    ['生成网格','add_mesh','addMesh','mesh_color_modes'],['加载模型','load_mesh','loadMesh','load_mesh_and_labels'],
    ['批量画图','add_instances','addInstances','instancing'],['更新位姿','set_transform','setTransform','handoff'],
    ['查询世界位置','get_transform','getTransform','scene_tree'],['选中一个点','on_pick','onEvent("picked", …)','picking'],
    ['拖动目标','on_transform','onEvent("transformed", …)','target_trajectory'],['控件回调','on_widget_change','onWidgetChange','scene_slider'],
    ['保存图片','screenshot','screenshot','save_png'],['导出三维图','export_html','exportHtml','export_html']
];
function apiLink(cpp,to,label){
    if(to==='connect'||to==='handoff')to=cpp?'handoff':'connect';
    return '<a href="'+route(to,cpp?'cpp':'py')+'">'+label+'</a>';
}
function api(cpp){
    return title('start','最小示例')+prose(cpp?'在已链接 frameviz::cpp 的项目中使用。运行后可以看到一个橙色方块，按 Enter 结束。':'在 Python 交互环境中逐行运行，画面中会出现一个橙色方块。查看后输入 viz.close()。')+
    block(cpp?'C++':'Python',cpp?firstCpp:first)+
    title('methods','按任务找接口')+prose('这里列的是教程用到的常用接口。点击任务看结果、参数和完整代码。')+
    table(['任务',cpp?'C++':'Python',cpp?'Python':'C++'],methodPairs.map(([label,a,b,to])=>[apiLink(cpp,to,label),'<code>'+esc(cpp?b:a)+'</code>','<code>'+esc(cpp?a:b)+'</code>']))+
    prose(link(entries[cpp?'cpp':'python'][4],cpp?'查看公开头文件和重载':'查看 Viz 方法签名与参数'));
}
function other(key){
if(groups.find(g=>g[0]==='debug')[2].some(e=>e[0]===key))return '<!--debug-->'
switch(key){

case 'connect':return connect();
case 'handoff':return handoff();
case 'install':return prose('以下命令适用于 Apple 芯片的 Mac 和 Ubuntu 22.04 / 24.04 x86-64。两种语言任选一种。')+
    title('py','安装 Python 包')+prose('使用 Python 3.9 或更新版本。在终端创建虚拟环境，然后进入 Python。')+
    block('终端','python3 -m venv .venv\nsource .venv/bin/activate\npython -m pip install frameviz==0.5.2 numpy\npython')+
    block('Python',first)+prose('能看到橙色方块就可以开始了。在交互环境中输入 <code>viz.close()</code> 关闭视图。独立脚本要在绘制完成后加 <code>viz.keep_running()</code>，按 Ctrl+C 结束。')+
    title('cpp','准备 C++ SDK')+prose('下载对应架构的 SDK 和共用示例 ZIP 并解压。命令按单配置 CMake 和 C++17 编译器编写。')+
    sdkLinks+prose('先在 SDK 目录执行安装脚本。')+block('SDK 目录','./install-runtime.sh')+prose('切换到示例包根目录，把 CMAKE_PREFIX_PATH 换成 SDK 解压后的绝对路径。')+block('示例包根目录',cmake+'\n'+cmd('hello_world',1))+prose('看到方块和球之后按 Enter 结束。')+
    title('samples','运行配套示例')+prose('Python 也可以直接使用同一份 <a href="'+zip+'">示例 ZIP</a>。在解压目录里运行下方命令，也可在其他空目录执行 <code>python -m frameviz download-examples</code> 获取示例。')+
    block('示例包根目录',cmd('hello_world',0))+prose(go('hello_world','查看预期结果')+'　'+go('runtime','没有弹出窗口？')+'　'+link('docs/INSTALLATION.md','平台和版本要求'));
case 'concepts':return photo('results/python-terminal-and-view.webp','在 Python 中逐行输入命令，右侧是对应的视图。')+
    title('object','对象和句柄')+block('Python · 逐行运行',first+'\nviz.set_transform(box, position=[1, 0, 0])\nprint(viz.get_transform(box)["position"])')+prose('add_box 返回的 box 是方块的句柄。用这个句柄调用 set_transform，原来的方块就移到了 X = 1。')+
    title('view','视图和窗口')+prose('场景里只有一个方块，却可以有多台相机。新开一个俯视窗口，再把方块移回原点。两个窗口都会显示这次移动。')+
    block('Python · 接着运行','top = fv.open(share_scene=viz.scene_id, reuse_browser=False)\ntop.set_camera_view(eye=[0, 0, 5], target=[0, 0, 0], up=[0, 1, 0])\nviz.set_transform(box, position=[0, 0, 0])')+prose('两个视图中方块都回到原点。看完依次输入 top.close() 和 viz.close()。'+go('multi_view','查看双视图示例 →'));
case 'projection':return '<!--player:projection-->'+prose('“透视”和“针孔内参”都遵循近大远小的规律。前者用垂直视场角设置视野，后者直接填入焦距和主点。试着把 cx 从 525 调到 450，主点就回到了图像的水平中心。切到正交投影后，远近才不再影响方块的显示大小。')+demoSource('projections')+
    title('perspective','先看远近')+block('Python · 逐行运行','import frameviz as fv\nv = fv.open()\nv.set_view_config(show_axes=False, show_grid=False)\nv.add_box(position=[-1, 0, 0], color="#1879ce")\nv.add_box(position=[1, 2, 0], color="#f48d12")\nv.set_camera_view(eye=[0, -4, 2], target=[0, 1, 0], fov=38)')+
    title('ortho','切换到正交投影')+block('Python','v.set_camera_view(projection=fv.Orthographic(ortho_height=2.7))')+prose('正交高度使用场景单位。两个方块的边长都是 1，投影后的宽度相同。')+
    title('pinhole','用一组示例内参')+block('Python','lens = fv.Pinhole(fx=490, fy=490, cx=525, cy=205, image_size=(900, 410))\nv.set_camera_view(projection=lens)')+prose('这里用的是示例值。要和实际拍摄的图像对齐，请换成标定得到的焦距、主点和对应的图像尺寸。')+
    title('mount','让相机跟着坐标系走')+prose('这里创建一个参考节点，把相机装在它上方。相机局部 −Z 朝前，+Y 朝上。节点沿 X 移动时，相机也会移动。挂载期间不能用鼠标自由转动相机。')+
    block('Python','mount = v.add_node(name="camera mount")\nv.set_camera_view(reference_frame=mount, position=[0, 0, 6],\n                  quaternion=[0, 0, 0, 1])\nv.set_transform(mount, position=[1, 0, 0])\nworld = v.get_camera_view()\nv.set_camera_view(reference_frame=None, **world)')+prose('最后两行保留当前位置并解除挂载。用 v.close() 结束。'+link('docs/SCENE_TREE.md','针孔内参、裁剪面与参考坐标系'));
case 'lan':return title('host','在发起端启动独立 Host')+prose('仅在可信局域网中使用。以下以 macOS 的 C++ SDK 为例。在解压后的 SDK 目录运行，先把例子中的 IP 换成本机实际的局域网地址。')+
    block('终端 A','./bin/frameviz-server --lan-address 192.168.1.20')+title('send','生成只读链接')+prose('在同一台电脑的另一个终端启动 Python，连接到上面启动的 Host。')+block('Python · 交互环境',first+'\nprint(viz.get_lan_view_link())')+
    title('observe','从另一台电脑查看')+prose('把刚才的只读链接发给同一网络的同事。对方可以转动自己的相机。你在 Python 中执行下方语句，两边的方块都会移动。')+
    block('Python','viz.set_transform(box, position=[1, 0, 0])')+prose('关闭视图或让视图切换到另一个场景后，链接失效。不要转发本机 Viewer 的私有会话地址。若无需同步更新，直接'+go('export_html','导出离线 HTML')+'。')+link('docs/SCENE_TREE.md','只读分享说明');
case 'vue':return photo('results/vue0.png','左边的按钮属于应用，右边的方块和球由 Python 创建。')+
    title('setup','从完整仓库运行')+prose('使用 0.5.2 源码、已安装的工作区依赖和匹配的 Python SDK。示例 ZIP 不含 Vue 工程。')+
    block('仓库根目录 · 终端 A','pnpm --filter @frameviz/vue build\npnpm --filter @frameviz/vue exec vite build --config ../../examples/vue/vite.config.mjs\npython3 -m http.server 8000 --bind 127.0.0.1 --directory examples/vue/dist')+
    block('仓库根目录 · 终端 B','python examples/vue/open_scene.py')+
    title('remount','卸载并重新显示')+prose('点 Hide viewer，右边的组件会被卸载。点 Show viewer，同一个 Host 仍然保存着场景，方块和球会重新出现。在终端 B 按 Enter 关闭场景，终端 A 用 Ctrl+C 停止服务。')+
    title('component','把组件接到现有视图')+block('Vue · 渲染函数',guideData.vue,'','part')+prose('viewId 选择启动程序创建的视图，sessionToken 由启动程序在运行时传入。不要把含凭据的地址写进源码或分享出去。')+link('examples/vue/embedded_viewer.html','页面源码')+'　'+link('examples/vue/open_scene.py','Python 启动程序');
case 'slider_app':return photo('results/vue-sliders.webp','应用自带滑条，Python 后端更新方块的位置和朝向。')+
    title('demo','运行滑条应用')+prose('需要完整仓库、Python 3、Node、pnpm 和 Rust。在 0.5.2 源码根目录运行。')+block('终端','bash examples/apps/simple_slider/run-demo.sh')+
    prose('拖动 X 或转动 Z，观察右边的方块。点 Reset 回到起点，在终端按 Enter 停止。')+
    title('backend','后端如何更新方块')+prose('Vue 负责界面。后台程序收到位置和四元数后，通过之前保留的句柄更新同一个对象。')+
    block('Python · 后端节选','self.viz.set_transform(self.box_handle, pos=self.pos, quat=self.quat)')+
    block('C++ · 后端节选','state_.viz->setTransform(state_.box_handle, state_.pos, state_.quat);')+
    prose('上面的脚本默认运行 Python 后端。切换到 C++ 需要单独准备 SDK 和业务连接。'+link('examples/apps/simple_slider/README.md','C++ 构建与启动命令'));
case 'python':return api(false);
case 'cpp':return api(true);
case 'vueapi':return title('props','连接参数')+table(['属性','用途'],[['name','注册时使用的组件名称。'],['viewId','复用已有视图。'],['sceneId','绑定指定场景。'],['authToken','由应用在运行时提供的 Host 凭据。'],['showWidgetPanel','是否显示场景控件，默认为关闭。']])+
    title('events','什么时候能操作视图？')+prose('ready 表示绘图核心已就绪，registered 表示组件已向 Host 注册，回调中能读到 viewId 和 sceneId。连接失败时检查 error。')+
    block('TypeScript · 公开类型',guideData.types)+link(entries.vueapi[4],'类型定义')+'　'+go('vue','查看嵌入示例');
case 'coords':return photo('../docs/trajectory.png','第 5 个坐标系仍在轨迹上，但绿色 Y 轴和蓝色 Z 轴反了。')+
    title('pose','七个数怎样表示位姿')+prose('前三个数是局部位置 x、y、z，后四个是四元数 x、y、z、w。第一个例子不旋转，第二个绕局部 X 轴翻转 180°。')+output('[0, 0, 0,  0, 0, 0, 1]\n[0, 0, 0,  1, 0, 0, 0]')+
    title('world','相对哪个原点？')+block('Python · 逐行运行','import frameviz as fv\nv = fv.open()\nparent = v.add_node(position=[-1, 0, 0])\nbox = v.add_box(parent=parent, position=[0, 0, 0.25])\nprint(v.get_transform(box)["position"])\nprint(v.get_transform(box, space="world")["position"])')+
    prose('两行分别是 [0, 0, 0.25] 和 [−1, 0, 0.25]。输入 v.close() 结束。')+go('scene_tree','切换父坐标系 →');
case 'runtime':return title('check','先查当前环境')+block('终端','python -c "import frameviz as fv; print(fv.__version__)"\npython -m frameviz runtime-info')+
    prose('第一条命令应该打印当前 Python 使用的 SDK 版本，这份教程使用 0.5.2。第二条显示本机运行时的选择信息。如果导入失败，检查终端和编辑器是否使用同一个虚拟环境。')+
    title('probe','让浏览器单独打开一个视图')+block('Python · 交互环境','import frameviz as fv\nv = fv.open(window_mode=1, reuse_browser=False)\nv.add_box(color="orange")')+
    prose('有桌面环境时应打开浏览器并看到橙色方块。用 v.close() 退出。存成脚本时在末尾加 v.keep_running()，避免程序一画完就结束。')+
    title('issues','根据现象检查')+table(['现象','检查方法'],[['没有窗口','window_mode=0 只创建视图。没有图形桌面时请看终端里的私有 Viewer 地址。'],['打开了之前的标签页','要同时比较两个视图，给每次 open 传 reuse_browser=False。'],['提示桌面应用版本不匹配','默认会尝试浏览器。需要桌面窗口时，用 python -m frameviz install-host 安装匹配版本。'],['connect 无法确定视图','先用 fv.list_views() 查看，再给 fv.connect(view_id=…) 指定唯一目标。'],['保存 PNG 或 HTML 时报错','核对 frameviz[capture] 和 Chromium 是否已安装。C++ 导出还要指定对应的 Python 解释器。']])+link(entries.runtime[4],'安装和平台说明');
}
}


function labImage(name,alt){return '<img src="results/'+name+'.png" alt="'+alt+'">'}
function flipbook(key,rows,start=0,play=false){
    return { key, rows:rows.map(([label,image,note])=>({label,image:resolveLinks(image),note})), start, play }
}
function treeLab(){
    const {labels,pics}=examples.scene_tree;
    const notes=['方块在左侧原点正上方，局部 X 为 0。','换到右侧坐标系后，方块还在原处。它在新原点左边 2 个单位。','把局部 X 设为 0，方块移到右侧原点上方。方块沿 X 加宽一倍，蓝球仍在它上方 0.5 处。'];
    return flipbook('tree',labels.map((label,i)=>{
        const values=[['父节点',i?'Right frame':'Left frame'],['局部 X',[0,'−2',0][i]],['世界 X',['−1','−1',1][i]]];
        const metrics='<div class="metrics">'+values.map(([name,value])=>'<div>'+name+'<b>'+value+'</b></div>').join('')+'</div>';
        return [label,labImage(pics[i][0],i<2?'橙色方块在左边':'橙色方块移到右边并加宽')+metrics,notes[i]];
    }),0,true);
}
function sliderLab(){
    const modes=['continuous','commit'],names=['连续更新','松手更新'];
    const notes=['按住滑块，两个方块都在原点。','两个滑块读数相同。连续模式的方块跟着滑块移动，松手模式的方块还在原点。','松开鼠标，松手模式的回调也执行了。两边的方块移到了同一位置。'];
    return flipbook('slider',examples.scene_slider.labels.map((label,i)=>{
        const images=modes.map((mode,j)=>{
            const row=guideData.slider[mode][i], val=n=>n.toFixed(2);
            const status='滑块 '+val(row.knob)+'　方块 X = '+val(row.x);
            return '<div><div class="mode">'+names[j]+' <code>'+mode+'</code></div>'+
                labImage(mode+i,names[j]+' · '+status)+'<div class="values"><span>滑块 '+val(row.knob)+'</span><b>方块 X = '+val(row.x)+'</b></div></div>';
        }).join('');
        return [label,'<div class="paired">'+images+'</div>','拖动实录 · '+notes[i]];
    }),1,true);
}
function layersLab(){
    const rows=[['合在一起','pointcloud_mesh0',examples.pointcloud_mesh.cap],['50 个点','layers0','从同一条曲线上每隔 40 个点取一个，能看见点与点之间的空隙。'],
        ['2,000 个点','layers1','恢复全部采样点。看似一条连贯的曲线，程序仍然只画了点。'],['只看网格','layers2','去掉外圈的点。灰色四棱锥由六个三角形组成。橙色四边形只用了底部四个顶点。']];
    return flipbook('layers',rows.map(([label,src,note])=>[label,labImage(src,note),note]));
}
function projectionLab(){
    const rows=[['透视 · 视场角','蓝色方块离相机更近，看起来也更大。'],['正交','两只方块边长相同，正交投影下看起来一样宽。'],['透视 · 针孔内参','这组内参的主点在 (525, 205)，比 900 × 410 图像的中心向右偏 75 像素。焦距也变了。']];
    return flipbook('projection',rows.map(([label,note],i)=>[label,labImage('projections'+i,note),note]));
}
function demoSource(key,show=false){
    const file=key+'.py';
    const install='python -m pip install "frameviz==0.5.2"'+(['two_views','projections'].includes(key)?'':' numpy');
    return '<div class="demo-source"><a class="get-file" href="demos/'+file+'" download>下载 '+file+' ↓</a>'+
        '<details class="full" '+(show?'open':'')+'><summary>查看完整 Python 程序</summary>'+block(file,guideData.demos[key])+'</details>'+
        block('在脚本所在目录运行',install+'\npython '+file)+'</div>';
}
function dualLab(){
    const positions=[0,5,10],xs=['0.320','1.045','1.770'];
    const rows=positions.map((j,i)=>['X = '+xs[i],'<div class="paired">'+['side','top'].map((tag,k)=>'<div><div class="mode">'+(k?'俯视图':'斜视图')+'</div><img src="../assets/'+tag+j+'.png" alt="终点 X 为 '+xs[i]+'"></div>').join('')+'</div>',
        '同一时刻的两个视图。两边的终点都在 ['+xs[i]+', 1, 0.5]。']);
    return flipbook('trajectory',rows,1,true);
}
function dualSection(){
    return title('dual','在两个窗口里查看同一条轨迹')+
        prose('运行脚本后，把两个视图并排放好。装有匹配版本的桌面 App 时，默认打开两个窗口。如果打开了两个浏览器标签页，把其中一个拖到新窗口。沿斜视图中的 X、Y 或 Z 轴移动终点，两幅图中的轨迹同步更新。转动斜视图，俯视图的方向保持不变。')+
        prose('为什么从上面看是一条直线？程序只给 Z 坐标加了一段起伏。俯视时沿 Z 轴看过去，这段高度差就看不见了。')+
        prose('第二个视图用 <code>share_scene=side.scene_id</code> 共享第一个视图的场景。拖动时，回调只需更新一次 96 个小球的位置。')+demoSource('dual_trajectory')+prose('回到终端按 Enter 关闭两个视图。');
}
function extraLab(key){
    if(key==='target_trajectory')return dualSection();
    if(key==='multi_view')return title('simple','只用 Python 打开两个视图')+
        prose('脚本优先使用匹配版本的桌面 App。如果浏览器打开两个标签页，把一个拖到新窗口并排查看。第一次按 Enter，两个视图里的方块一起移动。第二次按 Enter，关闭两个视图。')+
        demoSource('two_views');
    if(key==='pointcloud_mesh')return title('layers','分开看点云和网格')+prose('下载这个脚本，按 Enter 依次看稀疏点云、密集点云和两个网格。为看清单个点，脚本把点大小从 2 调到了 5。')+demoSource('layers');
    if(key==='instancing')return title('wave','一次更新 512 个方块')+
        '<!--player:wave-->'+
        prose('按 Enter 时，程序把更新后的两个数组一起交给 <code>update_instances</code>。方块数量没变，句柄也没变。')+demoSource('instances');
    return '';
}

function waveLab(){return flipbook('wave',[['更新前',labImage('instances0','一片由 512 个方块组成的波浪'),'每一行坐标对应一个方块。高处是黄色，低处是蓝色。'],['更新后',labImage('instances1','同一组方块的波峰变成波谷'),'相位增加 π，原先的波峰变成波谷。每个方块的颜色也跟着高度变。']])}

const players={tree:treeLab,slider:sliderLab,layers:layersLab,projection:projectionLab,trajectory:dualLab,wave:waveLab}
export {groups,entries,examples,details,keys,rail,languagePanel,switchSteps,steps}
export function article(id,pair){
    let html
    if(own(details,id)){
        html='<div id="crumb"><a href="../index.html#draw">绘图对象</a>　/　快速示例</div>'+mini(id)+pager(id,Object.keys(details))
    }else if(own(entries,id)){
        const item=entries[id],group=groups.find(g=>g[2].includes(item))
        const title=id==='compare' && pair ? entries[pair][1]+' · Python 与 C++':item[1]
        html='<div id="crumb"><a href="#browse">教程与示例</a>　/　'+go('group-'+group[0],group[1])+'</div><h1>'+title+'</h1><p class="intro">'+item[2]+'</p>'+
            (id==='compare'?compare(pair):own(examples,id)?example(id):other(id))+pager(id,topics)
    }else html=browse()
    const blocks=html.split(/<!--(languages|steps|debug|player:\w+)-->/).map((part,i)=>{
        if(i%2===0)return {html:resolveLinks(part)}
        if(part.startsWith('player:'))return {player:players[part.slice(7)]()}
        return {component:part}
    })
    return blocks
}

export {mark,excerpt,cmd,cmake,installCapture,first,firstCpp,link,zip,repo,release,esc,normal}
