from pathlib import Path
import json
from xml.sax.saxutils import escape
root=Path(__file__).resolve().parents[1]
site=json.loads((root/'site.json').read_text())
dist=root/'dist'/site['base'].strip('/')
pages=json.loads((root/'content/routes.json').read_text())
urls=[site['origin']+site['base']+(slug+'/' if slug else '') for slug in pages]
(dist/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+''.join('  <url><loc>'+escape(url)+'</loc></url>\n' for url in urls)+'</urlset>\n')
notices=[]
for k in ['NOTICE.txt','LICENSE.txt']:
    notices.append((dist/'licenses'/k).read_text())
for f in sorted((dist/'licenses/THIRD_PARTY_LICENSES').glob('*.txt')):
    notices.append(f.name+'\n'+f.read_text())
for package in ('vitepress','vue','@vue/shared','@vue/runtime-dom','@vue/runtime-core','@vue/reactivity'):
    notices.append(package+'\n'+(root/'node_modules'/package/'LICENSE').read_text())
(dist/'licenses/notices.txt').write_text('\n\n'.join(notices))
print(f"{len(urls)} documents under {site['base']}")
