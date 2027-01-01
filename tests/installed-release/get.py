from pathlib import Path
import os,sys,json,subprocess,hashlib
assert os.environ['GITHUB_ACTIONS']=='true'
d=Path('packages');d.mkdir(exist_ok=True)
for name,(n,h) in json.loads(Path(__file__).with_name('assets.json').read_text()).items():
 if os.environ["CHECK_RELEASE"] not in name:continue
 if not any(x in name for x in sys.argv[1:]):continue
 assert Path(name).name==name and type(n)==int
 p=d/name
 with p.open('xb') as f:
  subprocess.run(['gh','api','-H','Accept: application/octet-stream','repos/qqfly/frameviz/releases/assets/'+str(n)],stdout=f,check=True)
 assert hashlib.sha256(p.read_bytes()).hexdigest()==h,name
 print(h,name)
