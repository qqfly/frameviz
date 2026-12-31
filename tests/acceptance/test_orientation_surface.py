"""Photometric check. Compare the same pixels with just the overlay suppressed."""
import base64
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_python_scene_tree import tree_viz, standalone
from test_widget_browser import widget_pages


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("background", ["#fcfcfc", "#142030"])
def test_passive_surface(tree_viz, widget_pages, theme, background):
    v, _ = tree_viz
    p = widget_pages[2][0]
    p.set_viewport_size(dict(width=720, height=540))
    old = os.getenv("FV_AXIS_BASELINE") == "1"
    v.set_environment("minimal", background=background)
    v.set_view_config(show_axes=False,
                      **({} if old else dict(scene_tree="hidden", ui_theme=theme)))
    axis = p.locator(".fv-axis")
    expect(axis).to_be_visible()
    if not old:
        expect(p.locator("#container")).to_have_attribute("data-fv-theme", theme)
    p.wait_for_function("""() => document.querySelector('.fv-axis').getContext('2d')
        .getImageData(0,0,180,180).data.some(x=>x)""")
    p.wait_for_function("""() => {
        const r=document.querySelector('.fv-axis').getBoundingClientRect();
        return r.x>=0&&r.y>=0&&r.right<=innerWidth&&r.bottom<=innerHeight
    }""")
    rc = axis.bounding_box()
    css = axis.evaluate("""a=>{
        const s=getComputedStyle(a), r=a.getBoundingClientRect();
        return [s.backgroundColor,s.backgroundImage,s.boxShadow,s.filter,s.backdropFilter,
          s.pointerEvents,document.elementFromPoint(r.x+45,r.y+45).tagName]}""")
    effects = axis.evaluate("""a=>[a,a.parentElement].flatMap(el=>
        [null,':before',':after'].map(pseudo=>{
            const s=getComputedStyle(el,pseudo);
            return [s.backgroundImage,s.filter,s.backdropFilter,s.boxShadow,s.content];
        }))""")
    print('layers', effects)
    summary = []
    for pattern in (False, True):
        if pattern:
            axis.evaluate("""a=>{
                const bg=document.createElement('div'); bg.id='test-pattern';
                bg.style.cssText='position:absolute;pointer-events:none;background:repeating-conic-gradient(#adf 0 25%,#523 0 50%) 0/12px 12px';
                Object.assign(bg.style,{top:a.offsetTop+'px',left:a.offsetLeft+'px',
                    width:a.offsetWidth+'px',height:a.offsetHeight+'px'});
                a.before(bg)}""")
        images = []
        for visible in (True, False):
            axis.evaluate("(a,x)=>a.style.visibility=x?'':'hidden'", visible)
            png = p.screenshot(clip=rc, scale='css')
            if os.getenv('OUT'):
                (Path(os.environ['OUT']) / f'axis-{theme}-{background[1:]}-{pattern}-{visible}.png').write_bytes(png)
            images.append(base64.b64encode(png).decode())
        axis.evaluate("a=>a.style.visibility=''")
        # Expand the raw alpha mask by one CSS pixel to exclude resampling.
        result = axis.evaluate("""async(a,images)=>{
          const data=await Promise.all(images.map(async src=>{
            const i=new Image();i.src='data:image/png;base64,'+src;await i.decode();
            const c=document.createElement('canvas');c.width=c.height=90;
            const ctx=c.getContext('2d');ctx.drawImage(i,0,0,90,90);
            return ctx.getImageData(0,0,90,90).data}));
          const mask=a.getContext('2d').getImageData(0,0,180,180).data;
          const colors=new Set();let clear=0,changed=0,ink=0,max=0;
          for(let y=1;y<89;y++)for(let x=1;x<89;x++){
            let alpha=0;for(let j=-2;j<4;j++)for(let k=-2;k<4;k++)
              alpha+=mask[4*((2*y+j)*180+2*x+k)+3];
            let n=(y*90+x)*4;
            colors.add(data[1][n]);
            let diff=Math.max(...[0,1,2].map(k=>Math.abs(data[0][n+k]-data[1][n+k])));
            if(!alpha){clear++;max=Math.max(max,diff);if(diff>1)changed++}
            else if(diff>20)ink++;
          }
          return {clear,changed,ink,max,colors:colors.size}}""", images)
        print(theme, background, pattern, css, result)
        summary.append(result)
    assert all(x['clear'] > 4000 and x['ink'] > 80 and x['changed'] == 0 for x in summary)
    assert summary[1]['colors'] >= 2
    assert all(x[:4] == ['none']*4 for x in effects)
    assert css[1:6] == ["none"]*5 and css[6] == 'CANVAS'
    axis.evaluate("a=>a.parentNode.querySelector('#test-pattern').remove()")
    before = axis.evaluate('a=>a.toDataURL()')
    p.mouse.move(rc['x']+45,rc['y']+45)
    p.mouse.down()
    p.mouse.move(rc['x']-40,rc['y']+75, steps=10)
    p.mouse.up()
    p.wait_for_function("x=>document.querySelector('.fv-axis').toDataURL()!==x", arg=before)
    v.set_view_config(show_axes=True)
    expect(axis).to_be_visible()
    v.set_view_config(show_orientation_axis=False)
    expect(axis).to_be_hidden()
