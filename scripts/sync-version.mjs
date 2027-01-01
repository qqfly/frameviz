#!/usr/bin/env node
import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..')
const args=process.argv.slice(2),check=args.includes('--check')
const configPath=path.join(root,'version.json'),config=JSON.parse(fs.readFileSync(configPath,'utf8'))
const releasePattern=/^((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))(?:-(alpha|beta|rc|dev)\.(0|[1-9]\d*))?$/
if(args.includes('--bump')) {
 const value=args[args.indexOf('--bump')+1]
 if(!/^\d+\.\d+\.\d+$/.test(value))throw new Error('Use a plain semantic version')
 if(args.includes('--release'))throw new Error('Choose either --bump or --release')
 config.protocol_version=value;config.min_compatible_version=value.split('.').slice(0,2).join('.')+'.0'
 config.release_version=value
}
if(args.includes('--release')) config.release_version=args[args.indexOf('--release')+1] ?? ''
const version=config.protocol_version,min=config.min_compatible_version,errors=[]
if(!/^\d+\.\d+\.\d+$/.test(version) || !config.release_version || !min)
 throw new Error('version.json requires release_version, protocol_version and min_compatible_version')
const release=config.release_version
const match=release.match(releasePattern)
if(!match)throw new Error('Use a semantic release version such as 0.5.0 or 0.5.0-rc.1')
const [,releaseBase,prerelease,serial]=match
const pythonSuffix={alpha:'a',beta:'b',rc:'rc',dev:'.dev'}
const pythonRelease=prerelease ? `${releaseBase}${pythonSuffix[prerelease]}${serial}` : releaseBase
if(check && (args.includes('--bump') || args.includes('--release')))throw new Error('--check checks the stamped version')
if(args.includes('--bump') || args.includes('--release'))fs.writeFileSync(configPath,JSON.stringify(config,null,2)+'\n')
if(min!==version.split('.').slice(0,2).join('.')+'.0')errors.push('min_compatible_version must be major.minor.0')
for(const name of ['command','response','event']) {
 const file=path.join(root,`packages/frameviz-protocol/schemas/envelope-${name}.json`)
 const schema=JSON.parse(fs.readFileSync(file,'utf8'))
 const [major,minor]=version.split('.')
 const expected={type:'string',pattern:`^${major}\\.${minor}\\.(0|[1-9][0-9]{0,8})$`}
 if(check) {if(JSON.stringify(schema.properties.protocol_version)!==JSON.stringify(expected))errors.push(file+': version series pattern')}
 else {schema.properties.protocol_version=expected;fs.writeFileSync(file,JSON.stringify(schema,null,2)+'\n')}
}
function edit(file,patterns) {
 let text=fs.readFileSync(path.join(root,file),'utf8')
 for(const [pattern,replacement] of patterns) {
  const found=text.match(pattern)
  if(!found) {errors.push(file+': required declaration missing');continue}
  if(check) {if(found[0]!==replacement)errors.push(file+': '+found[0])}
  else text=text.replace(pattern,replacement)
 }
 if(!check)fs.writeFileSync(path.join(root,file),text)
}
edit('packages/frameviz-protocol/src/constants.ts',[[/export const PROTOCOL_VERSION = "[\d.]+" as const;/,`export const PROTOCOL_VERSION = "${version}" as const;`]])
edit('packages/frameviz-py/frameviz/client.py',[[/PROTOCOL_VERSION = "[\d.]+"/,`PROTOCOL_VERSION = "${version}"`],[/MIN_COMPATIBLE_VERSION = "[\d.]+"/,`MIN_COMPATIBLE_VERSION = "${min}"`]])
edit('packages/frameviz-py/pyproject.toml',[[/^version = "[^"\n]+"/m,`version = "${pythonRelease}"`]])
edit('packages/frameviz-server/src/websocket.rs',[[/const PROTOCOL_VERSION: &str = "[\d.]+";/,`const PROTOCOL_VERSION: &str = "${version}";`]])
edit('packages/frameviz-cpp/include/frameviz/types.hpp',[[/constexpr const char \*PROTOCOL_VERSION = "[\d.]+";/,`constexpr const char *PROTOCOL_VERSION = "${version}";`],[/constexpr const char \*MIN_COMPATIBLE_VERSION = "[\d.]+";/,`constexpr const char *MIN_COMPATIBLE_VERSION = "${min}";`]])
edit('packages/frameviz-cpp/CMakeLists.txt',[[/project\(frameviz-cpp VERSION [\d.]+ LANGUAGES CXX\)/,`project(frameviz-cpp VERSION ${releaseBase} LANGUAGES CXX)`]])
edit('packages/frameviz-web-viewer/index.html',[[/const PROTOCOL_VERSION = '[\d.]+';/,`const PROTOCOL_VERSION = '${version}';`]])
// Keep standalone consumers in sync even when the source-tree fallback
// lets an obsolete find_package() constraint pass a local build.
for (const file of [
 'examples/cpp/CMakeLists.txt',
 'examples/apps/simple_slider/cpp/CMakeLists.txt',
 'examples/apps/urdf_robot/cpp/CMakeLists.txt',
 'templates/frameviz-template-external-app/cpp/CMakeLists.txt',
]) {
 edit(file,[[/find_package\(frameviz [\d.]+(?= )/, 'find_package(frameviz '+releaseBase]])
}
edit('templates/frameviz-template-external-app/package.json',[
 [/"@frameviz\/vue": "[^"]+"/, '"@frameviz/vue": "' + release + '"'],
])
const tools='packages/frameviz-tools'
for(const file of ['examples/tools/cpp/CMakeLists.txt',tools+'/tests/CMakeLists.txt'])
 edit(file,[[/find_package\(frameviz [\d.]+ EXACT CONFIG REQUIRED COMPONENTS timeline skeleton urdf\)/,'find_package(frameviz '+releaseBase+' EXACT CONFIG REQUIRED COMPONENTS timeline skeleton urdf)']])
edit(tools+'/README.md',[[/^# FrameViz Tools · \S+/m,'# FrameViz Tools · '+release],[/frameviz==[\w.]+/,'frameviz=='+pythonRelease]])
edit('examples/tools/README.md',[[/配套 FrameViz [\w.]+/,'配套 FrameViz '+pythonRelease],[/frameviz==[\w.]+/,'frameviz=='+pythonRelease]])
edit('examples/DOWNLOAD.md',[[/FrameViz-[\w.]+-examples.zip/,'FrameViz-'+pythonRelease+'-examples.zip'],[/frameviz==[\w.]+/,'frameviz=='+pythonRelease]])
const casesPath=path.join(root,'examples/tools/cases.json')
const cases=JSON.parse(fs.readFileSync(casesPath,'utf8'))
const ids=['timeline_points','timeline_callback','trajectory_error','urdf_pose','robot_replay','fr3_gripper','g1_reach']
const build=fs.readFileSync(path.join(root,'examples/tools/cpp/CMakeLists.txt'),'utf8')
const pack=fs.readFileSync(path.join(root,'scripts/release/build_examples_zip.py'),'utf8')
if(cases.length!==ids.length)errors.push('examples/tools/cases.json: expected seven pairs')
for(const id of ids) {
 const row=cases.find(r=>r.id===id)
 if(!row || row.python!=='python/'+id+'.py' || row.cpp!=='cpp/'+id+'/main.cpp' ||
    ![row.python,row.cpp,...row.data].every(p=>fs.existsSync(path.join(root,'examples/tools',p))) ||
    !build.match(/foreach\(id ([^)]+)\)/)?.[1].split(/\s+/).includes(id) ||
    !pack.match(/^TOOLS = \((.+)\)$/m)?.[1].includes("'"+id+"'")) {
   errors.push(id+': missing example, build or archive entry')
   continue
 }
 const expected=['frameviz=='+pythonRelease]
 if(check) {
   if(JSON.stringify(row.dependencies)!==JSON.stringify(expected))errors.push(id+': dependencies')
 } else row.dependencies=expected
}
if(!check)fs.writeFileSync(casesPath,JSON.stringify(cases,null,2)+'\n')

function walk(dir) {
 for(const entry of fs.readdirSync(dir,{withFileTypes:true})) {
  if(entry.isSymbolicLink() || ['node_modules','.cache','.venv','.local','target','build','dist','dist-acceptance','.git'].includes(entry.name))continue
  const p=path.join(dir,entry.name),rel=path.relative(root,p)
  if(entry.isDirectory())walk(p)
  else if(entry.name==='package.json'||entry.name==='tauri.conf.json') {
   const data=JSON.parse(fs.readFileSync(p,'utf8'))
   if(data.version!==undefined) {if(check&&data.version!==release)errors.push(rel);else if(!check){data.version=release;fs.writeFileSync(p,JSON.stringify(data,null,2)+'\n')}}
  } else if(entry.name==='Cargo.toml')edit(rel,[[/^version = "[^"\n]+"/m,`version = "${release}"`]])
  else if(entry.name==='Cargo.lock') {
   const locked=fs.readFileSync(p,'utf8')
   const updated=locked.split(/(?=^\[\[package\]\]$)/m).map(section=> {
    if(!/^name = "(?:frameviz|frameviz-server)"$/m.test(section) || /^source = /m.test(section))return section
    return section.replace(/^version = "[^"\n]+"/m,`version = "${release}"`)
   }).join('')
   if(locked!==updated) {
    if(check)errors.push(`${rel}: local package release versions`)
    else fs.writeFileSync(p,updated)
   }
  }
 }
}
walk(root)
console.log(JSON.stringify({release_version:release,python_release:pythonRelease,protocol_version:version,min_compatible_version:min,errors},null,2))
if(errors.length)process.exit(1)
