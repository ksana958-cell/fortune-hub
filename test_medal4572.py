import unittest
import advancement as r
from rpg_content import AWARDS,AWARD_CONDITIONS,award_condition
import test_advancement45

class MedalTests(unittest.TestCase):
 def test_all_conditions(self):
  self.assertEqual(len(AWARDS),60)
  self.assertEqual(set(AWARD_CONDITIONS),{a['metric'] for a in AWARDS})
  for a in AWARDS:
   with self.subTest(id=a['id']):
    condition,hint=award_condition(a)
    self.assertIn(f"{a['target']:,}".replace(',',' '),condition)
    self.assertTrue(hint)
 def test_api_details(self):
  t=test_advancement45.RPGTests();t.setUp()
  try:
   d=t.activate();awards={a['id']:a for a in d['awards']};self.assertEqual(len(awards),60)
   self.assertEqual(awards['g-story-25']['condition'],'Заверши сюжет игр. Цель — 25 уникальных игр.')
   self.assertEqual(awards['g-story-25']['progress'],0)
   hidden=awards['g-trophy-2500'];self.assertIsNone(hidden['target']);self.assertIsNone(hidden['progress']);self.assertIn('2 500',hidden['condition'])
   t.state['categories']['anime']['items']=[t.anime(done=True)];t.write(t.state)
   a=next(x for x in t.act('status')[1]['awards'] if x['id']=='a-completed-1');self.assertTrue(a['earned']);self.assertEqual(a['progress'],1);self.assertIn('1 уникальное аниме',a['condition'])
  finally:t.tearDown()
