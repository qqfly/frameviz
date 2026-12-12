// Uses the same renderer and draw commands as the local Viewer. No SDK or Host on the web.
import {darkScene, watchSceneTheme, viewPalette} from './appearance.js'
import {FrameVizCore} from '../../../../packages/frameviz-core/src/core.ts'
import {bases,table,size,probe,world,basket,plug,radius,candidates,samples} from './debugMath.js'

const blue=[.025,.18,.94], amber=[1,.22,.022], red=[.92,.022,.025], ink=[.05,.09,.17]
const green=[.006,.49,.31]
export function mountDebug(el,kind,choose,onFail){
  const arm=kind==='coordinate_mismatch', collision=kind==='collision_geometry'
  const core=new FrameVizCore({container:el,viewId:'debug-'+kind,keyboardShortcuts:false,
    performanceMode:'quality',background:0xf6f9fd,onEvent:(name,data)=>{
      if(name==='picked'&&data.handle==='points'&&candidates[data.point_index])choose(data.point_index)
    }})
  const manager=core.getSceneManager(), canvas=manager.renderer.domElement
  const cmd=(name,args,handle)=>core.handleCommand(name,args,handle?{handle}:undefined)
  const show=(handle,visible)=>cmd('set_visible',{handle,visible})
  function move(handle,[x,y,z,yaw=0],scale){
    const pose={pos:[x,y,z],quat:[0,0,Math.sin(yaw/2),Math.cos(yaw/2)]}
    cmd('set_transform',{handle,pose,...(scale?{geometry_scale:scale}:{})})
  }
  const hues=new Map()
  let releaseTheme
  function repaint(dark){
    cmd('set_view_config',{config:viewPalette(dark,0xf6f9fd)})
    const paint=(handle,color)=>cmd('set_color',{handle,color})
    const brightBlue=[.11,.48,1]
    for(const [handle,color] of hues)paint(handle,!dark?color:color===blue?brightBlue:[.36,.52,.76])
    if(collision){
      paint('points',dark?[.78,.93,1]:[.005,.02,.1])
      paint('shell-edges',dark?[.24,.7,1]:[.01,.14,.45])
    }else if(!arm)paint('track-plan',dark?brightBlue:blue)
    draw()
  }
  function add(handle,type,params,color,pose){
    if(type!=='axes'&&(color===blue||color===ink))hues.set(handle,color)
    cmd('add_primitive',{type,params,color},handle)
    if(pose)move(handle,pose)
  }
  const box=(handle,size,color,pose)=>add(handle,'box',{size},color,pose)
  const ball=(handle,radius,color,pose)=>add(handle,'sphere',{radius},color,pose)
  function buffer(buffer_id,rows,pairs=false){
    const xyz=pairs?new Uint32Array(rows.flat()):new Float32Array(rows.flat())
    const ref={buffer_id,dtype:pairs?'u32':'f32',size_bytes:xyz.byteLength,shape:[rows.length,pairs?2:3]}
    cmd('create_buffer',ref)
    core.storeBufferData(buffer_id,0,xyz)
    return ref
  }
  const edges=[[size[0]/2,0],[-size[0]/2,0],[0,size[1]/2],[0,-size[1]/2]]
  function arms(){
    box('world',size,[.48,.59,.74],table)
    ball('probe',.035,red,probe)
    add('pin','arrow',{start:[...probe.slice(0,2),.84],end:[...probe.slice(0,2),.51],radius:.022},red)
    // A small surface marker makes the buried test point legible from directly above.
    ball('tip',.027,red,[...probe.slice(0,2),.507])
    bases.forEach((base,i)=>{
      const color=i?amber:blue,reach=i?-.38:.38
      const at=(x,z)=>world(base,[x,0,z])
      box('base'+i,[.20,.20,.10],color,at(0,.05))
      box('post'+i,[.09,.09,.54],color,at(0,.37))
      box('boom'+i,[.38,.08,.08],color,at(reach/2,.64))
      ball('joint'+i,.078,ink,at(0,.64))
      ball('end'+i,.055,ink,at(reach,.64))
      add('axes'+i,'axes',{length:.29,radius:.008},blue,base)
      edges.forEach(([x],j)=>box('rim'+i+j,x?[.019,size[1],.019]:[size[0],.019,.019],color))
    })
  }
  // The overlay outlines the same boxes used by contact(). Hiding it never changes the test.
  function wireframe(id,boxes,color){
    const vertices=[],edges=[]
    for(const [,center,dims] of boxes){
      const offset=vertices.length
      for(let j=0;j<8;j++){
        vertices.push(center.map((v,i)=>v+((j>>i)&1?1:-1)*(dims[i]/2+.001)))
        for(const bit of [1,2,4])if(!(j&bit))edges.push([offset+j,offset+(j|bit)])
      }
    }
    const positions=buffer(id+'-lines',vertices),indices=buffer(id+'-pairs',edges,true)
    cmd('add_lines',{positions,indices,width:2,color},id)
  }
  function container(){
    for(const [name,pos,dims] of basket)box(name,dims,[.1,.38,.63,name==='front'?.23:.50],pos)
    wireframe('shell-edges',basket,[.01,.14,.45])
    wireframe('plug-edges',[plug],[1,.14,.005])
    box('plug',plug[2],[1,.32,.025,.54],plug[1])
    ball('ball',radius,red,candidates[1][1])
    cmd('add_points',{positions:buffer('candidates',candidates.map(c=>c[1])),size:16,color:[.005,.02,.1]},'points')
  }
  function tracks(){
    for(const k of ['plan','measured']){
      const positions=buffer('track-'+k,samples.map(s=>s[k])),color=k==='plan'?blue:amber
      cmd('add_instances',{positions,type:'sphere',params:{radius:.016},color},'track-'+k)
      ball(k,.041,color)
    }
    box('error',[.014,.014,1],red)
  }
  function apply(state){
    if(arm){
      state.rows.forEach(({position},i)=>edges.forEach(([x,y],j)=>{
        move('rim'+i+j,world(position,[x,y,.05+i*.023]))
      }))
    }else if(collision){
      const index=state.index
      for(const [name] of basket)show(name,!state.picking)
      const overlay=state.overlay&&!state.picking
      show('shell-edges',overlay)
      show('plug-edges',overlay&&state.filled)
      show('plug',overlay&&state.filled)
      show('ball',!state.picking)
      move('ball',candidates[index][1])
      cmd('set_color',{handle:'ball',color:state.contacts[index]==='clear'?green:red})
      cmd('set_pick_config',{enabled:state.picking,mode:'point',button:0,ctrl_modifier:false,point_threshold:.055})
      if(!state.picking)cmd('clear_pick_highlight',{})
    }else{
      const {plan,measured,delta}=samples[state.i]
      move('plan',plan)
      move('measured',measured)
      if(delta>1e-6)move('error',[plan[0],plan[1],plan[2]+delta/2],[1,1,delta])
      show('error',delta>1e-6)
    }
    draw()
  }
  let side=false,frame=0,until=0,disposed=false,observer
  const controls=['pointerdown','pointermove','pointerup','touchend','wheel']
  function camera(reset,alternate=side){
    side=alternate
    const aspect=el.clientWidth/Math.max(1,el.clientHeight)
    const [eye,target,fit,width]=arm?
      [side?[.16,0,4.5]:[.85,-3.8,3.65],[.16,0,.225],side?2.08:1.65,3.08]:
      collision?[side?[0,-4,.45]:[1.7,-3.4,2.03],[0,0,.40],side?1.3:1.65,2.45]:
      [side?[0,-4,.40]:[.62,-3.4,1.44],[0,0,.4],.99,2.44]
    const projection={type:'orthographic',ortho_height:Math.max(fit,width/aspect)}
    const up=arm&&side?[0,1,0]:[0,0,1]
    cmd('set_camera_view',{camera_view:{projection,...(reset?{eye,target,up}:{})}})
    draw()
  }
  function tick(t){
    frame=0
    if(disposed)return
    core.render()
    if(t<until)frame=requestAnimationFrame(tick)
  }
  function draw(){
    if(disposed)return
    until=performance.now()+480
    if(!frame)frame=requestAnimationFrame(tick)
  }
  function stop(){cancelAnimationFrame(frame);frame=0}
  function dispose(){
    if(disposed)return
    disposed=true
    stop()
    observer?.disconnect()
    releaseTheme?.()
    for(const k of controls)canvas.removeEventListener(k,draw)
    canvas.removeEventListener('webglcontextlost',onFail)
    const gl=manager.renderer.getContext()
    core.dispose()
    gl.getExtension('WEBGL_lose_context')?.loseContext()
    el.replaceChildren()
  }
  try{
    cmd('set_view_config',{config:{show_grid:false,show_axes:false}})
    if(arm)arms()
    else if(collision)container()
    else tracks()
    repaint(darkScene())
    releaseTheme=watchSceneTheme(repaint)
    camera(true)
    for(const k of controls)canvas.addEventListener(k,draw,{passive:true})
    canvas.addEventListener('webglcontextlost',onFail)
    observer=new ResizeObserver(()=>{
      if(!el.clientWidth||!el.clientHeight||disposed)return
      manager.resize()
      camera(false)
    })
    observer.observe(el)
  }catch(e){dispose();throw e}
  return {apply,dispose,stop,draw,camera:alt=>camera(true,alt)}
}
