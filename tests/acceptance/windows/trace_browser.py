"""Run unchanged interaction assertions with the exact compiled product."""
import hashlib, json, os, pathlib, subprocess, sys
P=pathlib.Path
kit=P('kit').resolve()
data=json.loads((kit/'sdk.json').read_text())
assert data['product']=='22f1b1d85fcfe3f8bf57f840ac5e25ba1166d581' and data['driver']=='6d2f28ba6bc4971ab4dd236d363c27e39c9fb1a8'
print('Binary receipt',data['product'],data['driver'])
for name, digest in data['files'].items():
    assert P(name).name==name and hashlib.sha256((kit/name).read_bytes()).hexdigest()==digest
work=P(os.environ['RUNNER_TEMP'])/'isolated trace'
work.mkdir()
subprocess.run([sys.executable,'-m','venv',work/'env'],check=True)
py=work/'env/Scripts/python.exe'
subprocess.run([py,'-m','pip','install',next(kit.glob('*.whl')),'playwright','pytest','websockets'],check=True)
subprocess.run([py,'-m','playwright','install','chromium'],check=True)
folder=P(__file__).resolve().parents[1]
env=dict(os.environ,FRAMEVIZ_TEST_STANDALONE=str(kit/'frameviz-server.exe'),PYTHONPATH=str(folder))
src=(folder/'test_inspect.py').read_text()
(work/'conftest.py').write_text((folder/'conftest.py').read_text())
group=src[src.index("def test_three_real_views"):]
a=group.index("            pages=[]")
b=group.index("            p=pages[1]")
parallel=src.replace(group[a:b],"""            pages=[browser.new_page(viewport={'width':1000,'height':720}) for v in clients]
            deadlines=[]
            for v,page in zip(clients,pages):
                page.set_default_timeout(6000)
                deadlines.append(time.monotonic()+6)
                page.goto(v.get_viewer_url(), wait_until='commit')
            for page,deadline in zip(pages,deadlines):
                remaining=(deadline-time.monotonic())*1000
                assert remaining>0, "Navigation overdue"
                page.wait_for_load_state('load', timeout=remaining)
                print('loaded',6-(deadline-time.monotonic()),flush=True)
            for page in pages:
                page.wait_for_function('()=>window.__FRAMEVIZ_CORE__?.objects.size>0')
""")
def warp(test):
    return test.replace('--use-angle=swiftshader','--use-angle=warp')
def normal(test):
    return test.replace('args=["--use-angle=swiftshader",','ignore_default_args=["--disable-background-timer-throttling","--disable-renderer-backgrounding","--disable-backgrounding-occluded-windows"], args=["--use-angle=swiftshader",')
tests={'parallel':parallel,'warp':warp(src),'normal':normal(src),'warp_parallel':warp(parallel)}
assert len(set(tests.values()))==4
failures=[]
for name in ('parallel','warp','normal','warp_parallel','parallel','warp'):
    script=work/(name+'.py')
    script.write_text(tests[name])
    print('Trial',name,flush=True)
    result=subprocess.run([py,'-m','pytest',script.name+'::test_three_real_views','-q','--tb=short','--capture=tee-sys'],env=env,cwd=work)
    if result.returncode: failures.append(name)
if failures: sys.exit('Failed trials '+str(failures))
