"""User-level tests for the live renderers. No private hooks into the scene."""
from playwright.sync_api import expect

def exercise(page,go,shot,folder,base_url):
    q=page.locator
    def open_panel(prefix,kind,n=1):
        go(prefix+'docs/'+kind+'/#live')
        expect(q('#live')).to_have_attribute('data-ready','true',timeout=15000)
        canvas=q('#live canvas')
        expect(canvas).to_have_count(n)
        page.wait_for_timeout(350)
        assert canvas.evaluate_all('cs=>cs.every(c=>c.width>100 && c.height>100)')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        return canvas.first

    def surface(canvas):
        page.wait_for_timeout(210)
        return canvas.screenshot()
    def drag(canvas,x,y,dx,dy):
        box=canvas.bounding_box()
        x+=box['x'];y+=box['y']
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+dx,y+dy,steps=6)
        page.mouse.up()
        page.wait_for_timeout(350)
    def save(k):
        q('#live').screenshot(path=folder/(k+str(w)+'-demo.png'))
    for w,h,prefix in [(1366,768,'zh/'),(390,844,'')]:
        page.set_viewport_size({'width':w,'height':h})
        go(prefix)
        assert q('#interactive a').count()==4
        assert not page.evaluate("performance.getEntriesByType('resource').some(r=>r.name.includes('/chunks/live.'))")
        c=open_panel(prefix,'picking')
        box=c.bounding_box()
        # Orthographic projection of (0, 0, .25) and (1, 0, .25) at the initial angle.
        scale=min(box['height']/2.35,box['width']/3.95)
        for sign,hit in [(-1,'[0, 0, 0.25]'),(1,'[1, 0, 0.25]')]:
            if sign>0:q('[data-shift]').click()
            page.wait_for_timeout(160)
            c.click(position={'x':box['width']/2+sign*.485*scale,'y':box['height']/2+(sign*.082-.036)*scale})
            expect(q('#live output')).to_contain_text('#4')
            expect(q('#live output')).to_contain_text(('世界坐标 ' if prefix else 'World ')+hit)
            save('picked' if sign<0 else 'shifted')
        q('[data-reset]').click()
        expect(q('#live output')).to_contain_text('X = 0')
        print(w,'picked index 4 with world X=0 and 1',flush=True)
        c=open_panel(prefix,'instancing')
        wave=surface(c)
        q('#phase').press('End')
        q('#phase').press('Home')
        q('#phase').focus()
        for _ in range(5):q('#phase').press('PageUp')
        expect(q('#live output')).to_contain_text('1.00π')
        assert surface(c)!=wave
        save('wave')
        q('[data-animate]').click()
        page.wait_for_timeout(400)
        q('[data-animate]').click()
        assert float(q('#phase').input_value())!=1
        print(w,'phase slider and animated update',flush=True)
        c=open_panel(prefix,'target_trajectory',2)
        top=q('#live canvas').last
        initial=[surface(el) for el in (c,top)]
        q('#move-x').press('End')
        expect(q('#live output')).to_contain_text('[1.8, 1, 0.5]')
        assert all(surface(el)!=initial[i] for i,el in enumerate((c,top)))
        q('[data-reset]').click()
        page.wait_for_timeout(320)
        box=c.bounding_box()
        # Start at the positive X arrow, in CSS pixels, and drag along its projected axis.
        drag(c,box['width']/2+.31*box['height'],.45*box['height'],36,5)
        x=float(q('#move-x').input_value())
        assert x>1.07,(w,x)
        assert surface(top)!=initial[1]
        save('dragged')
        side_before=surface(c);top_before=surface(top)
        drag(c,54,65,62,38)
        assert surface(c)!=side_before and surface(top)==top_before
        print(w,'gizmo drag',x,'two views updated, independent orbit OK',flush=True)
        c=open_panel(prefix,'projection')
        perspective=surface(c)
        q('[data-projection=orthographic]').click()
        ortho=surface(c)
        q('[data-projection=pinhole]').click()
        calibrated=surface(c)
        assert len({ortho,perspective,calibrated})==3
        q('#principal').press('Home')
        expect(q('#live output')).to_contain_text('375 px')
        assert surface(c)!=calibrated
        save('pinhole')
        expect(q('#live .live-stills')).to_have_count(0)
        expect(c).to_be_visible()
        q('.locale').first.click()
        page.wait_for_url(base_url+('' if prefix else 'zh/')+'docs/projection/#live')
        expect(q('#live')).to_have_attribute('data-ready','true')
        print(w,'three projections, principal point and language switch OK',flush=True)
        c=open_panel(prefix,'gizmo')
        box=c.bounding_box()
        scale=min(box['height']/2.3,box['width']/3.6)
        cx=box['width']*.5
        cy=box['height']*.5
        for name,sign in [('sphere',1),('box',-1)]:
            c.click(position={'x':cx+sign*.537*scale,'y':cy+sign*.118*scale})
            expect(q('[data-object='+name+']')).to_have_attribute('aria-pressed','true',timeout=2500)
        before=q('#live output').inner_text()
        drag(c,cx-.04*scale,cy,34,8)
        after=q('#live output').inner_text()
        print(w,'arrow',before,after,flush=True)
        assert before!=after
        save('move')
        q('[data-reset]').click()
        q('[data-rotate]').click()
        start=surface(c)
        before=q('#live output').inner_text()
        drag(c,cx-.54*scale,cy+.068*scale,29,-4)
        after=q('#live output').inner_text()
        print(w,'ring',before,after,flush=True)
        assert before!=after and surface(c)!=start
        save('rotation')
        q('[data-reset]').click()
        expect(q('#live output')).to_contain_text('[-0.6, 0, 0.3]')

        c=open_panel(prefix,'pcd_pointcloud')
        a=surface(c)
        q('#stride').select_option('10')
        expect(q('#live output').first).to_contain_text('100 ')
        b=surface(c)
        q('#dot-size').press('End')
        expect(q('#live output').last).to_have_text('10 px')
        assert len({a,b,surface(c)})==3
        save('sampled')
        q('[data-reset]').click()
        expect(q('#live output').first).to_contain_text('1000')
        print(w,'PCD stride 1 → 10 and point size OK',flush=True)

        c=open_panel(prefix,'pointcloud_mesh')
        shots=set()
        for key in ('sparse','dense','mesh','all'):
            q('[data-layer='+key+']').click()
            shots.add(surface(c))
        assert len(shots)==4
        c=open_panel(prefix,'lines_indices')
        expect(q('#live .label')).to_have_count(8)
        assert sorted(q('#live .label').all_text_contents())==list('00112233')
        a=surface(c)
        expect(q('#live output')).to_contain_text('[[0, 1], [2, 3]]')
        save('segments')
        q('[data-join]').click()
        expect(q('#live .live-note')).to_contain_text('0 → 1 → 2 → 3')
        expect(q('#live output')).to_contain_text('省略' if prefix else 'omitted')
        assert surface(c)!=a
        save('joined')
        q('[data-join]').click()
        assert surface(c)==a
        expect(q('#live .live-note')).not_to_contain_text('0 → 1 → 2 → 3')
        q('[data-join]').click()
        q('[data-reset]').click()
        expect(q('#live output')).to_contain_text('[[0, 1], [2, 3]]')
        print(w,'point and mesh layers, indexed lines OK',flush=True)

        c=open_panel(prefix,'scene_slider',2)
        second=q('#live canvas').last
        begin=[surface(el) for el in (c,second)]
        bar=q('#slider-x').bounding_box()
        x=bar['x']+bar['width']/2
        y=bar['y']+bar['height']/2
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+.3*bar['width'],y,steps=6)
        page.wait_for_timeout(180)
        assert float(q('#slider-x').input_value())>.7
        assert surface(c)!=begin[0] and surface(second)==begin[1]
        save('hold')
        page.mouse.up()
        assert surface(second)!=begin[1]
        print(w,'only continuous updates during drag, commit on release OK',flush=True)

        go(prefix+'docs/export_html/#live')
        expect(q('#live')).to_have_attribute('data-ready','true',timeout=9000)
        offline_frame=page.frame_locator('iframe.fv-offline')
        play=offline_frame.locator('#play')
        seek=offline_frame.locator('#seek')
        play.click()
        page.wait_for_timeout(550)
        play.click()
        assert float(seek.input_value())>0
        seek.press('End')
        assert float(seek.input_value())==4
        save('file')
        expect(q('article a[href$="/lesson.html"][download]')).to_have_count(1)
        expect(q('article a[href$="/lesson.html"][target="_blank"]')).to_have_count(1)
        assert not q('#live .live-stills').count()
        expect(play).to_be_visible()
        print(w,'inline offline export, play and seek OK',flush=True)
        c=open_panel(prefix,'connect')
        q('[data-shift]').click()
        expect(q('#live output')).to_contain_text('X = 1')

    # Verify fallback when WebGL cannot be created.
    offline=page.context.new_page()
    try:
        offline.add_init_script("""const get=HTMLCanvasElement.prototype.getContext;
           HTMLCanvasElement.prototype.getContext=function(id,...args){
             return id.includes('webgl')?null:get.call(this,id,...args)
           }""")
        # Exercise the original images and frame controls only on the failure path.
        topics=['projection','lines_indices','pcd_pointcloud','gizmo','picking','connect',
                'scene_slider','pointcloud_mesh','target_trajectory','instancing','export_html']
        for locale in ['zh/','']:
            for k in topics:
                offline.goto(base_url+locale+'docs/'+k+'/#live')
                live=offline.locator('#live')
                live.scroll_into_view_if_needed()
                expect(live.locator('.live-stills')).to_be_visible(timeout=12000)
                expect(live.locator('[role=status]')).to_be_visible()
                expect(live.locator('[data-stills], [data-live], [data-reset], iframe, canvas')).to_have_count(0)
                picture=live.locator('img:visible').first
                expect(picture).to_be_visible()
                picture.evaluate("el=>el.decode()")
                if k=='scene_slider':
                    label='方块 X = ' if locale else 'Box X = '
                    def xvals():return live.locator('.values:visible b').all_text_contents()
                    assert xvals()==[label+'0.90',label+'0.00'],xvals()
                    play=live.locator('[data-play]')
                    play.click()
                    play.click()
                    expect(play).to_contain_text('回放一次' if locale else 'Replay')
                    play.click()
                    expect(live.locator('[data-frame="2"]')).to_have_attribute('aria-pressed','true')
                    assert xvals()==[label+'0.90']*2
                for button in live.locator('[data-frame]').all():
                    button.click()
                    expect(button).to_have_attribute('aria-pressed','true')
                    expect(live.locator('.visual:visible')).to_have_count(1)
                    live.locator('.visual:visible img').first.evaluate('im=>im.decode()')
                if k in ('lines_indices','scene_slider') and locale:
                    live.screenshot(path=folder/('fallback-'+k+'.png'))
            print(locale or 'en',len(topics),'No WebGL: original stills, steps and replay OK',flush=True)
    finally:offline.close()
