"""Copying a patient from the hospital test server: new IDs, references pointed at the copies, everything else
reduced to its display text. Uses a tiny made-up chart; does not contact the test server."""
import json
import unittest

from pa_packet import records, sandbox
from pa_packet.sandbox import BASE, TAG


class ConvertTests(unittest.TestCase):
    def test_references_follow_the_copies(self):
        p = {"resourceType": "Patient", "id": "1", "meta": {"versionId": "3"}, "text": {"div": "<div>x</div>"},
             "managingOrganization": {"reference": "Organization/9", "display": "Clinic"}}
        c = {"resourceType": "Condition", "id": "2", "subject": {"reference": "Patient/1"},
             "encounter": {"reference": "Encounter/8"}}
        e = {"resourceType": "Encounter", "id": "3", "subject": {"reference": f"{BASE}/Patient/1"},
             "contained": [{"resourceType": "Location", "id": "a"}],
             "reasonReference": [{"reference": "Condition/2"}, {"reference": "#a"}]}
        lp, lc, le = sandbox.convert(p, [c, e])
        self.assertTrue(lp["id"].startswith("p-") and lc["id"].startswith("x-"))
        self.assertEqual(lp["meta"], {"tag": [records.SYNTHETIC, TAG]})
        self.assertEqual(lc["meta"], {"tag": [TAG]})
        self.assertEqual(lp["identifier"], [{"system": sandbox.SOURCE, "value": "1"}])
        self.assertNotIn("text", lp)
        self.assertEqual(lp["managingOrganization"], {"display": "Clinic"})  # not copied: display only
        self.assertEqual(lc["subject"], {"reference": f"Patient/{lp['id']}"})
        self.assertEqual(lc["encounter"], {"display": "Encounter/8"})
        self.assertEqual(le["subject"], {"reference": f"Patient/{lp['id']}"})  # absolute links too
        self.assertEqual(le["reasonReference"], [{"reference": f"Condition/{lc['id']}"}, {"reference": "#a"}])
        self.assertEqual((c["id"], c["subject"]["reference"]), ("2", "Patient/1"))  # the originals are unchanged
        self.assertNotIn("versionId", json.dumps(lp))

    def test_links_must_stay_on_the_test_server(self):
        with self.assertRaises(sandbox.SandboxError):
            sandbox._get("https://example.com/fhir/Patient?name=x")


if __name__ == "__main__":
    unittest.main()
