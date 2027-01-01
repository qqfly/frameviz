from pathlib import Path as P
import sys,os,subprocess as sp,json,hashlib,zipfile,shutil
assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
src=P.cwd()/'product'
kit=P.cwd()/'kit'
tools=P.cwd()/'driver/tests/candidate-headless'
root=P(os.environ['RUNNER_TEMP'])/'release test'
py=root/'venv/Scripts/python.exe'
sdk=root/'relocated sdk'
labs=root/'example files'
def run(*args,**kw):
 print(*map(str,args),flush=True)
 sp.run(args,cwd=root,check=True,**kw)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
msi,=kit.glob('*.msi')
data=json.loads((kit/'desktop.json').read_bytes())
assert data['product']==os.environ['RUNTIME'] and sha(msi)==data['files'][msi.name]
wheel,=kit.glob('*.whl')
archive,=kit.glob('*-cpp-sdk-*.zip')
common,=(P.cwd()/'packages').glob('*-examples.zip')
if sys.argv[1]=='install':
 root.mkdir()
 for f in (msi,wheel,archive,common): print(f.name,sha(f))
 assert sha(archive)=='98be7a2326e8b8cf555dce950908f08e5084d47e3eaa28699639c2172b939917'
 assert sha(wheel)=='059daeeff174461a9d889cf2570c872f5e2d37bdd5dfc0eab686bdfac7525100'
 with zipfile.ZipFile(archive) as z:z.extractall(root)
 (root/archive.stem).rename(sdk)
 with zipfile.ZipFile(common) as z:z.extractall(labs)
 run(sys.executable,'-m','venv',root/'venv')
 run(py,'-Im','pip','install',wheel,'psutil','playwright','websockets')
 run(py,'-Im','pip','check')
 for name in ['core','labs']:
  b=root/'build'/name
  opts=['-DLESSONS='+labs.as_posix(),'-DCMAKE_DISABLE_FIND_PACKAGE_LibXml2=ON'] if name=='core' else []
  run('cmake','-S',tools if name=='core' else labs/'examples/tools/cpp','-B',b,'-A','x64','-DCMAKE_TOOLCHAIN_FILE='+P(os.environ['VCPKG_INSTALLATION_ROOT'],'scripts/buildsystems/vcpkg.cmake').as_posix(),'-Dframeviz_DIR='+(sdk/'lib/cmake/frameviz').as_posix(),*opts)
  run('cmake','--build',b,'--config','Release','--parallel','3')
 run('msiexec.exe','/i',msi,'/qn','/norestart','/L*v',root/'install.log',timeout=240)
 app=P(os.environ['ProgramFiles'])/'FrameViz/frameviz.exe'
 assert sha(app)==data['executable']
 notices,=app.parent.rglob('ThirdPartyNotices.zip')
 with zipfile.ZipFile(notices) as z: assert not z.testzip() and 'notices/NOTICE' in z.namelist()
 run(app,'--build-info','--version')
 print('PASS installed MSI, complete notices and independent consumers')
elif sys.argv[1]=='model':
 for n in ['fr3_gripper','g1_reach']:
  bad=root/('empty model '+n);bad.mkdir()
  r=sp.run([root/('build/labs/bin/Release/'+n+'.exe'),'--model-dir',bad],cwd=root,capture_output=True,env=dict(os.environ,FRAMEVIZ_TOOLS_BROWSER=str(root/'disabled.exe')),timeout=20)
  print('expected invalid input',r.returncode,r.stderr[:410])
  assert r.returncode and b'Unexpected or missing model members in' in r.stderr
elif sys.argv[1]=='browser':
 for l in ['py','cpp']:run(sys.executable,'-IBu',tools/'inspect_installed.py',l,root,src)
else:
 app=P(os.environ['ProgramFiles'])/'FrameViz/frameviz.exe'
 assert sha(app)==data['executable']
 acc=src/'tests/acceptance'
 if sys.argv[1]=='native':
  env=dict(os.environ,FRAMEVIZ_TAURI_APP=str(app),FRAMEVIZ_NATIVE_APP_EXECUTABLE=str(app),FRAMEVIZ_EVIDENCE=str(root/'native'))
  run(py,acc/'windows/launch.py',env=env,timeout=75)
  run(py,acc/'native_acceptance.py',env=env,timeout=150)
  print('PASS native', (root/'native/native-result.json').read_text()[:200])
 elif sys.argv[1]=='cold':
  discover=root/'build/core/Release/find_host.exe'
  assert P(sp.check_output([discover],text=True,cwd=root).strip()).samefile(app)
  run(py,acc/'cpp_native_cold.py',root/'build/core/Release/hello_world.exe',app,timeout=140)
 elif sys.argv[1]=='uninstall':
  run('msiexec.exe','/x',msi,'/qn','/norestart',timeout=160)
  assert not app.exists()
  run(py,'-Im','pip','uninstall','-y','frameviz')
  run(py,'-IBc',"import importlib.util;assert importlib.util.find_spec('frameviz') is None")
