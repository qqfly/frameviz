"""Validate the complete static site before handing off the domain root."""
import ast, json, zipfile
from pathlib import Path
from urllib.parse import urljoin,urlsplit,unquote
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1]
cfg=json.loads((root/'site.json').read_text())
base=cfg['base']
dist=root/'dist'/base.strip('/')
routes=json.loads((root/'content/routes.json').read_text())
data=json.loads((root/'content/lessons.json').read_text())
assert {p.parent.relative_to(dist).as_posix().replace('.','') for p in dist.rglob('index.html')}==set(routes)
locs={el.text for el in ET.parse(dist/'sitemap.xml').iterfind('.//{*}loc')}
assert len(locs)==len(routes)
links=[]; ids={}
class Document(HTMLParser):
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if 'id' in a:ids[self.path].add(a['id'])
        if a.get('rel')=='alternate' and a.get('hreflang')!='x-default':self.alt[a['hreflang']]=a['href']
        if a.get('rel')=='canonical':self.canonical=a['href']
        for attr in ['href','src']:
            if a.get(attr):links.append((self.path,a[attr],t))
for slug,meta in routes.items():
    p=dist/slug/'index.html'
    url=base+(slug+'/' if slug else '')
    text=p.read_text()
    assert '<h1' in text and '首页样稿' not in text and 'FrameViz · FrameViz' not in text,p
    page=Document()
    page.alt={}
    assert ('<html lang="en"' if meta.get('en') else '<html lang="zh-CN"') in text,slug
    assert ('name="robots" content="noindex"' in text)==cfg['preview'],slug
    ids[url]=set()
    page.path=url
    page.feed(text)
    assert page.canonical==cfg['origin']+url and page.canonical in locs,slug
    key=url[len(base):].removeprefix('zh/')
    assert page.alt=={k:cfg['origin']+base+prefix+key for k,prefix in [('zh-CN','zh/'),('en','')]},slug
    assert set(page.alt.values())<=locs
    if meta.get('method'):
        assert 'api-view' in text
    assert cfg['icp']['text'] in text and cfg['police']['text'] in text
for page,href,t in links:
    target=urlsplit(urljoin(page,href))
    if target.scheme:
        assert t in ('a','link') and (target.scheme=='https' or (cfg['preview'] and href.startswith(cfg['origin']+base))),(t,href)
        continue
    assert target.path.startswith(base),(page,href)
    f=dist/unquote(target.path[len(base):])
    assert (f/'index.html' if f.is_dir() else f).is_file(),(page,href)
    if target.fragment and not (target.path in (base,base+'zh/') and target.fragment in ['python','cpp','reproduce']):
        assert target.fragment in ids.get(target.path,set()),(page,href)
for f in dist.rglob('*'):
    if not f.is_file():continue
    assert (f.stat().st_size>0 or f==dist/'vp-icons.css') and f.suffix.lower() in {'.js','.json','.css','.html','.webp','.png','.xml','.txt','.py','.zip'},f
    if f.suffix in ('.html','.js','.txt','.py','.json','.xml','.css'):
        text=f.read_text()
        for forbidden in ('/Users/','/private/tmp/','#token=','/var/folders/','file:///Users/','BEGIN PRIVATE KEY'):
            assert forbidden not in text,(f,forbidden)
for key,paths in data['pairs'].items():
    for i,path in enumerate(paths):
        assert data['examples'][key]['src'][i]==(root.parent/path).read_text()
    compile(data['examples'][key]['src'][0],key,'exec')
for key,source in data['demos'].items():
    assert source==(dist/f'demos/{key}.py').read_text()
    tree=ast.parse(source)
    if key in ['two_views','dual_trajectory']:
        calls=[{arg.arg:arg.value for arg in c.keywords} for c in ast.walk(tree) if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and c.func.attr=='open']
        assert len(calls)==2 and all('window_mode' not in k and ast.literal_eval(k['reuse_browser']) is False for k in calls) and 'share_scene' in calls[1]
cases=json.loads((root/'content/debug-code.json').read_text())
case_ids=[row[0] for group,_,rows in data['groups'] if group=='debug' for row in rows]
assert len(case_ids)==3 and set(case_ids).isdisjoint(data['pairs'])
with zipfile.ZipFile(dist/'downloads/frameviz-debugging-0.5.2.zip') as z:
    assert z.testzip() is None and len(z.namelist())==18
    assert z.read('examples/python/07_debugging/inspect_coordinates.py').decode()==cases['inspector']
    for key in case_ids:
        for prefix in ('','zh/'):
            assert 'data-case="'+key+'"' in (dist/prefix/'docs'/key/'index.html').read_text()
        for n,path in enumerate((f'examples/python/07_debugging/use_{key}.py',f'examples/cpp/07_debugging/{key}/main.cpp')):
            assert z.read(path).decode()==cases[key][n]
        assert key in z.read('examples/cpp/CMakeLists.txt').decode()
        compile(cases[key][0],key,'exec')
with zipfile.ZipFile(dist/'downloads/handoff.zip') as z:
    assert z.testzip() is None
    for f,s in data['reverse'].items():assert z.read('handoff/'+f).decode()==s
eng=json.loads((root/'content/english.json').read_text())
for key,s in eng['demos'].items():
    assert s==(dist/f'demos/en/{key}.py').read_text()
    compile(s,key,'exec')
with zipfile.ZipFile(dist/'downloads/handoff-en.zip') as z:
    for f,s in eng['reverse'].items():assert z.read('handoff/'+f).decode()==s
ref=json.loads((root/'content/reference.json').read_text())
with zipfile.ZipFile(dist/'downloads/api-examples.zip') as z:
    assert len(z.namelist())==9 and z.testzip() is None
    for name,pair in ref['snippets'].items():
        compile(pair[0],name,'exec')
        for ext,src in zip(('py','cpp'),pair):
            assert z.read('api-examples/'+name+'.'+ext).decode()==src

for k,v in ref['items'].items():
    for lang,prefix in enumerate(['zh/','']):
        assert v['topic'] in eng['topics']
        assert routes[prefix+'api/'+k]['description']==v['desc'][lang]
    for lang,prefix in enumerate(['zh/','']):
        import html
        article=html.unescape((dist/prefix/'api'/k/'index.html').read_text().split('</article>')[0])
        for sdk,entry in zip(('py','cpp'),v['direct']):
            if entry:
                assert f"docs/{entry['topic']}/?lang={sdk}" in article,(k,sdk)
            else:
                assert '?lang='+sdk not in article,(k,sdk)
        for arg in v['args']:
            assert arg['desc'][lang] in article,(k,lang,arg)
        for el in [v['py'],*v['cpp'],v.get('ts')]:
            if el:
                assert el['sig'].strip() in article,(k,lang)
    for el in [v['py'],*v['cpp'],v.get('ts')]:
        if el:
            path=root.parent/el['path']
            assert path.read_text().splitlines()[el['line']-1].strip()
assert sum(bool(t['py']) for t in ref['items'].values())==ref['python']
assert sum(sum(bool(c['ret']) for c in t['cpp']) for t in ref['items'].values())==ref['declarations']
for f in (root/'docs/public').rglob('*'):
    if f.is_file() and not f.name.startswith('.'):assert f.read_bytes()==(dist/f.relative_to(root/'docs/public')).read_bytes(),f
print('PASS',len(routes),'HTML routes,',len(links),'links and resources,',len(data['pairs'])*2,'SDK source files,',len(data['demos']),'demos,',len(case_ids),'additional Python/C++ debugging pairs')
