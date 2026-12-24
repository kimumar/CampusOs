import unittest
from accounts.owner_navigation056 import BOARDS,available,matches

class OwnerNavigationRules056(unittest.TestCase):
    def test_registry_integrity(self):
        keys={b.key for b in BOARDS}; self.assertEqual(len(keys),len(BOARDS))
        self.assertEqual(len({(b.route,b.args) for b in BOARDS}),len(BOARDS))
        for board in BOARDS:
            self.assertTrue(set(board.related)<=keys)
            self.assertNotIn(board.key,board.related)
            self.assertTrue(board.title and board.description)
    def test_optional_routes_are_filtered(self):
        base={b.key for b in available(False,False,False)}
        self.assertIn('jobs',base); self.assertIn('growth',base); self.assertNotIn('sources',base)
        candidate={b.key for b in available(True,False,False)}
        self.assertIn('sources',candidate); self.assertNotIn('trust',candidate); self.assertNotIn('incidents',candidate)
        self.assertIn('trust',{b.key for b in available(True,False,True)})
        self.assertNotIn('incidents',{b.key for b in available(True,False,True)})
        self.assertEqual(len(available(True,True,True)),len(BOARDS))
    def test_search_is_literal(self):
        jobs=next(b for b in BOARDS if b.key=='jobs')
        self.assertTrue(matches(jobs,'  GIGS inventory '));self.assertFalse(matches(jobs,'unknown word'))
        self.assertFalse(matches(jobs,'<script>'));self.assertTrue(matches(jobs,''))
