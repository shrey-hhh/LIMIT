import unittest, math
from limit import Model
from models import MODELS
class Tests(unittest.TestCase):
 def test_electrical(self):
  m=Model(MODELS['Low-voltage resistor (ideal DC)']); self.assertAlmostEqual(m.evaluate()['outputs']['P'],.09); self.assertEqual(m.evaluate({'V':5,'R':50})['status'],'fail'); self.assertAlmostEqual(dict(m.boundaries('V'))['Current'],4)
 def test_thermal(self):
  m=Model(MODELS['Insulated box (steady state)']); self.assertAlmostEqual(m.evaluate()['outputs']['T'],40); self.assertAlmostEqual(dict(m.boundaries('Q'))['Temperature'],20); self.assertEqual(m.evaluate({'Q':30,'Rth':4})['status'],'fail')
 def test_spring(self):
  m=Model(MODELS['Ideal spring (Hooke law)']); self.assertAlmostEqual(m.evaluate()['outputs']['x'],.04); self.assertAlmostEqual(dict(m.boundaries('F'))['Displacement'],5)
 def test_circle(self):
  m=Model(MODELS['Custom example']); roots=m.boundaries('x'); self.assertAlmostEqual(roots[0][1],-math.sqrt(3)); self.assertAlmostEqual(roots[1][1],math.sqrt(3)); self.assertAlmostEqual(m.monte_carlo(20000)['pass_fraction'],math.pi/9,delta=.015)
 def test_grid(self):
  m=Model(MODELS['Custom example']); x,y,z=m.sweep('x','y',31); self.assertEqual(z[15,15],1); self.assertEqual(z[0,0],0)
 def test_invalid(self):
  m=Model(MODELS['Low-voltage resistor (ideal DC)']); self.assertEqual(m.evaluate({'R':0})['status'],'invalid')
 def test_parser(self):
  import copy
  s=copy.deepcopy(MODELS['Custom example']); s['equations']['radius_squared']='__import__("os")'; self.assertRaises(ValueError,Model,s)
 def test_reproducible(self):
  m=Model(MODELS['Custom example']); self.assertEqual(m.monte_carlo(100),m.monte_carlo(100))
 def test_sensitivity(self):
  m=Model(MODELS['Insulated box (steady state)']); self.assertAlmostEqual(m.sensitivity()['Q']['Temperature'],-1.5)
if __name__=='__main__': unittest.main()
