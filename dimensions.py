"""Dimension algebra for SI-valued expressions. No implicit unit conversions."""
import ast
from fractions import Fraction as F
ZERO=(F(0),)*7

def base(i): return tuple(F(j==i) for j in range(7))
def add(a,b): return tuple(x+y for x,y in zip(a,b))
def mul(a,k): return tuple(x*k for x in a)
U=dict(zip(('kg','m','s','A','K','mol','cd'),map(base,range(7))))
U.update(rad=ZERO,one=ZERO)
U['Hz']=mul(U['s'],-1)
U['N']=add(add(U['kg'],U['m']),mul(U['s'],-2))
U['Pa']=add(U['N'],mul(U['m'],-2)); U['J']=add(U['N'],U['m']); U['W']=add(U['J'],mul(U['s'],-1)); U['V']=add(U['W'],mul(U['A'],-1)); U['ohm']=add(U['V'],mul(U['A'],-1)); U['C']=add(U['A'],U['s']); U['F']=add(U['C'],mul(U['V'],-1)); U['H']=add(add(U['V'],U['s']),mul(U['A'],-1))

def constant(n):
    if isinstance(n,ast.Constant) and type(n.value) in (int,float): return F(str(n.value))
    if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)): return (-1 if isinstance(n.op,ast.USub) else 1)*constant(n.operand)
    if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div): return constant(n.left)/constant(n.right)
    raise ValueError('A dimensional power requires a literal rational exponent')

def dim_expr(source,env):
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float): return ZERO
        if isinstance(n,ast.Name) and n.id in env: return env[n.id]
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)): return walk(n.operand)
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left),walk(n.right)
            if isinstance(n.op,(ast.Add,ast.Sub)):
                if a!=b: raise ValueError('Addition/subtraction requires matching dimensions')
                return a
            if isinstance(n.op,ast.Mult): return add(a,b)
            if isinstance(n.op,ast.Div): return add(a,mul(b,-1))
            if isinstance(n.op,ast.Pow):
                if b!=ZERO: raise ValueError('Exponent must be dimensionless')
                return ZERO if a==ZERO else mul(a,constant(n.right))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name):
            name=n.func.id; args=[walk(a) for a in n.args]
            if name in ('min','max','abs','fabs') and args and all(a==args[0] for a in args): return args[0]
            if name=='sqrt' and len(args)==1: return mul(args[0],F(1,2))
            if name in ('sin','cos','tan','exp','log','log10','atan','asin','acos') and args and all(a==ZERO for a in args): return ZERO
            raise ValueError('Invalid dimensional arguments to '+name)
        raise ValueError('Unknown unit or dimension expression: '+ast.unparse(n))
    return walk(ast.parse(source,mode='eval').body)

def unit(s):
    if not isinstance(s,str) or len(s)>120: raise ValueError('Invalid unit declaration')
    def walk(n):
        if isinstance(n,ast.Name) and n.id in U: return U[n.id]
        if isinstance(n,ast.Constant) and type(n.value) in (int,float) and n.value==1: return ZERO
        if isinstance(n,ast.BinOp):
            if isinstance(n.op,ast.Pow): return mul(walk(n.left),constant(n.right))
            if isinstance(n.op,ast.Mult): return add(walk(n.left),walk(n.right))
            if isinstance(n.op,ast.Div): return add(walk(n.left),mul(walk(n.right),-1))
        raise ValueError('Use coherent SI units, without numerical scale factors or prefixes')
    try: return walk(ast.parse(s,mode='eval').body)
    except SyntaxError as e: raise ValueError('Invalid unit syntax') from e
def describe(d): return ' '.join(f'{k}^{v}' if v!=1 else k for k,v in zip(('kg','m','s','A','K','mol','cd'),d) if v) or '1'

def check(spec):
    if not any('unit' in p for p in spec['parameters'].values()): return {'status':'unchecked','reason':'No unit declarations; dimension consistency has not been checked.'}
    env={'pi':ZERO,'e':ZERO}
    for k,p in spec['parameters'].items():
        if 'unit' not in p: raise ValueError('Missing SI unit for '+k)
        try: env[k]=unit(p['unit'])
        except ValueError as e: raise ValueError(f'Parameter {k}: {e}') from e
    for k,s in spec['equations'].items():
        try: env[k]=dim_expr(s,env)
        except ValueError as e: raise ValueError(f'Equation {k}: {e}') from e
    for c in spec['constraints']:
        a=dim_expr(c['lhs'],env); b=dim_expr(c['rhs'],env)
        if 'rhs_unit' in c:
            if not isinstance(ast.parse(c['rhs'],mode='eval').body,(ast.Constant,ast.UnaryOp)): raise ValueError('rhs_unit is only for a literal numeric limit')
            constant(ast.parse(c['rhs'],mode='eval').body); b=unit(c['rhs_unit'])
        if a!=b: raise ValueError(f"Constraint {c['label']}: {describe(a)} vs {describe(b)}")
    return {'status':'checked','outputs':{k:describe(env[k]) for k in spec['equations']},'note':'SI values only; scales have the constraint dimension. No affine conversion or physical validation.'}
