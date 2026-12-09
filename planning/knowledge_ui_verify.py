"""Real browser commissioning on disposable staged runtime and corpus."""
import json,os,sys,tempfile,threading,subprocess,time
from pathlib import Path
from http.server import ThreadingHTTPServer
from release import REPO,STATE,manifest,write
def main():
    with tempfile.TemporaryDirectory(prefix="dvir-knowledge-ui-",dir="/private/tmp") as d:
        root=Path(d);stage=root/"runtime";stage.mkdir(mode=0o700)
        for name,data in manifest(REPO).items():write(stage,name,data)
        sys.path.insert(0,str(stage))
        import server,knowledge_actions
        knowledge_actions.ROOT=root/"fixture-corpus"
        fixture=root/"fixture.pdf"
        subprocess.run(["/usr/bin/swift",str(REPO/"integrations/knowledge/pdf_fixture.swift"),str(fixture)],timeout=60,check=True,capture_output=True)
        http=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        server.HOSTS={"127.0.0.1:"+str(http.server_port)}
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            subprocess.run(["/opt/homebrew/bin/node",str(REPO/"dashboard-refine/tests/knowledge_ui.cjs"),"http://127.0.0.1:"+str(http.server_port),str(fixture)],timeout=180,check=True)
            c=knowledge_actions.connection(knowledge_actions.ROOT)
            try:
                counts=knowledge_actions.stats(c)
                assert counts["documents"]==2 and counts["chunks"]>=2
            finally:c.close()
            evidence={"at":time.time(),"status":"verified","documents":counts["documents"],"chunks":counts["chunks"],
                      "dedup_verified":True,"semantic_search_verified":True,"pdf_provenance_verified":True,
                      "negative_http_probes":2,"production_corpus_modified":False}
        finally:http.shutdown();http.server_close();thread.join(timeout=5)
    write(STATE,"knowledge-ui-evidence.json",json.dumps(evidence).encode());print(json.dumps(evidence))
if __name__=="__main__":main()
