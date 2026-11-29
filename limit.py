"""LIMIT: bounded equation-driven feasibility analysis. Educational use only."""
import ast, math, json, copy, keyword
import numpy as np
from scipy.optimize import brentq
FUN={k:getattr(math,k) for k in ('sqrt','sin','cos','tan','exp','log','log10','fabs','atan','asin','acos')}
FUN.update(abs=abs,min=min,max=max)
OPS={ast.Add:lambda a,b:a+b,ast.Sub:lambda a,b:a-b,ast.Mult:lambda a,b:a*b,ast.Div:lambda a,b:a/b,ast.Pow:lambda a,b:a**b}
def expression(source, names):
    if not isinstance(source,str) or len(source)>4096: raise ValueError('Expression must be text of at most 4096 characters')
    try: tree=ast.parse(source,mode='eval').body
    except (SyntaxError,RecursionError) as e: raise ValueError('Invalid expression syntax') from e
    if sum(1 for _ in ast.walk(tree))>200: raise ValueError('Expression too complex')
    def build(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            v=float(n.value); return lambda e:v
        if isinstance(n,ast.Name) and n.id in names|{'pi','e'}: return lambda e:e[n.id]
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            a,b=build(n.left),build(n.right); op=OPS[type(n.op)]; return lambda e:op(a(e),b(e))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            a=build(n.operand); s=-1 if isinstance(n.op,ast.USub) else 1; return lambda e:s*a(e)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in FUN and not n.keywords:
            name=n.func.id; count=len(n.args)
            if (name in ('min','max') and count<2) or (name=='log' and count not in (1,2)) or (name not in ('min','max','log') and count!=1): raise ValueError('Wrong function arity: '+name)
            f=FUN[name]; args=[build(a) for a in n.args]; return lambda e:f(*(a(e) for a in args))
        raise ValueError('Unsupported expression or unknown variable: '+ast.unparse(n))
    return build(tree)
class Model:
    def __init__(self,spec):
        if not isinstance(spec,dict) or not isinstance(spec.get('parameters'),dict) or not isinstance(spec.get('equations'),dict) or not isinstance(spec.get('constraints'),list): raise ValueError('Model requires parameters, equations and constraints')
        if len(spec['parameters'])>64 or len(spec['equations'])>128 or len(spec['constraints'])>64: raise ValueError('Model size limit exceeded')
        if any(not isinstance(p,dict) or not {'min','value','max'}<=p.keys() for p in spec['parameters'].values()): raise ValueError('Each parameter requires min, value and max')
        if any(not isinstance(c,dict) or not {'label','lhs','rhs','op'}<=c.keys() or not isinstance(c['label'],str) or not c['label'].strip() for c in spec['constraints']): raise ValueError('Each constraint requires a nonempty label, lhs, rhs and op')
        spec=copy.deepcopy(spec); self.spec=spec; self.params=spec['parameters']; self.names=list(self.params); self.outputs=[]; self.constraints=[]
        if not self.names: raise ValueError('At least one parameter required')
        labels=[c['label'] for c in spec['constraints']]
        if len(set(labels))!=len(labels): raise ValueError('Constraint labels must be unique')
        for k,p in self.params.items():
            if not k.isidentifier() or keyword.iskeyword(k) or k in FUN or k in ('pi','e'): raise ValueError('Invalid parameter name '+k)
            lo,v,hi=map(float,(p['min'],p['value'],p['max']))
            if not all(map(math.isfinite,(lo,v,hi))) or not lo<=v<=hi or not math.isfinite(hi-lo): raise ValueError('Invalid bounds for '+k)
            p.update(min=lo,value=v,max=hi)
            if p.get('distribution','uniform') not in ('uniform','triangular','fixed'): raise ValueError('Invalid uncertainty distribution for '+k)
        names=set(self.names)
        for k,s in spec['equations'].items():
            if not k.isidentifier() or keyword.iskeyword(k) or k in names|set(FUN)|{'pi','e'}: raise ValueError('Duplicate or invalid output '+k)
            self.outputs.append((k,expression(s,names))); names.add(k)
        for c in spec['constraints']:
            if c['op'] not in ('<=','>='): raise ValueError('Expected <= or >=')
            scale=float(c.get('scale',1));
            if not math.isfinite(scale) or scale<=0: raise ValueError('Scale must be positive')
            self.constraints.append((c['label'],expression(c['lhs'],names),expression(c['rhs'],names),1 if c['op']=='<=' else -1,scale))
        if not self.constraints: raise ValueError('At least one constraint required')
        from dimensions import check
        self.dimensions=check(spec)
    def interval_partition(self,keys,budget=2047):
        from enclosure import IntervalModel
        return IntervalModel(self).partition(keys,budget)
    def objective_bounds(self,keys,objective,budget=2047,candidate=None):
        from enclosure import IntervalModel
        return IntervalModel(self).objective_bounds(keys,objective,budget,candidate)
    def evaluate(self,values=None):
        env={'pi':math.pi,'e':math.e,**{k:float(p['value']) for k,p in self.params.items()}}; 
        if values and not set(values)<=set(self.names): raise ValueError('Unknown parameter override')
        env.update({k:float(v) for k,v in (values or {}).items()})
        try:
            for k,f in self.outputs: env[k]=float(f(env))
            margins={k:float(sign*(b(env)-a(env))/scale) for k,a,b,sign,scale in self.constraints}
            if not all(map(math.isfinite,[*env.values(),*margins.values()])): raise ValueError('Nonfinite result')
            return {'status':'pass' if min(margins.values())>=0 else 'fail','outputs':{k:env[k] for k,_ in self.outputs},'margins':margins}
        except (ArithmeticError,ValueError,TypeError): return {'status':'invalid','outputs':{},'margins':{}}
    def verify_candidate(self,values,budget=2047):
        if not values or not set(values)<=set(self.names): raise ValueError('Choose valid design variables')
        spec=copy.deepcopy(self.spec)
        for k,v in values.items():
            p=spec['parameters'][k]; v=float(v)
            if not p['min']<=v<=p['max']: raise ValueError('Candidate outside declared range: '+k)
            p.update(min=v,max=v,value=v)
        m=Model(spec); uncertain=[k for k,p in m.params.items() if p['min']<p['max']]
        if uncertain: result=m.interval_partition(uncertain,budget)
        else: result=m.interval_partition(list(m.names),1)
        return result
    def sweep(self,x,y,n=61):
        if x==y or not 2<=n<=301 or any(self.params[k]['min']==self.params[k]['max'] for k in (x,y)): raise ValueError('Choose distinct axes and 2–301 points')
        xs=np.linspace(self.params[x]['min'],self.params[x]['max'],n); ys=np.linspace(self.params[y]['min'],self.params[y]['max'],n)
        z=np.array([[{'invalid':-1,'fail':0,'pass':1}[self.evaluate({x:a,y:b})['status']] for a in xs] for b in ys]); return xs,ys,z
    def boundaries(self,key,n=501):
        if not 2<=n<=100001: raise ValueError('Boundary samples must be 2–100001')
        p=self.params[key]; xs=np.linspace(p['min'],p['max'],n); roots=[]
        for label,*_ in self.constraints:
            def f(x): return self.evaluate({key:x})['margins'].get(label,float('nan'))
            vals=[f(x) for x in xs]
            for a,b,fa,fb in zip(xs[:-1],xs[1:],vals[:-1],vals[1:]):
                if not math.isfinite(fa) or not math.isfinite(fb): continue
                if fa==0 and fb!=0: roots.append((label,float(a)))
                elif fb==0 and fa!=0: roots.append((label,float(b)))
                elif (fa<0<fb) or (fb<0<fa):
                    try:
                        r=brentq(f,a,b); residual=f(r)
                        if math.isfinite(residual) and abs(residual)<1e-7: roots.append((label,r))
                    except (ValueError,RuntimeError): pass
        return sorted(set(roots),key=lambda t:t[1])
    def monte_carlo(self,n=10000,seed=42):
        if not 1<=n<=100000: raise ValueError('Sample count must be 1–100000')
        rng=np.random.default_rng(seed); samples={}
        for k,p in self.params.items():
            dist=p.get('distribution','uniform')
            if p['min']==p['max'] or dist=='fixed': samples[k]=np.full(n,p['value'])
            elif dist=='triangular': samples[k]=rng.triangular(p['min'],p['value'],p['max'],n)
            else: samples[k]=rng.uniform(p['min'],p['max'],n)
        counts=dict(pass_=0,fail=0,invalid=0); failures={c[0]:0 for c in self.constraints}
        for i in range(n):
            r=self.evaluate({k:float(a[i]) for k,a in samples.items()}); counts['pass_' if r['status']=='pass' else r['status']]+=1
            for k,v in r['margins'].items(): failures[k]+=v<0
        p=counts['pass_']/n; z=1.95996398454; d=1+z*z/n; center=(p+z*z/(2*n))/d; half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
        return {'counts':counts,'pass_fraction':p,'wilson_95':[max(0,center-half),min(1,center+half)],'violations':failures,'seed':seed,'distributions':{k:p.get('distribution','uniform') for k,p in self.params.items()}}
    def sensitivity(self):
        result={}
        for k,p in self.params.items():
            v=p['value']; h=(p['max']-p['min'])*1e-4
            a=max(p['min'],v-h); b=min(p['max'],v+h)
            if a==b: continue
            ra=self.evaluate({k:a}); rb=self.evaluate({k:b})
            if ra['status']!='invalid' and rb['status']!='invalid': result[k]={j:(rb['margins'][j]-ra['margins'][j])/(b-a)*(p['max']-p['min']) for j in ra['margins']}
        return result

    def inverse(self, keys, objective=None, seed=42):
        """Bounded heuristic search; validates candidate independently. No global guarantee."""
        from scipy.optimize import differential_evolution
        if not keys or len(set(keys))!=len(keys) or any(k not in self.params for k in keys):
            raise ValueError('Choose unique design parameters')
        bounds=[(float(self.params[k]['min']),float(self.params[k]['max'])) for k in keys]
        if objective is not None: expression(objective,set(self.names)|{k for k,_ in self.outputs})
        if all(a==b for a,b in bounds):
            values=dict(zip(keys,[a for a,b in bounds])); r=self.evaluate(values); answer={'parameters':values,'evaluation':r,'converged':True,'method':'fixed parameters','seed':seed}
            if objective is not None and r['status']=='pass':
                f=expression(objective,set(self.names)|{k for k,_ in self.outputs}); env={'pi':math.pi,'e':math.e,**{k:p['value'] for k,p in self.params.items()},**values,**r['outputs']}
                try: v=float(f(env)); answer.update(objective=objective,objective_value=v if math.isfinite(v) else None)
                except (ArithmeticError,TypeError,ValueError): answer.update(objective=objective,objective_value=None)
            return answer
        def result(x): return self.evaluate(dict(zip(keys,map(float,x))))
        def cost(x):
            r=result(x)
            return -min(r['margins'].values()) if r['status']!='invalid' else 1e100
        opt=differential_evolution(cost,bounds,seed=seed,maxiter=300,tol=1e-9,polish=True)
        values=dict(zip(keys,map(float,opt.x))); r=result(opt.x)
        answer={'parameters':values,'evaluation':r,'converged':bool(opt.success),'method':'differential evolution, maximize minimum normalized margin','seed':seed}
        if objective is not None and r['status']=='pass':
            from scipy.optimize import minimize
            f=expression(objective,set(self.names)|{k for k,_ in self.outputs})
            def target(x):
                rr=result(x)
                if rr['status']=='invalid': return 1e100
                env={'pi':math.pi,'e':math.e,**{k:float(p['value']) for k,p in self.params.items()},**dict(zip(keys,x)),**rr['outputs']}
                try:
                    v=float(f(env)); return v if math.isfinite(v) else 1e100
                except (ArithmeticError,ValueError,TypeError): return 1e100
            def margins(x):
                rr=result(x); return list(rr['margins'].values()) if rr['status']!='invalid' else [-1e10]*len(self.constraints)
            opt2=minimize(target,opt.x,bounds=bounds,constraints=[{'type':'ineq','fun':margins}],method='SLSQP',options={'maxiter':300,'ftol':1e-12})
            candidate=np.array(opt2.x, dtype=float)
            rr=result(candidate)
            if rr['status']!='pass':
                for fraction in (1e-12,1e-10,1e-8,1e-6,1e-4,.01,.1):
                    candidate=(1-fraction)*opt2.x+fraction*opt.x
                    rr=result(candidate)
                    if rr['status']=='pass': break
            if rr['status']=='pass' and target(candidate)<=target(opt.x):
                answer.update(parameters=dict(zip(keys,map(float,candidate))),evaluation=rr)
                optx=candidate
            else: optx=opt.x
            answer.update(objective=objective,objective_value=target(optx),objective_converged=bool(opt2.success),method='feasible margin search followed by local constrained optimization')
        return answer
