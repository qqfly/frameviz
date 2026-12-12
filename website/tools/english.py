"""Build the English pages from the same examples, Vue templates and demos."""
import re, json, zipfile, ast
from pathlib import Path
root=Path(__file__).resolve().parents[1]
theme=root/'docs/.vitepress/theme'
public=root/'docs/public'
content=root/'content'
def catalog(name):
    return json.loads((content/name).read_text())

def build(data):
    for name,labels in catalog('home.en.json').items():
        text=(theme/(name+'.vue')).read_text()
        def tr(m):
            v=m[0].strip()
            return m[0].replace(v,labels[v]) if re.search('[一-龥]',v) else m[0]
        text=re.sub(r"""[^<>\n'"]+""",tr,text).replace('。','.').replace("site.base+'zh/","site.base+'")
        for component in ['PointPicker']:
            text=text.replace(component+'.vue',component+'En.vue')
        assert not re.search('[一-龥]',text)
        (theme/(name+'En.vue')).write_text('<!-- Generated from '+name+'.vue and content/home.en.json -->\n'+text)
    labels=catalog('prompts.en.json')
    def translate(body):
        out=body
        for zh,en in labels.items():out=out.replace(zh,en)
        assert not re.search('[一-龥]',out)
        # Only the module docstring and the message passed to input() can differ.
        def normalized(src):
            tree=ast.parse(src)
            if ast.get_docstring(tree):tree.body.pop(0)
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and getattr(node.func,'id','')=='input':
                    for arg in ast.walk(node):
                        if isinstance(arg,ast.Constant) and isinstance(arg.value,str):arg.value=''
            return ast.dump(tree)
        assert normalized(body)==normalized(out)
        return out
    demos={k:translate(v) for k,v in data['demos'].items()}
    (public/'demos/en').mkdir(parents=True,exist_ok=True)
    for key,body in demos.items():(public/'demos/en'/f'{key}.py').write_text(body)
    reverse={k:translate(v) if k.endswith('.py') else v for k,v in data['reverse'].items()}
    with zipfile.ZipFile(public/'downloads/handoff-en.zip','w') as z:
        for f,body in reverse.items():z.writestr(zipfile.ZipInfo('handoff/'+f),body,compress_type=zipfile.ZIP_DEFLATED)
    topics={}
    for line in (content/'topics.en.txt').read_text().splitlines():
        if line:
            k,t,d,*rest=line.split('|')
            assert k not in topics and t and d
            if k in data['examples']:
                assert rest and len(rest[1:])==len(data['examples'][k]['labels']),k
            topics[k]=[t,d,*rest]
    assert set(topics)==set(data['details'])|{e[0] for g in data['groups'] for e in g[2]}
    out=dict(topics=topics,demos=demos,reverse=reverse)
    (content/'english.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
    return out
