import unittest
import external_workspace as e
class Tests(unittest.TestCase):
    def test_layout(self):
        for n in range(1,9):
            b=e.layout([0,25,3440,1369],n)
            self.assertEqual(len(b),n)
            self.assertEqual(sum((x[2]-x[0])*(x[3]-x[1]) for x in b),3440*1369)
            self.assertTrue(all(x[2]-x[0]>=860 and x[3]-x[1]>=684 for x in b))
    def test_membership(self):
        d={"rect":[0,25,3440,1369]}
        ws=[{"id":1,"bounds":[0,25,1720,709],"minimized":False},{"id":2,"bounds":[882,1478,2610,2557],"minimized":False},{"id":3,"bounds":[0,0,100,100],"minimized":True}]
        self.assertEqual(e.membership({"ids":[2,3]},ws,d),[3,1])

    def test_disconnect_preserves_unmanaged(self):
        from unittest.mock import patch
        s={"ids":[1],"page":0,"connected":True,"hidden":[]}
        with patch.object(e,"windows",return_value=[{"id":1,"minimized":False},{"id":2,"minimized":False}]),patch.object(e,"minimize") as m,patch.object(e,"save"):
            self.assertEqual(e.tick(s,[])["event"],"disconnected")
            m.assert_called_once_with(1,True)
            self.assertFalse(s["connected"])
    def test_reconnect_recovers_by_id(self):
        from unittest.mock import patch
        s={"ids":[1],"page":0,"connected":False,"hidden":[1]}
        d={"builtin":False,"rect":[0,25,3440,1369]}
        ws=[{"id":1,"minimized":True,"bounds":[0,0,500,500]}]
        with patch.object(e,"windows",return_value=ws),patch.object(e,"apply",return_value={"verified":True}) as a:
            self.assertEqual(e.tick(s,[d])["event"],"reconnected")
            a.assert_called_once_with(s,ws,d,0)
