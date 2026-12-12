"""Run the synthetic teaching cases through the same UI that readers use."""
import json
from playwright.sync_api import expect

def check_debugging(p,go,shot,download,root,base):
    code=json.loads((root/'content/debug-code.json').read_text())
    topics=['coordinate_mismatch','collision_geometry','trajectory_error']
    q=p.locator
    def ready(key):
        # The router updates location before it replaces the home demo with the lesson.
        panel=q('#live.lab-debug' if '/docs/' in p.url else '#debug.lab-debug')
        expect(panel).to_have_attribute('data-case',key)
        panel.scroll_into_view_if_needed()
        expect(panel).to_have_attribute('data-ready','true',timeout=15000)
        canvas=q('.db-mount canvas')
        expect(canvas).to_have_count(1)
        assert canvas.evaluate('c=>c.width>200 && c.height>100')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.wait_for_timeout(280)
        return canvas

    def check_values(k):
        if k==0:
            for n in (0,1):
                expect(q(f'[data-arm="{n}"]')).to_contain_text('0.00 mm')
                expect(q(f'[data-arm="{n}"] .db-good')).to_be_visible()
        elif k==1:
            expect(q('[data-candidate="72"]')).to_have_attribute('aria-pressed','true')
            expect(q('[data-candidate="18"] .db-good')).to_be_visible()
            expect(q('[data-candidate="72"] .db-bad')).to_be_visible()
            expect(q('[data-geometry=open]')).to_have_attribute('aria-pressed','true')
            expect(q('[data-model]')).to_be_checked()
        else:
            expect(q('[data-error]')).to_contain_text('160.0 mm')
            expect(q('#debug-sample')).to_have_value('40')

    for w,h,locale in [(1366,768,'zh/'),(390,844,'')]:
        p.set_viewport_size({'width':w,'height':h})
        for k,topic in enumerate(topics):
            go(locale)
            if k:q('[data-case-tab="'+topic+'"]').click()
            canvas=ready(topic)
            start=canvas.screenshot()
            if k==0:
                q('[data-measure]').click()
                expect(q('[data-arm="1"]')).to_contain_text('1035.89 mm')
                q('[data-convert="0"]').click()
                expect(q('[data-arm="0"]')).to_contain_text('1001.05 mm')
                expect(q('.db-values .db-bad')).to_have_count(2)
                q('[data-convert="1"]').click()
            elif k==1:
                q('[data-camera]').click()
                expect(q('[data-candidate="18"] .db-bad')).to_be_visible()
                p.wait_for_timeout(290)
                initial=canvas.screenshot()
                q('[data-model]').check()
                p.wait_for_timeout(300)
                assert initial!=canvas.screenshot()
                expect(q('[data-candidate="18"] .db-bad')).to_be_visible()
                q('[data-geometry=open]').click()
                expect(q('[data-candidate="18"] .db-good')).to_be_visible()
                q('[data-model]').uncheck()
                expect(q('[data-candidate="18"] .db-good')).to_be_visible()
                q('[data-model]').check()
                for x,label in ((-.43,103),(0,18),(.78,72)):
                    q('[data-isolate]').click()
                    p.wait_for_timeout(250)
                    box=canvas.bounding_box()
                    scale=min(box['width']/2.45,box['height']/1.3)
                    canvas.click(position={'x':box['width']/2+x*scale,'y':box['height']/2+.19*scale})
                    expect(q('[data-isolate]')).to_have_attribute('aria-pressed','false')
                    expect(q(f'[data-candidate="{label}"]')).to_have_attribute('aria-pressed','true')
            else:
                slider=q('#debug-sample')
                expect(q('[data-error]')).to_contain_text('50.6 mm')
                for key in ['End','Home']:
                    slider.press(key)
                    expect(q('[data-error]')).to_contain_text('+0.0 mm')
                slider.scroll_into_view_if_needed()
                box=slider.bounding_box()
                x,y=box['x'],box['y']+box['height']/2
                p.mouse.move(x+7,y)
                p.mouse.down()
                p.mouse.move(x+box['width']*.7,y,steps=8)
                p.mouse.up()
                assert 44<int(slider.input_value())<65
                q('[data-peak]').click()
            check_values(k)
            p.wait_for_timeout(250)
            assert canvas.screenshot()!=start
            shot(f'debug-{w}-{k}')
            q('[data-detail]').click()
            p.wait_for_url(base+locale+'docs/'+topic+'/**')
            canvas=ready(topic)
            check_values(k)
            if k==0:
                expect(q('.db-pose')).to_have_count(2)
                for n in [0,1]:
                    expect(q('.db-pose').nth(n).locator('code').last).to_have_text('[0, 0.2, 0.46] / 10°')
                compile(q('#inspect ~ .codebox pre').last.text_content(),'inspection','exec')
            if k==1:expect(q('.db-index')).to_contain_text('point_index = 2')
            before=canvas.screenshot()
            q('[data-camera]').click()
            p.wait_for_timeout(300)
            assert canvas.screenshot()!=before
            q('[data-case-reset]').click()
            if k==0:expect(q('[data-arm="1"] .db-bad')).to_be_visible()
            if k==1:
                expect(q('[data-model]')).not_to_be_checked()
                expect(q('[data-geometry=closed]')).to_have_attribute('aria-pressed','true')
            if k==2:expect(q('#debug-sample')).to_have_value('20')
            q('.db-article details summary').first.click()
            if w==1366:download(q('a.db-kit'))
            for n,lang in enumerate(['py','cpp','both']):
                q('#lang-'+lang).click()
                expect(q('#lang-'+lang)).to_have_attribute('aria-pressed','true')
                full=q('#panel .whole pre')
                assert [el.text_content() for el in full.all()]==(code[topic] if n==2 else [code[topic][n]])
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if w==1366:
                boxes=q('.db-excerpts .part').all()
                assert len(boxes)==2 and abs(boxes[0].bounding_box()['y']-boxes[1].bounding_box()['y'])<1
            p.reload()
            expect(q('#lang-both')).to_have_attribute('aria-pressed','true')
            if k==2:
                q('[data-peak]').click()
                q('.locale').first.click()
                ready(topic)
                check_values(k)
                expect(q('#lang-both')).to_have_attribute('aria-pressed','true')
            print(w,topic,'input, result, camera, reset, carry, sources, reload OK',flush=True)

    for w in [320,768]:
        p.set_viewport_size({'width':w,'height':790})
        for locale in ('zh/',''):
            go(locale)
            for k in topics:
                q('[data-case-tab="'+k+'"]').click()
                ready(k)
                assert q('.lab-debug').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    offline=p.context.new_page()
    try:
        offline.add_init_script("""const get=HTMLCanvasElement.prototype.getContext
        HTMLCanvasElement.prototype.getContext=function(id,...args){
            return id.includes('webgl') ? null : get.call(this,id,...args)
        }""")
        offline.goto(base)
        for k in topics:
            offline.locator('[data-case-tab="'+k+'"]').click()
            expect(offline.locator('.db-fallback')).to_be_visible()
            assert offline.locator('.db-cover img').evaluate('i=>i.src')==base+f'results/debug-{k}.png'
            assert offline.locator('.db-cover img').evaluate('async i=>{await i.decode();return i.naturalWidth>300}')
        offline.locator('[data-peak]').click()
        expect(offline.locator('[data-error]')).to_contain_text('160.0 mm')
    finally:offline.close()
    print('PASS all three debugging cases, narrow widths, static fallback',flush=True)
