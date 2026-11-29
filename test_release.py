import unittest, math, copy
from limit import Model
from models import MODELS,p,c
class ReleaseTests(unittest.TestCase):
 def test_inverse_circle(self):
  m=Model(MODELS['Custom example']); r=m.inverse(['x','y']); self.assertEqual(r['evaluation']['status'],'pass'); self.assertLess(r['evaluation']['outputs']['radius_squared'],1e-8)
 def test_inverse_objective(self):
  m=Model(MODELS['Custom example']); r=m.inverse(['x','y'],'x'); self.assertEqual(r['evaluation']['status'],'pass'); self.assertAlmostEqual(r['parameters']['x'],-2,places=5)
 def test_infeasible(self):
  m=Model(dict(parameters={'x':p(1,0,2)},equations={},constraints=[c('impossible','x','-1')])); self.assertEqual(m.inverse(['x'])['evaluation']['status'],'fail')
 def test_flow(self):
  m=Model(MODELS['Gravity-fed tank (ideal orifice)']); self.assertAlmostEqual(m.evaluate()['outputs']['flow'],.001*math.sqrt(9.81)); self.assertAlmostEqual(m.boundaries('h')[0][1],4/19.62)
 def test_mixing(self):
  m=Model(MODELS['Mixing two water streams (ideal)']); self.assertEqual(m.evaluate()['outputs']['T'],40); self.assertEqual(m.evaluate({'m1':3,'m2':.1})['status'],'fail')
 def test_fixed_axis(self):
  m=Model(MODELS['Insulated box (steady state)']); self.assertRaises(ValueError,m.sweep,'Q','Ta')
 def test_override(self):
  m=Model(MODELS['Custom example']); self.assertRaises(ValueError,m.evaluate,{'pi':0})
 def test_pole(self):
  m=Model(dict(parameters={'x':p(0,0,1)},equations={'y':'1/(x-0.12345)'},constraints=[c('pole','y','0')])); self.assertEqual(m.boundaries('x'),[])
 def test_all_models(self):
  for s in MODELS.values():
   m=Model(s); self.assertEqual(m.evaluate()['status'],'pass'); self.assertEqual(sum(m.monte_carlo(100)['counts'].values()),100)
