"""Check the website's reader preference and existing live canvases in a browser."""
from playwright.sync_api import expect


def check_theme(p, go, shot, base):
    q = p.locator
    system = p.evaluate("matchMedia('(prefers-color-scheme:dark)').matches")
    initial_viewport = p.viewport_size

    def theme(mode, effective=None):
        expect(q('html')).to_have_attribute('data-appearance', mode)
        expect(q('html')).to_have_attribute('data-theme', effective or mode)
        assert p.evaluate("getComputedStyle(document.documentElement).colorScheme") == (effective or mode)

    def choose(mode, key=None):
        btn = q('.theme-trigger')
        expect(btn).to_have_count(1)
        expect(btn.locator('svg')).to_have_count(1)
        expect(q('#theme-options, .theme-chevron')).to_have_count(0)
        assert btn.get_attribute('aria-haspopup') is None
        expect(btn.locator('.theme-day' if mode == 'light' else '.theme-night')).to_be_visible()
        zh = q('html').get_attribute('lang') == 'zh-CN'
        label = ('切换到浅色模式' if mode == 'light' else '切换到深色模式') if zh else f'Switch to {mode} mode'
        expect(btn).to_have_accessible_name(label)
        if key:btn.press(key)
        else:btn.click()
        theme(mode)
        expect(btn).to_be_focused()

    p.emulate_media(color_scheme='dark')
    go('zh/')
    theme('auto', 'dark')
    expect(q('#debug')).to_have_attribute('data-ready', 'true')
    q('[data-measure]').click()
    q('[data-convert="1"]').click()
    q('[data-camera]').click()
    canvas = q('.db-mount canvas')
    original = canvas.element_handle()
    p.wait_for_timeout(400)
    before = canvas.screenshot()
    shot('appearance-cn')
    p.emulate_media(color_scheme='light')
    theme('auto', 'light')
    p.wait_for_timeout(400)
    assert canvas.screenshot() != before
    choose('dark','Enter')
    p.wait_for_timeout(400)
    assert original.evaluate("el => el === document.querySelector('.db-mount canvas')")
    assert canvas.screenshot() == before, 'The camera or rendered scene changed after a round trip'
    expect(q('[data-convert="1"]')).to_have_attribute('aria-pressed', 'true')
    expect(q('[data-arm="1"]')).to_contain_text('0.00 mm')
    p.reload()
    expect(q('#debug')).to_have_attribute('data-ready', 'true')
    theme('dark')
    q('#draw').scroll_into_view_if_needed()
    shot('appearance-gallery')

    # The preference must work even before the Vue bundle loads.
    early = p.context.new_page()
    early.emulate_media(color_scheme='light')
    early.route('**/*.js', lambda route: route.abort())
    early.goto(base+'api/add_points/')
    assert early.evaluate("!document.getElementById('app').__vue_app__")
    expect(early.locator('html')).to_have_attribute('data-theme','dark')
    early.close()

    go('docs/picking/#live')
    theme('dark')
    expect(q('#live')).to_have_attribute('data-ready','true')
    q('[data-shift]').click()
    expect(q('#live output')).to_contain_text('X = 1')
    view = q('#live canvas').element_handle()
    choose('light','Space')
    p.emulate_media(color_scheme='dark')
    theme('light')
    expect(q('#live output')).to_contain_text('X = 1')
    assert view.evaluate("el => el === document.querySelector('#live canvas')")
    other = p.context.new_page()
    other.goto(base+'zh/api/add_points/')
    expect(other.locator('html')).to_have_attribute('data-theme','light')
    choose('dark')
    expect(other.locator('html')).to_have_attribute('data-theme','dark')
    other.close()
    print('PASS initial paint, keyboard, OS changes, manual preference, reload, tabs and 3D state', flush=True)

    for path in ('zh/docs/pcd_pointcloud/','docs/pointcloud_mesh/','zh/docs/target_trajectory/'):
        go(path+'#live')
        expect(q('#live')).to_have_attribute('data-ready','true')
        canvas = q('#live canvas').first
        p.wait_for_timeout(350)
        before = canvas.screenshot()
        choose('light')
        p.wait_for_timeout(350)
        assert canvas.screenshot() != before, path
        choose('dark')
        p.wait_for_timeout(350)
        assert canvas.screenshot() == before, path

    for w, path in [(390,'zh/docs/compare/picking/'), (320,'api/'), (320,'zh/'), (390,'')]:
        p.set_viewport_size({'width':w,'height':844})
        go(path)
        theme('dark')
        box = q('.theme-trigger').bounding_box()
        assert 0 <= box['x'] and box['x']+box['width'] <= w and box['height']>=32
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not path:shot('appearance-mobile')
        choose('light')
        choose('dark')
    p.set_viewport_size(initial_viewport)
    p.emulate_media(color_scheme='dark' if system else 'light')
    # Simulate the previous version's stored preference and return to a fresh test context.
    p.evaluate("localStorage.setItem('frameviz-appearance','auto')")
    go('zh/docs/')
    theme('auto','dark' if system else 'light')
    p.evaluate("localStorage.removeItem('frameviz-appearance')")
    print('PASS point clouds, two views, mobile icon in both languages, existing auto preference', flush=True)
