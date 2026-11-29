"""GUI integration tests: run under Xvfb on headless Linux."""
import os, sys, time, unittest
import tkinter as tk
from unittest.mock import patch
from app import App
from models import MODELS

@unittest.skipIf(sys.platform.startswith('linux') and not os.environ.get('DISPLAY'),'GUI requires a display; use xvfb-run')
class GUI(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.app=App(self.root);self.app.config.update(grid=15,samples=100,budget=127);self.root.update()
    def tearDown(self):self.root.destroy()
    def wait(self):
        end=time.monotonic()+15
        while self.app.busy and time.monotonic()<end:self.root.update();time.sleep(.015)
        self.assertFalse(self.app.busy);self.assertIsNotNone(self.app.result)
    def test_analysis_all_presets(self):
        for name,s in MODELS.items():
            with self.subTest(name=name):
                self.app.load(s);self.app.run();self.wait();self.assertEqual(self.app.result['nominal']['status'],'pass');self.assertGreater(len(self.app.canvas.find_all()),4)
    def test_inverse_workflow(self):
        self.app.load(MODELS['Custom example']);
        with patch('app.simpledialog.askstring',side_effect=['x,y','x']):self.app.inverse()
        self.wait();self.assertAlmostEqual(self.app.result['inverse']['parameters']['x'],-2,places=5)
    def test_new_and_edit(self):
        self.app.new();self.app.run();self.wait();self.assertNotIn('grid',self.app.result);tree,_=self.app.tables['Parameters'];item=tree.get_children()[0];tree.item(item,values=('x','0','0.5','2','1','uniform'));self.app.invalidate();self.assertIsNone(self.app.result);self.app.run();self.wait();self.assertEqual(self.app.result['nominal']['outputs']['y'],.25)
    def test_invalid_model(self):
        self.app.load(MODELS['Ideal spring (Hooke law)']);tree,_=self.app.tables['Equations'];tree.item(tree.get_children()[0],values=('x','F+k'))
        with patch('app.messagebox.showerror') as dialog:self.assertIsNone(self.app.apply());dialog.assert_called_once()
if __name__=='__main__':unittest.main()
