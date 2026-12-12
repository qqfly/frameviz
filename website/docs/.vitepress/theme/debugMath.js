// Synthetic inputs from the three 07_debugging programs. Lengths in m, yaw in radians.
// All calculations in the browser belong to this teaching example, not the renderer.
const rad = Math.PI / 180
export const bases = [[-.8,-.45,0,25*rad],[.8,-.45,0,-35*rad]]
export const table = [0,.2,.46,10*rad], probe = [-.28,.18,.46,0], size = [1.12,.62,.08]

export function relative([x,y,z,yaw], [a,b,c,angle=0]){
  const u=Math.cos(yaw), v=Math.sin(yaw)
  return [u*(a-x)+v*(b-y), -v*(a-x)+u*(b-y), c-z, angle-yaw]
}
export function world([x,y,z,yaw], [a,b,c,angle=0]){
  const u=Math.cos(yaw), v=Math.sin(yaw)
  return [x+u*a-v*b, y+v*a+u*b, z+c, angle+yaw]
}
const received = [relative(bases[0], table), table]
export function inspect(convert){
  return bases.map((base,i)=>{
    // Never feed the last correction back into the next trial.
    const local=convert===i ? relative(base,received[i]) : received[i]
    const position=world(base,local)
    const test=relative(local,relative(base,probe))
    const hit=size.every((width,j)=>Math.abs(test[j])<=width/2)
    const mm=1000*Math.hypot(...size.map((_,j)=>position[j]-table[j]))
    const degrees=Math.abs((position[3]-table[3])/rad)
    return {local,position,mm,degrees,hit}
  })
}

export const basket=[
  ['floor',[0,0,.04],[1.8,1,.08]],
  ['left',[-.86,0,.22],[.08,1,.44]],
  ['right',[.86,0,.22],[.08,1,.44]],
  ['front',[0,-.46,.22],[1.64,.08,.44]],
  ['back',[0,.46,.22],[1.64,.08,.44]],
  ['front post',[0,-.46,.65],[.09,.08,.42]],
  ['back post',[0,.46,.65],[.09,.08,.42]],
  ['handle',[0,0,.9],[.09,1,.08]]
]
export const plug=['plug',[0,0,.47],[.14,.84,.78]]
export const candidates=[[103,[-.43,0,.24]],[18,[0,0,.24]],[72,[.78,0,.24]]]
export const radius=.1
export function contact(point,filled){
  const boxes=filled?[...basket,plug]:basket
  for(const [name,center,width] of boxes){
    const gap=point.map((p,i)=>Math.max(0,Math.abs(p-center[i])-width[i]/2))
    if(Math.hypot(...gap)<=radius)return name
  }
  return 'clear'
}

export const samples=Array.from({length:81},(_,i)=>{
  const t=i/80, lift=4*t*(1-t)
  const plan=[2*t-1,.25*Math.sin(2*Math.PI*t),.2+.25*lift]
  const measured=[plan[0],plan[1],plan[2]+.16*lift**4]
  return {i,plan,measured,delta:measured[2]-plan[2]}
})
export const peak=samples.reduce((a,b)=>Math.abs(b.delta)>Math.abs(a.delta)?b:a)
