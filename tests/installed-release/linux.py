from pathlib import Path as P
import json,os,sys,subprocess as sp,tarfile,hashlib,shutil,re
from wheel.wheelfile import WheelFile
assert os.environ['GITHUB_ACTIONS']=='true'
base=P.cwd()
src=base/'product'
pkg=base/'packages'
revision=os.environ['PRODUCT']
runtime_revision=os.environ['RUNTIME']
manifest=(pkg/'runtime-assets.json').read_bytes()
runtime=json.loads(manifest)['assets']['linux-x86_64-standalone']
f=pkg/'FrameViz-0.7.0-linux-x86_64-standalone.tar.xz'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(f)==runtime['sha256']
with tarfile.open(f) as t:t.extractall('host',filter='data')
host=base/'host/frameviz-server'
assert sha(host)==runtime['binary_sha256']
wheel,=P('deb').glob('*.whl')
P('stamped').mkdir()
with WheelFile(wheel) as inp, WheelFile(P('stamped')/wheel.name,'w') as out:
 for e in inp.infolist():
  if e.filename!=inp.record_path:out.writestr(e,inp.read(e))
 out.writestr('frameviz/runtime-assets.json',manifest)
sdk,=P('ubuntu').glob('FrameViz-*-cpp-sdk-*.tar.gz')
with tarfile.open(sdk) as t:t.extractall('old',filter='data')
old=P('old')/sdk.name[:-7]
stage=P('prefix')
for d in ('lib','include','share'):shutil.copytree(old/d, stage/d)
def run(*args):
 print('run',*map(str,args),flush=True)
 sp.run(list(args),check=True)
for h,label in [(old/'bin/frameviz-server','initial'),(host,'release')]:
 run('objcopy','-O','binary','--only-section=.text',h,label+'.bin')
 assert P(label+'.bin').stat().st_size>1000000
 run(h,'--build-info','--version')
assert sha(P('initial.bin'))==sha(P('release.bin'))
print('Matching Host code',sha(P('release.bin')))
run('ldd',host)
for script,item in [('build_cpp_sdk.py',stage),('build_runtime_wheel.py',P('stamped')/wheel.name)]:
 run(sys.executable,src/'scripts/release'/script,item,'out','--standalone-host',host,'--standalone-notices',base/'host/notices','--source-revision',revision)
w,=P('out').glob('*.whl')
a=sp.check_output(['auditwheel','show',w],text=True)
print(a)
m=re.search(r'following platform tag:\s*"manylinux_2_(\d+)_x86_64"',a)
assert m and int(m[1])<=35
run(sys.executable,'-m','wheel','tags','--remove','--platform-tag','manylinux_2_35_x86_64',w)
w,=P('out').glob('*manylinux*.whl')
run('auditwheel','show',w)
for x in P('out').iterdir():print(sha(x),x.name)
