"""Headless LIMIT interface: all reports include model inputs and assumptions."""
import argparse,json,sys,csv
from pathlib import Path
from limit import Model
from models import MODELS

def analysis(model,x,y,n=81,samples=5000,budget=2047,seed=42):
    axes=[x] if x==y else [x,y]
    result={'model':model.spec,'dimensions':model.dimensions,'nominal':model.evaluate(),'boundary_axes':{k:model.boundaries(k) for k in axes},'uncertainty':model.monte_carlo(samples,seed),'sensitivity':model.sensitivity(),'interval':model.interval_partition(axes,budget)}
    if len(axes)==2 and all(model.params[k]['min']<model.params[k]['max'] for k in axes):
        xs,ys,z=model.sweep(x,y,n); result['grid']={'x_name':x,'y_name':y,'x':xs.tolist(),'y':ys.tolist(),'status':z.tolist()}
    return result

def inverse(model,keys,objective=None,budget=2047,seed=42):
    r=model.inverse(keys,objective,seed); result={'model':model.spec,'dimensions':model.dimensions,'inverse':r}
    if objective:
        b=model.objective_bounds(keys,objective,budget,r['parameters']); result['objective_bounds']=b
        if b['candidate'] is not None and (r['evaluation']['status']!='pass' or r.get('objective_value') is None or b['upper_bound']<r['objective_value']):
            r.update(parameters=b['candidate'],evaluation=model.evaluate(b['candidate']),objective=objective,objective_value=b['upper_bound'],method='interval subdivision candidate improved heuristic',converged=False,objective_converged=False)
    if r['evaluation']['status']=='pass': result['candidate_uncertainty']=model.verify_candidate(r['parameters'],budget)
    return result

def export_csv(result,path):
    if 'grid' not in result: raise ValueError('No two-dimensional grid in report')
    g=result['grid']; labels={-1:'invalid',0:'fail',1:'pass'}
    with open(path,'w',newline='',encoding='utf-8') as f:
        w=csv.writer(f); w.writerow([g['x_name'],g['y_name'],'status'])
        for y,row in zip(g['y'],g['status']):
            for x,z in zip(g['x'],row): w.writerow([x,y,labels[z]])

def main(argv=None):
    p=argparse.ArgumentParser(description='LIMIT numerical feasibility and inverse design. Educational use only.')
    p.add_argument('--list',action='store_true'); source=p.add_mutually_exclusive_group(); source.add_argument('--preset',choices=list(MODELS)); source.add_argument('--model',type=Path); p.add_argument('--axes',nargs='+'); p.add_argument('--inverse',nargs='+',metavar='PARAM'); p.add_argument('--objective'); p.add_argument('--samples',type=int,default=5000); p.add_argument('--grid',type=int,default=81); p.add_argument('--budget',type=int,default=2047); p.add_argument('--seed',type=int,default=42); p.add_argument('--output',type=Path); p.add_argument('--csv',type=Path); a=p.parse_args(argv)
    if a.list: print('\n'.join(MODELS)); return 0
    try:
        m=Model(json.loads(a.model.read_text(encoding='utf-8')) if a.model else MODELS[a.preset or next(iter(MODELS))]); keys=[k for k in m.names if m.params[k]['min']<m.params[k]['max']] or m.names
        if a.inverse: r=inverse(m,a.inverse,a.objective,a.budget,a.seed)
        else:
            axes=a.axes or keys[:2]
            if not 1<=len(axes)<=2 or any(k not in m.names for k in axes): raise ValueError('Choose one or two valid axes')
            r=analysis(m,axes[0],axes[-1],a.grid,a.samples,a.budget,a.seed)
        encoded=json.dumps(r,indent=2,allow_nan=False)
        if a.output: a.output.write_text(encoded,encoding='utf-8')
        else: print(encoded)
        if a.csv: export_csv(r,a.csv)
        return 0
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError) as e: print('LIMIT:',e,file=sys.stderr); return 2
if __name__=='__main__': raise SystemExit(main())
