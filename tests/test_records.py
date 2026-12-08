"""The chart forms: what is accepted, what is refused, and that editing gives back the same record."""
import unittest
from datetime import date

from pa_packet import records
from pa_packet.fhir_tools import entered_in_error
from pa_packet.records import FormError, build, build_patient, mark_entered_in_error, to_form

TODAY = date(2026, 12, 7)
P = "Patient/p-1"
OWN = {"Condition": {"Condition/cond-1"}, "Encounter": {"Encounter/enc-1"}}
FORMS = {
    "Condition": {"code": "low_back_pain", "onset": "2026-09-08", "abated": "", "recorded": "2026-09-08"},
    "Encounter": {"date": "2026-11-21", "virtual": False, "kind": "symptom_visit", "reason": "Condition/cond-1"},
    "MedicationRequest": {"code": "other", "text": "meloxicam 15 MG Oral Tablet", "dose": "15 mg daily",
                          "date": "2026-09-08", "status": "completed", "reason": ""},
    "Procedure": {"code": "physical_therapy", "start": "2026-09-22", "end": "2026-11-17", "reason": "Condition/cond-1"},
    "Observation": {"code": "body_temp", "value": 37.1, "date": "2026-11-21", "encounter": "Encounter/enc-1"},
    "DocumentReference": {"date": "2026-11-21", "encounter": "Encounter/enc-1", "text": "Back pain for 10 weeks.\nNo red flags."},
    "ServiceRequest": {"service": "73721", "date": "2026-12-01", "reason": "Condition/cond-1"},
}
SERVICES = {"72148": "MRI lumbar spine without contrast (CPT 72148)", "73721": "MRI knee without contrast (CPT 73721)"}


class RecordFormTests(unittest.TestCase):
    def test_every_form_round_trips(self):
        for rtype, form in FORMS.items():
            with self.subTest(rtype):
                r = build(rtype, "x-1", P, form, TODAY, OWN, SERVICES)
                self.assertEqual(r["subject"], {"reference": P})
                self.assertTrue(records.has_tag(r, records.TAG))
                self.assertEqual(build(rtype, "x-1", P, to_form(r), TODAY, OWN, SERVICES), r)

    def test_codes_and_free_text(self):
        self.assertEqual(build("Condition", "c", P, FORMS["Condition"], TODAY, OWN)["code"]["coding"][0]["code"], "279039007")
        med = build("MedicationRequest", "m", P, FORMS["MedicationRequest"], TODAY, OWN)
        self.assertEqual(med["medicationCodeableConcept"], {"text": "meloxicam 15 MG Oral Tablet"})
        knee = build("ServiceRequest", "r", P, FORMS["ServiceRequest"], TODAY, OWN, SERVICES)["code"]["coding"][0]
        self.assertEqual((knee["system"], knee["code"]), (records.CPT, "73721"))
        with self.assertRaises(FormError):  # visits have no free-text type
            build("Encounter", "e", P, FORMS["Encounter"] | {"kind": "other"}, TODAY, OWN)

    def test_bad_input_is_refused(self):
        bad = [
            ("Condition", {"recorded": "2026-12-08"}, "future"),
            ("Condition", {"recorded": "8 Sept"}, "date like"),
            ("Condition", {"abated": "2026-09-01"}, "before"),
            ("Procedure", {"end": "2026-09-01"}, "before"),
            ("Encounter", {"reason": "Condition/someone-else"}, "this patient"),
            ("Observation", {"value": 60}, "between"),
            ("Observation", {"value": "warm"}, "number"),
            ("DocumentReference", {"text": "  "}, "required"),
            ("DocumentReference", {"text": "x" * 5001}, "too long"),
            ("MedicationRequest", {"text": "bad\x00name"}, "not allowed"),
            ("ServiceRequest", {"service": "70551"}, "list"),  # no approved policy for brain MRI
        ]
        for rtype, change, message in bad:
            with self.subTest(rtype=rtype, change=change):
                with self.assertRaisesRegex(FormError, message):
                    build(rtype, "x", P, FORMS[rtype] | change, TODAY, OWN, SERVICES)
        with self.assertRaises(FormError):
            build("Patient", "x", P, {}, TODAY, OWN)

    def test_patient_must_be_marked_synthetic(self):
        form = {"given": "Test", "family": "Person", "gender": "female", "birth_date": "1980-02-03"}
        with self.assertRaisesRegex(FormError, "made-up"):
            build_patient("p-1", form, TODAY)
        p = build_patient("p-1", form | {"synthetic": True}, TODAY)
        self.assertTrue(records.has_tag(p, records.SYNTHETIC))

    def test_entered_in_error(self):
        cond = build("Condition", "c", P, FORMS["Condition"], TODAY, OWN)
        removed = mark_entered_in_error(cond)
        self.assertTrue(entered_in_error(removed))
        self.assertNotIn("clinicalStatus", removed)  # FHIR rule for entered-in-error conditions
        self.assertFalse(entered_in_error(cond))  # the original is not changed
        self.assertTrue(entered_in_error(mark_entered_in_error(build("Procedure", "p", P, FORMS["Procedure"], TODAY, OWN))))


if __name__ == "__main__":
    unittest.main()
