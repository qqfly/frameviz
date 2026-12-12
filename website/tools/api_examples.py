"""Associate API buttons with actual call sites, separately for each SDK."""
import ast
import re
from pathlib import Path

ALIASES = {
    'picked': ('on_pick','onEvent'),
    'on_pick': ('on_pick','onEvent'),
    'transformed': ('on_transform','onEvent'),
    'on_transform': ('on_transform','onEvent'),
    'widget_changed': ('on_widget_change','onWidgetChange')
}

def calls(src, cpp):
    if not cpp:
        return {node.attr for node in ast.walk(ast.parse(src)) if isinstance(node,ast.Attribute)}
    src = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', '', src, flags=re.S)
    return set(re.findall(r'(?:->|::|\.)\s*(\w+)\s*\(',src))

def attach(data,items,content):
    by_topic={k:[calls(src,i) for i,src in enumerate(v['src'])] for k,v in data['examples'].items()}
    linked=0
    for key,item in items.items():
        py=item['py']
        names=([py['name'].split('.')[-1]] if py else [],list(dict.fromkeys(
            re.split('->|::',f['name'])[-1] for f in item['cpp'] if f['ret'])))
        if key in ALIASES:names=([ALIASES[key][0]],[ALIASES[key][1]])
        direct=[]
        for i,methods in enumerate(names):
            topic='load_mesh_and_labels' if key=='on' and i==0 else item['topic']
            found=by_topic.get(topic,[set(),set()])[i].intersection(methods)
            link=dict(topic=topic,method=sorted(found)[0]) if found else None
            if link:linked+=1
            direct.append(link)
        item['direct']=direct
    # Small standalone programs cover readback and cleanup operations often omitted in tutorials.
    snippets={}
    for topic,keys in {
        'box':'get_color get_alpha set_alpha get_visible remove_objects get_transform',
        'widgets':'list_widgets get_widget off_widget_change remove_widget',
        'points':'add_points set_pick_config get_pick_config get_picked_info clear_pick_highlight',
        'camera':'get_camera_pose get_camera_controls get_view_config set_view',
    }.items():
        pair=[]
        for i,ext in enumerate(['py','cpp']):
            file=topic+'.'+ext
            src=(content/'snippets'/file).read_text()
            mentioned=calls(src,i)
            pair.append(src)
            for key in keys.split():
                t=items[key]
                entries=t['cpp'] if i else [t['py']] if t['py'] else []
                if not entries:continue
                assert any(re.split(r'\.|->|::',f['name'])[-1] in mentioned for f in entries),(file,key)
                t.setdefault('snippets',[None,None])[i]=topic
        snippets[topic]=pair
    print('API examples:',linked,'direct SDK links,',2*len(snippets),'standalone programs')
    return snippets
