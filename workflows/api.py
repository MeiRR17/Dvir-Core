"""A4 RuntimeBackend-compatible, local fixture service. No HTTP ingress.

The trusted controller supplies authorize(principal, project, operation, target).
Do not turn caller-supplied principal/project IDs into authentication.
Production dispatch remains denied until A2/A4/A6/A9 admission is integrated.
"""
from .contract import digest, exact
from .library import registered_fixture,library
from .graph import graph

class WorkflowAPI:
    def __init__(self,ledger,authorize):
        self.ledger=ledger
        self.authorize=authorize

    def _check(self,principal,project,operation,target):
        if self.authorize(principal,project,operation,target) is not True:
            raise PermissionError("denied")

    def templates(self,principal,project):
        self._check(principal,project,"templates",None)
        return library()

    def graph(self,principal,project,workflow_id):
        self._check(principal,project,"graph",workflow_id)
        d=registered_fixture(workflow_id) or library().get(workflow_id)
        if d is None:
            raise ValueError("unknown workflow")
        return graph(d)

    def submit(self,principal,project,request):
        exact(request,("workflow_id","definition_digest","idempotency_key","inputs"))
        self._check(principal,project,"submit",request["workflow_id"])
        exact(request["inputs"],("goal",))
        d=registered_fixture(request["workflow_id"])
        if d is None or request["definition_digest"]!=digest(d):
            raise PermissionError("provider and resource admission not qualified")
        return {"run_id":self.ledger.submit(principal,project,request["idempotency_key"],request["inputs"]["goal"],d)}

    def status(self,principal,project,run_id):
        self._check(principal,project,"status",run_id)
        s=self.ledger.state(run_id,principal,project)
        s.pop("events")
        return s

    def _page(self,principal,project,run_id,after,limit,operation):
        self._check(principal,project,operation,run_id)
        if type(after) is not int or not 0<=after<=2**63-1 or type(limit) is not int or not 1<=limit<=100:
            raise ValueError("invalid cursor")
        s=self.ledger.state(run_id,principal,project,after)
        if operation=="events":
            items=s["events"]
        else:
            items=[{"seq":e["seq"],"node_id":e["payload"]["node_id"],
                    "sha256":e["payload"]["output_digest"]}
                   for e in s["events"] if e["kind"]=="node_succeeded"]
        page=items[:limit]
        return {"items":page,"next_cursor":page[-1]["seq"] if page else after,
                "has_more":len(items)>limit,"last_event_sequence":s["last_event_sequence"]}

    def events(self,principal,project,run_id,after=0,limit=50):
        return self._page(principal,project,run_id,after,limit,"events")

    def artifacts(self,principal,project,run_id,after=0,limit=50):
        return self._page(principal,project,run_id,after,limit,"artifacts")

    def control(self,principal,project,run_id,action):
        self._check(principal,project,action,run_id)
        return {"state":self.ledger.control(run_id,action,principal,project)}

    def cancel(self,principal,project,run_id):
        return self.control(principal,project,run_id,"cancel")

    def pause(self,principal,project,run_id):
        return self.control(principal,project,run_id,"pause")

    def resume(self,principal,project,run_id):
        return self.control(principal,project,run_id,"resume")
