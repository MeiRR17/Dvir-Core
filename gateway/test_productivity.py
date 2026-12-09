import unittest
from unittest.mock import patch
import integrated_mcp as g
import productivity as p
class TestProductivity(unittest.TestCase):
    def test_four_tools_and_exact_arguments(self):
        regs=[r for r in g.REGISTRY if r[0].startswith("productivity_")]
        self.assertEqual(len(regs),4)
        with patch.object(p,"dispatch",return_value={"ok":True}) as call:
            for name,fn,desc,props,required in regs:
                args={"rank":1} if required else {}
                self.assertEqual(g.handler(fn,props,required)(args),{"ok":True})
                call.assert_called_with(name,args)
            self.assertEqual(call.call_count,4)
    def test_reject_before_call(self):
        regs={x[0]:x for x in g.REGISTRY}
        with patch.object(p,"dispatch") as call:
            for name,args in [("productivity_overview",{"path":"/"}),("productivity_tool_status",{"rank":True}),("productivity_tool_status",{"rank":51}),("productivity_tool_status",{"rank":"1"}),("productivity_resources",{"url":"http://external.invalid"}),("productivity_services",[])]:
                _,fn,_,props,required=regs[name]
                with self.assertRaises(ValueError):g.handler(fn,props,required)(args)
            call.assert_not_called()
    def test_no_sensitive_fields(self):
        d={"at":"fixture","registry":[{"rank":1,"paths":["PRIVATE"],"evidence":{"detail":"SECRET"}}],"projects":{"projects":[{"name":"PRIVATE"}]},"roadmap":{"tasks":[]},"workspace":{}}
        for name,args in [("productivity_overview",{}),("productivity_tool_status",{"rank":1})]:
            result=p.dispatch(name,args,lambda:d)
            self.assertNotIn("PRIVATE",str(result));self.assertNotIn("SECRET",str(result))
