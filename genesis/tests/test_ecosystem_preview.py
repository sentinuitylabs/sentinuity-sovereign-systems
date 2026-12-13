import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from genesis_core.ecosystem_preview import plan, simulate, export, FIXTURE

class EcosystemPreview(unittest.TestCase):
    def test_full_plan(self):
        p = plan(); self.assertEqual(len(p['interfaces']), 6); self.assertEqual(len(p['scouts']), 3)
        self.assertEqual(p['live_trading'], 'PROHIBITED')
    def test_research_mode(self):
        p=plan('RESEARCH'); self.assertNotIn('lattice',p['interfaces']); self.assertNotIn('codebase',p['scouts'])
    def test_unavailable(self):
        p=plan(available=dict(FIXTURE, github='NOT_INSTALLED')); self.assertNotIn('github',p['scouts']); self.assertEqual(simulate(p)['outcome'],'DEGRADED_PREVIEW')
    def test_permissions(self):
        for kw in ({'permission':'paper'},{'permission':'live'},{'api_cap_usd':1},{'minutes':31},{'selected':['x']}):
            with self.subTest(kw=kw), self.assertRaises(ValueError): plan(**kw)
    def test_schedule(self):
        r=simulate(plan(minutes=60),pressure_minutes=[5]); e=[x for x in r['events'] if x['kind']=='scout_model']; self.assertEqual([x['minute'] for x in e],[5]*3+[35]*3); self.assertTrue(all(x['state']=='YIELDED' for x in e[:3]))
        self.assertEqual(r['provider_calls'],0); self.assertFalse(r['operational_qualification'])
    def test_failure_and_stop(self):
        r=simulate(plan(),failed_components=['hub'],stop_at=3); self.assertEqual(r['outcome'],'DEGRADED_PREVIEW'); self.assertEqual(r['events'][-1]['reason'],'operator_stop')
        self.assertFalse(any(x['kind']=='scout_model' for x in r['events']))
    def test_tampered_plan(self):
        with self.assertRaises(ValueError): simulate(dict(plan(),live_trading='ON'))
    def test_export(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/'preview'; export(simulate(plan()),d); m=json.loads((d/'MANIFEST.json').read_text()); self.assertEqual(m['files']['PREVIEW_REPORT.json'],hashlib.sha256((d/'PREVIEW_REPORT.json').read_bytes()).hexdigest())
            with self.assertRaises(FileExistsError): export(simulate(plan()),d)
