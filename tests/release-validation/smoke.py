"""Clean public-channel installation without any desktop or browser launch."""
import hashlib,json,os,platform,socket,sys,subprocess as sp,tarfile,tempfile,time,zipfile
from pathlib import Path as P
from urllib.request import urlopen
here=P(__file__).resolve().parent
pins=json.loads((here/"published.json").read_bytes())
tag={'win32':'windows-x64','darwin':'macos-arm64','linux':'linux-x86_64'}[sys.platform]
win=sys.platform=='win32'
wheeltag={'win32':'win_amd64','darwin':'macosx_11_0_arm64','linux':'manylinux_2_35_x86_64'}[sys.platform]
if sys.platform=='linux' and platform.machine() in ('aarch64','arm64'):
 tag='linux-arm64'
 wheeltag='manylinux_2_35_aarch64'
shas=pins['sha256']
root=P(os.environ['RUNNER_TEMP'])/'public-test'
root.mkdir()
os.chdir(root)
print(platform.platform(),sys.version)
def run(*args,**kw):sp.run(args,check=True,timeout=240,**kw)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sdk,=[k for k in shas if '-cpp-sdk-'+tag in k]
whl,=[k for k in shas if k.endswith(wheeltag+'.whl')]
address='https://github.com/qqfly/frameviz/releases/download/v0.7.1/'
def download(name):
 with urlopen(address+name,timeout=75) as r:
  body=r.read()
 assert hashlib.sha256(body).hexdigest()==shas[name]
 P(name).write_bytes(body)
 print('download',name,len(body),shas[name])
download('SHA256SUMS')
download(sdk)
run(sys.executable,'-Im','venv','env')
py=root/('env/Scripts/python.exe' if win else 'env/bin/python')
run(py,'-Im','pip','install','--index-url','https://pypi.org/simple','--no-cache-dir','--report','report.json','frameviz')
run(py,'-Im','pip','check')
a,=[r for r in json.loads(P('report.json').read_bytes())['install'] if r['metadata']['name']=='frameviz']
assert a['metadata']['version']=='0.7.1' and a['download_info']['archive_info']['hashes']['sha256']==shas[whl]
print('PyPI default',whl,shas[whl])
run(py,'-IBc',"import frameviz as fv,sys;assert fv.__version__=='0.7.1' and 'frameviz.tools' not in sys.modules;from frameviz import tools as ft;assert ft.Timeline and ft.urdf and ft.skeleton")
run(py,'-Im','frameviz','download-examples','--output','lessons')
m=json.loads(P('lessons/source-manifest.json').read_bytes())
assert m['documentation_ref']==pins['docs'] and len(m['files'])==119
for path,h in m['files'].items():assert sha(P('lessons')/path)==h
if win:
 with zipfile.ZipFile(sdk) as f:f.extractall('sdk')
else:
 with tarfile.open(sdk) as f:f.extractall('sdk',filter='data')
prefix,=(root/'sdk').iterdir()
hname='frameviz-server'+('.exe' if win else '')
exe=prefix/'bin'/hname
pyhost=P(sp.check_output([py,'-IBc',"import frameviz,pathlib;print(pathlib.Path(frameviz.__file__).parent/'_binaries'/"+repr(hname)+")"],text=True).strip())
assert sha(exe)==sha(pyhost)==json.loads((prefix/'cpp-sdk.json').read_bytes())['Host']['sha256']
print('same standalone runtime',sha(exe))
for binary in (exe,pyhost):
 info=json.loads(sp.check_output([binary,'--build-info','--version']))
 assert info['release']=='0.7.1' and info['protocol']=='0.7.0' and info['role']=='standalone'
 print('Verified Host',info)
if sys.platform=='linux':
 assert ('-arm' in os.environ['RUNNER_ARCH_LABEL'])==(tag=='linux-arm64')
 download('FrameViz-0.7.1-'+tag+'-standalone.tar.xz')
 if tag=='linux-arm64':
  env={k:v for k,v in os.environ.items() if not k.startswith('FRAMEVIZ_') and k not in ('DISPLAY','WAYLAND_DISPLAY','BROWSER')}
  env.update(FRAMEVIZ_HOME=str(root/'cold'),FRAMEVIZ_DISCOVERY_PATH=str(root/'cold'/'host.json'))
  run(py,'-IBc',"import frameviz as fv;v=fv.open(window_mode=fv.WindowMode.Manual); h=v.add_box();assert v.is_object_alive(h);v.close();print('ARM auto Host OK')",env=env)
opts=[]
if win:
 opts=['-A','x64','-DCMAKE_TOOLCHAIN_FILE='+P(os.environ['VCPKG_INSTALLATION_ROOT'],'scripts/buildsystems/vcpkg.cmake').as_posix()]
run('cmake','-S','lessons/examples/cpp','-B','build','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_PREFIX_PATH='+prefix.as_posix(),*opts)
run('cmake','--build','build','--config','Release','--target','environment','--parallel','3')
for name,b,cmd in [('Python',pyhost,[py,'-IB','lessons/examples/python/environment.py']),('C++',exe,[root/('build/Release/environment.exe' if win else 'build/environment')])]:
 with socket.socket() as sock:
  sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 state=root/name;state.mkdir()
 env={k:v for k,v in os.environ.items() if not k.startswith('FRAMEVIZ_')}
 env.update(FRAMEVIZ_HOME=str(state),FRAMEVIZ_HOST_PATH=str(b),FRAMEVIZ_DISCOVERY_PATH=str(state/'host.json'),FRAMEVIZ_HOST='ws://127.0.0.1:'+str(port))
 p=sp.Popen([b,'--headless','--ws-port',str(port),'--http-port','0'],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
 try:
  for _ in range(150):
   if (state/'host.json').is_file():break
   time.sleep(.1)
  assert json.loads((state/'host.json').read_bytes())['pid']==p.pid
  result=sp.run(cmd,env=env,capture_output=True,timeout=35)
  assert not result.returncode and b'ground' in result.stdout
  print('PASS',name,'installed environment example with Manual window mode')
 finally:
  if p.poll() is None:p.terminate()
  p.wait(timeout=15)
run(py,'-Im','pip','uninstall','-y','frameviz')
run(py,'-IBc',"import importlib.util;assert importlib.util.find_spec('frameviz') is None")
print('PASS uninstall')
