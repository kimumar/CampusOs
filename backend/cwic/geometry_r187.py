"""Deterministic educational plots, with a bounded typed input. No expression eval."""
import math
from .visual_rules_r180 import validate
from .academic_compute_r188 import compile_expression, plot_samples


def plot(data):
    common={'operation','x_min','x_max','y_min','y_max'}
    if type(data) is not dict or data.get('operation')!='plot':raise ValueError('Invalid plot request')
    def bounded(v):
        if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>10000:raise ValueError('Invalid plot number')
        return float(v)
    if set(data)==common|{'expression'}:
        expression=data['expression'];title='Sampled expression plot';compiled=compile_expression(expression,variable=True)
    elif set(data)==common|{'family','coefficients'}:
        # Historical API compatibility, not a second computation implementation.
        family=data['family'];coeff=data['coefficients'];counts={'linear':2,'quadratic':3,'sine':3}
        if type(family) is not str or family not in counts or type(coeff) is not list or len(coeff)!=counts[family]:raise ValueError('Unknown plot family')
        c=list(map(bounded,coeff));title=family.title()+' function — sampled educational plot'
        expression=f'({c[0]})*x+({c[1]})' if family=='linear' else f'({c[0]})*x^2+({c[1]})*x+({c[2]})' if family=='quadratic' else f'({c[0]})*sin(({c[1]})*x)+({c[2]})'
        compiled=compile_expression(expression,variable=True)
    else:raise ValueError('Invalid plot request')
    xmin,xmax,ymin,ymax=map(bounded,(data['x_min'],data['x_max'],data['y_min'],data['y_max']))
    if not .001<=xmax-xmin<=20000 or not .001<=ymax-ymin<=20000:raise ValueError('Invalid plot range')
    if data.get('family')=='sine' and abs(c[1])*(xmax-xmin)>16*math.pi:raise ValueError('Frequency too high for plot sampling; narrow range')
    w,h=640,400;pad=50
    def xy(x,y):return [round(pad+(x-xmin)/(xmax-xmin)*(w-2*pad),3),round(h-pad-(y-ymin)/(ymax-ymin)*(h-2*pad),3)]
    objects=[]
    def line(a,b,color='muted'):
        objects.append(dict(kind='line',color=color,x1=a[0],y1=a[1],x2=b[0],y2=b[1]))
    def label(x,y,t):objects.append(dict(kind='text',color='ink',x=x,y=y,text=t))
    objects.append(dict(kind='rect',color='muted',x=pad,y=pad,width=w-2*pad,height=h-2*pad))
    if xmin<=0<=xmax:line(xy(0,ymin),xy(0,ymax))
    if ymin<=0<=ymax:line(xy(xmin,0),xy(xmax,0))
    label(pad,h-20,f'x min {xmin:g}');label(w-150,h-20,f'x max {xmax:g}');label(6,25,f'y max {ymax:g}');label(6,h-5,f'y min {ymin:g}')
    # The numerical library samples all points once; this code only adapts the
    # sampled coordinates to the existing bounded vector schema.
    samples=plot_samples(compiled,xmin,xmax)
    for i in range(120):
        (a,ya),(_,ym),(b,yb)=samples[2*i:2*i+3]
        if any(v is None or not math.isfinite(v) for v in (ya,yb,ym)):continue
        if abs(ya-yb)>2*(ymax-ymin) or abs(ym-(ya+yb)/2)>(ymax-ymin)/2:continue
        if max(ya,yb)<ymin or min(ya,yb)>ymax:continue
        if ya==yb:lo,hi=0.,1.
        else:
            t1=(ymin-ya)/(yb-ya);t2=(ymax-ya)/(yb-ya);lo=max(0.,min(t1,t2));hi=min(1.,max(t1,t2))
        if lo>hi:continue
        p=xy(a+(b-a)*lo,max(ymin,min(ymax,ya+(yb-ya)*lo)));q=xy(a+(b-a)*hi,max(ymin,min(ymax,ya+(yb-ya)*hi)))
        if p!=q:line(p,q,'blue')
    return validate({'version':1,'title':title,'width':w,'height':h,'objects':objects})
