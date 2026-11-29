"""Adaptive interval screening of explicit models. Unresolved boxes are never passed."""
import ast, math, heapq, itertools
from collections import deque
from fractions import Fraction
from mpmath import iv

def bounds(v):
    a,b=float(v.a),float(v.b)
    if not math.isfinite(a) or not math.isfinite(b): raise ValueError('Nonfinite enclosure')
    return (0. if v.a==0 else math.nextafter(a,-math.inf), 0. if v.b==0 else math.nextafter(b,math.inf))

def compile_iv(source):
    def build(n):
        if isinstance(n,ast.Constant):
            v=iv.mpf(float(n.value)); return lambda e:v
        if isinstance(n,ast.Name): return lambda e:e[n.id]
        if isinstance(n,ast.UnaryOp):
            f=build(n.operand); return (lambda e:-f(e)) if isinstance(n.op,ast.USub) else f
        if isinstance(n,ast.BinOp):
            a,b=build(n.left),build(n.right)
            if isinstance(n.op,ast.Add): return lambda e:a(e)+b(e)
            if isinstance(n.op,ast.Sub): return lambda e:a(e)-b(e)
            if isinstance(n.op,ast.Mult): return lambda e:a(e)*b(e)
            if isinstance(n.op,ast.Div): return lambda e:a(e)/b(e)
            if isinstance(n.op,ast.Pow): return lambda e:a(e)**b(e)
        if isinstance(n,ast.Call):
            fs=[build(a) for a in n.args]; name=n.func.id
            if name in ('abs','fabs'): return lambda e:abs(fs[0](e))
            if name in ('min','max'):
                def fn(e):
                    vs=[bounds(f(e)) for f in fs]; op=min if name=='min' else max
                    return iv.mpf([op(a for a,b in vs),op(b for a,b in vs)])
                return fn
            if name in ('sqrt','sin','cos','tan','exp','log','log10'):
                return lambda e:getattr(iv,name)(*(f(e) for f in fs))
        def unsupported(e): raise ValueError('Unsupported interval expression')
        return unsupported
    return build(ast.parse(source,mode='eval').body)

class IntervalModel:
    def __init__(self,model):
        self.model=model; s=model.spec
        self.outputs=[(k,compile_iv(v)) for k,v in s['equations'].items()]
        self.constraints=[(c['label'],compile_iv(c['lhs']),compile_iv(c['rhs']),1 if c['op']=='<=' else -1,float(c.get('scale',1))) for c in s['constraints']]
    def evaluate(self,box,objective=None):
        try:
            env={'pi':iv.mpf(math.pi),'e':iv.mpf(math.e),**{k:iv.mpf(list(box.get(k,(p['value'],p['value'])))) for k,p in self.model.params.items()}}
            for k,f in self.outputs: env[k]=f(env); bounds(env[k])
            margins={k:bounds(sign*(b(env)-a(env))/scale) for k,a,b,sign,scale in self.constraints}
            ob=bounds(objective(env)) if objective else None
            status='excluded' if any(b<0 for a,b in margins.values()) else 'enclosed_pass' if all(a>=0 for a,b in margins.values()) else 'unresolved'
            return status,margins,ob
        except (ArithmeticError,ValueError,TypeError,AttributeError): return 'unresolved',{},None

    def partition(self,keys,budget=2047):
        if not keys or len(set(keys))!=len(keys) or any(k not in self.model.params for k in keys): raise ValueError('Invalid interval axes')
        if type(budget)!=int or not 1<=budget<=20001: raise ValueError('Budget must be 1–20001')
        init={k:(self.model.params[k]['min'],self.model.params[k]['max']) for k in keys}
        widths={k:b-a for k,(a,b) in init.items()}; stack=deque([(init,Fraction(1))]); counts=dict(enclosed_pass=0,excluded=0,unresolved=0); volume={k:Fraction(0) for k in counts}; evaluated=0; leaves=[]
        while stack:
            box,weight=stack.popleft(); state,_,_=self.evaluate(box); evaluated+=1
            key=max(keys,key=lambda k:(box[k][1]-box[k][0])/widths[k] if widths[k] else 0); a,b=box[key]; mid=a+(b-a)/2
            if state=='unresolved' and a<mid<b and evaluated+len(stack)+2<=budget:
                fraction=(Fraction(mid)-Fraction(a))/(Fraction(b)-Fraction(a))
                stack.extend([({**box,key:(a,mid)},weight*fraction),({**box,key:(mid,b)},weight*(1-fraction))])
            else:
                counts[state]+=1; volume[state]+=weight; leaves.append({'bounds':box,'status':state})
        lo=volume['enclosed_pass']; hi=lo+volume['unresolved']; lower=float(lo); upper=float(hi)
        if Fraction(lower)>lo: lower=math.nextafter(lower,-math.inf)
        if Fraction(upper)<hi: upper=math.nextafter(upper,math.inf)
        return {'evaluations':evaluated,'counts':counts,'relative_volume':{k:float(v) for k,v in volume.items()},'pass_volume_bounds':[lower,upper],'leaves':leaves,'scope':'Selected box axes; all other parameters nominal. Numerical enclosures, not formal certification.'}

    def objective_bounds(self,keys,objective,budget=2047,candidate=None):
        # Best-first box subdivision; unresolved objective domains give no lower bound.
        if not keys or len(set(keys))!=len(keys) or any(k not in self.model.params for k in keys): raise ValueError('Invalid design axes')
        if type(budget)!=int or not 1<=budget<=20001: raise ValueError('Budget must be 1–20001')
        fn=compile_iv(objective); init={k:(self.model.params[k]['min'],self.model.params[k]['max']) for k in keys}; widths={k:b-a for k,(a,b) in init.items()}
        serial=itertools.count(); heap=[]; evaluated=0; frozen=[]; incumbent=None
        from limit import expression
        scalar=expression(objective,set(self.model.names)|{k for k,_ in self.model.outputs})
        def witness(values):
            nonlocal incumbent
            r=self.model.evaluate(values)
            if r['status']!='pass': return
            env={'pi':math.pi,'e':math.e,**{k:p['value'] for k,p in self.model.params.items()},**values,**r['outputs']}
            try: value=float(scalar(env))
            except (ArithmeticError,TypeError,ValueError): return
            if math.isfinite(value) and (incumbent is None or value<incumbent[0]): incumbent=(value,dict(values))
        if candidate and set(candidate)==set(keys) and all(init[k][0]<=v<=init[k][1] for k,v in candidate.items()): witness(candidate)
        def add(box):
            nonlocal evaluated
            state,_,ob=self.evaluate(box,fn); evaluated+=1
            if state=='excluded': return
            witness({k:a+(b-a)/2 for k,(a,b) in box.items()})
            low=ob[0] if ob else -math.inf
            heapq.heappush(heap,(low,next(serial),box))
        add(init)
        while heap and evaluated+2<=budget:
            low,_,box=heapq.heappop(heap)
            if incumbent and low>=incumbent[0]: continue
            key=max(keys,key=lambda k:(box[k][1]-box[k][0])/widths[k] if widths[k] else 0); a,b=box[key]; mid=a+(b-a)/2
            if not a<mid<b: frozen.append(low); continue
            add({**box,key:(a,mid)}); add({**box,key:(mid,b)})
        lows=[h[0] for h in heap]+frozen+([incumbent[0]] if incumbent else [])
        lower=min(lows,default=math.inf); upper=incumbent[0] if incumbent else None
        return {'evaluations':evaluated,'lower_bound':lower if math.isfinite(lower) else None,'upper_bound':upper,'candidate':incumbent[1] if incumbent else None,'gap':max(0.,upper-lower) if upper is not None and math.isfinite(lower) else None,'status':'candidate_found' if incumbent else 'no_candidate_found','scope':'Numerical interval estimate; no formal global certificate.'}
