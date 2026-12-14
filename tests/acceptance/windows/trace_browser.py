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
src=src.replace('                page.goto(v.get_viewer_url())','''                t=time.monotonic()
                for kind in ('domcontentloaded','load'):
                    page.on(kind,lambda *_args, name=kind, origin=t: print('event',name,time.monotonic()-origin,flush=True))
                print('navigate',v.view_id,flush=True)
                try:
                    page.goto(v.get_viewer_url())
                finally:
                    print('elapsed',v.view_id,time.monotonic()-t,flush=True)''')
assert 'elapsed' in src
tests={'original':src,'angle':src.replace('args=["--use-angle=swiftshader",','args=["--use-gl=angle", "--use-angle=swiftshader",')}
tests['staged']=tests['angle'].replace("""            pages=[]
            for v in clients:
                page=browser.new_page(viewport={'width':1000,'height':720})
                pages.append(page)
                page.set_default_timeout(6000)""","""            pages=[browser.new_page(viewport={'width':1000,'height':720}) for v in clients]
            for v,page in zip(clients,pages):
                page.set_default_timeout(6000)""")
assert len(set(tests.values()))==3
failures=[]
for name in ('original','angle','staged','original','staged','angle'):
    script=work/(name+'.py')
    script.write_text(tests[name])
    print('Trial',name,flush=True)
    result=subprocess.run([py,'-m','pytest',script.name+'::test_three_real_views','-q','--tb=short','--capture=tee-sys'],env=env,cwd=work)
    if result.returncode: failures.append(name)
if failures: sys.exit('Failed trials '+str(failures))
