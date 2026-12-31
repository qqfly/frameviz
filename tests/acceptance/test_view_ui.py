"""UI contract on two real Viewer pages. Optional C++ probe is built from cpp/view_ui.cpp."""
import json,math,os,subprocess
import numpy as np
import pytest
from playwright.sync_api import expect
from test_python_scene_tree import tree_viz,standalone
from test_widget_browser import widget_pages
from test_scene_tree_browser import screen,wait_drawable

def raw(p):
    return json.loads(p.get_by_test_id('raw').text_content())

def shot(p,n):
    if os.getenv('OUT'):
        p.screenshot(path=os.environ['OUT']+'/'+n+'.png')

def row(p,h):
    return p.locator(f'[data-handle="{h}"] .fv-name')

def cpp(info):
    path=os.getenv('FRAMEVIZ_CPP_UI')
    if not path:pytest.skip('Build cpp/view_ui.cpp and set FRAMEVIZ_CPP_UI')
    return [path,info['ws_url']],dict(os.environ,FRAMEVIZ_HOST=info['ws_url'],FRAMEVIZ_AUTH_TOKEN=info['token'],FRAMEVIZ_AUTO_START_WS='0')

def test_config_cpp(tree_viz,widget_pages):
    v,info=tree_viz
    cmd,env=cpp(info)
    p=widget_pages[2][0];L=p.get_by_test_id
    with subprocess.Popen(cmd+['create'],env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as a:
        try:
            view,c=json.loads(a.stdout.readline())
            print('initial',c)
            assert [c[k] for k in ['scene_tree','show_widgets','show_orientation_axis','ui_theme']]==['expanded',False,False,'dark']
            p.goto(f"{info['viewer_url']}?view_id={view}&ws_port={info['port']}#token={info['token']}")
            expect(L('inspect-tree')).to_be_visible()
            expect(L('orientation')).to_be_hidden()
            expect(p.locator('#container')).to_have_attribute('data-fv-theme','dark')
            a.stdin.write('go\n');a.stdin.flush()
            c=json.loads(a.stdout.readline())
            print('updated',c)
            assert [c[k] for k in ['scene_tree','show_widgets','show_orientation_axis','ui_theme']]==['collapsed',True,True,'light']
            expect(L('inspect-tree')).to_be_hidden()
            expect(L('orientation')).to_be_visible()
            expect(p.locator('#container')).to_have_attribute('data-fv-theme','light')
        finally:
            a.communicate('close\n',timeout=6)
    assert a.returncode==0

def test_box(tree_viz,widget_pages):
    v,info=tree_viz
    _,_,(p,q)=widget_pages
    L=p.get_by_test_id
    p.set_viewport_size(dict(width=1420,height=910))
    v.set_camera_view(eye=[0,-2,2],target=[0,0,0],up=[0,0,1])
    h=v.add_box([.6,.2,.1],[.4,.3,.1],name='Crate')
    wait_drawable(p,h);wait_drawable(q,h)
    L('inspect-entry').click()
    row(p,h).click()
    expect(L('inspect-outline')).to_be_visible()
    expect(L('inspect-details')).to_be_hidden()
    expect(p.locator('.fv-mark')).to_be_hidden()
    expect(q.get_by_test_id('inspect-outline')).to_be_hidden()
    shot(p,'outline');shot(q,'other')
    row(p,h).click(button='right')
    expect(L('group-062').locator('summary')).to_have_text('World AABB')
    for i,deg in enumerate([0,45,90,0,0]):
        center=np.array([.4,.3,.1 if i<4 else .6])
        a=math.radians(deg)
        v.set_transform(h,pos=center.tolist(),quat=[0,0,math.sin(a/2),math.cos(a/2)])
        size=np.array([.6*math.cos(a)+.2*math.sin(a),.2*math.cos(a)+.6*math.sin(a),.1])
        truth=[center-size/2,center+size/2,size]
        display=[[format(float(y),'.5f') for y in x] for x in truth]
        expect(L('max').locator('td')).to_have_text(['Max (m)',*display[1]])
        b=raw(p)['world_bounds']
        actual=[L(k).locator('td').all_text_contents()[1:] for k in ('min','max','size')]
        assert actual==display
        py=v.get_display_state(include_bounds=True)
        state=next(o for o in py['objects'] if o['handle']==h)
        assert set(state['world_bounds'])=={'min','max'}
        cmd,env=cpp(info)
        native=json.loads(subprocess.check_output(cmd+[v.view_id],env=env,timeout=7))
        other=next(o['world_bounds'] for o in native['objects'] if o['handle']==h)
        error=max(float(np.max(np.abs(np.array([obj['min'],obj['max']])-truth[:2]))) for obj in [b,state['world_bounds'],other])
        print('geometry',json.dumps([deg,b,actual,state['world_bounds'],other,error]))
        assert error<1e-6
        shot(p,'box'+str(i))
    for deg,want in [(0.001,'0.00001'),(.01,'0.00009'),(.05,'0.00044')]:
        z=math.sin(math.radians(deg)/2)
        v.set_transform(h,pos=[-2.98e-10,-.055,2.25],quat=[0,0,z,math.sqrt(1-z*z)])
        expect(L('local-q').locator('td').nth(3)).to_have_text(want)
        assert L('world-m').locator('td').all_text_contents()[1:]==['0.00000','-0.05500','2.25000','']
        assert abs(raw(p)['local']['quaternion'][2]-z)<1e-9

def test_view_options(widget_pages):
    v,_,(p,q)=widget_pages
    L=p.get_by_test_id
    v.add_widget('checkbox','Power',False)
    h=v.add_box(name='Test')
    c=v.get_view_config()
    for k,x in [('scene_tree','collapsed'),('ui_theme','light'),('show_orientation_axis',True),('show_widgets',True)]:assert c[k]==x
    expect(L('inspect-tree')).to_be_hidden()
    expect(L('orientation')).to_be_visible()
    L('inspect-entry').click()
    assert not p.locator('.fv-tools button').filter(has_text='Axes').count()
    row(p,h).click(button='right')
    L('inspect-pick').click()
    expect(L('inspect-details')).to_be_visible()
    v.set_view_config(scene_tree='hidden')
    for n in ['entry','details','finish','tree','outline']:expect(L('inspect-'+n)).to_be_hidden()
    expect(L('orientation')).to_be_visible()
    v.set_view_config(scene_tree='collapsed')
    expect(L('inspect-entry')).to_be_visible()
    expect(L('inspect-tree')).to_be_hidden()
    v.set_view_config(scene_tree='expanded',show_orientation_axis=False)
    expect(L('inspect-tree')).to_be_visible()
    expect(L('orientation')).to_be_hidden()
    L('inspect-entry').click()
    v.set_view_config(show_axes=False,show_orientation_axis=True)
    expect(L('orientation')).to_be_visible()
    expect(L('inspect-tree')).to_be_hidden()
    expect(q.get_by_test_id('orientation')).to_be_visible()
    for opts in [dict(scene_tree='open'),dict(show_widgets='true'),dict(show_orientation_axis='false',ui_theme='dark'),dict(ui_theme='auto')]:
        before=v.get_view_config()
        with pytest.raises(Exception,match='Invalid view config'):v.set_view_config(**opts)
        assert v.get_view_config()==before
    for bg in ['#fffFFF','#233446']:
        for theme in ['light','dark']:
            v.set_environment("minimal", background=bg)
            v.set_view_config(ui_theme=theme)
            expect(p.locator('#container')).to_have_attribute('data-fv-theme',theme)
            p.wait_for_timeout(150)
            shot(p,bg[1:]+theme)
    v.set_view_config(show_axes=True,axes_length=.35,axes_size=.65)
    c=v.get_view_config()
    assert 'show_ground' not in c and 'show_grid' not in c and c['axes_length']==.35 and 'axes_size' not in c
    q.goto(v.get_viewer_url())
    expect(q.get_by_test_id('inspect-tree')).to_be_visible()
    expect(q.locator('#container')).to_have_attribute('data-fv-theme','dark')

def test_subtree(widget_pages):
    v,_,(p,q)=widget_pages
    L=p.get_by_test_id
    root=v.add_node(name='Group');a=v.add_box(parent=root,name='Frame');child=v.add_box(pos=[20,0,0],parent=a,name='Child')
    L('inspect-entry').click()
    row(p,a).click(button='right')
    assert raw(p)['world_bounds']==dict(min=[-.5]*3,max=[.5]*3)
    L('inspect-focus').click()
    p.wait_for_function('window.__FRAMEVIZ_CORE__.getCameraView().target[0]>8')
    v.set_visible(child,False)
    expect(row(p,child).get_by_role('img')).to_be_visible()
    L('inspect-focus').click()
    p.wait_for_function('Math.abs(window.__FRAMEVIZ_CORE__.getCameraView().target[0])<0.01')
    row(p,root).click()
    expect(L('group-062')).to_be_hidden()
    assert raw(p)['world_bounds'] is None
    expect(L('inspect-outline')).to_be_visible()
    shot(p,'group')
    v.set_visible(a,False)
    expect(L('inspect-outline')).to_be_hidden()
    expect(L('inspect-focus')).to_be_disabled()
    row(p,a).click()
    assert raw(p)['world_bounds']['min']==[-.5]*3
    expect(L('inspect-outline')).to_be_hidden()

def test_instance(widget_pages):
    v,_,(p,q)=widget_pages
    p.set_viewport_size(dict(width=1420,height=910))
    v.set_camera_view(eye=[0,0,4],target=[0,0,0],up=[0,1,0])
    positions=np.array([[i*.3-1,0,0] for i in range(8)],dtype=np.float32)
    h=v.add_instances('box',positions,size=[.22]*3)
    wait_drawable(p,h)
    L=p.get_by_test_id
    L('inspect-entry').click();L('inspect-pick').click()
    p.mouse.click(*screen(p,positions[-1].tolist()))
    expect(L('inspect-details')).to_be_hidden()
    expect(L('inspect-outline')).to_be_visible()
    expect(p.locator('.fv-mark')).to_be_visible()
    shot(p,'item8')
    L('inspect-quick').click()
    expect(L('instance_index')).to_have_text('7')
    v.update_instances(h,positions=positions[::-1].copy())
    expect(L('inspect-expired')).to_be_visible()
    expect(L('inspect-copy')).to_be_disabled()
    expect(L('inspect-outline')).to_be_hidden()
    expect(p.locator('.fv-mark')).to_be_hidden()
