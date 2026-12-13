import tempfile, unittest
from pathlib import Path
import hive
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.db=Path(self.tmp.name)/'events.db'
 def tearDown(self): self.tmp.cleanup()
 def a(self,kind,state,t,actor='grok',ref='r1'):
  hive.add(self.db,'a9',actor,kind,state,'validation',ref,t)
 def test_empty(self): self.assertEqual(hive.snapshot(self.db,1)['tasks'],[])
 def test_stall(self):
  self.a('state','working',0); self.a('heartbeat','working',650)
  self.assertEqual(hive.snapshot(self.db,700)['tasks'][0]['alert'],'NO REPORTED PROGRESS')
  self.assertEqual(hive.snapshot(self.db,1000)['tasks'][0]['alert'],'STALE HEARTBEAT')
 def test_other_actor_heartbeat(self):
  self.a('state','working',0); self.a('heartbeat','working',350,'claw'); self.assertEqual(hive.snapshot(self.db,400)['tasks'][0]['alert'],'STALE HEARTBEAT')
 def test_wait(self):
  self.a('state','working',0); self.a('state','waiting_owner',20); self.a('state','rework',50); self.a('state','done',80)
  t=hive.snapshot(self.db,200)['tasks'][0]; self.assertEqual((t['seconds']['working'],t['seconds']['waiting_owner'],t['seconds']['rework']),(20,30,30)); self.assertEqual(t['alert'],'')
 def test_attest(self):
  self.a('state','working',0); self.a('evidence','working',1,ref='hash1'); self.a('verification','working',2,ref='hash1'); self.assertFalse(hive.snapshot(self.db,3)['tasks'][0]['attestation']); self.a('verification','working',4,'claw','hash1'); self.assertTrue(hive.snapshot(self.db,5)['tasks'][0]['attestation'])
 def test_probe(self):
  hive.add(self.db,'gateway','local_probe','probe','done','validation','rpc_probe_exit_0',5); self.assertEqual(hive.snapshot(self.db,6)['probe']['ref'],'rpc_probe_exit_0'); self.assertEqual(hive.snapshot(self.db,6)['tasks'],[])
 def test_bad_ref(self):
  with self.assertRaises(ValueError): self.a('evidence','working',1)
  with self.assertRaises(Exception): self.a('state','working',0,ref='a b')
if __name__=='__main__': unittest.main()
