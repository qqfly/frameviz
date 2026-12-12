"""Smoke-test an actual HTTP mount at the configured public root. Optional: python tools/browser.py --all"""
from functools import partial
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os,sys,threading,tempfile,json,time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
cfg=json.loads((root/'site.json').read_text())
routes=json.loads((root/'content/routes.json').read_text())
data=json.loads((root/'content/lessons.json').read_text())
folder=Path(os.getenv('PUBLIC_ROOT',str(root/'dist'))).resolve()
out=Path(os.getenv('CAPTURES',str(root/'screens'))).resolve()
out.mkdir(exist_ok=True)
class PreviewServer(ThreadingHTTPServer):
    # Chrome can queue more than the default five connections during initial navigation.
    request_queue_size=64
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,format,*args):pass
    def handle(self):
        try:super().handle()
        except (ConnectionResetError,BrokenPipeError):pass
errors=[]
with tempfile.TemporaryDirectory() as t, PreviewServer(('127.0.0.1',0),partial(Quiet,directory=str(folder))) as server:
    os.environ.update(HOME=t,TMPDIR=t)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin='http://127.0.0.1:'+str(server.server_port)
    base=origin+cfg['base']
    dist=folder/cfg['base'].strip('/')
    try:
      with sync_playwright() as pw:
        path=os.getenv('CHROME','/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        b=pw.chromium.launch(executable_path=path if Path(path).is_file() else None,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
        context=b.new_context(viewport={'width':1366,'height':768},reduced_motion='reduce',locale='zh-CN',color_scheme='dark' if '--dark' in sys.argv else 'light')
        p=context.new_page()
        p.set_default_timeout(10000)
        p.on('pageerror',lambda e:errors.append(str(e)[:120]))
        p.on('console',lambda m:errors.append(m.text[:110]) if 'hydration' in m.text.lower() or 'Hydration' in m.text else None)
        p.on('response',lambda r:errors.append((r.status,urlsplit(r.url).path)) if r.status>=400 else None)
        p.on('websocket',lambda s:errors.append('websocket'))
        def restrict(r):
            if r.request.url.startswith(origin+'/'):r.continue_()
            else:
                errors.append('external '+r.request.url[:60])
                r.abort()
        context.route('**/*',restrict)
        q=p.locator
        def shot(key):
            p.screenshot(path=out/(key+'.png'))
        def loaded():
            p.wait_for_function("document.getElementById('app')?.__vue_app__ && (document.querySelector('#home') || document.querySelector('.api-view') || document.querySelector('#toc a'))")
            # A locale change may replace SSR images during hydration. Check the settled DOM.
            p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))")
            bad=p.evaluate("""async () => {
              await Promise.allSettled([...document.images].map(img=>img.decode()))
              return [...document.images].filter(img=>!img.complete || !img.naturalWidth).map(img=>img.src)
            }""")
            assert not bad,(p.url,bad)
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),urlsplit(p.url).path
        def go(slug=''):
            p.goto(base+slug)
            loaded()
        def download(link):
            rel=link.evaluate("a=>a.pathname").removeprefix(cfg['base'])
            with p.expect_download() as event:link.click()
            assert event.value.path().read_bytes()==(dist/rel).read_bytes(),rel
        if '--theme' in sys.argv or ('--all' in sys.argv and '--pages' not in sys.argv):
            from theme_check import check_theme
            check_theme(p,go,shot,base)
            if '--theme' in sys.argv:
                assert not errors,errors[:8]
                b.close()
                sys.exit(0)
        if '--home' in sys.argv:
            from home_check import check_examples
            for w,h,lang in [(1366,768,'zh/'),(390,844,'')]:
                p.set_viewport_size({'width':w,'height':h})
                go(lang)
                check_examples(p,w,shot)
            assert not errors,errors[:8]
            b.close()
            sys.exit(0)
        if '--debug' in sys.argv or ('--all' in sys.argv and '--pages' not in sys.argv):
            from debug_check import check_debugging
            check_debugging(p,go,shot,download,root,base)
            if '--debug' in sys.argv:
                assert not errors,errors[:8]
                b.close()
                sys.exit(0)
        if '--live' in sys.argv or ('--all' in sys.argv and '--pages' not in sys.argv):
            from live_check import exercise
            exercise(p,go,shot,out,base)
        if '--live' in sys.argv:
            assert not errors,errors[:8]
            b.close()
            sys.exit(0)
        for w,h in [(1366,768),(390,844)]:
            p.set_viewport_size({'width':w,'height':h})
            go('zh/')
            expect(q('#debug')).to_have_attribute('data-ready','true')
            p.wait_for_timeout(440)
            shot('home'+str(w))
            assert not q('.hero a[href="#reproduce"]').count()
            go('zh/docs/connect/' if '/zh/' in p.url else 'docs/connect/')
            q('article a[href$="#reproduce"]').click()
            expect(q('#guide')).to_be_visible()
            assert q('#guide pre:visible').count()==6
            box=q('#cloud').bounding_box()
            assert box['y']+box['height']<h
            for n in range(9):
                q('#reset').click()
                q('#dots button').nth(n).click()
                q('#next').click()
                q('#dots button').nth(n).click()
                assert '索引仍是 '+str(n) in q('#hint').inner_text()
            p.keyboard.press('Escape')
            expect(q('#guide')).to_be_hidden()
            for name in ['python','cpp']*3:
                q('a[href="#'+name+'"]').first.click()
                expect(q('#guide')).to_be_visible()
                assert q('#guide pre:visible').count()==2
                p.keyboard.press('Escape')
                expect(q('#guide')).to_be_hidden()
                assert not urlsplit(p.url).fragment
            from home_check import check_examples
            check_examples(p,w,shot)
            if w==1366:
                for a in q('.share a[download]').all():download(a)
            q('#draw .objects a').last.click()
            expect(q('#s-wave')).to_be_visible()
            p.wait_for_timeout(380)
            assert 40<q('#s-wave').bounding_box()['y']<h-30,q('#s-wave').bounding_box()
            shot('wave'+str(w))
            go('zh/docs/scene_slider/')
            expect(q('#live')).to_have_attribute('data-ready','true')
            q('#slider-x').press('End')
            expect(q('#live output')).to_have_text('2.00')
            q('[data-reset]').click()
            expect(q('#live output')).to_have_text('0.00')
            shot('slider'+str(w))
            go('zh/docs/scene_tree/')
            q('[data-frame="2"]').click()
            photo=q('.lab .visual:visible img').first
            photo.click()
            expect(q('.zoom-photo')).to_be_visible()
            q('.zoom-photo button').first.click()
            expect(q('.zoom-area.enlarged img')).to_be_visible()
            p.keyboard.press('Escape')
            expect(q('.zoom-photo')).to_be_hidden()
            if w==1366:
                q('#toc a').first.click()
                p.go_back()
                expect(q('[data-frame="2"]')).to_have_attribute('aria-pressed','true')
            else:q('#menu').click()
            q('#search').fill('keep_running')
            expect(q('#groups a[href$="/runtime/"]')).to_be_visible()
            go('zh/docs/compare/picking/')
            q('[data-action="1"]').click()
            p.reload()
            loaded()
            expect(q('[data-action="1"]')).to_have_attribute('aria-pressed','true')
            q('#pair').select_option('pointcloud_mesh')
            expect(q('#duocode pre').first).to_contain_text('for i in range(point_count)')
            assert 'colors.push_back' in q('#duocode pre').last.text_content()
            shot('compare'+str(w))
            print(w,'home, dialogs, 9 picks, linked cameras, quick entry, live slider, table of contents, search, comparison and reload OK',flush=True)
            go('')
            expect(q('#debug')).to_have_attribute('data-ready','true')
            p.wait_for_timeout(440)
            shot('home-en'+str(w))
            assert not q('.hero a[href="#reproduce"]').count()
            go('zh/docs/connect/' if '/zh/' in p.url else 'docs/connect/')
            q('article a[href$="#reproduce"]').click()
            expect(q('#guide')).to_be_visible()
            q('#next').click()
            q('#dots button').nth(4).click()
            expect(q('#hint')).to_contain_text('Still point 4')
            go('docs/scene_slider/?lang=cpp#s-code')
            expect(q('#lang-cpp')).to_have_attribute('aria-pressed','true')
            q('.locale').first.click()
            loaded()
            assert p.url==base+'zh/docs/scene_slider/?lang=cpp#s-code',p.url
            expect(q('#lang-cpp')).to_have_attribute('aria-pressed','true')
            go('zh/docs/compare/picking/?step=1')
            q('.locale').first.click()
            loaded()
            assert p.url==base+'docs/compare/picking/?step=1',p.url
            expect(q('[data-action="1"]')).to_have_attribute('aria-pressed','true')
            go('docs/scene_slider/')
            expect(q('#live')).to_have_attribute('data-ready','true')
            q('#slider-x').press('End')
            expect(q('#live output')).to_have_text('2.00')
            q('[data-reset]').click()
            expect(q('#live output')).to_have_text('0.00')
            shot('slider-en'+str(w))
            go('api/')
            for keyword,method in [('keep_running','keep_running'),('point_index','picked'),('onEvent','on'),('addPoints','add_points')]:
                q('#api-find').fill(keyword)
                expect(q('article a[href$="/api/'+method+'/"]')).to_be_visible()
            q('article a[href$="/api/add_points/"]').click()
            expect(q('.declaration')).to_have_count(3)
            shot('api-en'+str(w))
            q('#parameters').scroll_into_view_if_needed()
            shot('params-en'+str(w))
            assert q('dl').text_content().find('3N packed floats')>=0
            q('article a[href*="?lang=cpp"]').click()
            expect(q('#lang-cpp')).to_have_attribute('aria-pressed','true')
            go('zh/api/add_points/')
            shot('api-zh'+str(w))
            q('#parameters').scroll_into_view_if_needed()
            shot('params-zh'+str(w))
            q('article a[href*="?lang=py"]').click()
            expect(q('#lang-py')).to_have_attribute('aria-pressed','true')
            print(w,'localized picker, callback comparison, API search, deep links and language switch OK',flush=True)
            if '--all' in sys.argv:
                for slug,meta in routes.items():
                    if not slug or slug=='zh':continue
                    go(slug+'/')
                    expect(q('.theme-trigger')).to_be_visible()
                    if '--dark' in sys.argv:expect(q('html')).to_have_attribute('data-theme','dark')
                    assert len(q('h1').all())==1,slug
                    assert p.locator('html').get_attribute('lang')==('en' if meta.get('en') else 'zh-CN'),slug
                    key=meta['topic']
                    if key in data['examples']:
                        for i,lang in enumerate(('py','cpp')):
                            q('#lang-'+lang).click()
                            assert q('#src'+str(i)).text_content()==data['examples'][key]['src'][i],slug
                        q('#lang-both').click()
                        assert q('#panel .twocol pre').count()==2
                        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),slug
                        q('#lang-py').click()
                    if meta.get('pair'):
                        for item in q('[data-action]').all():item.click()
                        compile(q('#duocode pre').first.text_content(),slug,'exec')
                    assert not q('[data-stills], [data-live], #theme-options, .theme-chevron').count(),slug
                    for btn in q('figure [data-frame]').all():
                        btn.click()
                        assert btn.locator('xpath=ancestor::figure').locator('.visual:visible').count()==1,slug
                    if w==1366:
                        for a in q('article a[download]').all():download(a)
                print(w,'all',len(routes),'routes, source parity, 22 comparisons, chapter controls OK',flush=True)
        p.set_viewport_size({'width':1366,'height':768})
        for lang,other,page in [('cpp','py','cpp'),('py','cpp','python')]:
            go('zh/docs/'+page+'/?lang='+other)
            p.get_by_role('link',name='画点云',exact=True).click()
            expect(q('#lang-'+lang)).to_have_attribute('aria-pressed','true')
            p.reload()
            loaded()
            expect(q('#lang-'+lang)).to_have_attribute('aria-pressed','true')
        for alias,expected in [('compare:picking:1','compare/picking/?step=1'),('target_trajectory/dual','target_trajectory/#s-dual'),('points','points/')]:
            p.goto(base+'zh/docs/index.html#'+alias)
            p.wait_for_url(base+'zh/docs/'+expected)
            loaded()
        go('zh/docs/target_trajectory/#s-dual')
        shot('dual')
        go('zh/docs/projection/')
        expect(q('#live')).to_have_attribute('data-ready','true')
        q('[data-projection=pinhole]').click()
        shot('projection')
        print('API language, legacy targets and deep links OK',flush=True)
        assert not errors,errors[:8]
        print('PASS browser',b.version,'no external page requests',flush=True)
        b.close()
    finally:
        if errors:print('errors',errors[:7])
        server.shutdown()
