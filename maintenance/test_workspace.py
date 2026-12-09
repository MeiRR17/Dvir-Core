import unittest
import workspace as w

class WorkspaceTests(unittest.TestCase):
    def test_grid_has_no_overlap_and_fills(self):
        for n in range(1,9):
            cells=w.grid([0,25,3440,1369],n)
            self.assertEqual(len(cells),n)
            self.assertEqual(sum((c[2]-c[0])*(c[3]-c[1]) for c in cells),3440*1369)
            for i,a in enumerate(cells):
                for b in cells[i+1:]:
                    self.assertTrue(a[2]<=b[0] or b[2]<=a[0] or a[3]<=b[1] or b[3]<=a[1])
    def test_preserves_secondary(self):
        ws=[{"id":i,"bounds":[0,0,600,600]} for i in range(4)]+[{"id":4,"bounds":[882,1478,2610,2557]}]
        p=w.plan(ws,[[0,25,3440,1369],[882,1472,1728,1085]])
        self.assertEqual(p[-1]["id"],4)
        self.assertEqual(p[-1]["bounds"],[882,1472,2610,2557])
    def test_detect_geometry_mismatch(self):
        self.assertFalse(w.verify_layout([{"id":1,"bounds":[0,0,600,600]}],[{"id":1,"bounds":[0,0,600,620]}]))

