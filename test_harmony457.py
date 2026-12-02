"""Harmony regression: fallback after an XP correction, without changing user data."""
import tempfile,unittest
from pathlib import Path
import storage,studio
class HarmonyRegression(unittest.TestCase):
 def test_locked_pose_falls_back_without_rewriting_history(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'db.sqlite3';storage.initialize(db);c=storage.connect(db)
   try:
    payload={**studio.defaults(),'stage':1,'pose':'stage-1'}
    c.execute('INSERT INTO r456_studio VALUES(?,?,?)',('test-user',4,studio.dump(payload)))
    before=studio.snapshot(c,'test-user',{'xp':4950});self.assertEqual((before['stage'],before['pose']),(1,'stage-1'))
    after=studio.snapshot(c,'test-user',{'xp':4949});self.assertEqual((after['stage'],after['pose']),(0,'idle'))
    self.assertEqual(studio.read(c,'test-user'),(4,payload))
   finally:c.close()
if __name__=='__main__':unittest.main()
