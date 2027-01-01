from PIL import Image
from pathlib import Path
import numpy as np,os,io,math,time,subprocess
def exercise(viz,box,pid):
    script=[str(Path(os.environ['BUILD'])/'macwin'),str(pid)]
    def probe(action):
        p=subprocess.run([*script,action],timeout=6,capture_output=True,text=True)
        print(action,p.returncode,p.stdout.strip(),flush=True)
        return p
    failures=[]
    def measure(mode):
        for i in range(3):
            b=time.monotonic()
            png=viz.screenshot(width=480,height=360)
            image=np.asarray(Image.open(io.BytesIO(png)).convert('RGB'),dtype=int)
            assert image.shape==(360,480,3) and np.sum(image[:,:,2]-image[:,:,0]>25)>250
            if i==0:(Path(os.environ["OUT"])/'logs'/('view-'+mode+'.png')).write_bytes(png)
            t=time.monotonic()
            try:
                assert math.dist(viz.get_camera_pose()['eye'],[0,-5,0])<.01
                status='OK'
            except TimeoutError:
                status='TIMEOUT'
                failures.append([mode,i])
            print(mode,i,'png',round(t-b,3),'live pose',status,round(time.monotonic()-t,3),flush=True)
    assert 'true' in probe('onscreen').stdout
    measure('visible')
    with subprocess.Popen([*script,'cover'],stdout=subprocess.PIPE,text=True) as panel:
        try:
            assert 'true' in panel.stdout.readline()
            measure('covered')
        finally:
            panel.terminate()
            panel.wait(timeout=4)
    minimize=probe('min')
    if minimize.returncode==0:
        try:measure('minimized')
        finally:probe('restore')
    else:
        try:
            probe('hide')
            time.sleep(.6)
            if 'false' in probe('onscreen').stdout:measure('hidden')
        finally:probe('unhide')
    time.sleep(.75)
    print('pose timeouts',failures,flush=True)
    assert math.dist(viz.get_camera_pose()['eye'],[0,-5,0])<.01
