import unittest, math, copy, tempfile, json, csv, subprocess, sys, random
from pathlib import Path
from limit import Model
from models import MODELS,p,c
from dimensions import unit
from enclosure import IntervalModel
from cli import analysis, inverse, export_csv

def model(lo=-3,hi=3,expr='x**2',limit='1'):
    return Model(dict(parameters={'x':p((lo+hi)/2,lo,hi)},equations={'y':expr},constraints=[c('limit','y',limit)]))

class Dimensions(unittest.TestCase):
    def test_presets(self):
        for name,s in MODELS.items():
            with self.subTest(name=name):self.assertEqual(Model(s).dimensions['status'],'checked')
    def test_add_mismatch(self):
        s=copy.deepcopy(MODELS['Ideal spring (Hooke law)']);s['equations']['x']='F+k';self.assertRaisesRegex(ValueError,'matching dimensions',Model,s)
    def test_limit_mismatch(self):
        s=copy.deepcopy(MODELS['Ideal spring (Hooke law)']);s['constraints'][0]['rhs_unit']='s';self.assertRaisesRegex(ValueError,'Constraint',Model,s)
    def test_partial_units(self):
        s=copy.deepcopy(MODELS['Ideal spring (Hooke law)']);del s['parameters']['k']['unit'];self.assertRaisesRegex(ValueError,'Missing SI unit',Model,s)
    def test_units(self):
        self.assertEqual(unit('V/A'),unit('ohm'));self.assertEqual(unit('N*m'),unit('J'));self.assertEqual(unit('(m**2)**(1/2)'),unit('m'));self.assertRaises(ValueError,unit,'1000*m')
    def test_dimensionless_log(self):
        s=copy.deepcopy(MODELS['Ideal spring (Hooke law)']);s['equations']['x']='log(F)';self.assertRaises(ValueError,Model,s)
    def test_legacy(self):self.assertEqual(model().dimensions['status'],'unchecked')

class IntervalTests(unittest.TestCase):
    def test_disk_analytic(self):
        m=Model(MODELS['Custom example']);a=m.interval_partition(['x','y'],511);b=m.interval_partition(['x','y'],4095);truth=math.pi/9
        for r in (a,b):
            lo,hi=r['pass_volume_bounds'];self.assertLessEqual(lo,truth);self.assertGreaterEqual(hi,truth);self.assertAlmostEqual(sum(r['relative_volume'].values()),1);self.assertLessEqual(r['evaluations'],4095)
        self.assertLess(b['pass_volume_bounds'][1]-b['pass_volume_bounds'][0],a['pass_volume_bounds'][1]-a['pass_volume_bounds'][0])
    def test_narrow_disconnected(self):
        m=model(0,1,'((x-0.12345)*(x-0.87654))**2','1e-9');r=m.interval_partition(['x'],4095);self.assertGreater(r['pass_volume_bounds'][0],0);self.assertLess(r['pass_volume_bounds'][1],.001)
    def test_singularity_unresolved(self):
        m=model(0,1,'1/(x-0.12345)','10');state,_,_=IntervalModel(m).evaluate({'x':(0,.5)});self.assertEqual(state,'unresolved')
    def test_negative_sqrt(self):
        m=model(-1,1,'sqrt(x)','2');r=m.interval_partition(['x'],511);lo,hi=r['pass_volume_bounds'];self.assertLessEqual(lo,.5);self.assertGreaterEqual(hi,.5);self.assertGreater(r['relative_volume']['unresolved'],0)
    def test_trig(self):
        m=model(0,2*math.pi,'sin(x)','0');lo,hi=m.interval_partition(['x'],511)['pass_volume_bounds'];self.assertLessEqual(lo,.5);self.assertGreaterEqual(hi,.5)
    def test_tangent(self):
        m=model(-1,1,'(x-0.12345)**2','0');r=m.interval_partition(['x'],511);self.assertEqual(r['relative_volume']['enclosed_pass'],0);self.assertGreater(r['relative_volume']['unresolved'],0)
    def test_enclosure_random_audit(self):
        rng=random.Random(31)
        for s in MODELS.values():
            m=Model(s);r=m.interval_partition(m.names,127)
            for leaf in r['leaves']:
                if leaf['status']=='unresolved':continue
                for _ in range(5):
                    point={k:rng.uniform(*v) for k,v in leaf['bounds'].items()};status=m.evaluate(point)['status'];self.assertEqual(status,'pass' if leaf['status']=='enclosed_pass' else 'fail')
    def test_objective_disk(self):
        m=Model(MODELS['Custom example']);r=m.objective_bounds(['x','y'],'x',511,{'x':-2.,'y':0.});self.assertLessEqual(r['lower_bound'],-2);self.assertAlmostEqual(r['upper_bound'],-2);self.assertLess(r['gap'],.002)
    def test_objective_disconnected(self):
        m=model(-3,3,'(x**2-1)**2','0.01');r=m.objective_bounds(['x'],'x',1023);truth=-math.sqrt(1.1);self.assertLessEqual(r['lower_bound'],truth);self.assertGreaterEqual(r['upper_bound'],truth);self.assertLess(r['gap'],1e-9)
    def test_candidate_uncertainty(self):
        m=Model(MODELS['Low-voltage resistor (ideal DC)']);r=m.verify_candidate({'V':3},255);lo,hi=r['pass_volume_bounds'];self.assertLessEqual(lo,125/150);self.assertGreaterEqual(hi,125/150)
    def test_unsupported_function(self):
        m=model(-1,1,'asin(x)','2');r=m.interval_partition(['x'],31);self.assertEqual(r['relative_volume']['unresolved'],1)
    def test_exact_constant_equality(self):
        m=model(-1,1,'0','0');self.assertEqual(m.interval_partition(['x'],7)['pass_volume_bounds'],[1,1])

class NumericalAndWorkflow(unittest.TestCase):
    def test_rc_analytical(self):
        m=Model(MODELS['RC charging (ideal DC)']);self.assertAlmostEqual(m.evaluate()['outputs']['Vc'],3*(1-math.exp(-1)));roots=dict(m.boundaries('t'));self.assertAlmostEqual(roots['Minimum capacitor voltage'],-math.log(2/3),places=9)
    def test_garden_optimum(self):
        m=Model(MODELS['Rectangular garden area']);r=inverse(m,['length','width'],'perimeter',1023);self.assertAlmostEqual(r['inverse']['objective_value'],8,places=5);self.assertLessEqual(r['objective_bounds']['lower_bound'],8)
    def test_fixed_distribution(self):
        s=copy.deepcopy(MODELS['Custom example']);s['parameters']['x']['distribution']='fixed';s['parameters']['y']['distribution']='fixed';self.assertEqual(Model(s).monte_carlo(100)['pass_fraction'],1)
    def test_triangular(self):
        s=dict(parameters={'x':dict(p(.5,0,1),distribution='triangular')},equations={},constraints=[c('limit','x','.25')]);self.assertAlmostEqual(Model(s).monte_carlo(30000)['pass_fraction'],.125,delta=.01)
    def test_schema(self):
        for s in ({},{'parameters':[],'equations':{},'constraints':[]},{'parameters':{'x':{}},'equations':{},'constraints':[]}):self.assertRaises(ValueError,Model,s)
    def test_syntax(self):
        for expr in ('x+','min(x)','sqrt(x,2)','x.__class__','[x]','__import__("os")'):self.assertRaises(ValueError,model,-1,1,expr)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'report.json';grid=Path(tmp)/'grid.csv';r=subprocess.run([sys.executable,'cli.py','--preset','Custom example','--axes','x','y','--grid','11','--samples','100','--budget','127','--output',str(out),'--csv',str(grid)],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);data=json.loads(out.read_text());self.assertEqual(data['grid']['status'][5][5],1)
            with grid.open() as f:self.assertEqual(len(list(csv.reader(f))),122)
    def test_fixed_axes_cli(self):
        m=Model(MODELS['Insulated box (steady state)']);r=analysis(m,'Q','Ta',11,100,31);self.assertNotIn('grid',r);self.assertIn('interval',r)
    def test_serialization(self):
        for s in MODELS.values():
            m=Model(s);r=analysis(m,m.names[0],m.names[1],11,100,31);self.assertEqual(json.loads(json.dumps(r,allow_nan=False))['nominal']['status'],'pass')

if __name__=='__main__':unittest.main()
