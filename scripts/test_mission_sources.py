"""Regressions fiche mission et synchronisation API, sans appels externes."""
import json
import tempfile
import unittest
from pathlib import Path
from refresh_mission_sources import norm, merge_catalog, normalize_api_mission, api_version_ok

SITE = Path(__file__).resolve().parent.parent / 'site'

class MissionDataTests(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads((SITE / 'mission_sources.json').read_text('utf-8'))
    def test_specific_bombing_run(self):
        mission = self.catalog['missions']['strategic-bombing']
        self.assertEqual(mission['title'], 'Strategic Bombing')
        self.assertEqual(mission['giver'], 'InterSec Defense Solutions')
        self.assertEqual(mission['system'], 'Nyx')
        self.assertEqual(mission['category'], 'Mercenary')
        self.assertEqual(mission['rank'], 'Sr. Contractor')
        self.assertEqual(mission['reputation_points'], 5800)
        self.assertIn('Bombing Run', mission['aliases'])
        self.assertIn('pas PNJ', mission['contact_role'])
    def test_normalize_api_explicit_only(self):
        source={'title':'Trade Recovery','mission_giver':{'name':'A merchant'},'star_systems':[{'name':'Stanton'}],'version':'4.10.3'}
        obj=normalize_api_mission(source, '4.10.3')
        self.assertEqual(obj['giver'],'A merchant')
        self.assertEqual(obj['system'],'Stanton')
        self.assertNotIn('region',obj)
        self.assertNotIn('rank',obj)
        self.assertNotIn('reputation_points',obj)
        self.assertNotIn('contact',obj)
    def test_patch_rejection(self):
        self.assertFalse(api_version_ok({'version':'4.9.0-LIVE.123'}, '4.10.3'))
        self.assertTrue(api_version_ok({'version':'4.10.3-LIVE.456'}, '4.10.3'))
    def test_curated_entry_not_overwritten(self):
        rows=[{'title':'Strategic Bombing','faction':{'name':'Wrong Giver'},'star_systems':['Stanton']}]
        obj,added=merge_catalog(self.catalog,rows,'4.10.3')
        self.assertEqual(added,0)
        self.assertEqual(obj['missions']['strategic-bombing']['giver'],'InterSec Defense Solutions')
    def test_new_mission_without_fake_details(self):
        rows=[{'title':'Test Contract','faction':{'name':'Test Faction'},'star_systems':['Nyx']}]
        result,added=merge_catalog(self.catalog,rows,'4.10.3')
        self.assertEqual(added,1)
        self.assertEqual(result['missions']['test-contract']['giver'],'Test Faction')
        self.assertNotIn('region',result['missions']['test-contract'])
        self.assertNotIn('rank',result['missions']['test-contract'])
    def test_unknown_giver_not_guessed(self):
        self.assertIsNone(normalize_api_mission({'title':'Mystery Contract'},'4.10.3'))
    def test_safe_stable_keys(self):
        self.assertEqual(norm('Bómbing-Run'),'bombing run')

if __name__=='__main__':
    unittest.main(verbosity=2)
