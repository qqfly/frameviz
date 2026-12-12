import data from '../../../content/lessons.json'
import english from '../../../content/english.json'
import * as zh from './lessons.js'
import {base,examples,keys,steps,esc,normal,mark,excerpt,cmd,cmake,installCapture,first,firstCpp,release,zip,link} from './lessons.js'
export {base,examples,keys,steps}
const {topics:topicsEn,demos,reverse}=english
export const entries=topicsEn, details=data.details
const home=base
const names={debug:'Debugging',start:'Get started',together:'Python and C++',draw:'Points, lines and meshes',looks:'Color and shading',pose:'Objects and transforms',view:'Cameras and views',input:'Picking and dragging',widgets:'Controls',output:'Save and share',app:'Embed in an app',api:'Quick reference',notes:'Troubleshooting'}
const groups=data.groups.map(([k,,rows])=>[k,names[k],rows.map(e=>e[0])])
const ids=groups.flatMap(g=>g[2])
const title=k=>entries[k][0]
export const route=(k,lang)=>zh.route(k,lang).replace(base+'zh/docs/',home+'docs/')
export const resolveLinks=html=>html
const go=(k,label,lang)=>'<a href="'+route(k,lang)+'">'+(label||title(k))+'</a>'
const p=t=>'<p>'+t+'</p>', h=(id,t)=>'<h2 id="s-'+id+'">'+t+'</h2>'
const photo=(path,alt)=>'<figure class="shot"><img src="'+base+path+'" alt="'+esc(alt)+'"><figcaption>'+alt+'</figcaption></figure>'
const output=t=>'<pre class="output">'+esc(t)+'</pre>'
const code=(label,s,id='',part=false)=>'<div class="codebox '+(part?'part':'')+'"><div class="topline"><span>'+esc(label)+'</span>'+(part?'<small>Excerpt</small>':'<button type="button" class="copy">Copy</button>')+'</div><pre tabindex="0" '+(id?'id="'+id+'"':'')+'>'+mark(s)+'</pre></div>'
const lang=['Python','C++']
const sdk='<div class="primary"><a href="'+release+'cpp-sdk-macos-arm64.tar.gz">macOS SDK ↓</a><a href="'+release+'cpp-sdk-linux-x86_64.tar.gz">Linux SDK ↓</a><a href="'+zip+'">Examples ZIP ↓</a></div>'
const labels={picking:['Draw nine points','Enable picking','Read index and position'],pointcloud_mesh:['Point cloud','Triangles','Polygon'],scene_slider:['Create slider','Move box','Reset'],target_trajectory:['Handle drag','Compute path','Update positions']}
const labNotes={
 slider:[['Press','Both boxes start at the origin.'],['Drag','The sliders show the same number. Only the box on the left has moved.'],['Release','The commit callback runs on release. Now the boxes agree.']],
 tree:[['Initial','The box is above the left origin. Local X is zero.'],['Reparent','The box stays put. It is now two units left of its new parent.'],['Set local pose','The box moves to the right origin. The blue sphere remains 0.5 units above it.']],
 layers:[['All','The ring is a cloud of 2,000 points. The two meshes sit inside it.'],['50 points','Take every 40th sample to see the gaps between points.'],['2,000 points','At full density the dots look like a line. No segments connect them.'],['Meshes','The pyramid has six triangles. The orange face uses four base vertices.']],
 projection:[['Field of view','The nearer blue box looks larger.'],['Orthographic','The boxes have equal widths on screen.'],['Pinhole','The principal point is (525, 205), 75 pixels right of the center of a 900 × 410 image. The focal length also changes.']],
 trajectory:['0.320','1.045','1.770'].map(x=>['X = '+x,'Both views show the endpoint at ['+x+', 1, 0.5].']),
 wave:[['Before','One row per box. The peaks are yellow and the valleys blue.'],['After','A phase shift of π turns peaks into valleys. Color tracks the new height.']]
}
function player(key){
  const model=zh.article(key,'picking').find(b=>b.player).player
  const rows=model.rows.map((r,j)=>{
    const [label,note]=labNotes[model.key][j]
    let image=r.image.replace(/alt="[^"]*"/g,'alt="'+esc(title(key)+' · '+label)+'"')
    for(const [a,b] of Object.entries({'滑块':'Slider','方块':'Box','连续更新':'Live','松手更新':'On release','俯视图':'Top','斜视图':'Side','父节点':'Parent','局部':'Local','世界':'World'}))image=image.replaceAll(a,b)
    return {label,note,image}
  })
  return {player:{...model,en:true,rows}}
}
export function rail(id,query){
  const filter=normal(query)
  let n=0
  return '<a class="top" href="'+home+'">FrameViz home</a><a class="top" href="'+route('browse')+'">All tutorials</a>'+groups.map(([g,name,rows])=>{
    const show=rows.filter(k=>!filter||normal([name,k,...entries[k],data.aliases[k]||''].join(' ')).includes(filter))
    if(!show.length)return ''
    n+=show.length
    return '<details '+(filter||show.includes(id)||id==='browse'&&['start','draw'].includes(g)?'open':'')+'><summary>'+name+'</summary>'+show.map(k=>'<a href="'+route(k)+'" '+(k===id?'class="current" aria-current="page"':'')+'>'+title(k)+'</a>').join('')+'</details>'
  }).join('')+(n?'':'<p>No tutorial matches. Try picking or View ID.</p>')
}
function pager(id){
  const order=details[id]?Object.keys(details):ids,i=order.indexOf(id)
  const cell=(k,label)=>k?go(k,'<small>'+label+'</small><strong>'+title(k)+'</strong>'):'<span></span>'
  return '<div class="pager">'+cell(order[i-1],'← Previous')+cell(order[i+1],'Next →')+'</div>'
}
function browse(){
  return '<h1 id="browse">Tutorials and examples</h1><p class="intro">Start with 3D objects, then explore transforms, cameras and callbacks. The debugging examples combine these techniques to check inputs and verify results.</p><div class="primary">'+go('install')+go('compare','Compare code')+go('group-debug','Debugging examples')+'</div>'+groups.map(([g,name,rows])=>'<h2 id="group-'+g+'">'+name+'</h2>'+rows.map(k=>'<div class="en-list">'+go(k,'<b>'+title(k)+'</b>')+'<p>'+entries[k][1]+'</p></div>').join('')).join('')
}
function part(k,i,ranges){
  if(k==='multi_view'&&!i)return code('Python · Standalone example',demos.two_views)
  const e=examples[k],r=ranges||e.ranges[i]
  return code(lang[i]+' · Lines '+r,excerpt(e.src[i],r),'',true)
}
function source(k,i){
  const path=data.pairs[k][i]
  return '<details class="full"><summary>'+lang[i]+' source　<span>'+path.split('/').pop()+'</span></summary>'+code(path,examples[k].src[i],'src'+i)+link(path,'View on GitHub')+'</details>'
}
function commands(k,i){
  const command=cmd(k,i),slider=k==='scene_slider'
  return (i?'<details class="setup"><summary>First build with CMake</summary>'+p('Run ./install-runtime.sh in the SDK folder first. From the examples root, use your absolute SDK path below.')+code('Terminal',cmake)+'</details>':'')+
    code(lang[i]+(slider?' · Continuous':' · Run'),command+(slider?' --mode continuous':''),'cmd'+(i?'Cpp':'Py'))+
    (slider?p('Stop the first run, then drag to the same value in commit mode.')+code(lang[i]+' · On release',command.split('\n').pop()+' --mode commit'):'')
}
export function languagePanel(k,n){
  const list=n===2?[0,1]:[n]
  return '<div class="switch" aria-label="Code language">'+['Python','C++','Side by side'].map((label,i)=>'<button class="lang" id="lang-'+keys[i]+'" data-lang="'+i+'" aria-pressed="'+(i===n)+'">'+label+'</button>').join('')+'</div><div class="'+(n===2?'twocol':'')+'">'+list.map(i=>part(k,i)).join('')+'</div>'+
    '<div class="muted short">'+go('compare:'+k,'Compare Python and C++ →')+'</div>'+
    h('run','Run locally')+p(go('install','Install your SDK')+', unzip the <a href="'+zip+'">0.5.2 examples</a> and run from the extracted root directory.')+
    (['save_png','export_html'].includes(k)?p('The exporter uses Python and Chromium, even from C++. Activate your virtual environment and install the dependencies once.')+code('Terminal',installCapture):'')+
    (k==='load_mesh_and_labels'&&n!==0?p('The Python helper serves the local STL and passes its URL to the C++ executable.'):'')+
    list.map(i=>commands(k,i)).join('')+h('source','Full source')+
    p('These are the original 0.5.2 files, including their comments. Keep the full example tree for headers and sample data.')+list.map(i=>source(k,i)).join('')
}
export function switchSteps(k,n){
  const a=labels[k],s=steps[k]?.[n]
  return (a?'<div class="viewsteps steps">'+a.map((v,i)=>'<button data-pair="'+k+'" data-action="'+i+'" aria-pressed="'+(i===n)+'">'+v+'</button>').join('')+'</div>':'')+
    '<div id="duocode"><div class="twocol">'+part(k,0,s?.[1])+part(k,1,s?.[2])+'</div></div>'
}
function comparison(k){
  const options=groups.filter(g=>g[2].some(v=>examples[v])).map(([,group,rows])=>'<optgroup label="'+group+'">'+rows.filter(v=>examples[v]).map(v=>'<option value="'+v+'" '+(k===v?'selected':'')+'>'+title(v)+'</option>').join('')+'</optgroup>').join('')
  return '<div class="comparebar"><label class="picklist">Example<select id="pair">'+options+'</select></label><div>'+Object.keys(labels).map(v=>go('compare:'+v,({picking:'Pick',pointcloud_mesh:'Mesh',scene_slider:'Slider',target_trajectory:'Path'})[v])).join('')+'</div></div>'+
    '<div class="comparelead"><img alt="'+title(k)+'" src="'+base+'results/'+examples[k].pics[0][0]+'.png"><div><b>'+title(k)+'</b>'+p(entries[k][2])+'</div></div><!--steps-->'+
    p(go(k,'Run this example →'))+h('source','Full source')+source(k,0)+source(k,1)+h('work','Share the running view')+p(go('connect')+' · '+go('handoff'))
}
function demo(k){
  const f=k+'.py'
  return '<div class="demo-source"><a class="get-file" href="'+base+'demos/en/'+f+'" download>Download '+f+' ↓</a><details class="full"><summary>Full Python script</summary>'+code(f,demos[k])+'</details>'+code('In the download directory','python -m pip install "frameviz==0.5.2"'+(['two_views','projections'].includes(k)?'':' numpy')+'\npython '+f)+'</div>'
}
function sample(k){
  const e=examples[k],labels=entries[k].slice(3)
  const controls=labels.length?'<div class="viewsteps">'+labels.map((s,i)=>'<button data-frame="'+i+'" aria-pressed="'+(i===0)+'">'+s+'</button>').join('')+'</div>':''
  const view=['pointcloud_mesh','scene_slider','scene_tree','target_trajectory'].includes(k)?'<!--player-->':'<figure class="preview '+k+'">'+controls+e.pics.map((pics,i)=>'<div class="visual '+(pics.length>1?'two':'')+'" '+(i?'hidden':'')+'>'+pics.map(v=>'<img src="'+base+'results/'+v+'.png" alt="'+title(k)+' '+(labels[i]||'')+'">').join('')+'</div>').join('')+'</figure>'
  const extras={
    multi_view:h('simple','Open two views in Python')+p('If two tabs open, move one to its own window. Press Enter to move the box in both views. Press Enter again to close them.')+demo('two_views'),
    target_trajectory:h('dual','Run the example in two windows')+p('Place the windows side by side and drag the endpoint along the X, Y or Z axis. The path looks straight from above because the arch varies only in Z. Orbit the side camera and the top camera stays put.')+p('The second view uses share_scene=side.scene_id. Each drag updates the same 96 positions once. Press Enter to close both views.')+demo('dual_trajectory'),
    pointcloud_mesh:h('layers','Separate points from surfaces')+p('Press Enter to move from 50 points to 2,000 and finally to the meshes. The script increases point size from 2 to 5 for visibility.')+demo('layers'),
    instancing:h('wave','Update 512 boxes at once')+'<!--player-->'+p('Press Enter. One call to update_instances passes both arrays. The handle stays the same.')+demo('instances'),
    export_html:h('path','Check the orientation along a path')+p('The fifth frame’s Z axis points in the opposite direction from its neighbors. Open the plot and orbit the scene to inspect its axes. To make the same file, save trajectory.py in an empty folder and use the Python environment you just set up.')+code('Terminal','python trajectory.py')+'<div class="primary"><a target="_blank" rel="noreferrer" href="'+base+'downloads/play.html">Open animation ↗</a><a download href="'+base+'downloads/trajectory.py">Generator ↓</a><a download href="'+base+'downloads/play.html">Download animation ↓</a><a target="_blank" rel="noreferrer" href="'+base+'downloads/trajectory.html">Static view ↗</a></div>'
  }
  const jump={multi_view:'target_trajectory/dual',target_trajectory:'target_trajectory/dual',pointcloud_mesh:'pointcloud_mesh/layers',instancing:'instancing/wave',picking:'connect'}[k]
  return view+(jump?p(go(jump,({multi_view:'Drag a path in two views',target_trajectory:'Two-view script',pointcloud_mesh:'Download the layer demo',instancing:'Try the 512-box wave',picking:'Move the cloud from Python'})[k]+' →')):'')+
    h('code',({
      picking:'Find the original row',gizmo:'Handle a drag',pcd_pointcloud:'Why does a stride of 10 leave a plane?',
      pointcloud_mesh:'Pass points and faces to the renderer',lines_indices:'Choose which vertices to connect',
      export_html:'Why five keyframes for four edges?',save_png:'Use a separate camera for the screenshot',
      scene_slider:'When does the callback run?',target_trajectory:'Recalculate the path',instancing:'Update one batch with a single handle'
    })[k]||'How it works')+p(entries[k][2])+'<!--languages-->'+(extras[k]||'')
}

function other(k){
  if(groups.find(g=>g[0]==='debug')[2].includes(k))return '<!--debug-->'
  const A=(topic,caption)=>'<a href="'+home+'api/'+topic+'/">'+caption+'</a>'
  const shots=(path,x,y)=>'<div class="pairshots">'+[x,y].map((v,i)=>'<figure><img src="'+base+path+i+'.png" alt="'+v+'"><figcaption>'+v+'</figcaption></figure>').join('')+'</div>'
  switch(k){
    case 'install':return h('py','Install Python support')+
      p('Use Python 3.9 or later. Create a virtual environment and start a Python prompt.')+code('Terminal','python3 -m venv .venv\nsource .venv/bin/activate\npython -m pip install frameviz==0.5.2 numpy\npython')+code('Python',first)+
      p('Look for an orange box in the desktop app or browser. Type viz.close() to close the view. In a script, add viz.keep_running() after drawing and press Ctrl+C to stop.')+
      h('cpp','Set up the C++ SDK')+p('Download your SDK and the example archive. These commands use a C++17 compiler and a single-configuration CMake generator.')+sdk+
      code('From the SDK directory','./install-runtime.sh')+p('Switch to the extracted examples root. Replace the path below with the absolute path to the SDK.')+code('Examples root',cmake+'\n'+cmd('hello_world',1))+
      h('samples','Run the Python example')+p('Use the same examples ZIP for Python. From the extracted root, run the command below.')+code('Examples root',cmd('hello_world',0))+p(go('hello_world','Expected result')+' · '+go('runtime','No window?')+' · '+link('docs/INSTALLATION.md','Installation guide'))
    case 'concepts':return photo('results/python-terminal-and-view.webp','The Python prompt controls the view on the right.')+h('object','Keep the handle')+
      code('Python prompt',first+'\nviz.set_transform(box, position=[1, 0, 0])\nprint(viz.get_transform(box)["position"])')+p('The result of add_box is a handle. Reuse it to change the same box and read its position.')+
      h('view','Add a top view')+code('Continue in the same prompt','top = fv.open(share_scene=viz.scene_id, reuse_browser=False)\ntop.set_camera_view(eye=[0, 0, 5], target=[0, 0, 0], up=[0, 1, 0])\nviz.set_transform(box, position=[0, 0, 0])')+
      p('The box returns to the origin in both views. Close top first with top.close(), then run viz.close(). '+go('multi_view','See both cameras →'))
    case 'connect':return shots('media/points','First pick · X = 0','After moving · X = 1')+
      p('<a href="'+home+'#reproduce" target="_self">Nine-point picking recording and setup →</a>')+
      h('prepare','Open two terminals')+p('Use the same machine and user account. '+go('install','Set up both SDKs')+' and change to the root of the examples archive in terminal A. The example above runs entirely in the browser. In the next steps you’ll start two local programs.')+
      h('create','Terminal A · Draw nine points')+p('Replace the SDK path. Click the center point and leave C++ running.')+code('Terminal A',cmake+'\n'+cmd('picking',1))+output('Point 4: input=[0.0,0.0,0.25], hit=[0,0,0.25]')+
      h('move','Terminal B · Join from Python')+p('Start Python in your virtual environment. With multiple views, use fv.list_views() and pass the ID to fv.connect(view_id=...).')+
      code('Python','import frameviz as fv\nviz = fv.connect()\ncloud = next(o["handle"] for o in viz.list_objects()\n             if o["type"] == "points")\nviz.set_transform(cloud, position=[1, 0, 0])')+
      p('This sets the position. Repeating the call leaves X at 1.')+h('read','Pick the center point again')+output('Point 4: input=[0.0,0.0,0.25], hit=[1,0,0.25]')+
      p('The fifth row has not changed. Only its world position has moved. Run viz.close() in Python and click again. C++ still receives the event. Press Enter in terminal A to exit.')+go('compare:picking','Compare on_pick and onEvent →')
    case 'handoff':return shots('results/handoff','Python creates the box','C++ moves and recolors it')+
      '<div class="primary"><a download href="'+base+'downloads/handoff-en.zip">Download three source files ↓</a>'+go('install','Install both SDKs')+'</div>'+
      h('build','Build the C++ program')+p('Unzip the archive. Open two terminals in the handoff directory. Use the same user account and replace the SDK path below.')+
      code('Terminal B','cmake -S . -B build "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK" -DCMAKE_BUILD_TYPE=Release\ncmake --build build --target move_box')+
      '<details class="full"><summary>CMakeLists.txt</summary>'+code('CMake',reverse['CMakeLists.txt'])+'</details>'+
      h('open','Create the box')+p('Use one open view for this exercise. Leave Python waiting at the first prompt.')+code('Terminal A','python owner.py')+code('owner.py',reverse['owner.py'])+
      h('edit','Move the box')+p('The C++ client looks for a single object named handoff-box.')+code('Terminal B','./build/move_box')+code('main.cpp',reverse['main.cpp'])+
      h('check','Read the result in Python')+p('After C++ exits, press Enter in terminal A to read the world position. Press Enter again to close the view.')+output('[1.0, 0.0, 0.25]')
    case 'projection':return '<!--player-->'+p('Perspective and Pinhole both make distant objects look smaller. Perspective takes a vertical field of view. Pinhole takes focal lengths and the principal point. Move cx from 525 to 450 to center the principal point horizontally. In orthographic mode, both cubes appear equally wide.')+
      demo('projections')+h('perspective','Set a field of view')+code('Python prompt','import frameviz as fv\nv = fv.open()\nv.set_view_config(show_axes=False, show_grid=False)\nv.add_box(position=[-1, 0, 0], color="#1879ce")\nv.add_box(position=[1, 2, 0], color="#f48d12")\nv.set_camera_view(eye=[0, -4, 2], target=[0, 1, 0], fov=38)')+
      h('ortho','Use a fixed vertical span')+code('Python','v.set_camera_view(projection=fv.Orthographic(ortho_height=2.7))')+
      h('pinhole','Use pinhole intrinsics')+code('Python','lens = fv.Pinhole(fx=490, fy=490, cx=525, cy=205, image_size=(900, 410))\nv.set_camera_view(projection=lens)')+
      p('Use the same width and height as your calibration image. Both focal lengths and the principal point are measured in pixels.')+
      h('mount','Move the camera with a frame')+p('While mounted, the camera follows the node. Local −Z points forward and +Y points up. The last two lines detach it and preserve the world pose.')+
      code('Python','mount = v.add_node(name="camera mount")\nv.set_camera_view(reference_frame=mount, position=[0, 0, 6],\n                  quaternion=[0, 0, 0, 1])\nv.set_transform(mount, position=[1, 0, 0])\nworld = v.get_camera_view()\nv.set_camera_view(reference_frame=None, **world)')+p('Finish with v.close().')
    case 'lan':return h('host','Start a standalone host')+p('Use a trusted LAN. In the macOS C++ SDK directory, replace the example IP address with this computer’s LAN address.')+
      code('Terminal A','./bin/frameviz-server --lan-address 192.168.1.20')+h('send','Get a read-only link')+p('Open a Python prompt on the same machine and connect to this host.')+
      code('Python',first+'\nprint(viz.get_lan_view_link())')+h('observe','Watch from another device')+p('Share only the read-only link with your colleague. Keep the local session URL private. Run the next line to move the box in both views.')+
      code('Python','viz.set_transform(box, position=[1, 0, 0])')+p('The link expires if you close the view or attach it to another scene. For a file that works offline, '+go('export_html','export HTML')+'.')
    case 'vue':return photo('results/vue0.png','Vue controls the layout. Python owns the geometry.')+h('setup','Run from the repository')+p('Use the full 0.5.2 checkout with workspace dependencies installed and a matching Python SDK. The examples ZIP omits the Vue project.')+
      code('Repository root · Terminal A','pnpm --filter @frameviz/vue build\npnpm --filter @frameviz/vue exec vite build --config ../../examples/vue/vite.config.mjs\npython3 -m http.server 8000 --bind 127.0.0.1 --directory examples/vue/dist')+
      code('Repository root · Terminal B','python examples/vue/open_scene.py')+h('remount','Unmount and remount')+p('Click Hide viewer and then Show viewer. The host retains the scene. Press Enter in terminal B and Ctrl+C in terminal A to stop.')+
      h('component','Connect the component')+code('Vue render function',data.vue,'',true)+p('The launcher supplies sessionToken at runtime. Keep session URLs out of code and logs. '+link('examples/vue/embedded_viewer.html','Page source'))
    case 'slider_app':return photo('results/vue-sliders.webp','The app controls position and orientation.')+h('demo','Run the app')+p('Use the full repository with Python 3, Node, pnpm and Rust.')+
      code('Repository root','bash examples/apps/simple_slider/run-demo.sh')+p('Drag X, rotate around Z and click Reset. Press Enter in the terminal to stop.')+h('backend','Update the same object')+
      code('Python','self.viz.set_transform(self.box_handle, pos=self.pos, quat=self.quat)','',true)+code('C++','state_.viz->setTransform(state_.box_handle, state_.pos, state_.quat);','',true)+p('The launcher runs Python by default. '+link('examples/apps/simple_slider/README.md','Build and run the C++ backend'))
    case 'python':case 'cpp':{
      const c=k==='cpp'
      return h('start','Draw a box')+code(c?'C++':'Python',c?firstCpp:first)+p(c?'Press Enter to exit.':'Enter viz.close() when done.')+h('methods','Find a method')+
        [['add_points','addPoints','pointcloud_mesh'],['set_parent','setParent','scene_tree'],['add_instances','addInstances','instancing'],['on_pick','onEvent','picking'],['on_widget_change','onWidgetChange','scene_slider'],['screenshot','screenshot','save_png'],['export_html','exportHtml','export_html']].map(([py,cpp,topic])=>p(A(py,c?cpp:py)+' · '+go(topic,title(topic),c?'cpp':'py'))).join('')+p('<a href="'+home+'api/">API reference →</a>')}
    case 'vueapi':return h('props','Viewer props')+p('Use name to register the component. Set showWidgetPanel to display scene controls. Provide authToken at runtime.')+h('events','When is the view available?')+p('The ready event provides the core instance. Wait for registered to read viewId and sceneId. Handle error for connection failures.')+code('TypeScript',data.types)+A('framevizviewer','Component reference →')
    case 'coords':return photo('media/trajectory.png','Compare the blue Z axes.')+h('pose','Read a pose')+p('The first three components are the local xyz position. The next four are a quaternion in xyzw order. The second pose turns 180 degrees around local X.')+output('[0, 0, 0,  0, 0, 0, 1]\n[0, 0, 0,  1, 0, 0, 0]')+
      h('world','Choose an origin')+code('Python prompt','import frameviz as fv\nv = fv.open()\nparent = v.add_node(position=[-1, 0, 0])\nbox = v.add_box(parent=parent, position=[0, 0, 0.25])\nprint(v.get_transform(box)["position"])\nprint(v.get_transform(box, space="world")["position"])')+p('Expect [0, 0, 0.25] locally and [−1, 0, 0.25] in world space. Close with v.close().')
    case 'runtime':return h('check','Check your environment')+code('Terminal','python -c "import frameviz as fv; print(fv.__version__)"\npython -m frameviz runtime-info')+p('These examples use 0.5.2. Check that the terminal and editor use the same virtual environment.')+
      h('probe','Try a separate browser tab')+code('Python prompt','import frameviz as fv\nv = fv.open(window_mode=1, reuse_browser=False)\nv.add_box(color="orange")')+
      p('Look for the orange box and finish with v.close(). If a script exits immediately, add v.keep_running() after drawing.')+h('issues','Check the view')+p('window_mode=0 creates a view without opening a window. A missing or mismatched desktop app normally falls back to a browser. Use python -m frameviz install-host to install a matching runtime.')+p('For multiple views, inspect fv.list_views() and pass the target ID to fv.connect(view_id=...).')
    default:throw Error('Unknown page '+k)
  }
}
export function article(k,pair){
  if(k==='browse')return [{html:browse()}]
  const detail=details[k], group=groups.find(g=>g[2].includes(k)),cmp=k==='compare'
  const head='<div id="crumb">'+go('browse','Tutorials')+'　/　'+(detail?'<a href="'+home+'#draw">Gallery</a>':go('group-'+group[0],group[1]))+'</div><h1>'+(cmp?title(pair)+' · Python and C++':title(k))+'</h1><p class="intro">'+entries[k][1]+'</p>'
  const body=detail?photo('media/'+k+'.png',title(k))+h('code','Draw this example')+p(go('install','Install Python support')+' and run this in a Python prompt. '+(k==='model'?'Start Python in examples/python/01_basic_primitives in the extracted examples ZIP so it can import serve_sample_mesh. ':'')+'Close with v.close().')+code('Python',detail[3])+go(detail[0],'See both languages →'):cmp?comparison(pair):examples[k]?sample(k):other(k)
  return (head+body+pager(k)).split(/<!--(languages|steps|debug|player)-->/).map((s,i)=>i%2?s==='player'?player(k):{component:s}:{html:s})
}
