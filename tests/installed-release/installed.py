import os,sys
assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
"""Isolated candidate checks. Must run from an external venv and disposable HOME."""
import contextlib,io,sys,os,json,pathlib,time,socket,subprocess,threading,http.server,webbrowser,math
import numpy as np
from pathlib import Path
import frameviz as fv
from frameviz import host
from contextlib import closing
assert fv.__version__==os.environ['CHECK_RELEASE'] and Path(fv.__file__).is_relative_to(Path(sys.prefix)),fv.__file__
mode=sys.argv[1]
state=Path(os.environ['FRAMEVIZ_HOME'])
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
def check(p,n=160):
    for _ in range(n):
        if p():return
        time.sleep(.1)
    raise AssertionError(p)
def bad_browser(*a,**kw): raise AssertionError('unexpected browser')
webbrowser.open=bad_browser
print("Installed",fv.__version__,sys.version.split()[0],mode, "uid",os.getuid(),flush=True)
assert not (state/'host.json').exists()
if mode=='standalone':
    with contextlib.redirect_stdout(io.StringIO()):
        viz=fv.open(timeout=30)
    exe=Path(host._started_host_proc.args[0]).resolve()
    assert exe.name=='frameviz-server' and (exe.is_relative_to(Path(sys.prefix)) or exe.is_relative_to(state)),exe
    assert exe.read_bytes()==(Path(fv.__file__).parent/'_binaries/frameviz-server').read_bytes()
    assert not viz.is_viewer_ready()
    c=viz.add_points(np.array([[2.,1,4]],dtype='f'))
    assert viz.update_points(c, np.array([[3.,2.,1.],[5.,3.,2.]],dtype='f'))==2
    with closing(fv.open(share_scene=viz,window_mode=0)) as b:
        assert b.scene_id==viz.scene_id and b.view_id!=viz.view_id
        viz.close()
        assert b.is_object_alive(c)
        assert b.get_display_state(include_bounds=True)['objects'][0]['data_seq']==2
    print("PASS wheel standalone automatic Host, two Views, point update, independent close",flush=True)
    sys.exit()
assert mode in ('native','mac')
if mode=='mac':
    os.environ.update(FRAMEVIZ_HOST='ws://127.0.0.1:'+str(port()),FRAMEVIZ_TAURI_CONTROL_PORT=str(port()))
title="FrameViz 070 package check"
def observe(frame,event,arg):
    if frame.f_code.co_filename.endswith('/frameviz/viz.py') and frame.f_code.co_name in ('_native_request','_wait_for_viewer'):
        if event in ('call','return','exception'):
            action=frame.f_locals.get('payload',{}).get('action')
            print('native-check',round(time.monotonic(),4),frame.f_code.co_name,event,action,arg[0].__name__ if event=='exception' else arg,flush=True)
        return observe
    return None
sys.settrace(observe)
with closing(fv.open(title=title,width=800,height=600,x=80,y=100,timeout=40)) as a:
    sys.settrace(None)
    assert a._opened_via_tauri and a.wait_for_viewer(35)
    proc=host._started_host_proc
    assert proc and Path(proc.args[0]).resolve().is_relative_to(state.resolve()),proc.args[0]
    print("PASS installed native runtime",proc.pid,flush=True)
    h=a.add_box(size=[.5,.5,.5],color="#167ed3")
    a.set_camera_view(fov=45,eye=[0,-5,0],target=[0,0,0],up=[0,0,1])
    a.set_environment("minimal"); a.set_view_config(show_axes=False)
    a.set_pick_config(enabled=True,mode="object",button=0,ctrl_modifier=False)
    time.sleep(.5)
    assert math.dist(a.get_camera_pose()['eye'],[0,-5,0])<.01
    if mode=='native':
        def x(*args):
            return subprocess.check_output(["xdotool",*map(str,args)],text=True).strip()
        w=x('search','--onlyvisible','--name',title).splitlines()[-1]
        dim=dict(l.split('=') for l in x('getwindowgeometry','--shell',w).splitlines() if '=' in l)
        cx,cy=int(dim['WIDTH'])//2,int(dim['HEIGHT'])//2
        print("X11 window",cx*2,cy*2,flush=True)
        x('mousemove','--window',w,cx,cy)
        time.sleep(.3)
        x('click',1)
        check(lambda:a.get_picked_info()['handle']==h,40)
        print("PASS pointer pick",flush=True)
        a.attach_gizmo(h,size=1.2,mask=1,scale_mode="world")
        # Shaft occupies [0.5, 0.7] times the world scale. Aim for its center.
        offset=round(cy*1.2*.6/(5*math.tan(math.radians(45/2))))
        print("X axis center",offset,flush=True)
        time.sleep(.8)
        x('mousemove','--window',w,cx+offset,cy)
        time.sleep(.25)
        x('mousedown',1)
        try:
            for i in range(1,9):
                x('mousemove','--window',w,cx+offset+7*i,cy)
                time.sleep(.05)
        finally:x('mouseup',1)
        check(lambda:abs(a.get_transform(h)['position'][0])>.05,40)
        print("PASS X11 drag",a.get_transform(h)['position'],flush=True)
    else:
        from macviews import exercise
        exercise(a,h,proc.pid)
    wid=a.add_widget("number","Position",0,minimum=-2,maximum=2)
    with closing(fv.open(share_scene=a,title="FrameViz second check",width=580,height=420,x=500,y=250,timeout=40)) as b:
        assert b._opened_via_tauri and b.wait_for_viewer(35)
        assert b.view_id!=a.view_id and b.scene_id==a.scene_id and b.is_object_alive(h)
        b.set_camera_view(eye=[1,0,5],target=[0,0,0],up=[0,1,0])
        b.set_widget_value(wid,1,emit=True)
        time.sleep(.3)
        assert a.get_widget_value(wid)==1
        assert math.dist(b.get_camera_pose()['eye'],[1,0,5])<.01
        assert math.dist(a.get_camera_view()['eye'],[0,-5,0])<.01
    assert a.is_object_alive(h) and a.is_viewer_ready()
    print("PASS shared-scene, synchronized widget, independent cameras, sibling close",flush=True)
    class Mesh(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            body=b"solid demo\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid demo\n"
            self.send_response(200 if self.path=='/mesh.stl' else 404)
            self.send_header('Access-Control-Allow-Origin','*')
            self.send_header('Content-Type','model/stl')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Mesh) as srv:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{srv.server_port}/'
        handles=[a.load_mesh(base+'mesh.stl',pos=[x,0,0]) for x in [-1,1]]
        handles.append(a.load_mesh(base+'bad.stl?key=not-real'))
        for i in range(45):
            rows=a.get_model_status(handles)
            if all(r['load_status']!='loading' for r in rows.values()):break
            time.sleep(.15)
        print('Model states',[rows[k]['load_status'] for k in handles],flush=True)
        assert [rows[k]['load_status'] for k in handles]==['ready','ready','failed'] and 'not-real' not in str(rows)
        srv.shutdown()
        print("PASS concurrent mesh and sanitized missing URL",flush=True)
print("PASS native checks",flush=True)
