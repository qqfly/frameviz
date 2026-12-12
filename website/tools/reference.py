"""Generate the high-level API index from versioned source, without importing or launching the SDK."""
import ast, re, json
from pathlib import Path
from collections import defaultdict
root=Path(__file__).resolve().parents[1]
content=root/'content'
release=root.parent
pyroot='packages/frameviz-py/frameviz/'
croot='packages/frameviz-cpp/include/frameviz/'

def python_symbols():
    exported=next(ast.literal_eval(x.value) for x in ast.parse((release/pyroot/'__init__.py').read_text()).body
                  if isinstance(x,ast.Assign) and getattr(x.targets[0],'id','')=='__all__')
    out={}
    for module in ('viz','_camera','host','_host_install'):
        path=pyroot+module+'.py'
        src=(release/path).read_text()
        for obj in ast.parse(src).body:
            method=isinstance(obj,ast.ClassDef) and obj.name=='Viz'
            for f in (obj.body if method else [obj]):
                if not isinstance(f,ast.FunctionDef) or f.name.startswith('_') or (not method and f.name not in exported):continue
                prop=any(getattr(x,'id','')=='property' for x in f.decorator_list)
                if method:
                    assert f.args.args[0].arg=='self'
                    f.args.args.pop(0)
                name=('viz.' if method else 'fv.')+f.name
                ret=ast.unparse(f.returns) if f.returns else {'Orthographic':'dict','Pinhole':'dict','install_host':'Path'}.get(f.name)
                signature=name if prop else name+'('+ast.unparse(f.args)+')'
                out[f.name]=dict(name=name,sig=signature,ret=ret,path=path,line=f.lineno,prop=prop,params=[a.arg for a in [*f.args.args,*f.args.kwonlyargs,*([f.args.kwarg] if f.args.kwarg else [])]])
    assert set(exported)-set(out)=={'FrameVizClient','Viz','DEFAULT_VIEWER_URL','DEFAULT_WS_URL'}
    return out

def arguments(args):
    if not args.strip():return []
    # Split only at top-level commas (templates and vector defaults may contain commas).
    parts=[];depth=0;start=0
    for i,ch in enumerate(args+','):
        if ch in '({<[':depth+=1
        elif ch in ')}>]':depth-=1
        elif ch==',' and not depth:
            part=args[start:i].split('=')[0].strip()
            parts.append(re.search(r'\b(\w+)$',part)[1])
            start=i+1
    assert depth==0
    return parts

def parameter_guide(items):
    lookup={}
    for line in (content/'parameters.txt').read_text().splitlines():
        keys,zh,en=line.split('|')
        for name in keys.split():
            assert name not in lookup and zh and en
            lookup[name]=[zh,en]
    count=0
    for k,item in items.items():
        groups={}
        for j,source in enumerate([item['py'],*item['cpp']]):
            if not source:continue
            for key in source.pop('params',[]):
                name=k+'.'+key if k+'.'+key in lookup else key
                assert name in lookup,(k,name)
                count+=1
                g=groups.setdefault(tuple(lookup[name]),[[],[]])
                dest=g[bool(j)]
                if key not in dest:dest.append(key)
        item['args']=[dict(py=a,cpp=b,desc=d) for d,(a,b) in groups.items()]
    print(count,'parameter occurrences checked against named Python and C++ arguments')
    return count

def cxx_symbols():
    out=defaultdict(list)
    for filename in ('viz','host'):
        path=croot+filename+'.hpp'
        code=(release/path).read_text()
        # Keep character offsets intact for permanent source links.
        stripped=re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"',lambda m:m[0] if m[0][0]=='"' else re.sub('[^\n]',' ',m[0]),code,flags=re.S)
        start=stripped.index('public:')+7 if filename=='viz' else stripped.index('namespace frameviz {')+len('namespace frameviz {')
        stop=stripped.index('private:',start) if filename=='viz' else len(code)
        for part in re.finditer(r'[^;]+;',stripped[start:stop]):
            stmt=part[0].strip()
            if stmt.startswith(('~Viz(','Viz(','Viz &operator=','using ')):continue
            line=code.count('\n',0,start+part.start()+len(part[0])-len(part[0].lstrip()))+1
            flat=' '.join(stmt.split())
            m=re.match(r'(static )?(.+?) (\w+)\((.*)\)( const)?;',flat)
            if not m:raise ValueError(stmt)
            _,ret,key,args,const=m.groups()
            name=('frameviz::' if filename=='host' else 'frameviz::Viz::' if m[1] else 'viz->')+key
            out[key].append(dict(name=name,sig=flat,ret=ret,path=path,line=line,params=arguments(args)))
    return dict(out)

def camel(key):
    first,*other=key.split('_')
    return first+''.join(t[0].upper()+t[1:] for t in other)
def build(data):
    py,cpp=python_symbols(),cxx_symbols()
    notes=(content/'reference.txt').read_text()
    groups={};items={};seen=set();used=set()
    for row in notes.splitlines():
        if not row.strip():continue
        if row.startswith('@'):
            group,*name=row[1:].split('|')
            groups[group]=name
            continue
        name,topic,zh,en=row.split('|')
        alias,_,explicit=name.partition(':')
        key=alias.lower()
        assert key not in items
        python=py.get(alias)
        if python:seen.add(alias)
        cs=[]
        for k in (explicit.split(',') if explicit else [camel(alias)]):
            if k in cpp:
                cs.extend(cpp[k]);used.add(k)
            elif explicit:raise ValueError(k)
        assert cs or python or group in ('event','vue'),alias
        assert topic in [e[0] for g in data['groups'] for e in g[2]] or topic.split('/')[0] in data['examples'],topic
        items[key]=dict(key=key,group=group,tag=alias,topic=topic,desc=[zh,en],py=python,cpp=cs)
    assert not set(py)-seen,sorted(set(py)-seen)
    assert not set(cpp)-used,sorted(set(cpp)-used)
    for row in items.values():
        for lang in row['desc']:assert lang.strip()
    path=croot+'viz.hpp'
    code=(release/path).read_text()
    for k in ['Pinhole','Orthographic']:
        m=re.search('struct '+k+r' \{.*?\};',code,re.S)
        items[k.lower()]['cpp'].append(dict(name='frameviz::'+k,path=path,line=1+code.count('\n',0,m.start()),sig=m[0],ret=''))
    folder='packages/frameviz-vue/src/'
    for k in ['FrameVizViewer','useFrameViz','useFrameVizConnection']:
        if k=='FrameVizViewer':
            path=folder+'types/index.ts'
            snippet=(release/path).read_text().split('export interface ConnectionState')[0].split('\n',2)[2].strip()
        else:
            path=folder+'composables/'+k+'.ts'
            src=(release/path).read_text()
            snippet=next(line for line in src.splitlines() if line.startswith('export function '+k+'('))+'\n    …\n    return {'+src.rsplit('    return {',1)[1]
        items[k.lower()]['ts']=dict(path=path,sig=snippet,line=3 if k=='FrameVizViewer' else 1+src.count('\n',0,src.index('export function '+k)))
    types={}
    for f in ('types','viz'):
        path=croot+f+'.hpp'
        src=(release/path).read_text()
        for m in re.finditer(r'^(?:struct |enum class |using )(\w+)\s+(?:= [^;]+;|\{[^\n]*\};|\{.*?^\};)',src,re.S|re.M):
            types[m[1]]=dict(name=m[1],sig=m[0],path=path,line=1+src.count('\n',0,m.start()))
    for item in items.values():
        text=' '.join(c['sig'] for c in item['cpp'] if c['ret'])
        item['types']=[k for k in types if re.search(r'\b'+k+r'\b',text)]
    from api_examples import attach
    snippets=attach(data,items,content)
    index=dict(snippets=snippets,params=parameter_guide(items),types=types,groups=groups,items=items,version=data['version'],python=len(py),cpp=len(cpp),declarations=sum(map(len,cpp.values())))
    (content/'reference.json').write_text(json.dumps(index,ensure_ascii=False,separators=(',',':')))
    print('API:',len(py),'Python,',len(cpp),'C++ names,',index['declarations'],'C++ declarations')
    return index
if __name__=='__main__':
    py,cpp=python_symbols(),cxx_symbols()
    print(len(py),len(cpp),sum(map(len,cpp.values())))
    print('Python only',','.join(k for k in py if camel(k) not in cpp))
    print('C++ only',','.join(k for k in cpp if k not in [camel(t) for t in py]))
    print('No annotation',[(k,x['sig']) for k,x in py.items() if not x['ret']])
