import ref from '../../../content/reference.json'
export const {items,groups,version}=ref
export const all=Object.values(items)
export const refs=key=>all.filter(t=>t.topic===key)
export const label=t=>t.py?.name||t.cpp[0]?.name||t.tag
export const cppName=t=>t.cpp[0]?.name.split(/->|::/).pop()
const strip=s=>s.toLowerCase().replace(/[_\s:.-]|->/g,'')
export function matches(t,query){
  return strip([t.key,t.tag,...t.desc,...groups[t.group],t.py?.name,t.py?.sig,t.ts?.sig,...t.cpp.flatMap(c=>[c.name,c.sig])].join(' ')).includes(strip(query))
}
export function search(query,base,en){
  if(!query.trim())return ''
  const found=all.filter(t=>matches(t,query)).slice(0,8)
  if(!found.length)return ''
  return '<details open><summary>API</summary>'+found.map(t=>'<a href="'+base+(en?'':'zh/')+'api/'+t.key+'/">'+t.tag+(t.py&&cppName(t)?' · '+cppName(t):'')+'</a>').join('')+'</details>'
}
