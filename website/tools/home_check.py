"""Exercise the visible controls on all three homepage examples."""
from playwright.sync_api import expect

def check_examples(p,w,shot):
    q=p.locator
    def scroll_to(target):
        target.evaluate('el=>el.scrollIntoView({block:"center"})')
        p.wait_for_timeout(320)
    def rendered(c):
        p.wait_for_timeout(260)
        return c.screenshot()

    scroll_to(q('#home-target_trajectory'))
    expect(q('#home-target_trajectory')).to_have_attribute('data-ready','true')
    c=q('#drag canvas').first
    top=q('#drag canvas').last
    original=[rendered(v) for v in [c,top]]
    for i,axis in enumerate('xyz'):
        q('#drag [data-reset]').click()
        scroll_to(c)
        box=c.bounding_box()
        # Orthographic projection of [1,1,.5], then offsets to the three arrowheads.
        h=box['height']
        scale=min(h/2.5,box['width']/3.1)
        offx,offy,dx,dy=[(.15,.021,35,5),(.052,-.059,25,-29),(0,-.15,0,-34)][i]
        x=box['x']+.5*box['width']+.349*scale+offx*h
        y=box['y']+.5*h-.211*scale+offy*h
        p.mouse.move(x,y)
        p.mouse.down()
        p.mouse.move(x+dx,y+dy,steps=7)
        p.mouse.up()
        p.wait_for_timeout(310)
        vals=[float(q('#move-'+a).input_value()) for a in 'xyz']
        print(w,axis,'drag',vals,flush=True)
        for j,v in enumerate([1,1,.5]):
            if i==j:assert vals[j]>v+.06,(w,axis,vals)
            else:assert abs(vals[j]-v)<.01,(w,axis,vals)
        assert rendered(c)!=original[0]
        if i!=2:assert rendered(top)!=original[1]
        q('#move-'+axis).press('Home')
        assert float(q('#move-'+axis).input_value())==[.2,0,0][i]
    q('#drag [data-reset]').click()
    expect(q('#drag output')).to_contain_text('[1, 1, 0.5]')
    scroll_to(q('#home-target_trajectory'))
    shot('trajectory-'+str(w))
    assert q('#load').count()==0
    scroll_to(q('#playerBox'))
    frame=p.frame_locator('#playerBox iframe')
    play=frame.locator('#play')
    expect(play).to_be_visible()
    if p.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"):
        expect(play).to_have_text('Play')
        play.click()
    expect(play).to_have_text('Pause')
    p.wait_for_timeout(500)
    assert float(frame.locator('#seek').input_value())>0
    shot('export-'+str(w))
    scroll_to(q('#vue .fv-live'))
    expect(q('#home-app_box')).to_have_attribute('data-ready','true')
    expect(play).to_have_text('Play')
    scene=q('#vue canvas')
    previous=rendered(scene)
    for control in ['#box-x','#box-y','#box-z','#box-yaw','#box-color']:
        if control=='#box-color':
            q(control).evaluate("el=>{el.value='#135bf1';el.dispatchEvent(new Event('input',{bubbles:true}))}")
        else:
            q(control).press('PageUp')
        changed=rendered(scene)
        assert changed!=previous,(w,control)
        previous=changed
    shot('vue-'+str(w))
    q('#vue [data-reset]').click()
    expect(q('#box-x')).to_have_value('0')
    expect(q('#box-z')).to_have_value('0.5')
    expect(q('#box-yaw')).to_have_value('0')
    expect(q('#box-color')).to_have_value('#ff6b6b')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    print(w,'PASS XYZ handles, sliders, export, Vue pose and color',flush=True)
