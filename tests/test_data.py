import json
import unittest
from pathlib import Path
from scripts.validate import validate_events, validate_front


class DataTests(unittest.TestCase):
    def test_events(self):
        events = json.loads(Path("data/events.json").read_text())["events"]
        validate_events(events)
        e = events[0]
        for patch in ({"lat": 91}, {"date": "2026-02-31"}, {"source_url": "https://"}, {"title": " "}):
            with self.assertRaises(ValueError):
                validate_events([dict(e, **patch)])
        validate_events([e, dict(e, id="second", place="Autre ville")])
        with self.assertRaises(ValueError):
            validate_events([e, dict(e, id="second")])

    def test_front(self):
        front = json.loads(Path("data/frontline.json").read_text())
        validate_front(front)
        front["snapshots"].pop()
        with self.assertRaises(ValueError):
            validate_front(front)
