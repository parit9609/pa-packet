import unittest

from pa_packet.guardrails import check_answer

RECORDS = {"Condition/1"}


class GuardrailTests(unittest.TestCase):
    def test_cited_answer_passes(self):
        answer = {"status": "met", "citations": ["Condition/1"]}
        self.assertEqual(check_answer(answer, RECORDS), [])

    def test_answer_without_citation_fails(self):
        self.assertTrue(check_answer({"status": "met"}, RECORDS))

    def test_made_up_citation_fails(self):
        answer = {"status": "met", "citations": ["Condition/999"]}
        self.assertTrue(check_answer(answer, RECORDS))

    def test_insufficient_needs_no_citation(self):
        self.assertEqual(check_answer({"status": "insufficient"}, RECORDS), [])


if __name__ == "__main__":
    unittest.main()
