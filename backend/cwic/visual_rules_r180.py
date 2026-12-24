"""Bounded vector interchange. No code, HTML, SVG input, URLs or resource loads."""
import math
import unicodedata
from types import MappingProxyType

PALETTE=frozenset({'ink','muted','accent','paper','blue','green','red','gold'})
FIELDS=MappingProxyType({'line':('x1','y1','x2','y2'),'arrow':('x1','y1','x2','y2'),'rect':('x','y','width','height'),'circle':('x','y','radius'),'ellipse':('x','y','rx','ry'),'polyline':('points',),'polygon':('points',),'text':('x','y','text')})

def text(value,cap):
    if type(value) is not str or not 1<=len(value.strip())<=cap or any(unicodedata.category(c) in ('Cc','Cf','Cs','Zl','Zp') or 0xfdd0<=ord(c)<=0xfdef or ord(c)&0xffff in (0xfffe,0xffff) for c in value):raise ValueError('Invalid visual label')
    # Labels are plain text, never markup, URLs or executable paths.
    if any(c in value for c in '<>') or '://' in value:raise ValueError('Unsafe visual label')
    return value.strip()

def number(value,maximum):
    if type(value) not in (int,float) or not 0<=value<=maximum or not math.isfinite(value):raise ValueError('Invalid coordinate')
    return value

def arrow_lines(row,w,h):
    x,y,a,b=(row[k] for k in ('x1','y1','x2','y2'))
    length=math.hypot(a-x,b-y)
    if length<12:raise ValueError('Arrow too short')
    ux,uy=(a-x)/length,(b-y)/length
    points=[(a-10*ux-4*uy,b-10*uy+4*ux),(a-10*ux+4*uy,b-10*uy-4*ux)]
    return [dict(row,kind='line')]+[dict(kind='line',color=row['color'],x1=number(px,w),y1=number(py,h),x2=a,y2=b) for px,py in points]


def component_drawing(raw):
    """Compile explicit block topology to the existing non-executable vector schema."""
    if set(raw)!={'version','title','description','width','height','components','connections','objects'}:raise ValueError('Invalid component drawing')
    w,h=raw['width'],raw['height']
    if any(type(v) is not int or not 64<=v<=2048 for v in (w,h)):raise ValueError('Invalid canvas size')
    cs,es,extras=raw['components'],raw['connections'],raw['objects']
    if type(cs) is not list or not 1<=len(cs)<=12 or type(es) is not list or len(es)>20 or type(extras) is not list or len(extras)>32:raise ValueError('Diagram complexity')
    import re
    nodes={};objects=[];descriptions=[]
    for c in cs:
        if type(c) is not dict or set(c)!={'id','label','x','y','width','height','color'} or type(c['id']) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,15}',c['id']) or c['id'] in nodes:raise ValueError('Invalid component ID')
        x,y,cw,ch=(number(c[k],w if k in ('x','width') else h) for k in ('x','y','width','height'))
        name=text(c['label'],24)
        if cw<max(48,14*len(name)+12) or ch<32 or x+cw>w or y+ch>h:raise ValueError('Component bounds')
        if any(x<ox+ow and x+cw>ox and y<oy+oh and y+ch>oy for ox,oy,ow,oh,_ in nodes.values()):raise ValueError('Overlapping components')
        nodes[c['id']]=(x,y,cw,ch,name)
        objects.extend([dict(kind='rect',color=c['color'],x=x,y=y,width=cw,height=ch),dict(kind='text',color='ink',x=x+6,y=y+22,text=name)])
    def port(node,side):
        x,y,cw,ch,_=node
        return {'left':(x,y+ch/2),'right':(x+cw,y+ch/2),'top':(x+cw/2,y),'bottom':(x+cw/2,y+ch)}[side]
    seen=set()
    for e in es:
        if type(e) is not dict or set(e)!={'from','to','from_port','to_port','directed','color'} or any(type(e[k]) is not str for k in ('from','to','from_port','to_port')) or type(e['directed']) is not bool:raise ValueError('Invalid connection')
        a,b,ap,bp=e['from'],e['to'],e['from_port'],e['to_port'];key=(a,b,ap,bp)
        if a==b or a not in nodes or b not in nodes or key in seen or ap not in ('left','right','top','bottom') or bp not in ('left','right','top','bottom'):raise ValueError('Unknown or duplicate connection')
        seen.add(key);x,y=port(nodes[a],ap);xx,yy=port(nodes[b],bp)
        if not ((ap,bp)==('right','left') and y==yy and xx-x>=12 or (ap,bp)==('left','right') and y==yy and x-xx>=12 or (ap,bp)==('bottom','top') and x==xx and yy-y>=12 or (ap,bp)==('top','bottom') and x==xx and y-yy>=12):raise ValueError('Ports must face each other on a clear axis')
        if any((min(x,xx)<ox+ow and max(x,xx)>ox and oy<y<oy+oh) if y==yy else (min(y,yy)<oy+oh and max(y,yy)>oy and ox<x<ox+ow) for k,(ox,oy,ow,oh,_) in nodes.items() if k not in (a,b)):raise ValueError('Connection crosses a component')
        objects.append(dict(kind='arrow' if e['directed'] else 'line',color=e['color'],x1=x,y1=y,x2=xx,y2=yy));descriptions.append(nodes[a][4]+(' to ' if e['directed'] else ' connected to ')+nodes[b][4])
    description=text(raw['description'],512)+'; Components: '+', '.join(v[4] for v in nodes.values())
    if descriptions:description+='; Connections: '+'; '.join(descriptions)
    return dict(version=1,title=raw['title'],description=description,width=w,height=h,objects=objects+extras)


def validate(raw):
    if type(raw) is dict and type(raw.get('version')) is int and raw['version']==2:raw=component_drawing(raw)
    if type(raw) is not dict or set(raw) not in ({'version','title','width','height','objects'},{'version','title','width','height','objects','description'}) or type(raw['version']) is not int or raw['version']!=1:raise ValueError('Invalid visual schema')
    w,h=raw['width'],raw['height']
    if any(type(v) is not int or not 64<=v<=2048 for v in (w,h)):raise ValueError('Invalid canvas size')
    objs=raw['objects']
    if type(objs) is not list or not 1<=len(objs)<=128:raise ValueError('Invalid drawing object count')
    out=[];points=0;chars=0
    for obj in objs:
        if type(obj) is not dict or type(obj.get('kind')) is not str or obj['kind'] not in FIELDS:raise ValueError('Unknown drawing primitive')
        kind=obj['kind'];fields=FIELDS[kind]
        if set(obj)!=set(fields)|{'kind','color'} or type(obj['color']) is not str or obj['color'] not in PALETTE:raise ValueError('Invalid drawing primitive fields')
        row={'kind':kind,'color':obj['color']}
        for k in fields:
            v=obj[k]
            if k=='text':row[k]=text(v,120);chars+=len(row[k])
            elif k=='points':
                if type(v) is not list or not (3 if kind=='polygon' else 2)<=len(v)<=64:raise ValueError('Invalid points')
                points+=len(v);row[k]=[]
                for pt in v:
                    if type(pt) is not list or len(pt)!=2:raise ValueError('Invalid point')
                    row[k].append([number(pt[0],w),number(pt[1],h)])
            else:row[k]=number(v,w if k in ('x','x1','x2','width','rx') else h if k in ('y','y1','y2','height','ry') else min(w,h))
        if kind=='rect' and (not row['width'] or not row['height'] or row['x']+row['width']>w or row['y']+row['height']>h):raise ValueError('Rectangle outside canvas')
        if kind in ('circle','ellipse'):
            rx=row.get('radius',row.get('rx'));ry=row.get('radius',row.get('ry'))
            if not rx or not ry or row['x']-rx<0 or row['x']+rx>w or row['y']-ry<0 or row['y']+ry>h:raise ValueError('Shape outside canvas')
        if kind=='arrow':out.extend(arrow_lines(row,w,h))
        else:out.append(row)
    if len(out)>128 or points>1024 or chars>4096:raise ValueError('Visual complexity limit')
    return {'version':1,'title':text(raw['title'],120),'width':w,'height':h,'objects':out,**({'description':text(raw['description'],2048)} if 'description' in raw else {})}


def render_svg(raw):
    """Trusted static renderer for testing/export foundation; no executable attributes."""
    from xml.sax.saxutils import escape
    spec=validate(raw); colors={'ink':'#20242b','muted':'#606770','accent':'#7953aa','paper':'#ffffff','blue':'#326da8','green':'#25764c','red':'#b94343','gold':'#b38b28'}
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {spec["width"]} {spec["height"]}"><title>{escape(spec["title"])}</title>']
    if 'description' in spec:parts.append('<desc>'+escape(spec['description'])+'</desc>')
    for o in spec['objects']:
        k=o['kind'];c=colors[o['color']]
        if k=='text':parts.append(f'<text x="{o["x"]}" y="{o["y"]}" fill="{c}" font-size="14">{escape(o["text"])}</text>');continue
        if k in ('polygon','polyline'):attrs='points="'+' '.join(f'{x},{y}' for x,y in o['points'])+'"'
        else:
            renames={'circle':{'x':'cx','y':'cy','radius':'r'},'ellipse':{'x':'cx','y':'cy'}}.get(k,{})
            attrs=' '.join(f'{renames.get(a,a)}="{o[a]}"' for a in FIELDS[k])
        parts.append(f'<{k} {attrs} fill="none" stroke="{c}" stroke-width="2"/>')
    parts.append('</svg>');result=''.join(parts)
    if len(result.encode())>65536:raise ValueError('Drawing export too large')
    return result
