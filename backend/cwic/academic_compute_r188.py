"""Logical AI adapter to NumExpr, not a Campus Walk calculation engine.

The AST is used solely for input validation and numeric literal normalization;
all expression execution is delegated to the established library. No eval,
Python execution, attribute access, imports or model-selected callable objects.
"""
import ast
import math
import re
from functools import lru_cache
from decimal import Decimal

class ComputeError(ValueError): pass

# NumExpr's scalar numerical functions; aliases translate only syntax.
_ALIASES = {'asin':'arcsin','acos':'arccos','atan':'arctan','ln':'log'}
_FUNCTIONS = frozenset('sin cos tan arcsin arccos arctan sinh cosh tanh arcsinh arccosh arctanh sqrt exp expm1 log log10 log1p floor ceil abs'.split())
_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)

class _SafeSyntax(ast.NodeTransformer):
    def __init__(self, variable): self.names = {'pi','e','x'} if variable else {'pi','e'}
    def visit_Expression(self,node): return self.generic_visit(node)
    def visit_BinOp(self,node):
        if not isinstance(node.op,_OPERATORS): raise ComputeError('Unsupported operation')
        node.left=self.visit(node.left); node.right=self.visit(node.right); return node
    def visit_UnaryOp(self,node):
        if not isinstance(node.op,(ast.UAdd,ast.USub)): raise ComputeError('Unsupported operation')
        node.operand=self.visit(node.operand); return node
    def visit_Constant(self,node):
        if type(node.value) not in (int,float) or not math.isfinite(float(node.value)) or abs(node.value)>1e100:
            raise ComputeError('Number outside supported range')
        # Force floating point rather than silently overflowing fixed-width integers.
        return ast.copy_location(ast.Constant(float(node.value)),node)
    def visit_Name(self,node):
        if node.id not in self.names: raise ComputeError('Unsupported variable')
        return node
    def visit_Call(self,node):
        if not isinstance(node.func,ast.Name) or len(node.args)!=1 or node.keywords: raise ComputeError('Unsupported function')
        name=_ALIASES.get(node.func.id,node.func.id)
        if name not in _FUNCTIONS: raise ComputeError('Unsupported function')
        node.func.id=name; node.args=[self.visit(node.args[0])]; return node
    def generic_visit(self,node):
        if not isinstance(node,ast.Expression): raise ComputeError('Unsupported expression')
        return super().generic_visit(node)

def compile_expression(expression, *, variable=False):
    if type(expression) is not str or not 1<=len(expression.strip())<=180: raise ComputeError('Invalid expression length')
    expression=expression.strip().replace('×','*').replace('÷','/').replace('−','-').replace('^','**').replace('π','pi')
    expression=re.sub(r'(?<![\w.])(\d+(?:\.\d+)?)\s*%\s+of\s+',r'(\1/100)*',expression,flags=re.I)
    if not re.fullmatch(r'[a-zA-Z0-9_+.*/%()\- \t]+',expression): raise ComputeError('Unsupported expression')
    try:
        tree=ast.parse(expression,mode='eval')
        if sum(1 for _ in ast.walk(tree))>80: raise ComputeError('Expression too complex')
        return ast.unparse(_SafeSyntax(variable).visit(tree))
    except (SyntaxError,ValueError,RecursionError,OverflowError) as exc: raise ComputeError('Unsupported expression') from exc

@lru_cache(maxsize=1)
def _library():
    import numexpr
    # Scalar and short educational arrays do not need a parallel math pool.
    numexpr.set_num_threads(1)
    return numexpr

def _strict_source(expression):
    # Check raw literal ranges before AST normalization can hide underflow.
    for m in re.finditer(r'(?<![\w.])'+_NUMERIC_LITERAL,expression):
        _quantity_literal(m[0])


def _strict_library_eval(expression, values):
    """Check original validated subexpressions before optimized evaluation.

    Uses the existing NumExpr/NumPy adapter, bounded by the validated AST and
    existing scalar/sample limits. Reject undefined or underflowed operands
    even when a surrounding operation (e.g. power zero) masks them.
    """
    import numpy as np
    library=_library()
    def visit(node):
        children=[]
        if isinstance(node,ast.BinOp):children=[visit(node.left),visit(node.right)]
        elif isinstance(node,ast.UnaryOp):children=[visit(node.operand)]
        elif isinstance(node,ast.Call):children=[visit(node.args[0])]
        value=np.asarray(library.evaluate(ast.unparse(node),local_dict=values,global_dict={},sanitize=True,optimization='moderate'))
        if not np.isfinite(value).all() or np.any(np.abs(value)>1e100) or np.any((value!=0)&(np.abs(value)<1e-100)):
            raise ComputeError('Undefined or out of range intermediate')
        if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Mult,ast.Div,ast.Pow)):
            if isinstance(node.op,ast.Pow) and np.any((children[0]==0)&(children[1]==0)):raise ComputeError('Undefined zero power')
            if np.any((children[0]!=0)&(children[1]!=0)&(value==0)):raise ComputeError('Intermediate underflow')
        if isinstance(node,ast.Call) and node.func.id=='exp' and np.any(value==0):raise ComputeError('Intermediate underflow')
        return value
    return visit(ast.parse(expression,mode='eval').body)


def evaluate_compiled(expression, *, x=None, strict=False):
    # Revalidate at the public boundary even for callers supplying their own string.
    if strict:_strict_source(expression)
    expression=compile_expression(expression,variable=x is not None)
    try:
        numexpr=_library()
        values={'pi':math.pi,'e':math.e}
        if x is not None:
            x=float(x)
            if not math.isfinite(x) or abs(x)>1e100: raise ComputeError('Invalid variable')
            values['x']=x
        value=float((_strict_library_eval(expression,values) if strict else numexpr.evaluate(expression,local_dict=values,global_dict={},sanitize=True,optimization='moderate')).item())
        if not math.isfinite(value) or abs(value)>1e100: raise ComputeError('Result outside supported range')
        return Decimal(str(value))
    except (ImportError,ArithmeticError,ValueError,TypeError,RuntimeError,KeyError) as exc: raise ComputeError('Calculation unavailable or undefined') from exc

def plot_samples(expression, xmin, xmax):
    """One bounded library call for the existing vector renderer, no new engine."""
    expression=compile_expression(expression,variable=True)
    try:
        import numpy as np  # dependency of NumExpr, not a separate service
        if not all(math.isfinite(v) and abs(v)<=10000 for v in (xmin,xmax)) or not xmin<xmax:
            raise ComputeError('Invalid sample range')
        xs=np.linspace(xmin,xmax,241)
        ys=_library().evaluate(expression,local_dict={'x':xs,'pi':math.pi,'e':math.e},global_dict={},sanitize=True,optimization='moderate')
        ys=np.broadcast_to(ys,xs.shape)
        return [(float(x),float(y) if math.isfinite(float(y)) and abs(float(y))<=1e100 else None) for x,y in zip(xs,ys)]
    except (ImportError,ArithmeticError,ValueError,TypeError,RuntimeError,KeyError) as exc:raise ComputeError('Plot unavailable or undefined') from exc

def evaluate(expression, *, x=None, strict=False): return evaluate_compiled(expression,x=x,strict=strict)

def question_expression(question):
    q=re.sub(r'^(?:calculate|compute|evaluate|what is)\s+','',question.strip(),flags=re.I).rstrip('?').strip()
    if not re.search(r'\d',q): return None
    try: return compile_expression(q)
    except ComputeError: return None

def display(value):
    if value==0:return '0'
    if abs(value)>=Decimal('1e12') or abs(value)<Decimal('1e-8'):return format(value,'.8E')
    return format(value,'.8f').rstrip('0').rstrip('.')

# Explicit educational unit/substitution syntax. Existing NumExpr remains the
# only server expression evaluator; unit scales use ordinary scalar primitives.
_NUMERIC_LITERAL = r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
_SIGNED_LITERAL = re.compile(r'[+-]?'+_NUMERIC_LITERAL)
# scale, length, mass, time, current, temperature, amount. Symbols are case-sensitive.
_SCALAR_UNITS = {'m': (1, 1, 0, 0, 0, 0, 0), 'km': (1000, 1, 0, 0, 0, 0, 0), 'cm': (0.01, 1, 0, 0, 0, 0, 0), 'mm': (0.001, 1, 0, 0, 0, 0, 0), 's': (1, 0, 0, 1, 0, 0, 0), 'min': (60, 0, 0, 1, 0, 0, 0), 'h': (3600, 0, 0, 1, 0, 0, 0), 'kg': (1, 0, 1, 0, 0, 0, 0), 'g': (0.001, 0, 1, 0, 0, 0, 0), 'mg': (1e-06, 0, 1, 0, 0, 0, 0), 'L': (0.001, 3, 0, 0, 0, 0, 0), 'mL': (1e-06, 3, 0, 0, 0, 0, 0), 'N': (1, 1, 1, -2, 0, 0, 0), 'J': (1, 2, 1, -2, 0, 0, 0), 'W': (1, 2, 1, -3, 0, 0, 0), 'Pa': (1, -1, 1, -2, 0, 0, 0), 'Hz': (1, 0, 0, -1, 0, 0, 0), 'A': (1, 0, 0, 0, 1, 0, 0), 'C': (1, 0, 0, 1, 1, 0, 0), 'V': (1, 2, 1, -3, -1, 0, 0), 'ohm': (1, 2, 1, -3, -2, 0, 0), 'K': (1, 0, 0, 0, 0, 1, 0), 'mol': (1, 0, 0, 0, 0, 0, 1), 'mmol': (0.001, 0, 0, 0, 0, 0, 1), 'kPa': (1000, -1, 1, -2, 0, 0, 0), 'MPa': (1000000, -1, 1, -2, 0, 0, 0), 'kJ': (1000, 2, 1, -2, 0, 0, 0), 'kW': (1000, 2, 1, -3, 0, 0, 0), 'mA': (0.001, 0, 0, 0, 1, 0, 0)}

def _scalar_bound(n):
    if not math.isfinite(n) or abs(n)>1e100:raise ComputeError('Number outside supported range')
    return n

def _scalar_units(text):
    if not 1<=len(text)<=80:raise ComputeError('Unsupported units')
    pos=0; sign=1; count=0; scale=1.; dims=[0]*6
    while pos<len(text):
        m=re.compile(r'([A-Za-z]+)(?:\^(-?[0-9]+))?').match(text,pos)
        count+=1
        if not m or m[1] not in _SCALAR_UNITS or count>12:raise ComputeError('Unsupported units')
        u=_SCALAR_UNITS[m[1]];p=sign*int(m[2] or '1')
        if abs(p)>6:raise ComputeError('Unit exponent too large')
        scale=_scalar_bound(scale*u[0]**p)
        if scale==0:raise ComputeError('Unit scale underflow')
        for i in range(6):dims[i]+=u[i+1]*p
        pos=m.end()
        if pos==len(text):break
        op=text[pos];pos+=1
        if pos==len(text) or op not in '*/':raise ComputeError('Unsupported units')
        sign=-1 if op=='/' else 1
    return scale,dims

def question_scalar_extension(question, *, strict=False):
    """Only explicitly typed scalar requests; None leaves other routing alone."""
    q=question.strip().translate(str.maketrans({'×':'*','·':'*','÷':'/','−':'-','²':'^2','³':'^3','π':'pi'})).rstrip('?').strip()
    convert=re.fullmatch(r'convert\s+(.+?)\s+([^\s]+)\s+to\s+([^\s]+)',q,re.I)
    dimension=re.fullmatch(r'check dimensions\s+([^\s]+)\s*=\s*([^\s]+)',q,re.I)
    formula=re.fullmatch(r'(?:calculate|compute|evaluate)\s+(.+?)\s+where\s+(.+)',q,re.I)
    if not any((convert,dimension,formula)):return None
    try:
        if len(q)>180:raise ComputeError('Too long')
        if convert:
            if not _SIGNED_LITERAL.fullmatch(convert[1]):raise ComputeError('Invalid magnitude')
            a,ad=_scalar_units(convert[2]);b,bd=_scalar_units(convert[3]);n=_quantity_literal(convert[1]) if strict else _scalar_bound(float(convert[1]))
            if ad!=bd:return {'status':'incompatible'}
            return {'status':'ok','value':_nonzero_product(n,a/b) if strict else _scalar_bound(n*(a/b)),'unit':convert[3]}
        if dimension:return {'status':'compatible' if _scalar_units(dimension[1])[1]==_scalar_units(dimension[2])[1] else 'incompatible'}
        rows=formula[2].split(',');bindings={}
        if len(rows)>8:raise ComputeError('Too many bindings')
        for row in rows:
            m=re.fullmatch(r'([A-Za-z][A-Za-z0-9_]{0,11})\s*=\s*('+r'[+-]?'+_NUMERIC_LITERAL+r')',row.strip())
            if not m or m[1] in bindings or m[1] in {'pi','e'}:raise ComputeError('Invalid binding')
            bindings[m[1]]=_quantity_literal(m[2]) if strict else _scalar_bound(float(m[2]))
        # Replace complete identifier tokens with normalized literal strings.
        # Functions and constants remain validated by the existing AST adapter.
        # The negative lookbehind prevents matching e in scientific literals.
        body=re.sub(r'(?<![A-Za-z0-9_.])[A-Za-z][A-Za-z0-9_]*',lambda m:'('+repr(bindings[m[0]])+')' if m[0] in bindings else m[0],formula[1])
        return {'status':'ok','value':float(evaluate(body,strict=strict))}
    except (ComputeError,ValueError,ArithmeticError,OverflowError):return {'status':'unsupported'}

def scalar_message(result):
    status=result['status']
    if status=='compatible':return 'Dimensions are compatible; this does not establish equation validity.'
    if status=='incompatible':return 'Dimensions are incompatible; no conversion or equivalence is valid.'
    if status!='ok':return 'Unable to resolve this bounded calculation. Check the explicit values and supported units. No result is assumed.'
    return f"Approximate result: {result['value']:.10g}{' '+result['unit'] if 'unit' in result else ''}. Not a symbolic derivation or verified design."

# M33A: bounded extensions to the same numerical adapter. Explicit syntax only.
# No symbolic evaluation, arbitrary code or unbounded arrays.
_ALG_DEC=r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)'
_ALG_TERM=re.compile(r'([+-]?)(?:('+_ALG_DEC+r')\*?x(?:\^([012]))?|x(?:\^([012]))?|('+_ALG_DEC+r'))')
_STATS=re.compile(r'^(mean|median|mode|range|sum|population variance|sample variance|population standard deviation|sample standard deviation)\s+of\s+([\[+\-0-9.].*)$',re.I)
_MATRIX=re.compile(r'^matrix (add|subtract|multiply|transpose|determinant)\s+(\[.*)$',re.I)

def _alg_number(n):
    if type(n) not in (int,float) or not math.isfinite(n) or abs(n)>1e12 or (n!=0 and abs(n)<1e-12):raise ComputeError('Input outside supported range')
    return float(n)

def _alg_literal(text):
    value=_alg_number(float(text))
    if value==0 and re.search(r'[1-9]',re.split(r'[eE]',text)[0]):raise ComputeError('Literal underflow')
    return value

def _alg_sum(values):
    total=correction=0.
    for v in values:
        t=total+v
        correction+=(total-t)+v if abs(total)>=abs(v) else (v-t)+total
        total=t
    return _scalar_bound(total+correction)

def _poly(text):
    if re.search(r'[0-9.]\s+[0-9.]',text):raise ComputeError('Ambiguous number')
    text=re.sub(r'\s+','',text);pos=0;coeff=[[],[],[]];count=0
    while pos<len(text):
        m=_ALG_TERM.match(text,pos);count+=1
        if not m or count>24 or (pos and not m[1]):raise ComputeError('Unsupported polynomial')
        k=int(m[3] or m[4] or ('0' if m[5] is not None else '1'))
        coeff[k].append((-1 if m[1]=='-' else 1)*_alg_literal(m[2] or m[5] or '1'))
        pos=m.end()
    if not count:raise ComputeError('Empty polynomial')
    return [_alg_sum(v) for v in coeff]

def question_algebra_extension(question):
    import json
    q=question.strip().translate(str.maketrans({'×':'*','−':'-','²':'^2'})).rstrip('?').strip()
    alg=re.fullmatch(r'(solve|simplify)\s+([xX0-9.+\-].*)',q,re.I);stats=_STATS.fullmatch(q);matrix=_MATRIX.fullmatch(q)
    if not any((alg,stats,matrix)):return None
    try:
        if len(q)>300:raise ComputeError('Too long')
        if alg:
            op=alg[1].lower();parts=alg[2].lower().split('=')
            if len(parts)!=(2 if op=='solve' else 1):raise ComputeError('Use explicit equality')
            c=_poly(parts[0]);
            if op=='simplify':return {'status':'ok','kind':'polynomial','values':c}
            r=_poly(parts[1]);c,b,a=[_scalar_bound(x-y) for x,y in zip(c,r)]
            if a==0:
                if b==0:return {'status':'all_real' if c==0 else 'no_real'}
                return {'status':'ok','kind':'roots','values':[_scalar_bound(-c/b)]}
            # Stable quadratic formula, reject numerically ambiguous discriminants.
            d=b*b-4*a*c;scale=b*b+abs(4*a*c)
            if d!=0 and abs(d)<=1e-14*scale:raise ComputeError('Ambiguous discriminant')
            if d<0:return {'status':'no_real'}
            if d==0:return {'status':'ok','kind':'roots','values':[_scalar_bound(-b/(2*a))]}
            t=-.5*(b+(1 if b>=0 else -1)*math.sqrt(d));return {'status':'ok','kind':'roots','values':sorted([_scalar_bound(t/a),_scalar_bound(c/t)])}
        if stats:
            op=stats[1].lower();text=stats[2].strip();text=text[1:-1] if text.startswith('[') and text.endswith(']') else text
            rows=text.split(',');
            if not 1<=len(rows)<=32 or any(not _SIGNED_LITERAL.fullmatch(v.strip()) for v in rows):raise ComputeError('Use comma-separated numbers')
            vals=sorted(_alg_literal(v.strip()) for v in rows);n=len(vals);total=_alg_sum(vals);mean=total/n
            if op=='mode':
                counts={v:vals.count(v) for v in vals};m=max(counts.values());return {'status':'ok','kind':'modes','values':[v for v in counts if counts[v]==m] if m>1 else []}
            if op=='mean':value=mean
            elif op=='sum':value=total
            elif op=='median':value=(vals[(n-1)//2]+vals[n//2])/2
            elif op=='range':value=vals[-1]-vals[0]
            else:
                divisor=n-(1 if op.startswith('sample') else 0)
                if divisor<1:raise ComputeError('Sample needs two values')
                value=_alg_sum((v-mean)**2 for v in vals)/divisor
                if op.endswith('deviation'):value=math.sqrt(value)
            return {'status':'ok','kind':op,'value':_scalar_bound(value)}
        op=matrix[1].lower();parts=re.split(r'\s+by\s+',matrix[2],flags=re.I)
        if len(parts)!=(1 if op in ('transpose','determinant') else 2):raise ComputeError('Matrix operand count')
        def mat(s):
            for token in re.finditer(_NUMERIC_LITERAL,s):_alg_literal(token[0])
            v=json.loads(s)
            if not isinstance(v,list) or not 1<=len(v)<=3 or any(not isinstance(row,list) or not 1<=len(row)<=3 or len(row)!=len(v[0]) for row in v):raise ComputeError('Matrix shape')
            return [[_alg_number(x) for x in row] for row in v]
        a=mat(parts[0]);m,n=len(a),len(a[0]);
        if op=='transpose':out=[list(row) for row in zip(*a)]
        elif op=='determinant':
            if m!=n:raise ComputeError('Square matrix required')
            def det(v):return v[0][0] if len(v)==1 else _alg_sum((-1)**i*v[0][i]*det([row[:i]+row[i+1:] for row in v[1:]]) for i in range(len(v)))
            return {'status':'ok','kind':op,'value':_scalar_bound(det(a))}
        else:
            b=mat(parts[1]);
            if op=='multiply':
                if n!=len(b):raise ComputeError('Matrix shape')
                out=[[_alg_sum(a[i][k]*b[k][j] for k in range(n)) for j in range(len(b[0]))] for i in range(m)]
            else:
                if m!=len(b) or n!=len(b[0]):raise ComputeError('Matrix shape')
                out=[[a[i][j]+(1 if op=='add' else -1)*b[i][j] for j in range(n)] for i in range(m)]
        return {'status':'ok','kind':'matrix','values':[[_scalar_bound(x) for x in row] for row in out]}
    except (ValueError,TypeError,ArithmeticError,RecursionError):return {'status':'unsupported'}

def algebra_message(r):
    if r['status']=='unsupported':return 'Unable to resolve this bounded algebra, statistics or matrix problem. Check the explicit syntax and limits. No result is assumed.'
    if r['status']=='all_real':return 'Within supported numerical precision, every real x satisfies this equation.'
    if r['status']=='no_real':return 'No real solution in the supported numerical polynomial domain.'
    fmt=lambda v:f'{v:.10g}'
    k=r['kind'];v=r.get('values')
    if k=='polynomial':body=' + '.join(f'({fmt(x)})'+('' if i==0 else ('*x' if i==1 else '*x^2')) for i,x in enumerate(v) if x!=0) or '0'
    elif k=='roots':body='x = '+', '.join(map(fmt,v))
    elif k=='modes':body=', '.join(map(fmt,v)) if v else 'No repeated mode'
    elif k=='matrix':body='['+', '.join('['+', '.join(map(fmt,row))+']' for row in v)+']'
    else:body=k+': '+fmt(r['value'])
    return 'Approximate result: '+body+'. Bounded numerical calculation; not a symbolic proof.'

# M37C: typed numerical methods on the existing evaluator. No symbolic
# promises or general-purpose code execution; all samples remain bounded.
_ADVANCED_NUMBER=r'[+-]?'+_NUMERIC_LITERAL
_DERIVATIVE=re.compile(r'(?:differentiate|(?:calculate |compute |evaluate )?derivative of)\s+(.+?)\s+at\s+x\s*=\s*('+_ADVANCED_NUMBER+r')',re.I)
_INTEGRAL=re.compile(r'(?:integrate|(?:calculate |compute |evaluate )?integral of)\s+(.+?)\s+from\s+('+_ADVANCED_NUMBER+r')\s+to\s+('+_ADVANCED_NUMBER+r')',re.I)
_QUANTITY_FORMULA=re.compile(r'(?:calculate|compute|evaluate)\s+(.+?)\s+where\s+(.+?)\s+in\s+(\S+)',re.I)
_FACTOR=re.compile(r'([A-Za-z][A-Za-z0-9_]{0,11}|'+_NUMERIC_LITERAL+r')(?:\^(-?[0-9]{1,2}))?')

def _advanced_normal(q):
    return q.strip().translate(str.maketrans({'×':'*','·':'*','÷':'/','−':'-','²':'^2','³':'^3','π':'pi'})).rstrip('?').strip()

def advanced_request(q):
    if type(q) is not str:return False
    q=_advanced_normal(q)
    return bool(re.match(r'^(?:differentiate|integrate|(?:calculate |compute |evaluate )?(?:derivative|integral) of)\b',q,re.I) or _QUANTITY_FORMULA.fullmatch(q))

def _common_calculus_syntax(expression):
    # Constrain the existing scalar evaluator to a portable real-valued subset.
    if not 1<=len(expression)<=120 or re.search(r'[%]|\b(?:floor|ceil|tan)\b',expression):return False
    if any(t not in {'x','pi','e','sin','cos','sqrt','abs','exp','log','log10','ln'} for t in re.findall(r'(?<![A-Za-z0-9_.])[A-Za-z][A-Za-z0-9_]*',expression)):return False
    for m in re.finditer(r'\^',expression):
        tail=expression[m.end():];p=re.match(r'\s*([+-]?'+_NUMERIC_LITERAL+r')',tail)
        if not p or abs(float(p[1]))>12 or tail[p.end():].lstrip().startswith(('^','.', 'e','E')):return False
    return True

def _bounded_calculus(expression,points, *, strict=False):
    import numpy as np
    expression=expression.replace('**','^')
    if not _common_calculus_syntax(expression):raise ComputeError('Unsupported sampled expression')
    if strict:_strict_source(expression)
    expr=compile_expression(expression,variable=True)
    # Common real-domain subset shared with the existing client scalar parser.
    if re.search(r'\b(?:floor|ceil|tan)\b|%',expr):raise ComputeError('Discontinuous functions unsupported')
    for node in ast.walk(ast.parse(expr,mode='eval')):
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Pow):
            exponent=node.right
            if isinstance(exponent,ast.UnaryOp) and isinstance(exponent.op,ast.USub):exponent=exponent.operand
            if not isinstance(exponent,ast.Constant) or abs(exponent.value)>12:raise ComputeError('Unsupported power in numerical method')
    x=np.asarray(points,dtype=float)
    if len(x)>129 or not np.isfinite(x).all():raise ComputeError('Invalid sample range')
    values={'x':x,'pi':math.pi,'e':math.e}
    y=_strict_library_eval(expr,values) if strict else _library().evaluate(expr,local_dict=values,global_dict={},sanitize=True,optimization='moderate')
    y=np.broadcast_to(y,x.shape)
    if not np.isfinite(y).all() or np.max(np.abs(y))>1e30:raise ComputeError('Undefined or out of range sample')
    return [float(v) for v in y]

def _quantity_literal(text):
    value=_scalar_bound(float(text))
    if value==0 and re.search(r'[1-9]',re.split(r'[eE]',text)[0]):raise ComputeError('Literal underflow')
    if value and abs(value)<1e-100:raise ComputeError('Magnitude outside supported range')
    return value

def _nonzero_product(a,b):
    value=_scalar_bound(a*b)
    if a and b and not value:raise ComputeError('Product underflow')
    return value

def _quantity_formula(match):
    expression,raw,target=match.groups();bindings={}
    rows=raw.split(',')
    if not 1<=len(rows)<=8:raise ComputeError('Invalid bindings')
    for row in rows:
        m=re.fullmatch(r'([A-Za-z][A-Za-z0-9_]{0,11})\s*=\s*('+_ADVANCED_NUMBER+r')\s+(\S+)',row.strip())
        if not m or m[1] in bindings or m[1] in {'pi','e'}:raise ComputeError('Invalid quantity')
        scale,dims=_scalar_units(m[3]);bindings[m[1]]=(_nonzero_product(_quantity_literal(m[2]),scale),dims)
    # Explicit products/quotients of scalar quantities, numeric coefficients,
    # integer powers. No addition of quantities, offset temperatures or guesses.
    expression=re.sub(r'\s*([*/^])\s*',r'\1',expression.strip());pos=0;sign=1;used=set();dims=[0]*6;product=1.;count=0
    while pos<len(expression):
        m=_FACTOR.match(expression,pos)
        count+=1
        if not m or count>12:raise ComputeError('Unsupported quantity expression')
        base,p=m[1],sign*int(m[2] or 1)
        if abs(p)>6:raise ComputeError('Unsupported power')
        if base in bindings:
            value,dim=bindings[base];used.add(base)
            for i in range(6):dims[i]+=p*dim[i]
        elif _SIGNED_LITERAL.fullmatch(base):value=_quantity_literal(base)
        elif base in ('pi','e'):value=math.pi if base=='pi' else math.e
        else:raise ComputeError('Unbound quantity')
        if value==0 and p<=0:raise ComputeError('Division by zero')
        factor=_scalar_bound(math.pow(value,p))
        if value and not factor:raise ComputeError('Power underflow')
        product=_nonzero_product(product,factor);pos=m.end()
        if pos==len(expression):break
        op=expression[pos];pos+=1
        if op not in '*/' or pos==len(expression):raise ComputeError('Unsupported quantity expression')
        sign=-1 if op=='/' else 1
    if not count or used!=set(bindings):raise ComputeError('Missing or unused quantity')
    scale,out_dims=_scalar_units(target)
    if dims!=out_dims:return {'status':'incompatible','advanced':True}
    val=_scalar_bound(product/scale)
    if product and not val:raise ComputeError('Output underflow')
    return {'status':'ok','advanced':True,'method':'quantity','value':val,'unit':target}

def question_advanced_extension(question, *, strict=False):
    if not advanced_request(question):return None
    q=_advanced_normal(question)
    try:
        if len(q)>180:raise ComputeError('Request too long')
        m=_QUANTITY_FORMULA.fullmatch(q)
        if m:return _quantity_formula(m)
        m=_DERIVATIVE.fullmatch(q)
        if m:
            x=_alg_literal(m[2]);h=1e-4*max(1,abs(x))
            if abs(x)>10000:raise ComputeError('Point outside domain')
            ys=_bounded_calculus(m[1],[x-2*h,x-h,x-h/2,x,x+h/2,x+h,x+2*h],strict=strict);a,b,c,d,e,f,g=ys
            # Second-order one-sided estimates also reject common cusps.
            left=(3*d-4*b+a)/(2*h);right=(-3*d+4*f-g)/(2*h);coarse=(f-b)/(2*h);fine=(e-c)/h
            if max(abs(left-fine),abs(right-fine),abs(coarse-fine))>1e-4*max(1,abs(fine)):raise ComputeError('Unstable derivative')
            return {'status':'ok','advanced':True,'method':'derivative','value':_scalar_bound(fine)}
        m=_INTEGRAL.fullmatch(q)
        if not m:raise ComputeError('Explicit finite limits required')
        a,b=_alg_literal(m[2]),_alg_literal(m[3]);delta=b-a
        if max(abs(a),abs(b))>10000 or abs(delta)<1e-8:raise ComputeError('Unsupported interval')
        y=_bounded_calculus(m[1],[a+delta*i/128 for i in range(129)],strict=strict)
        # Staggered probes reject a range of aliasing and hidden-pole cases.
        # This is a heuristic, not proof of smoothness or a guaranteed error.
        indices=range(0,128,7);offset=.371
        probes=_bounded_calculus(m[1],[a+delta*(i+offset)/128 for i in indices],strict=strict)
        scale=max(1.,max(abs(z) for z in y))
        if any(abs(z-((1-offset)*y[i]+offset*y[i+1]))>.005*scale for i,z in zip(indices,probes)):raise ComputeError('Unresolved variation between samples')
        def simpson(v):return delta/(3*(len(v)-1))*math.fsum(x*(1 if i in (0,len(v)-1) else 4 if i%2 else 2) for i,x in enumerate(v))
        coarse,fine=simpson(y[::2]),simpson(y)
        if abs(fine-coarse)>1e-4*max(1,abs(fine)):raise ComputeError('Unstable integral')
        return {'status':'ok','advanced':True,'method':'integral','value':_scalar_bound(fine)}
    except (ComputeError,ValueError,ArithmeticError,OverflowError,ImportError,TypeError,RuntimeError,KeyError):return {'status':'unsupported','advanced':True}

def advanced_message(result):
    if result['status']=='restricted':return 'Advanced calculation tutoring requires current Plus access. Basic calculations remain available.'
    if result['status']=='incompatible':return 'The supplied quantities do not match the requested output dimensions. No result is assumed.'
    if result['status']!='ok':return 'Unable to resolve this bounded calculation. Provide explicit real expression and point or finite limits, or a product of quantities with a target unit. No result is assumed.'
    value=f"{result['value']:.8g}"
    if result['method']=='quantity':return f"Approximate result: {value} {result['unit']}. Converted supplied quantities to SI, evaluated the explicit product and converted to the requested unit. Dimensions match; the formula and physical assumptions are not independently established."
    method='central difference with one-sided and refinement checks' if result['method']=='derivative' else 'composite Simpson sampling at 64 and 128 intervals'
    return f'Approximate result: {value}. Used {method}. Assumes a smooth real function over the sampled domain, angles in radians. Agreement of samples is not a symbolic proof or guaranteed error bound.'

# M38A: independently compare explicit claims using the same bounded adapter.
# A numerical check establishes neither a physical law nor the relevance of a
# model-selected setup. No model code, implicit assumptions or invented inputs.
_VERIFY_PREFIX = re.compile(r'^verify\b', re.I)
_VERIFY_ROOT = re.compile(r'^verify root x\s*=\s*('+_SIGNED_LITERAL.pattern+r')\s+in\s+(.+?)\s*=\s*(.+)$', re.I)
_VERIFY_VALUE = re.compile(r'^verify\s+(.+?)\s*;\s*result\s*:\s*('+_SIGNED_LITERAL.pattern+r')(?:\s+(\S+))?$', re.I)

def verification_request(question):
    return type(question) is str and bool(_VERIFY_PREFIX.match(question.strip()) and (re.match(r'^verify root\b',question.strip(),re.I) or re.search(r';\s*result\s*:',question,re.I)))

def _close_claim(a,b):
    # Relative comparison, no absolute floor that could certify a tiny wrong result.
    return a==b or abs(a-b)<=1e-6*max(abs(a),abs(b))

def checkable_calculation(request):
    """Existing scalar domain only, no nested verification or arbitrary dispatch."""
    if type(request) is not str or len(request)>180 or _VERIFY_PREFIX.match(request.strip()):return None
    r=question_advanced_extension(request,strict=True) or question_algebra_extension(request) or question_scalar_extension(request,strict=True)
    if r is not None:return r
    expression=question_expression(request)
    if expression is None:return None
    return {'status':'ok','value':float(evaluate_compiled(re.sub(r'^(?:calculate|compute|evaluate|what is)\s+','',request.strip(),flags=re.I).rstrip('?').strip(),strict=True))}

def question_verification(question, *, plus):
    if not verification_request(question):return None
    def result(status,**fields):return {'verification':True,'status':status,**fields}
    if plus is not True:return result('restricted')
    q=_advanced_normal(question)
    if len(q)>300:return result('unsupported')
    try:
        root=_VERIFY_ROOT.fullmatch(q)
        if root:
            x=_quantity_literal(root[1]);left,right=root[2],root[3]
            if abs(x)>1e12:raise ComputeError('Root outside supported range')
            def substitute(candidate):
                # Evaluate both original sides before simplification; reject
                # invalid roots, including a masked undefined intermediate.
                a,b=(float(evaluate_compiled(side,x=candidate,strict=True)) for side in (left,right))
                residual=_scalar_bound(a-b);scale=max(abs(a),abs(b))
                try:
                    terms=[abs(c*candidate**i) for side in (left,right) for i,c in enumerate(_poly(side))]
                    scale=max(scale,math.fsum(terms))
                except (ComputeError,ArithmeticError):pass
                return residual==0 or abs(residual)<=1e-8*scale,a,b,residual
            match,a,b,residual=substitute(x)
            candidates=[]
            if not match:
                # Reuse the existing bounded polynomial solver; do not offer
                # any alternative until it satisfies the original equation.
                solved=question_algebra_extension('solve '+left+'='+right)
                if solved and solved.get('kind')=='roots':
                    for v in solved['values'][:2]:
                        if abs(v)>1e12:continue
                        try:
                            if substitute(v)[0]:candidates.append(v)
                        except (ComputeError,ArithmeticError):pass
            return result('match' if match else 'mismatch',method='root',left=a,right=b,residual=residual,root=x,candidates=candidates)
        m=_VERIFY_VALUE.fullmatch(q)
        if not m:raise ComputeError('Explicit verification request required')
        r=checkable_calculation(m[1]);claim=_quantity_literal(m[2]);unit=m[3]
        if r is None:raise ComputeError('Unsupported calculation')
        if r['status']=='incompatible':return result('incompatible')
        if r['status']!='ok' or 'value' not in r:raise ComputeError('Unsupported scalar claim')
        expected=float(r['value']);expected_unit=r.get('unit')
        if bool(unit)!=bool(expected_unit):return result('incompatible',value=expected,unit=expected_unit)
        if unit:
            s,d=_scalar_units(unit);t,td=_scalar_units(expected_unit)
            if d!=td:return result('incompatible',value=expected,unit=expected_unit)
            claim=_nonzero_product(claim,s/t)
        return result('match' if _close_claim(expected,claim) else 'mismatch',method='value',value=expected,unit=expected_unit)
    except (ValueError,ArithmeticError,TypeError,RecursionError):return result('unsupported')

def verification_message(r):
    if r['status']=='restricted':return 'Advanced calculation tutoring requires current Plus access. Basic calculations remain available.'
    if r['status']=='unsupported':return 'Unable to verify this claim in the bounded real numerical domain. Check the original equation, explicit operands and units. No result is assumed.'
    fmt=lambda x:display(Decimal(str(x)))
    if r['status']=='incompatible':
        correction=(' Independently calculated value: '+fmt(r['value'])+(' '+r['unit'] if r.get('unit') else '')+'.') if 'value' in r else ''
        return 'Unit or dimensional mismatch; the supplied claim is not established.'+correction+' Formula applicability and assumptions are not independently established.'
    if r.get('method')=='root':
        return ('Candidate agrees with' if r['status']=='match' else 'Candidate contradicts')+' the original equation on numerical substitution: left = '+fmt(r['left'])+', right = '+fmt(r['right'])+', residual = '+fmt(r['residual'])+'.'+(' Rechecked polynomial candidates: x = '+', '.join(fmt(v) for v in r['candidates'])+'.' if r.get('candidates') else '')+' This is a bounded approximate substitution check, not proof of all roots or physical admissibility.'
    return ('Claim agrees with' if r['status']=='match' else 'Claim disagrees with')+' the independent approximate calculation: '+fmt(r['value'])+(' '+r['unit'] if r.get('unit') else '')+'. Only the explicit computation and supported dimensions were checked; formula applicability and assumptions are not independently established.'

# M52B: bounded explicit-premise composition inside the existing Logical AI
# computation adapter. Synthetic source tests only; not a chat routing surface.
_REASON_LITERAL = re.compile(r'!?[a-z][a-z0-9_]{0,47}\Z', re.ASCII)
_REASON_ID = re.compile(r'[a-z][a-z0-9_]{0,47}\Z', re.ASCII)


def compose_premises(facts, rules, query, *, assumptions=None):
    """Forward-chain signed atomic propositions, without closed-world negation.

    Facts are supplied premises, not verified real-world facts. Rules are
    supplied implications, not discovered causal relationships. Hypothetical
    replacements affect only base premises; consequences are recomputed.
    Return one trace witness per proposition, never an invented fact.
    """
    def valid(s, pattern):
        return type(s) is str and pattern.fullmatch(s) is not None
    def opposite(s):
        return s[1:] if s.startswith('!') else '!'+s
    def unsupported():
        return {'status':'unsupported','reason':'invalid_or_out_of_bounds'}
    if assumptions is None:
        assumptions = []
    if (not valid(query,_REASON_LITERAL) or type(facts) is not list or len(facts)>64
            or type(rules) is not list or len(rules)>64 or type(assumptions) is not list
            or len(assumptions)>16):
        return unsupported()
    if any(not valid(x,_REASON_LITERAL) for x in facts+assumptions):
        return unsupported()
    if len(set(assumptions))!=len(assumptions) or any(opposite(x) in assumptions for x in assumptions):
        return unsupported()
    ids=set(); atoms={x.lstrip('!') for x in facts+assumptions+[query]}
    for r in rules:
        if (type(r) is not dict or set(r)!={'id','if','then'} or not valid(r['id'],_REASON_ID)
                or r['id'] in ids or type(r['if']) is not list or not 1<=len(r['if'])<=8
                or any(not valid(x,_REASON_LITERAL) for x in r['if'])
                or not valid(r['then'],_REASON_LITERAL)):
            return unsupported()
        if len(set(r['if']))!=len(r['if']):
            return unsupported()
        ids.add(r['id']); atoms.update(x.lstrip('!') for x in r['if']+[r['then']])
    if len(atoms)>128:
        return unsupported()
    # Remove both signs of hypothetical atoms before inserting the assumptions.
    replaced={x.lstrip('!') for x in assumptions}
    known={x:{'literal':x,'kind':'premise','parents':[]} for x in sorted(set(facts)) if x.lstrip('!') not in replaced}
    for x in sorted(assumptions):
        known[x]={'literal':x,'kind':'assumption','parents':[]}
    ordered=sorted(rules,key=lambda r:r['id'])
    # Monotone finite closure: at most 2 * 128 signed atoms; no arbitrary code.
    for _ in range(257):
        changed=False
        for r in ordered:
            if r['then'] not in known and all(x in known for x in r['if']):
                known[r['then']]={'literal':r['then'],'kind':'implication','rule':r['id'],'parents':sorted(r['if'])}
                changed=True
        if not changed:
            break
    conflicts=sorted(x for x in known if not x.startswith('!') and opposite(x) in known)
    positive=query in known; negative=opposite(query) in known
    verdict='both' if positive and negative else 'supported' if positive else 'opposed' if negative else 'unknown'
    # Conservative: any inconsistent premises/consequences forbid a clean verdict.
    status='conflict' if conflicts else verdict
    trace=[]; seen=set()
    def witness(x):
        if x in seen or x not in known:return
        seen.add(x)
        for p in known[x]['parents']:witness(p)
        trace.append(known[x])
    witness(query); witness(opposite(query))
    missing=sorted({p for r in ordered if r['then'] in (query,opposite(query)) for p in r['if'] if p not in known})
    return {'status':status,'query_support':verdict,'query':query,'trace':trace,'conflicts':conflicts,
            'missing_direct_premises':missing,'assumptions':sorted(assumptions),
            'interpretation':'conditional_on_supplied_premises_and_rules'}


def compare_premise_scenarios(facts, rules, query, assumptions):
    """Recompute a hypothetical scenario; no claim of real-world causation."""
    base=compose_premises(facts,rules,query)
    scenario=compose_premises(facts,rules,query,assumptions=assumptions)
    if base['status']=='unsupported' or scenario['status']=='unsupported':
        return {'status':'unsupported','reason':'invalid_or_out_of_bounds'}
    return {'status':'comparison','baseline':base,'hypothetical':scenario,
            'changed':base['status']!=scenario['status'],
            'interpretation':'rule_based_hypothesis_not_causal_proof'}


# M52B: controlled academic premise language, not open-ended semantic parsing.
def parse_premise_question(text):
    """Parse explicit clauses; never infer facts or rules from free-form prose."""
    if type(text) is not str or len(text)>2400 or not text.isascii() or any(ord(c)<32 or ord(c)>126 for c in text):
        return None
    clauses=[x.strip() for x in text.strip().split(';')]
    if not 2<=len(clauses)<=82 or not clauses[0].lower().startswith('given '):
        return None
    def lit(s):
        s=s.strip().lower()
        if s.startswith('not '):s='!'+s[4:]
        s=s.replace(' ','_')
        return s if _REASON_LITERAL.fullmatch(s) else None
    def group(s):return [lit(x) for x in re.split(r'\s+and\s+|,\s*',s,flags=re.I)]
    facts=group(clauses[0][6:]);rules=[];assumptions=[];query=None;mode='deduce';have_assumptions=False
    for clause in clauses[1:]:
        if query is not None:return None
        m=re.fullmatch(r'if (.+?) then (.+)',clause,re.I)
        if m and not have_assumptions:
            rules.append({'id':f'r{len(rules)+1:02}','if':group(m[1]),'then':lit(m[2])});continue
        m=re.fullmatch(r'assume (.+)',clause,re.I)
        if m and not have_assumptions:
            assumptions=group(m[1]);have_assumptions=True;continue
        m=re.fullmatch(r'(does|compare) (.+?) follow\?',clause,re.I)
        if not m:return None
        query=lit(m[2]);mode='compare' if m[1].lower()=='compare' else 'deduce'
        if query is None:return None
    if query is None or (mode=='compare' and not have_assumptions):return None
    if compose_premises(facts,rules,query,assumptions=assumptions)['status']=='unsupported':return None
    return {'facts':facts,'rules':rules,'query':query,'assumptions':assumptions,'mode':mode}


def explain_premise_question(text):
    parsed=parse_premise_question(text)
    if parsed is None:return {'status':'unsupported','message':'Use explicit given, if/then and does ... follow? clauses. No premises were inferred.'}
    facts,rules,query,assumptions=(parsed[k] for k in ('facts','rules','query','assumptions'))
    def explain(r):
        show=lambda x: ('not ' if x.startswith('!') else '')+x.lstrip('!').replace('_',' ')
        if r['status']=='conflict':return 'The supplied premises or implications conflict: '+', '.join(map(show,r['conflicts']))+'. No clean conclusion follows.'
        sentences={'supported':f'Under the supplied premises and rules, the proposition “{show(query)}” follows.', 'opposed':f'Under the supplied premises and rules, the opposite of “{show(query)}” follows.', 'unknown':f'The supplied premises and rules do not establish whether “{show(query)}” follows.'}
        out=sentences[r['status']]
        for step in r['trace']:
            if step['kind']=='implication':out+=' From '+', '.join(map(show,step['parents']))+', rule '+step['rule']+' gives '+show(step['literal'])+'.'
        if r['assumptions']:out+=' Hypothetical assumptions: '+', '.join(map(show,r['assumptions']))+'.'
        if r['status']=='unknown' and r['missing_direct_premises']:out+=' Missing direct premises: '+', '.join(map(show,r['missing_direct_premises']))+'.'
        return out+' This is not independent factual or causal verification.'
    if parsed['mode']=='compare':
        r=compare_premise_scenarios(facts,rules,query,assumptions)
        return {**r,'message':'Baseline: '+explain(r['baseline'])+' Hypothetical: '+explain(r['hypothetical'])}
    r=compose_premises(facts,rules,query,assumptions=assumptions)
    return {**r,'message':explain(r)}


def compare_evidence_hypotheses(observations, hypotheses):
    """Compare explicit predictions against observations; not probabilities or proof.

    Unobserved predictions remain unknown. No conclusion of cause or induction
    beyond the sample is licensed. A contradiction in observations blocks ranking.
    """
    bad={'status':'unsupported','reason':'invalid_or_out_of_bounds'}
    if type(observations) is not list or len(observations)>64 or type(hypotheses) is not list or not 1<=len(hypotheses)<=16:return bad
    if any(type(x) is not str or not _REASON_LITERAL.fullmatch(x) for x in observations):return bad
    seen=set();rows=[];obs=set(observations)
    opp=lambda x:x[1:] if x.startswith('!') else '!'+x
    for h in hypotheses:
        if type(h) is not dict or set(h)!={'id','predictions'} or type(h['id']) is not str or not _REASON_ID.fullmatch(h['id']) or h['id'] in seen:return bad
        p=h['predictions']
        if type(p) is not list or not 1<=len(p)<=16 or any(type(x) is not str or not _REASON_LITERAL.fullmatch(x) for x in p) or len(set(p))!=len(p) or any(opp(x) in p for x in p):return bad
        seen.add(h['id']);rows.append({'id':h['id'],'matched':sorted(x for x in p if x in obs),'opposed':sorted(x for x in p if opp(x) in obs),'unknown':sorted(x for x in p if x not in obs and opp(x) not in obs)})
    if any(opp(x) in obs for x in obs):return {'status':'conflict','reason':'inconsistent_observations'}
    return {'status':'comparison','hypotheses':sorted(rows,key=lambda x:x['id']),'interpretation':'observed_prediction_alignment_only_not_causal_or_statistical_proof'}


# R307: source-free descriptive comparison and structural analogy. No inference
# about a population, causation or real-world similarity is licensed.
def compare_explicit_samples(left, right):
    if any(type(xs) is not list or not 1 <= len(xs) <= 12 or
           any(type(x) is not int or abs(x) > 1000000 for x in xs) for xs in (left, right)):
        return {'status': 'unsupported'}
    a,b=sum(left),sum(right); n,m=len(left),len(right)
    delta=a*m-b*n
    # Independent exact summation check, not rounded means.
    if a != sum(sorted(left)) or b != sum(sorted(right)):
        return {'status': 'unsupported'}
    return {'status':'comparison','left_sum':a,'right_sum':b,'left_n':n,'right_n':m,
            'difference_numerator':delta,'difference_denominator':n*m,
            'higher':'first' if delta>0 else 'second' if delta<0 else 'equal',
            'interpretation':'descriptive_sample_only_not_population_inference'}


def compare_explicit_analogy(left, right, mapping):
    """Compare directed relations under a supplied one-to-one mapping."""
    def valid_atom(x):return type(x) is str and re.fullmatch(r'[a-z][a-z0-9_]{0,23}',x) is not None
    def valid_pairs(xs):
        return (type(xs) is list and 1<=len(xs)<=12 and all(type(x) is list and len(x)==2 and
                all(valid_atom(a) for a in x) and x[0]!=x[1] for x in xs) and
                len({tuple(x) for x in xs})==len(xs))
    if not all(valid_pairs(xs) for xs in (left,right,mapping)):
        # Mapping a symbol to itself is permitted; validate it separately below.
        if not valid_pairs(left) or not valid_pairs(right) or type(mapping) is not list or not 1<=len(mapping)<=12 or any(type(x) is not list or len(x)!=2 or not all(valid_atom(a) for a in x) for x in mapping):return {'status':'unsupported'}
    lm={x[0] for x in mapping};rm={x[1] for x in mapping}
    if len(lm)!=len(mapping) or len(rm)!=len(mapping) or lm!={a for pair in left for a in pair} or rm!={a for pair in right for a in pair}:return {'status':'unsupported'}
    table=dict(mapping); projected={(table[a],table[b]) for a,b in left}; actual={tuple(x) for x in right}
    return {'status':'comparison','matched':[list(x) for x in sorted(projected&actual)],
            'unmatched':[list(x) for x in sorted(projected-actual)],'extra':[list(x) for x in sorted(actual-projected)],
            'interpretation':'supplied_relation_alignment_only_no_property_transfer'}


def compare_explicit_options(options, weights, minimums):
    """Rank only supplied benefit scores under explicit integer weights and floors."""
    if (type(options) is not dict or not 2<=len(options)<=6 or type(weights) is not list or
        not 1<=len(weights)<=6 or any(type(x) is not int or not 0<=x<=100 for x in weights) or not any(weights) or
        type(minimums) is not list or len(minimums)!=len(weights) or any(type(x) is not int or not -1000<=x<=1000 for x in minimums)):
        return {'status':'unsupported'}
    rows=[]
    for label, scores in options.items():
        if type(label) is not str or not re.fullmatch(r'[a-z][a-z0-9_]{0,15}',label) or type(scores) is not list or len(scores)!=len(weights) or any(type(x) is not int or not -1000<=x<=1000 for x in scores):return {'status':'unsupported'}
        failed=[i+1 for i,(x,f) in enumerate(zip(scores,minimums)) if x<f]
        terms=[a*b for a,b in zip(scores,weights)]
        rows.append({'id':label,'eligible':not failed,'failed_criteria':failed,'score':sum(terms)})
    eligible=[r for r in rows if r['eligible']];best=max((r['score'] for r in eligible),default=None)
    return {'status':'comparison','options':sorted(rows,key=lambda r:r['id']),'best':sorted(r['id'] for r in eligible if r['score']==best),'interpretation':'supplied_benefits_weights_and_constraints_only'}
