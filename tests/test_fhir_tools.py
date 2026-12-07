import base64
import unittest
from datetime import date

from pa_packet.fhir_tools import note_text, summarize

REQUEST = date(2026, 12, 1)
NAMES = {"Condition/lbp": "Low back pain"}


def coded(text):
    return {"coding": [{"display": text}], "text": text}


class SummarizeTests(unittest.TestCase):
    def test_condition_counts_days_back_from_request(self):
        s = summarize({"resourceType": "Condition", "id": "lbp", "code": coded("Low back pain"),
                       "clinicalStatus": {"coding": [{"code": "active"}]},
                       "onsetDateTime": "2026-10-20", "recordedDate": "2026-10-20"}, REQUEST, NAMES)
        self.assertEqual(s["id"], "Condition/lbp")
        self.assertEqual(s["onset_days_before_request"], 42)
        self.assertEqual(s["clinical_status"], "active")
        self.assertNotIn("abated", s)

    def test_virtual_visit_is_not_in_person(self):
        s = summarize({"resourceType": "Encounter", "id": "v", "class": {"code": "VR", "display": "virtual"},
                       "period": {"start": "2026-11-26T10:00:00-05:00"},
                       "reasonReference": [{"reference": "Condition/lbp"}]}, REQUEST, NAMES)
        self.assertFalse(s["in_person"])
        self.assertEqual(s["date_days_before_request"], 5)
        self.assertEqual(s["reasons"], ["Condition/lbp (Low back pain)"])

    def test_procedure_in_progress_has_no_end(self):
        s = summarize({"resourceType": "Procedure", "id": "pt", "status": "in-progress",
                       "code": coded("Physical therapy procedure"),
                       "performedPeriod": {"start": "2026-08-23"}}, REQUEST, NAMES)
        self.assertEqual(s["start_days_before_request"], 100)
        self.assertNotIn("end", s)

    def test_unknown_reason_is_flagged_not_invented(self):
        s = summarize({"resourceType": "MedicationRequest", "id": "m", "status": "active",
                       "medicationCodeableConcept": coded("ibuprofen 600 MG Oral Tablet"),
                       "authoredOn": "2026-10-01", "reasonReference": [{"reference": "Condition/x"}]},
                      REQUEST, NAMES)
        self.assertEqual(s["reasons"], ["Condition/x (not found)"])

    def test_note_text_is_decoded(self):
        data = base64.b64encode("Red flag screen negative.".encode()).decode()
        note = {"resourceType": "DocumentReference", "id": "n", "date": "2026-11-29T10:20:00-05:00",
                "content": [{"attachment": {"contentType": "text/plain", "data": data}}]}
        self.assertEqual(note_text(note), "Red flag screen negative.")
        self.assertEqual(summarize(note, REQUEST, NAMES)["preview"], "Red flag screen negative.")


if __name__ == "__main__":
    unittest.main()
