import tempfile
import unittest
from pathlib import Path

from backseat.memory import MemoryStore


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite3"
        self.store = MemoryStore(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def observation(
        self, text="Blue fish crossed river", session_id="sample", application="game"
    ):
        return self.store.add_observation(
            {
                "summary": text,
                "timestamp": "2026-12-24T07:00:00+00:00",
                "source": "synthetic",
                "session_id": session_id,
                "application": application,
                "evidence": [{"frame_hash": "test123", "offset_ms": 100}],
                "confidence": 0.9,
            }
        )

    def test_persistence_and_provenance(self):
        oid = self.observation()
        self.store.close()
        self.store = MemoryStore(self.path)
        row = self.store.get(oid)
        self.assertEqual(row["text"], "Blue fish crossed river")
        self.assertEqual(row["timestamp"], "2026-12-24T07:00:00+00:00")
        self.assertEqual(row["layer"], "sensory")
        self.assertEqual(row["kind"], "observation")
        self.assertEqual(row["confidence"], 0.9)
        self.assertEqual(row["evidence"][0]["frame_hash"], "test123")

    def test_four_layers_and_revisions(self):
        oid = self.observation()
        wid = self.store.add_working(
            "Current game is fishing", [oid], session_id="sample"
        )
        eid = self.store.add_reflection(
            "Fish may cross river", [oid], kind="hypothesis"
        )
        sid = self.store.add_reflection(
            "Fish are aquatic animals", [oid, eid], kind="concept"
        )
        new = self.store.revise_theory(
            eid, "Only evidence of one fish crossing", [oid], confidence=0.3
        )
        self.assertEqual(
            {r["layer"] for r in self.store.timeline()},
            {"sensory", "working", "episodic", "semantic"},
        )
        self.assertEqual(self.store.get(wid)["evidence_ids"], [oid])
        self.assertEqual(self.store.get(new)["supersedes"], eid)
        self.assertEqual(self.store.get(sid)["kind"], "concept")
        self.assertNotIn(eid, [r["id"] for r in self.store.list_theories()])
        self.assertIn(
            eid, [r["id"] for r in self.store.list_theories(include_superseded=True)]
        )
        with self.assertRaises(ValueError):
            self.store.revise_theory(eid, "Stale revision", [oid])

    def test_search_literal_and_filters(self):
        oid = self.observation("Blue fish is 100% visible")
        self.observation("Red fish is 100 pixels tall", session_id="another")
        self.assertEqual([r["id"] for r in self.store.search("blue FISH")], [oid])
        self.assertEqual([r["id"] for r in self.store.search("100%")], [oid])
        self.assertEqual(self.store.search("unknown"), [])
        self.assertEqual(self.store.search("' OR 1=1 --"), [])
        self.assertEqual(len(self.store.search("")), 2)
        self.assertEqual(len(self.store.timeline(session_id="sample")), 1)
        self.assertEqual(len(self.store.search("fish", application="game", limit=1)), 1)

    def test_invalid_evidence_and_confidence(self):
        with self.assertRaises(ValueError):
            self.store.add_reflection("Unfounded guess", [])
        with self.assertRaises(ValueError):
            self.store.add_reflection("Missing evidence", [99999])
        with self.assertRaises(ValueError):
            self.store.add_observation({"text": "x", "confidence": 2})
        self.assertEqual(self.store.timeline(), [])

    def test_deletion_cascades_and_export(self):
        oid = self.observation("PRIVATE TEST TOKEN")
        other = self.observation("Other evidence")
        reflection = self.store.add_reflection("Dependent claim", [oid, other])
        self.store.add_working("Dependent working context", [reflection])
        self.assertEqual(len(self.store.export()["memories"]), 4)
        self.store.delete(oid)
        self.assertEqual([r["id"] for r in self.store.timeline()], [other])
        self.assertNotIn(b"PRIVATE TEST TOKEN", self.path.read_bytes())
        self.store.delete_all()
        self.assertEqual(self.store.export()["memories"], [])
        self.assertNotIn(b"Other evidence", self.path.read_bytes())
        self.store.close()
        self.store = MemoryStore(self.path)
        self.assertEqual(self.store.timeline(), [])


if __name__ == "__main__":
    unittest.main()
