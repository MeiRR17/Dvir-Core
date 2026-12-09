import unittest
from scoped_tools import dispatch
class TestScoped(unittest.TestCase):
    def fixture(self):
        return {"at":"fixture","roadmap":{"tasks":[{"status":"accepted"}]},"registry":[{"rank":1,"detected":True,"evidence":{"status":"mcp-handshake-passed","detail":"PRIVATE"},"paths":["SECRET"]}],"workspace":{"last_exit":0},"projects":{"projects":[{"name":"PRIVATE"}]},"disk":{"free":100,"total":200},"local_services":[{"key":"paperless","status":"running","verified_at":"fixture","secret":"PRIVATE"},{"key":"unapproved","status":"running"}]}
    def test_fixed_projections(self):
        for name,args in [("productivity_overview",{}),("productivity_services",{}),("productivity_resources",{}),("productivity_tool_status",{"rank":1})]:
            r=dispatch(name,args,self.fixture)
            self.assertNotIn("PRIVATE",str(r));self.assertNotIn("SECRET",str(r));self.assertNotIn("unapproved",str(r))
    def test_reject_before_read(self):
        def forbidden():raise AssertionError("Unexpected snapshot read")
        for name,args in [("shell",{}),("productivity_overview",{"url":"http://external.invalid"}),("productivity_tool_status",{"rank":True}),("productivity_tool_status",{"rank":51}),("productivity_tool_status",{"rank":1,"path":"/"}),("productivity_services",[])]:
            with self.assertRaises(ValueError):dispatch(name,args,forbidden)
