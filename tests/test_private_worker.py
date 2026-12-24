import contextlib
import http.client
import json
import os
import secrets
import tempfile
import threading
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import urlopen
from unittest.mock import patch

from monstera.private_worker import (Worker, SnapshotServer, SnapshotClient,
    ViewerServer, PROFILES, ACTIVE, MAX_BATCH, render_view)
from monstera.dashboard import read_json, write_json
from monstera.runner import League

@contextlib.contextmanager
def running(server):
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=4)

def request(server, method, path, headers=None):
    c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=6)
    try:
        c.request(method,path,headers=headers or {})
        r=c.getresponse()
        return r.status,dict(r.getheaders()),r.read().decode()
    finally:
        c.close()

class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.worker=Worker(self.root)
        self.token=secrets.token_urlsafe(32)
    def test_bounds_and_pristine(self):
        for bad in (True,0,-1,MAX_BATCH+1,1.5):
            with self.assertRaises(ValueError):self.worker.run(bad)
        self.assertEqual(self.worker.snapshot()["availability"],"not_started")
        self.assertFalse((self.root/"league").exists())
    def test_snapshot_is_synthetic_and_committed(self):
        job=self.worker.run(1)
        self.assertEqual(job["status"],"complete")
        d=self.worker.snapshot()
        self.assertEqual(d["completed"],1)
        self.assertFalse(d["actual_data"])
        self.assertFalse(d["paper_requirement_met"])
        self.assertEqual(d["readiness"],"NOT_READY")
        self.assertEqual(tuple(x["profile"] for x in d["profiles"]),PROFILES)
        self.assertEqual(tuple(x["profile"] for x in d["funnels"]),ACTIVE)
        self.assertEqual(d["job"]["completed"],1)
        self.assertNotIn("open_positions",json.dumps(d))
        self.assertNotIn("raw_hash",json.dumps(d))
        self.assertNotIn("credentials",json.dumps(d))
        self.assertTrue(all(x["cycle"]==1 and x["committed"] for x in d["funnels"]))
        stale=self.worker.snapshot(datetime.now(timezone.utc)+timedelta(seconds=100))
        self.assertEqual(stale["availability"],"stale")
        self.assertEqual(League(self.root/"league").status()["completed"],1)
    def test_research_batches_are_independent_and_only_counts_exported(self):
        job=self.worker.run(1,kind="research")
        self.assertEqual(job["kind"],"research")
        d=self.worker.snapshot()
        self.assertEqual(d["completed"],0)
        self.assertEqual(sum(p["completed_batches"] for p in d["research"]),1)
        self.assertEqual(sum(p["candidate_versions"] for p in d["research"]),3)
        self.assertNotIn("rule_hash",json.dumps(d))
        self.assertNotIn("base_weights",json.dumps(d))
        self.assertEqual(tuple(x["profile"] for x in d["research"]),ACTIVE)
        self.worker.run(1)
        self.assertEqual(self.worker.snapshot()["completed"],1)
        self.assertEqual(sum(p["completed_batches"] for p in self.worker.snapshot()["research"]),1)
    def test_tampered_private_field_is_rejected(self):
        self.worker.run(1)
        d=read_json(self.worker.snapshot_path)
        d["actual_holdings"]=["fictional undisclosed field"]
        write_json(self.worker.snapshot_path,d)
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_failure_is_not_counted_and_recovery(self):
        with self.assertRaises(RuntimeError):self.worker.run(1,fail_after=1)
        d=self.worker.snapshot()
        self.assertEqual(d["job"]["status"],"interrupted")
        self.assertEqual(d["completed"],0)
        self.assertEqual(d["partial_cycle"],1)
        self.assertEqual(d["funnels"],[])
        job=self.worker.run(1)
        self.assertEqual(job["status"],"complete")
        self.assertEqual(self.worker.snapshot()["completed"],1)
        league=League(self.root/"league")
        self.assertEqual([len(league._profile_records(p)[0]) for p in PROFILES],[1]*5)
        self.assertEqual(len(list(self.worker.jobs.glob("*.json"))),2)
    def test_recover_abandoned_job(self):
        abandoned={"id":"a"*32,"status":"running","requested":1,"completed":0,
                   "created_at":"2026-01-01T00:00:00+00:00","updated_at":"2026-01-01T00:00:00+00:00"}
        write_json(self.worker.jobs/("a"*32+".json"),abandoned)
        self.worker.run(1)
        self.assertEqual(read_json(self.worker.jobs/("a"*32+".json"))["status"],"interrupted")
    def test_token_origin_bounds(self):
        for bad in ("short",None,"x "*20,"é"*40):
            with self.assertRaises(ValueError):SnapshotServer(self.root,bad,0)
        for bad in ("http://localhost:1","https://127.0.0.1:2","http://example.org:2",
                    "http://127.0.0.1:2/path","http://127.0.0.1:2?x=1",
                    "http://127.0.0.1:2@other.example:2","http://127.0.0.1"):
            with self.assertRaises(ValueError):SnapshotClient(bad,self.token)
    def test_transport_read_only_and_host_gate(self):
        with running(SnapshotServer(self.root,self.token,0)) as server:
            auth={"Authorization":"Bearer "+self.token}
            self.assertEqual(server.server_address[0],"127.0.0.1")
            self.assertEqual(request(server,"GET","/v1/snapshot")[0],401)
            self.assertEqual(request(server,"GET","/v1/snapshot",{"Authorization":"Bearer wrong"})[0],401)
            self.assertEqual(request(server,"GET","/v1/snapshot",{**auth,"Host":"evil.example"})[0],403)
            self.assertEqual(request(server,"POST","/v1/snapshot",auth)[0],405)
            self.assertEqual(request(server,"PUT","/v1/health",auth)[0],405)
            self.assertEqual(request(server,"GET","/actual",auth)[0],404)
            self.assertEqual(request(server,"GET","/v1/snapshot?token=x",auth)[0],404)
            status,hdr,body=request(server,"GET","/v1/snapshot",auth)
            self.assertEqual(status,200)
            self.assertEqual(hdr["Cache-Control"],"no-store")
            self.assertNotIn(self.token,body)
            self.assertEqual(json.loads(body)["availability"],"not_started")
            self.assertEqual(json.loads(request(server,"GET","/v1/health",auth)[2])["actual_data"],False)
            self.worker.run(1)
            client=SnapshotClient("http://"+server.expected_host,self.token)
            self.assertEqual(client.fetch()["completed"],1)
    def test_viewer_auth_and_offline_fail_closed(self):
        self.worker.run(1)
        with running(SnapshotServer(self.root,self.token,0)) as server:
            client=SnapshotClient("http://"+server.expected_host,self.token)
            with running(ViewerServer(client,0)) as viewer:
                self.assertEqual(viewer.server_address[0],"127.0.0.1")
                self.assertEqual(request(viewer,"GET","/")[0],401)
                code,hdr,body=request(viewer,"GET","/?key="+viewer.session)
                self.assertEqual(code,303)
                self.assertEqual(hdr["Location"],"/")
                cookie=hdr["Set-Cookie"].split(";")[0]
                status,headers,body=request(viewer,"GET","/",{"Cookie":cookie})
                self.assertEqual(status,200)
                self.assertIn("FICTIONAL FIXTURE",body)
                self.assertIn("Committed fictional sessions: 1",body)
                self.assertIn("bheema",body)
                self.assertNotIn(self.token,body)
                self.assertNotIn(viewer.session,body)
                self.assertEqual(request(viewer,"POST","/",{"Cookie":cookie})[0],405)
                with patch.object(client,"fetch",side_effect=OSError("secret internal path")):
                    _,_,body=request(viewer,"GET","/",{"Cookie":cookie})
                    self.assertIn("Offline / unavailable",body)
                    self.assertNotIn("secret internal path",body)
    def test_tampered_readiness_rejected(self):
        self.worker.run(1)
        d=read_json(self.worker.snapshot_path)
        d["actual_data"]=True
        write_json(self.worker.snapshot_path,d)
        with self.assertRaises(ValueError):self.worker.snapshot()
        with running(SnapshotServer(self.root,self.token,0)) as server:
            status,hdr,body=request(server,"GET","/v1/snapshot",{"Authorization":"Bearer "+self.token})
            self.assertEqual(status,503)
            self.assertNotIn("True",body)
    def test_html_escapes_untrusted_text(self):
        d={"availability":"available","generated_at":"<script>","completed":0,"profiles":[],"funnels":[]}
        self.assertNotIn("<script>",render_view(d))
        self.assertIn("&lt;script&gt;",render_view(d))

if __name__=="__main__":unittest.main()
