import unittest
from unittest.mock import patch, MagicMock
from pipeline.stage_gpp import _process_control

class TestStageGppLogic(unittest.TestCase):
    def test_process_control_methodik(self):
        # Control without target_object_categories and modalverb MUSS
        control = {
            "id": "SENS.1.1",
            "title": "Test Methodik",
            "props": [{"name": "alt-identifier", "value": "uuid-1"}],
            "parts": [{
                "name": "statement",
                "prose": "MUSS do something",
                "props": [{"name": "modal_verb", "value": "MUSS"}]
            }]
        }
        keys, uuid, simplified = _process_control(control)
        self.assertIn("Methodik", keys)
        self.assertEqual(uuid, "uuid-1")

    def test_process_control_prozesse(self):
        # Control without target_object_categories and modalverb NOT MUSS
        control = {
            "id": "SENS.1.2",
            "title": "Test Prozesse",
            "props": [{"name": "alt-identifier", "value": "uuid-2"}],
            "parts": [{
                "name": "statement",
                "prose": "SOLLTE do something",
                "props": [{"name": "modal_verb", "value": "SOLLTE"}]
            }]
        }
        keys, uuid, simplified = _process_control(control)
        self.assertIn("SENS_prozesse", keys)
        self.assertEqual(uuid, "uuid-2")

    def test_process_control_methodik_sollte_without_target(self):
        # SOLLTE controls in Methodik practices (e.g. VRB.6.2, VRB.7.1, GC.3.1.2, PERF.2.1)
        # have no target_object_categories and must land in Methodik, not <prefix>_prozesse.
        for cid in ("VRB.6.2", "VRB.7.1", "GC.3.1.2", "STM.3.1", "UMS.1.2", "PERF.2.1"):
            control = {
                "id": cid,
                "class": "BSI-Methodik-Grundschutz-plus-plus",
                "title": f"Test {cid}",
                "props": [{"name": "alt-identifier", "value": f"uuid-{cid}"}],
                "parts": [{
                    "name": "statement",
                    "prose": "SOLLTE do something",
                    "props": [{"name": "modal_verb", "value": "SOLLTE"}]
                }]
            }
            keys, uuid, _ = _process_control(control)
            self.assertEqual(keys, ["Methodik"], f"{cid} must map to Methodik")
            self.assertEqual(uuid, f"uuid-{cid}")

    def test_process_control_with_target(self):
        # Control with target_object_categories
        control = {
            "id": "SYS.1.1",
            "title": "Test Target",
            "props": [{"name": "alt-identifier", "value": "uuid-3"}],
            "parts": [{
                "name": "statement",
                "props": [{"name": "target_object_categories", "value": "Server"}]
            }]
        }
        keys, uuid, simplified = _process_control(control)
        self.assertIn("Server", keys)
        self.assertEqual(uuid, "uuid-3")

if __name__ == '__main__':
    unittest.main()
