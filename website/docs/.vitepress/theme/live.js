// Bundled only when a reader reaches a live panel. No host, socket or Python interpreter.
import {darkScene, watchSceneTheme, viewPalette} from './appearance.js'
import { FrameVizCore } from '../../../../packages/frameviz-core/src/core.ts'
import picks from '../../../content/picks.json'

import sample from '../../../../data/models/pointcloud/synthetic_cloud.pcd?raw'

const cloud = picks[0].map(p => p.hit)
const ortho = ortho_height => ({type:'orthographic', ortho_height})
const perspective = fov => ({type:'perspective', fov})
const blue = [0.025, 0.22, 0.72]
const orange = [0.96, 0.28, 0.025]

function buffer(view, buffer_id, data, columns=3) {
  const ref = {buffer_id, dtype: data instanceof Uint8Array ? 'u8' : data instanceof Uint32Array ? 'u32' : 'f32',
               size_bytes: data.byteLength, shape:columns===1?[data.length]:[data.length/columns, columns]}
  view.handleCommand('create_buffer',ref)
  view.storeBufferData(buffer_id,0,data)
  return ref
}
function move(view,handle,pos) {
  view.handleCommand('set_transform',{handle,pose:{pos,quat:[0,0,0,1]}})
}
function primitive(view,handle,type,params,color,pos) {
  view.handleCommand('add_primitive',{type,params,color},{handle})
  move(view,handle,pos)
}

// Same grid, heights and colors as demos/instances.py. Reuse the same two buffer IDs.
function wave(view,phase,create) {
  const xyz = new Float32Array(512*3), rgb = new Uint8Array(512*3)
  for(let i=0;i<512;i++) {
    const x=(i%32-15.5)/5, y=(Math.floor(i/32)-7.5)/5
    const z=0.64*Math.sin(1.65*x+1.3*y+phase), h=(z/0.64+1)/2
    xyz.set([x,y,z],3*i)
    rgb.set([.05+.95*h**3, .35+.36*h, .92-.85*h].map(c=>Math.round(255*c)),3*i)
  }
  const data={positions:buffer(view,'xyz',xyz),colors:buffer(view,'rgb',rgb)}
  if(create)view.handleCommand('add_instances',{...data,type:'box',params:{size:[.17,.17,.17]}},{handle:'boxes'})
  else view.handleCommand('update_instances',{...data,handle:'boxes'})
}

// The SDK examples use this same XYZ fixture. Slice before coloring, just as --stride does.
function addPCD(view, state) {
  const input=sample.split(/DATA ascii\s+/)[1].trim().split(/\r?\n/).map(row=>row.split(/\s+/).map(Number))
  const rows=input.filter((_,i)=>i%state.stride===0)
  const z=rows.map(p=>p[2]), lo=Math.min(...z), dz=Math.max(...z)-lo || 1
  const dark=darkScene()
  const colors=z.flatMap(h=>{
    const red=Math.round(255*(h-lo)/dz)
    return dark?[Math.round(74+181*red/255),Math.round(120-32*red/255),255-Math.round(174*red/255)]:[red,0,255-red]
  })
  view.handleCommand('add_points',{
    positions:buffer(view,'pcd_xyz',new Float32Array(rows.flat())),
    colors:buffer(view,'pcd_colors',new Uint8Array(colors)),
    size:state.size
  },{handle:'scan'})
  state.count=rows.length
}

function addClouds(view) {
  const dark=darkScene()
  for(const step of [1,40]){
    const xyz=[],rgb=[]
    for(let i=0;i<2000;i+=step){
      const t=i*Math.PI/1000
      xyz.push(2*Math.cos(t),2*Math.sin(t),.2*Math.sin(3*t))
      // Keep the hue variation while giving even the lightest samples contrast on white.
      if(dark)rgb.push(Math.round(155+83*Math.cos(t)),Math.round(175+53*Math.sin(t)),255)
      else rgb.push(Math.round(53*(1+Math.cos(t))),Math.round(36*(1+Math.sin(t))),136)
    }
    view.handleCommand('add_points',{positions:buffer(view,'xyz'+step,new Float32Array(xyz)),
      colors:buffer(view,'rgb'+step,new Uint8Array(rgb)),size:step===1?4:8},{handle:'cloud'+step})
  }
}
function addLayers(view) {
  addClouds(view)
  const vertices=buffer(view,'vertices',new Float32Array([0,0,1,-.5,-.5,0,.5,-.5,0,.5,.5,0,-.5,.5,0]))
  const faces=buffer(view,'faces',new Uint32Array([0,1,2,0,2,3,0,3,4,0,4,1,1,2,3,1,3,4]))
  view.handleCommand('add_mesh',{vertices,faces,color:[.28,.38,.51]},{handle:'pyramid'})
  move(view,'pyramid',[-.65,0,0])
  const quad={counts:buffer(view,'counts',new Uint32Array([4]),1), indices:buffer(view,'indices',new Uint32Array([1,2,3,4]),1)}
  view.handleCommand('add_mesh',{vertices,faces:quad,faces_format:'poly',color:orange},{handle:'quad'})
  move(view,'quad',[.65,0,0])
}

function addPaths(view) {
  // In a short, wide canvas the default drag speed can turn this plane edge-on in one swipe.
  view.handleCommand('set_camera_controls',{rotate_sensitivity:.12})
  for(const x of [-3,3]){
    const color=x<0?[0,.16,.065]:[.62,.025,.02]
    const vertices=[[x-1,0,.5],[x+1,0,.5],[x+1,1,.5],[x-1,1,.5]]
    const positions=buffer(view,'xyz'+x,new Float32Array(vertices.flat()))
    // Anchor the indices in world space so they follow the vertices as the camera turns.
    vertices.forEach(([px,py,z],i)=>view.handleCommand('add_text_3d',{
      text:String(i),pos:[px,py+(py ? .37 : -.37),z],font_size:13,background_color:'transparent'
    },{handle:'index'+x+'-'+i}))
    view.handleCommand('add_points',{positions,color,size:8},{handle:'vertices'+x})
    view.handleCommand('add_lines',{positions,color,width:2},{handle:x<0?'connected':'path'})
    if(x<0){
      const indices=buffer(view,'pairs',new Uint32Array([0,1,2,3]),2)
      view.handleCommand('add_lines',{positions,indices,color,width:2},{handle:'segments'})
    }
  }
}

export function mountScene(kind,elements,state,fail) {
  const views=[], watchers=[]
  let frame=0, disposed=false, previous=0, pending=0
  // A single array supplies both views. The two cores own separate cameras.
  function trajectory(end,create=false) {
    const xyz=new Float32Array(96*3)
    for(let i=0;i<96;i++){
      const t=i/95
      xyz.set([t*end[0],t*end[1],t*end[2]+.3*Math.sin(Math.PI*t)],i*3)
    }
    for(const view of views){
      move(view,'goal',end)
      const positions=buffer(view,'path',xyz)
      if(create)view.handleCommand('add_instances',{type:'sphere',positions,params:{radius:.04},color:[.012,.25,.23]},{handle:'curve'})
      else view.handleCommand('update_instances',{handle:'curve',positions})
    }
    state.end=[...end]
  }

  // Both objects are at the scene root, so local and world poses agree.
  const objects={box:[-.6,0,.3],sphere:[.6,0,.3]}
  function attach(){
    views[0].handleCommand('attach_gizmo',{handle:state.selected,mask:state.rotate?0x38:0x07,size:.76,scale_mode:'world'})
  }
  function handleEvent(name,data){
    if(kind==='gizmo' && Object.hasOwn(objects,data.handle)){
      if(name==='picked'){
        state.selected=data.handle
        attach()
      }
      if(name==='transformed')state.poses[data.handle]=data.pose
      draw()
    }
    if(name==='picked' && data.handle==='cloud' && Number.isInteger(data.point_index)){
      state.pick={index:data.point_index,input:cloud[data.point_index],hit:data.point_world,offset:state.offset}
    }
    if(name==='transformed' && data.handle==='goal'){
      // The goal is unparented. Its local pose is also its world pose.
      trajectory(data.pose.pos)
    }
  }

  function lens(i) {
    const el=elements[i], aspect=el.clientWidth/Math.max(el.clientHeight,1)
    if(kind==='pcd_pointcloud')return ortho(Math.max(1.9,1.92/aspect))
    if(kind==='pointcloud_mesh')return ortho(Math.max(3.25,4.7/aspect))
    if(kind==='lines_indices')return ortho(Math.max(2.4,9/aspect))
    if(kind==='gizmo')return ortho(Math.max(2.3,3.6/aspect))
    if(kind==='scene_slider')return ortho(Math.max(2.5,5.8/aspect))
    if(kind==='picking')return ortho(Math.max(2.35,3.95/aspect))
    if(kind==='instancing')return ortho(Math.max(5.2,7.5/aspect))
    if(kind==='app_box')return ortho(Math.max(6.3,10/aspect))
    if(kind==='target_trajectory')return ortho(Math.max(2.5,3.1/aspect))
    if(state.mode==='orthographic')return ortho(2.7)
    if(state.mode==='pinhole')return {type:'pinhole',fx:490,fy:490,cx:state.cx,cy:205,image_size:[900,410]}
    return perspective(38)
  }

  function camera(i,reset) {
    let pose={}
    if(reset){
      const [eye,target,up]=kind==='target_trajectory'
        ? (i ? [[.8,.52,5],[.8,.52,0],[0,1,0]] : [[2.4,-4,2.5],[.8,.52,.45]])
        : kind==='app_box'? [[3.2,-7,4.4],[0,0,1.1]]
        : kind==='pcd_pointcloud'? [[2.4,-3.2,2.3],[.45,.45,.45]]
        : kind==='pointcloud_mesh'? [[5,5,3],[0,0,.3]]
        : kind==='lines_indices'? [[0,.5,6],[0,.5,.5],[0,1,0]]
        : kind==='gizmo'? [[2,-4,2.5],[0,0,.3]]
        : kind==='scene_slider'? [[.8,-4,1.6],[0,0,0]]
        : kind==='instancing'? [[1.9,-7,4.7],[0,0,0]]
        : kind==='projection'? [[0,-4,2],[0,1,0]]
        : [[1.7,-4.8,4.8],[.5,0,.2]]
      pose={eye,target,up:up||[0,0,1]}
    }
    views[i].handleCommand('set_camera_view',{camera_view:{...pose,projection:lens(i)}})
  }
  function apply() {
    const view=views[0]
    if(kind==='target_trajectory')trajectory(state.end)
    if(kind==='gizmo')attach()
    if(kind==='app_box'){
      const half=state.yaw*Math.PI/360
      const pose={pos:[...state.boxPosition],quat:[0,0,Math.sin(half),Math.cos(half)]}
      const color=[1,3,5].map(k=>parseInt(state.color.slice(k,k+2),16)/255)
      for(const handle of ['box','local-axes'])view.handleCommand('set_transform',{handle,pose})
      view.handleCommand('set_color',{handle:'box',color})
    }
    if(kind==='scene_slider')views.forEach((v,i)=>move(v,'box',[i?state.committed:state.slider,0,0]))
    if(kind==='pcd_pointcloud')addPCD(view,state)
    const visible=(handle,show)=>view.handleCommand('set_visible',{handle,visible:show})
    if(kind==='pointcloud_mesh'){
      visible('cloud40',state.layer==='sparse')
      visible('cloud1',state.layer==='dense'||state.layer==='all')
      for(const obj of ['pyramid','quad'])visible(obj,state.layer==='mesh'||state.layer==='all')
    }
    if(kind==='lines_indices'){
      visible('segments',!state.joined)
      visible('connected',state.joined)
    }
    if(kind==='instancing')wave(view,state.phase*Math.PI,false)
    if(kind==='projection')camera(0,false)
    if(kind==='picking'){
      move(view,'cloud',[state.offset,0,0])
      view.handleCommand('clear_pick_highlight',{})
    }
    draw()
  }
  function render(t) {
    frame=0
    if(disposed)return
    if(state.playing && previous){
      state.phase=(state.phase+Math.min(60,t-previous)/3300)%2
      wave(views[0],state.phase*Math.PI,false)
    }
    previous=t
    for(const view of views)view.render()
    // A short tail lets the orbit controls settle. Idle pages do not redraw.
    if(state.playing || t<pending)frame=requestAnimationFrame(render)
    else previous=0
  }
  function draw(){
    if(disposed)return
    pending=performance.now()+550
    if(!frame)frame=requestAnimationFrame(render)
  }
  function stop(){
    cancelAnimationFrame(frame)
    previous=frame=0
    state.playing=false
  }
  function dispose(){
    if(disposed)return
    disposed=true
    stop()
    watchers.forEach(remove=>remove())
    for(const view of views){
      const gl=view.getSceneManager().renderer.getContext()
      view.dispose()
      gl.getExtension('WEBGL_lose_context')?.loseContext()
    }
    elements.forEach(el=>el.replaceChildren())
  }

  try{
    for(const [i,container] of elements.entries()){
      const view=new FrameVizCore({container,viewId:'lesson-'+i,keyboardShortcuts:false,
        background:0xf7fafc,onEvent:handleEvent,performanceMode:window.devicePixelRatio<=2?'quality':'balanced'})
      views.push(view)
      const grid=['picking','target_trajectory','gizmo','app_box'].includes(kind)
      view.handleCommand('set_view_config',{config:{show_axes:false,show_grid:grid}})
      camera(i,true)
      if(kind==='instancing')wave(view,0,true)
      if(kind==='pcd_pointcloud')primitive(view,'origin','axes',{length:.5,radius:.012},blue,[0,0,0])
      if(kind==='gizmo'){
        primitive(view,'box','box',{size:[.6,.6,.6]},[.13,.37,.63],objects.box)
        primitive(view,'sphere','sphere',{radius:.3},orange,objects.sphere)
        view.handleCommand('set_pick_config',{enabled:true,mode:'object',button:0,ctrl_modifier:false})
      }
      if(kind==='app_box'){
        primitive(view,'box','box',{size:[1,1,1]},orange,state.boxPosition)
        primitive(view,'local-axes','axes',{length:1.1,radius:.025},blue,state.boxPosition)
      }
      if(kind==='scene_slider')primitive(view,'box','box',{size:[1,1,1]},i?orange:blue,[0,0,0])
      if(kind==='pointcloud_mesh')addLayers(view)
      if(kind==='lines_indices')addPaths(view)
      if(kind==='picking'){
        view.handleCommand('add_points',{positions:buffer(view,'points',new Float32Array(cloud.flat())),size:17,color:blue},{handle:'cloud'})
        view.handleCommand('set_pick_config',{enabled:true,mode:'point',button:0,ctrl_modifier:false,point_threshold:.12,marker_size:.16})
      }
      if(kind==='target_trajectory'){
        primitive(view,'goal','axes',{length:.45,radius:.018},blue,state.end)
        if(i===0)view.handleCommand('attach_gizmo',{handle:'goal',mask:7,size:.6})
      }
      if(kind==='projection'){
        primitive(view,'near','box',{size:[1,1,1]},blue,[-1,0,0])
        primitive(view,'far','box',{size:[1,1,1]},orange,[1,2,0])
      }
      const canvas=view.getSceneManager().renderer.domElement
      const events=['pointerdown','pointermove','pointerup','mousedown','wheel','touchend']
      for(const name of events)canvas.addEventListener(name,draw,{passive:true})
      canvas.addEventListener('webglcontextlost',fail)
      const observer=new ResizeObserver(()=>{
        if(!container.clientWidth||!container.clientHeight||disposed)return
        view.getSceneManager().resize()
        camera(i,false)
        draw()
      })
      observer.observe(container)
      watchers.push(()=>{
        observer.disconnect()
        for(const name of events)canvas.removeEventListener(name,draw)
        canvas.removeEventListener('webglcontextlost',fail)
      })
    }
    if(kind==='target_trajectory')trajectory(state.end,true)
    if(['app_box','gizmo','pcd_pointcloud','pointcloud_mesh','lines_indices','scene_slider'].includes(kind))apply()
    function repaint(dark){
      for(const view of views){
        view.handleCommand('set_view_config',{config:viewPalette(dark)})
        const paint=(handle,color)=>view.handleCommand('set_color',{handle,color})
        if(kind==='target_trajectory')paint('curve',dark?[.03,.72,.59]:[.012,.25,.23])
        if(kind==='picking')paint('cloud',dark?[.1,.48,1]:blue)
        if(kind==='lines_indices'){
          for(const x of [-3,3])for(let i=0;i<4;i++)view.handleCommand('update_text_3d',{
            handle:'index'+x+'-'+i,color:dark?[.76,.83,.92]:[.22,.31,.44]
          })
          for(const h of ['connected','segments','vertices-3'])paint(h,dark?[.06,.81,.44]:[0,.16,.065])
          for(const h of ['path','vertices3'])paint(h,dark?[1,.24,.17]:[.62,.025,.02])
        }
      }
      draw()
    }
    repaint(darkScene())
    watchers.push(watchSceneTheme(dark=>{
      repaint(dark)
      if(kind==='pointcloud_mesh')addClouds(views[0])
      if(kind==='pointcloud_mesh'||kind==='pcd_pointcloud')apply()
    }))
    views.forEach(view=>view.render())
    draw()
  } catch (error) {
    dispose()
    throw error
  }
  return {apply,draw,stop,dispose,reset(){
    views.forEach((view,i)=>camera(i,true))
    if(kind==='gizmo'){
      views[0].handleCommand('clear_pick_highlight',{})
      for(const [key,pos] of Object.entries(objects))move(views[0],key,pos)
    }
    apply()
  }}
}
