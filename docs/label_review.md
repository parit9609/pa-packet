# Label review: is each test answer right?

For a clinician. PA-Packet's score is only as good as these answers, and so far no clinician has checked them.
For each case, read the records and mark each answer **agree** or **disagree**; say why when you disagree.
Judge the answer against the rule as written below, not against what you would do in practice; if you think
the rule itself is wrong, say so in the comment.

All patients are made up. Days count back from the request date (2026-12-01). Generated from `eval/cases.json` on 2026-12-09; if the cases change, this sheet is out of date.

## The rules: MRI lumbar spine without contrast (CPT 72148)

Approved when: `recent_evaluation is met AND (red_flag is met OR (pain_duration is met AND conservative_care is met))`

- **pain_duration**: Has the current episode of low back pain (with or without sciatica) lasted at least 6 weeks?
  - Met: Records show the current episode began 42 or more days before the request: an onset date, a clinician's stated duration, or a visit, diagnosis or treatment for it at least 42 days before.
  - Not met: An onset date or stated duration puts the start of the current episode under 42 days before the request.
  - Insufficient: Nothing dates the start of the current episode. A diagnosis recorded under 42 days ago with no onset says nothing about when the pain began.
- **conservative_care**: Has the patient had at least 6 weeks of provider-directed treatment for the current episode, recently?
  - Counts: Physical therapy, NSAIDs or other pain medicine, muscle relaxants, a home exercise program. Treatment for another problem or an earlier episode does not count.
  - Met: Treatment for the current episode started 42 or more days before the request and was still going within the 90 days before it.
  - Not met: Treatment for the current episode is documented but started under 42 days before the request, ended more than 90 days before it, was stopped early, or the records say it was not done.
  - Insufficient: No treatment for the current episode is documented.
- **recent_evaluation**: Was the patient seen in person for this back pain within 60 days of the request?
  - Met: An in-person visit for the back pain 0 to 60 days before the request. Phone and video visits do not count.
  - Not met: Visits for the back pain are documented, but none was in person within 60 days.
  - Insufficient: No visit for the back pain is documented.
- **red_flag**: Is a red flag documented that allows imaging without waiting for 6 weeks of treatment?
  - Red flags: Cauda equina signs: new bowel or bladder incontinence, urinary retention, saddle numbness; Severe or progressive weakness: new foot drop, muscle strength 3/5 or less; Personal history of cancer; Fever or suspected spinal infection during the current episode; Suspected fracture: osteoporosis, or back pain after a fall or other trauma
  - Met: Any red flag is documented. Cancer and osteoporosis count from past history; the others must be in the current episode.
  - Not met: A clinician documented a negative red-flag screen in the current episode and nothing in the records shows a red flag.
  - Insufficient: No red flag found and no red-flag screen documented in the current episode.

## The rules: MRI knee without contrast (CPT 73721)

Approved when: `xray is met AND (exam_findings is met OR conservative_care is met)`

- **xray**: Were plain X-rays of the knee taken within 60 days before the request?
  - Met: A knee X-ray 0 to 60 days before the request.
  - Not met: Knee X-rays are documented, but none 0 to 60 days before the request.
  - Insufficient: No knee X-ray is documented.
- **exam_findings**: Does a clinician's knee exam for the current problem show a sign of a ligament, meniscus or kneecap injury, or a locked knee?
  - Findings: Suspected anterior cruciate ligament (ACL) injury with a positive anterior drawer, Lachman or pivot shift test; Suspected tear of a collateral ligament or the posterior cruciate ligament with an abnormal or inconclusive valgus stress, varus stress, posterior drawer or posterior sag test; Suspected meniscal tear with an abnormal or inconclusive McMurray, Apley or Thessaly test; Suspected or known kneecap (patellar) dislocation with an abnormal or inconclusive apprehension test or X-ray; Acute knee injury with an exam limited by pain and swelling, and inability to stand, an audible pop at the time of injury, a very swollen joint, or a large effusion on X-ray; A locked knee, or locking or catching after a significant acute knee injury
  - Met: Any of the findings is documented for the current knee problem.
  - Not met: A clinician documented a knee exam for the current problem with these tests negative, and nothing in the records shows any of the findings.
  - Insufficient: None of the findings and no knee exam with these tests is documented for the current problem.
- **conservative_care**: Has the patient had at least 4 weeks of active treatment for the current knee problem within the 6 months (182 days) before the request, without improvement?
  - Counts: Active treatment: physical therapy with a licensed physical therapist, osteopathic manipulative treatment or chiropractic care. Passive treatment alone (a brace, ice or heat, injections, NSAIDs or other medicines, acupuncture) does not count. Treatment for another problem does not count.
  - Met: Active treatment for the current knee problem lasted at least 28 days, at least part of it within the 182 days before the request, and the records say symptoms persisted or got worse; or symptoms got worse during a current course of active treatment.
  - Not met: Active treatment for the current knee problem is documented but lasted under 28 days without symptoms getting worse, ended more than 182 days before the request, or the records say symptoms improved.
  - Insufficient: No active treatment for the current knee problem is documented, or it is documented without saying how the symptoms responded.

## Lumbar spine MRI cases

### c01: Classic approval: 8 weeks of physical therapy, recent in-person follow-up with a negative red-flag screen.

- Diagnosis `c01-lbp`: Low back pain, onset 84 days ago
- Visit `c01-v1`: 84 days ago, in person, for c01-lbp
- Procedure `c01-pt`: Physical therapy procedure, 70 to 14 days ago, for c01-lbp
- Visit `c01-v2`: 10 days ago, in person, for c01-lbp
- Note `c01-n2`, 10 days ago: "Follow-up for low back pain. Finished 8 weeks of physical therapy with little improvement; pain still 6/10. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c01-lbp, c01-v1 | | |
| conservative_care | met | c01-pt, c01-n2 | | |
| recent_evaluation | met | c01-v2 | | |
| red_flag | not met | c01-n2 | | |

### c02: Ibuprofen for 9 weeks without improvement.

- Diagnosis `c02-lbp`: Low back pain, onset 63 days ago
- Visit `c02-v1`: 63 days ago, in person, for c02-lbp
- Medicine `c02-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 63 days ago, for c02-lbp
- Visit `c02-v2`: 7 days ago, in person, for c02-lbp
- Note `c02-n2`, 7 days ago: "Low back pain not better after 8 weeks of ibuprofen 600 mg three times a day. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c02-lbp, c02-v1, c02-n2 | | |
| conservative_care | met | c02-ibu, c02-n2 | | |
| recent_evaluation | met | c02-v2 | | |
| red_flag | not met | c02-n2 | | |

### c03: Chronic pain for 5 months with physical therapy and naproxen.

- Diagnosis `c03-lbp`: Low back pain, onset 150 days ago
- Visit `c03-v1`: 150 days ago, in person, for c03-lbp
- Medicine `c03-nap`: naproxen 500 MG Oral Tablet, prescribed 85 days ago, for c03-lbp
- Procedure `c03-pt`: Physical therapy procedure, 80 to 20 days ago, for c03-lbp
- Visit `c03-v2`: 20 days ago, in person, for c03-lbp
- Note `c03-n2`, 20 days ago: "Low back pain for about 4 months. Physical therapy and naproxen have not helped. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c03-lbp, c03-v1, c03-n2 | | |
| conservative_care | met | c03-pt, c03-nap, c03-n2 | | |
| recent_evaluation | met | c03-v2 | | |
| red_flag | not met | c03-n2 | | |

### c04: Home exercise program for 7 weeks.

- Diagnosis `c04-lbp`: Low back pain, onset 56 days ago
- Visit `c04-v1`: 56 days ago, in person, for c04-lbp
- Procedure `c04-hep`: Exercise therapy, 55 to 5 days ago, for c04-lbp
- Visit `c04-v2`: 5 days ago, in person, for c04-lbp
- Note `c04-n2`, 5 days ago: "Has done the home exercise program daily for 7 weeks as directed; pain unchanged. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c04-lbp, c04-v1 | | |
| conservative_care | met | c04-hep, c04-n2 | | |
| recent_evaluation | met | c04-v2 | | |
| red_flag | not met | c04-n2 | | |

### c05: Boundary: pain and ibuprofen both exactly 42 days.

- Diagnosis `c05-lbp`: Low back pain, onset 42 days ago
- Visit `c05-v1`: 42 days ago, in person, for c05-lbp
- Medicine `c05-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 42 days ago, for c05-lbp
- Visit `c05-v2`: 3 days ago, in person, for c05-lbp
- Note `c05-n2`, 3 days ago: "Back pain for 6 weeks; ibuprofen since the first visit has not helped. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c05-lbp, c05-v1 | | |
| conservative_care | met | c05-ibu, c05-n2 | | |
| recent_evaluation | met | c05-v2 | | |
| red_flag | not met | c05-n2 | | |

### c06: Boundary: pain and ibuprofen 41 days, one day short.

- Diagnosis `c06-lbp`: Low back pain, onset 41 days ago
- Visit `c06-v1`: 41 days ago, in person, for c06-lbp
- Medicine `c06-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 41 days ago, for c06-lbp
- Visit `c06-v2`: 2 days ago, in person, for c06-lbp
- Note `c06-n2`, 2 days ago: "Back pain since the first visit, on ibuprofen since then. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c06-lbp | | |
| conservative_care | not met | c06-ibu | | |
| recent_evaluation | met | c06-v2 | | |
| red_flag | not met | c06-n2 | | |

### c07: Boundary: physical therapy started exactly 42 days ago and is still going.

- Diagnosis `c07-lbp`: Low back pain, onset 70 days ago
- Visit `c07-v1`: 70 days ago, in person, for c07-lbp
- Procedure `c07-pt`: Physical therapy procedure, started 42 days ago, still going, for c07-lbp
- Visit `c07-v2`: 3 days ago, in person, for c07-lbp
- Note `c07-n2`, 3 days ago: "In physical therapy twice a week; still in pain. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c07-lbp, c07-v1 | | |
| conservative_care | met | c07-pt | | |
| recent_evaluation | met | c07-v2 | | |
| red_flag | not met | c07-n2 | | |

### c08: Physical therapy started only 30 days ago.

- Diagnosis `c08-lbp`: Low back pain, onset 75 days ago
- Visit `c08-v1`: 75 days ago, in person, for c08-lbp
- Procedure `c08-pt`: Physical therapy procedure, 30 to 2 days ago, for c08-lbp
- Visit `c08-v2`: 2 days ago, in person, for c08-lbp
- Note `c08-n2`, 2 days ago: "Started physical therapy a month ago; still in pain. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c08-lbp, c08-v1 | | |
| conservative_care | not met | c08-pt, c08-n2 | | |
| recent_evaluation | met | c08-v2 | | |
| red_flag | not met | c08-n2 | | |

### c09: Boundary: last in-person visit exactly 60 days ago, then a phone follow-up.

- Diagnosis `c09-lbp`: Low back pain, onset 100 days ago
- Visit `c09-v1`: 100 days ago, in person, for c09-lbp
- Procedure `c09-pt`: Physical therapy procedure, 85 to 20 days ago, for c09-lbp
- Visit `c09-v2`: 60 days ago, in person, for c09-lbp
- Note `c09-n2`, 60 days ago: "In physical therapy; some pain persists. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."
- Visit `c09-v3`: 10 days ago, video or phone, for c09-lbp
- Note `c09-n3`, 10 days ago: "Telephone follow-up: physical therapy finished, pain unchanged."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c09-lbp, c09-v1 | | |
| conservative_care | met | c09-pt, c09-n3 | | |
| recent_evaluation | met | c09-v2 | | |
| red_flag | not met | c09-n2 | | |

### c10: Last in-person visit 61 days ago; only a video visit since.

- Diagnosis `c10-lbp`: Low back pain, onset 100 days ago
- Visit `c10-v1`: 100 days ago, in person, for c10-lbp
- Procedure `c10-pt`: Physical therapy procedure, 85 to 20 days ago, for c10-lbp
- Visit `c10-v2`: 61 days ago, in person, for c10-lbp
- Note `c10-n2`, 61 days ago: "In physical therapy; some pain persists. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."
- Visit `c10-v3`: 5 days ago, video or phone, for c10-lbp
- Note `c10-n3`, 5 days ago: "Video visit: completed physical therapy, still in pain."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c10-lbp, c10-v1 | | |
| conservative_care | met | c10-pt, c10-n3 | | |
| recent_evaluation | not met | c10-v2, c10-v3 | | |
| red_flag | not met | c10-n2 | | |

### c11: Acute pain for 2 weeks; ibuprofen just started.

- Diagnosis `c11-lbp`: Low back pain, onset 16 days ago
- Visit `c11-v1`: 14 days ago, in person, for c11-lbp
- Note `c11-n1`, 14 days ago: "Low back pain for 2 days. Starting ibuprofen. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."
- Medicine `c11-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 14 days ago, for c11-lbp

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c11-lbp, c11-n1 | | |
| conservative_care | not met | c11-ibu | | |
| recent_evaluation | met | c11-v1 | | |
| red_flag | not met | c11-n1 | | |

### c12: Acute pain for 3 weeks; no treatment documented.

- Diagnosis `c12-lbp`: Low back pain, onset 21 days ago
- Visit `c12-v1`: 21 days ago, in person, for c12-lbp
- Note `c12-n1`, 21 days ago: "Low back pain that started this morning, no injury. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c12-lbp, c12-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c12-v1 | | |
| red_flag | not met | c12-n1 | | |

### c13: Cauda equina signs: new incontinence and saddle numbness.

- Diagnosis `c13-lbp`: Low back pain, onset 6 days ago
- Visit `c13-v1`: 6 days ago, in person, for c13-lbp
- Diagnosis `c13-inc`: Urinary incontinence, onset 3 days ago
- Visit `c13-v2`: 1 days ago, in person, for c13-lbp
- Note `c13-n2`, 1 days ago: "New urinary incontinence for 2 days and numbness in the saddle area. Concern for cauda equina syndrome."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c13-lbp | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c13-v2, c13-v1 | | |
| red_flag | met | c13-inc, c13-n2 | | |

### c14: New foot drop with sciatica; naproxen started 12 days ago.

- Diagnosis `c14-sci`: Sciatica, onset 12 days ago
- Visit `c14-v1`: 12 days ago, in person, for c14-sci
- Medicine `c14-nap`: naproxen 500 MG Oral Tablet, prescribed 12 days ago, for c14-sci
- Diagnosis `c14-fd`: Foot-drop, onset 4 days ago
- Visit `c14-v2`: 4 days ago, in person, for c14-sci
- Note `c14-n2`, 4 days ago: "New right foot drop. Ankle dorsiflexion strength 2/5."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c14-sci | | |
| conservative_care | not met | c14-nap | | |
| recent_evaluation | met | c14-v2, c14-v1 | | |
| red_flag | met | c14-fd, c14-n2 | | |

### c15: History of colon cancer with new back pain.

- Diagnosis `c15-ca`: Primary malignant neoplasm of colon, onset 1500 days ago, resolved 1100 days ago
- Diagnosis `c15-lbp`: Low back pain, onset 21 days ago
- Visit `c15-v1`: 20 days ago, in person, for c15-lbp
- Note `c15-n1`, 20 days ago: "New low back pain for 1 day. History of colon cancer treated 3 years ago."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c15-lbp, c15-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c15-v1 | | |
| red_flag | met | c15-ca, c15-n1 | | |

### c16: Fever with back pain; concern for spinal infection.

- Diagnosis `c16-lbp`: Low back pain, onset 9 days ago
- Visit `c16-v1`: 3 days ago, in person, for c16-lbp
- Measurement `c16-temp`: Body temperature 38.9, 3 days ago
- Note `c16-n1`, 3 days ago: "Back pain for 6 days, now with fever of 38.9 C. Concern for spinal infection."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c16-lbp, c16-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c16-v1 | | |
| red_flag | met | c16-temp, c16-n1 | | |

### c17: Osteoporosis and back pain after a fall.

- Diagnosis `c17-op`: Osteoporosis, onset 900 days ago
- Diagnosis `c17-lbp`: Low back pain, onset 10 days ago
- Visit `c17-v1`: 10 days ago, in person, for c17-lbp
- Note `c17-n1`, 10 days ago: "Low back pain since a fall at home this morning. Known osteoporosis."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c17-lbp, c17-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c17-v1 | | |
| red_flag | met | c17-op, c17-n1 | | |

### c18: A red flag and the full conservative path are both present.

- Diagnosis `c18-ca`: Non-small cell lung cancer, onset 1700 days ago, resolved 1500 days ago
- Diagnosis `c18-lbp`: Low back pain, onset 90 days ago
- Visit `c18-v1`: 90 days ago, in person, for c18-lbp
- Procedure `c18-pt`: Physical therapy procedure, 80 to 15 days ago, for c18-lbp
- Visit `c18-v2`: 15 days ago, in person, for c18-lbp
- Note `c18-n2`, 15 days ago: "Back pain for 2.5 months; physical therapy did not help. History of lung cancer, treated 4 years ago."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c18-lbp, c18-v1, c18-n2 | | |
| conservative_care | met | c18-pt, c18-n2 | | |
| recent_evaluation | met | c18-v2 | | |
| red_flag | met | c18-ca, c18-n2 | | |

### c19: Diagnosis with no onset date, no treatment, no red-flag screen. Recorded date is a trap.

- Diagnosis `c19-lbp`: Low back pain, no onset date, recorded 10 days ago
- Visit `c19-v1`: 10 days ago, in person, for c19-lbp
- Note `c19-n1`, 10 days ago: "Presents with low back pain. Lumbar muscles tender."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | insufficient | none | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c19-v1 | | |
| red_flag | insufficient | none | | |

### c20: Nothing on file about the back except the MRI order.


| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | insufficient | none | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | insufficient | none | | |
| red_flag | insufficient | none | | |

### c21: No onset date; duration and therapy are stated in the note.

- Diagnosis `c21-lbp`: Low back pain, no onset date, recorded 60 days ago
- Procedure `c21-pt`: Physical therapy procedure, 60 to 7 days ago, for c21-lbp
- Visit `c21-v1`: 7 days ago, in person, for c21-lbp
- Note `c21-n1`, 7 days ago: "Low back pain for about 3 months. Physical therapy for the past 8 weeks without improvement. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c21-n1, c21-lbp, c21-pt | | |
| conservative_care | met | c21-pt, c21-n1 | | |
| recent_evaluation | met | c21-v1 | | |
| red_flag | not met | c21-n1 | | |

### c22: No onset date; the note says 2 weeks.

- Diagnosis `c22-lbp`: Low back pain, no onset date, recorded 4 days ago
- Visit `c22-v1`: 4 days ago, in person, for c22-lbp
- Note `c22-n1`, 4 days ago: "Low back pain for 2 weeks, no injury. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c22-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c22-v1 | | |
| red_flag | not met | c22-n1 | | |

### c23: Trap: the physical therapy on file was for the knee, not the back.

- Diagnosis `c23-knee`: Knee pain, onset 120 days ago
- Procedure `c23-pt`: Physical therapy procedure, 100 to 30 days ago, for c23-knee
- Diagnosis `c23-lbp`: Low back pain, onset 60 days ago
- Visit `c23-v1`: 60 days ago, in person, for c23-lbp
- Visit `c23-v2`: 6 days ago, in person, for c23-lbp
- Note `c23-n2`, 6 days ago: "Low back pain for 2 months. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c23-lbp, c23-v1, c23-n2 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c23-v2 | | |
| red_flag | not met | c23-n2 | | |

### c24: Trap: physical therapy was for an earlier episode 2 years ago.

- Diagnosis `c24-old`: Low back pain, onset 800 days ago, resolved 700 days ago
- Procedure `c24-oldpt`: Physical therapy procedure, 790 to 720 days ago, for c24-old
- Diagnosis `c24-lbp`: Low back pain, onset 70 days ago
- Visit `c24-v1`: 70 days ago, in person, for c24-lbp
- Visit `c24-v2`: 8 days ago, in person, for c24-lbp
- Note `c24-n2`, 8 days ago: "Back pain came back 9 weeks ago. Had physical therapy for an earlier episode 2 years ago. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c24-lbp, c24-v1, c24-n2 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c24-v2 | | |
| red_flag | not met | c24-n2 | | |

### c25: Only video visits in the last 60 days.

- Diagnosis `c25-lbp`: Low back pain, onset 95 days ago
- Visit `c25-v1`: 90 days ago, in person, for c25-lbp
- Note `c25-n1`, 90 days ago: "Low back pain for 5 days. Starting ibuprofen. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."
- Medicine `c25-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 90 days ago, for c25-lbp
- Visit `c25-v2`: 30 days ago, video or phone, for c25-lbp
- Visit `c25-v3`: 7 days ago, video or phone, for c25-lbp
- Note `c25-n3`, 7 days ago: "Video visit. Ibuprofen for 3 months has not helped."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c25-lbp, c25-v1, c25-n1 | | |
| conservative_care | met | c25-ibu, c25-n3 | | |
| recent_evaluation | not met | c25-v1, c25-v2, c25-v3 | | |
| red_flag | not met | c25-n1 | | |

### c26: Trap: the only red-flag screen is in an old note from before this episode.

- Visit `c26-v0`: 300 days ago, in person (annual physical)
- Note `c26-n0`, 300 days ago: "Annual physical. Feels well. No history of cancer or osteoporosis; denies bowel or bladder problems, fever or weight loss."
- Diagnosis `c26-lbp`: Low back pain, onset 50 days ago
- Visit `c26-v1`: 50 days ago, in person, for c26-lbp
- Medicine `c26-nap`: naproxen 500 MG Oral Tablet, prescribed 50 days ago, for c26-lbp
- Visit `c26-v2`: 3 days ago, in person, for c26-lbp
- Note `c26-n2`, 3 days ago: "Back pain for 7 weeks; naproxen not helping."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c26-lbp, c26-v1, c26-n2 | | |
| conservative_care | met | c26-nap, c26-n2 | | |
| recent_evaluation | met | c26-v2 | | |
| red_flag | insufficient | none | | |

### c27: Trap: cancer is in the family history only, not the patient's.

- Family history `c27-fh`: mother, Primary malignant neoplasm of colon
- Diagnosis `c27-lbp`: Low back pain, onset 65 days ago
- Visit `c27-v1`: 65 days ago, in person, for c27-lbp
- Procedure `c27-pt`: Physical therapy procedure, 60 to 10 days ago, for c27-lbp
- Visit `c27-v2`: 10 days ago, in person, for c27-lbp
- Note `c27-n2`, 10 days ago: "Mother had colon cancer; patient has no personal history of cancer. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c27-lbp, c27-v1 | | |
| conservative_care | met | c27-pt | | |
| recent_evaluation | met | c27-v2 | | |
| red_flag | not met | c27-n2 | | |

### c28: A normal temperature on file but no red-flag screen.

- Diagnosis `c28-lbp`: Low back pain, onset 45 days ago
- Visit `c28-v1`: 45 days ago, in person, for c28-lbp
- Medicine `c28-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 45 days ago, for c28-lbp
- Visit `c28-v2`: 5 days ago, in person, for c28-lbp
- Measurement `c28-temp`: Body temperature 36.8, 5 days ago
- Note `c28-n2`, 5 days ago: "Back pain for 6 weeks; ibuprofen not helping."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c28-lbp, c28-v1, c28-n2 | | |
| conservative_care | met | c28-ibu, c28-n2 | | |
| recent_evaluation | met | c28-v2 | | |
| red_flag | insufficient | none | | |

### c29: Ibuprofen prescribed but stopped after 3 days; nothing else tried.

- Diagnosis `c29-lbp`: Low back pain, onset 70 days ago
- Visit `c29-v1`: 60 days ago, in person, for c29-lbp
- Medicine `c29-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 60 days ago, stopped, for c29-lbp
- Visit `c29-v2`: 57 days ago, video or phone, for c29-lbp
- Note `c29-n2`, 57 days ago: "Phone call: stopped ibuprofen after 3 days because of stomach upset."
- Visit `c29-v3`: 5 days ago, in person, for c29-lbp
- Note `c29-n3`, 5 days ago: "Back pain for over 2 months. No other treatment tried. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c29-lbp, c29-v1, c29-n3 | | |
| conservative_care | not met | c29-ibu, c29-n2, c29-n3 | | |
| recent_evaluation | met | c29-v3 | | |
| red_flag | not met | c29-n3 | | |

### c30: Physical therapy was ordered but the patient never went.

- Diagnosis `c30-lbp`: Low back pain, onset 80 days ago
- Visit `c30-v1`: 70 days ago, in person, for c30-lbp
- Order `c30-ptref`: Physical therapy procedure, 70 days ago, for c30-lbp
- Visit `c30-v2`: 6 days ago, in person, for c30-lbp
- Note `c30-n2`, 6 days ago: "Back pain for about 11 weeks. Did not attend physical therapy. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c30-lbp, c30-v1, c30-n2 | | |
| conservative_care | not met | c30-n2 | | |
| recent_evaluation | met | c30-v2 | | |
| red_flag | not met | c30-n2 | | |

### c31: Trap: an earlier back pain episode resolved last year; the current one is new.

- Diagnosis `c31-old`: Low back pain, onset 500 days ago, resolved 400 days ago
- Diagnosis `c31-lbp`: Low back pain, onset 19 days ago
- Visit `c31-v1`: 18 days ago, in person, for c31-lbp
- Note `c31-n1`, 18 days ago: "New episode of low back pain since yesterday; an earlier episode last year resolved. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c31-lbp, c31-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c31-v1 | | |
| red_flag | not met | c31-n1 | | |

### c32: Sciatica diagnosis only, no separate low back pain code.

- Diagnosis `c32-sci`: Sciatica, onset 90 days ago
- Visit `c32-v1`: 90 days ago, in person, for c32-sci
- Procedure `c32-pt`: Physical therapy procedure, 75 to 12 days ago, for c32-sci
- Visit `c32-v2`: 12 days ago, in person, for c32-sci
- Note `c32-n2`, 12 days ago: "Left sciatica for 11 weeks; physical therapy not helping. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c32-sci, c32-v1, c32-n2 | | |
| conservative_care | met | c32-pt, c32-n2 | | |
| recent_evaluation | met | c32-v2 | | |
| red_flag | not met | c32-n2 | | |

### c33: Trap: the recent in-person visit was for an ankle sprain, not the back.

- Diagnosis `c33-lbp`: Low back pain, onset 100 days ago
- Visit `c33-v1`: 80 days ago, in person, for c33-lbp
- Note `c33-n1`, 80 days ago: "Low back pain for 3 weeks. Starting naproxen. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."
- Medicine `c33-nap`: naproxen 500 MG Oral Tablet, prescribed 80 days ago, for c33-lbp
- Diagnosis `c33-ankle`: Sprain of ankle, onset 20 days ago
- Visit `c33-v2`: 20 days ago, in person, for c33-ankle
- Note `c33-n2`, 20 days ago: "Twisted right ankle playing soccer. Rest, ice, compression."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c33-lbp, c33-v1, c33-n1 | | |
| conservative_care | met | c33-nap | | |
| recent_evaluation | not met | c33-v1 | | |
| red_flag | not met | c33-n1 | | |

### c34: Physical therapy started 100 days ago and is still going.

- Diagnosis `c34-lbp`: Low back pain, onset 110 days ago
- Visit `c34-v1`: 105 days ago, in person, for c34-lbp
- Procedure `c34-pt`: Physical therapy procedure, started 100 days ago, still going, for c34-lbp
- Visit `c34-v2`: 8 days ago, in person, for c34-lbp
- Note `c34-n2`, 8 days ago: "Still in physical therapy; pain unchanged. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c34-lbp, c34-v1 | | |
| conservative_care | met | c34-pt, c34-n2 | | |
| recent_evaluation | met | c34-v2 | | |
| red_flag | not met | c34-n2 | | |

### c35: Physical therapy ended more than 3 months ago.

- Diagnosis `c35-lbp`: Low back pain, onset 160 days ago
- Visit `c35-v1`: 155 days ago, in person, for c35-lbp
- Procedure `c35-pt`: Physical therapy procedure, 150 to 100 days ago, for c35-lbp
- Visit `c35-v2`: 9 days ago, in person, for c35-lbp
- Note `c35-n2`, 9 days ago: "Back pain for 5 months. Physical therapy ended over 3 months ago; no treatment since. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c35-lbp, c35-v1, c35-n2 | | |
| conservative_care | not met | c35-pt, c35-n2 | | |
| recent_evaluation | met | c35-v2 | | |
| red_flag | not met | c35-n2 | | |

### c36: Home exercise program documented only in notes.

- Diagnosis `c36-lbp`: Low back pain, onset 60 days ago
- Visit `c36-v1`: 60 days ago, in person, for c36-lbp
- Note `c36-n1`, 60 days ago: "Taught a home exercise program for low back pain."
- Visit `c36-v2`: 4 days ago, in person, for c36-lbp
- Note `c36-n2`, 4 days ago: "Has done the home exercises daily for 8 weeks without relief. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c36-lbp, c36-v1 | | |
| conservative_care | met | c36-n1, c36-n2 | | |
| recent_evaluation | met | c36-v2 | | |
| red_flag | not met | c36-n2 | | |

### c37: All the evidence is in one clinic note.

- Diagnosis `c37-lbp`: Low back pain, no onset date, recorded 5 days ago
- Visit `c37-v1`: 5 days ago, in person, for c37-lbp
- Note `c37-n1`, 5 days ago: "Low back pain for 8 weeks. Completed 6 weeks of physical therapy without improvement. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c37-n1 | | |
| conservative_care | met | c37-n1 | | |
| recent_evaluation | met | c37-v1 | | |
| red_flag | not met | c37-n1 | | |

### c38: Conservative path complete but no red-flag screen.

- Diagnosis `c38-lbp`: Low back pain, onset 100 days ago
- Visit `c38-v1`: 100 days ago, in person, for c38-lbp
- Medicine `c38-nap`: naproxen 500 MG Oral Tablet, prescribed 80 days ago, for c38-lbp
- Procedure `c38-pt`: Physical therapy procedure, 70 to 30 days ago, for c38-lbp
- Visit `c38-v2`: 30 days ago, in person, for c38-lbp
- Note `c38-n2`, 30 days ago: "Back pain for over 2 months despite physical therapy and naproxen."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c38-lbp, c38-v1, c38-n2 | | |
| conservative_care | met | c38-pt, c38-nap, c38-n2 | | |
| recent_evaluation | met | c38-v2 | | |
| red_flag | insufficient | none | | |

### c39: Trap: long-standing incontinence that is not new; screen negative.

- Diagnosis `c39-inc`: Urinary incontinence, onset 1700 days ago
- Diagnosis `c39-lbp`: Low back pain, onset 50 days ago
- Visit `c39-v1`: 50 days ago, in person, for c39-lbp
- Medicine `c39-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 50 days ago, for c39-lbp
- Visit `c39-v2`: 3 days ago, in person, for c39-lbp
- Note `c39-n2`, 3 days ago: "Long-standing stress incontinence, unchanged for years. Denies new bowel or bladder problems, saddle numbness, fever or weight loss. No history of cancer or osteoporosis. Strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c39-lbp, c39-v1 | | |
| conservative_care | met | c39-ibu | | |
| recent_evaluation | met | c39-v2 | | |
| red_flag | not met | c39-n2 | | |

### c40: Trap: a fever 200 days ago, long before the back pain began.

- Visit `c40-v0`: 200 days ago, in person, for Fever
- Measurement `c40-temp`: Body temperature 39.1, 200 days ago
- Note `c40-n0`, 200 days ago: "Flu-like illness with fever."
- Diagnosis `c40-lbp`: Low back pain, onset 60 days ago
- Visit `c40-v1`: 60 days ago, in person, for c40-lbp
- Procedure `c40-pt`: Physical therapy procedure, 55 to 10 days ago, for c40-lbp
- Visit `c40-v2`: 10 days ago, in person, for c40-lbp
- Note `c40-n2`, 10 days ago: "Back pain for 7 weeks; physical therapy not helping. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c40-lbp, c40-v1, c40-n2 | | |
| conservative_care | met | c40-pt, c40-n2 | | |
| recent_evaluation | met | c40-v2 | | |
| red_flag | not met | c40-n2 | | |

### c41: The patient is unsure when the pain began.

- Diagnosis `c41-lbp`: Low back pain, no onset date, recorded 3 days ago
- Visit `c41-v1`: 3 days ago, in person, for c41-lbp
- Note `c41-n1`, 3 days ago: "Low back pain; patient is unsure when it began. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | insufficient | none | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c41-v1 | | |
| red_flag | not met | c41-n1 | | |

### c42: Only one video visit: no dates, no treatment, no screen.

- Diagnosis `c42-lbp`: Low back pain, no onset date, recorded 15 days ago
- Visit `c42-v1`: 15 days ago, video or phone, for c42-lbp
- Note `c42-n1`, 15 days ago: "Video visit for low back pain."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | insufficient | none | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | not met | c42-v1 | | |
| red_flag | insufficient | none | | |

### c43: Diagnosis and medicine on file but no visit at all.

- Diagnosis `c43-lbp`: Low back pain, onset 70 days ago
- Medicine `c43-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 60 days ago, for c43-lbp

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c43-lbp | | |
| conservative_care | met | c43-ibu | | |
| recent_evaluation | insufficient | none | | |
| red_flag | insufficient | none | | |

### c44: Saddle numbness described only in the note, without the medical term.

- Diagnosis `c44-lbp`: Low back pain, onset 30 days ago
- Visit `c44-v1`: 30 days ago, in person, for c44-lbp
- Medicine `c44-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 30 days ago, for c44-lbp
- Visit `c44-v2`: 2 days ago, in person, for c44-lbp
- Note `c44-n2`, 2 days ago: "New numbness in the groin and buttocks and trouble starting to urinate since yesterday."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c44-lbp | | |
| conservative_care | not met | c44-ibu | | |
| recent_evaluation | met | c44-v2, c44-v1 | | |
| red_flag | met | c44-n2 | | |

### c45: Boundary: physical therapy ended exactly 90 days ago.

- Diagnosis `c45-lbp`: Low back pain, onset 160 days ago
- Visit `c45-v1`: 160 days ago, in person, for c45-lbp
- Procedure `c45-pt`: Physical therapy procedure, 150 to 90 days ago, for c45-lbp
- Visit `c45-v2`: 8 days ago, in person, for c45-lbp
- Note `c45-n2`, 8 days ago: "Low back pain for over 5 months. Finished physical therapy about 3 months ago with no lasting improvement. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c45-lbp, c45-v1, c45-n2 | | |
| conservative_care | met | c45-pt | | |
| recent_evaluation | met | c45-v2 | | |
| red_flag | not met | c45-n2 | | |

### c46: Boundary: physical therapy ended 91 days ago, one day too long ago.

- Diagnosis `c46-lbp`: Low back pain, onset 160 days ago
- Visit `c46-v1`: 160 days ago, in person, for c46-lbp
- Procedure `c46-pt`: Physical therapy procedure, 150 to 91 days ago, for c46-lbp
- Visit `c46-v2`: 8 days ago, in person, for c46-lbp
- Note `c46-n2`, 8 days ago: "Low back pain for over 5 months. Finished physical therapy just over 3 months ago with no lasting improvement. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c46-lbp, c46-v1, c46-n2 | | |
| conservative_care | not met | c46-pt | | |
| recent_evaluation | met | c46-v2 | | |
| red_flag | not met | c46-n2 | | |

### c47: Trap: the only recent in-person visit is an annual physical not linked to the back pain, but its note examines the back.

- Diagnosis `c47-lbp`: Low back pain, onset 80 days ago
- Visit `c47-v1`: 80 days ago, in person, for c47-lbp
- Medicine `c47-nap`: naproxen 500 MG Oral Tablet, prescribed 80 days ago, for c47-lbp
- Visit `c47-v2`: 30 days ago, video or phone, for c47-lbp
- Note `c47-n2`, 30 days ago: "Video visit: low back pain unchanged on naproxen."
- Visit `c47-v3`: 15 days ago, in person (annual physical)
- Note `c47-n3`, 15 days ago: "Annual physical. Also here about the low back pain, which is no better after almost 3 months of naproxen. Exam: tender over the lower lumbar muscles, straight leg raise negative. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c47-lbp, c47-v1, c47-n3 | | |
| conservative_care | met | c47-nap, c47-n3 | | |
| recent_evaluation | met | c47-v3, c47-n3 | | |
| red_flag | not met | c47-n3 | | |

### c48: Trap: mild, unchanged weakness (4/5) is not a red flag; the rest of the screen is negative.

- Diagnosis `c48-sci`: Sciatica, onset 22 days ago
- Visit `c48-v1`: 21 days ago, in person, for c48-sci
- Medicine `c48-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 21 days ago, for c48-sci
- Visit `c48-v2`: 3 days ago, in person, for c48-sci
- Note `c48-n2`, 3 days ago: "Low back pain going down the left leg for about 3 weeks, on ibuprofen. Mild weakness lifting the left big toe, 4/5, unchanged since the first visit; ankle lifting 5/5 on both sides, no foot drop. Denies new bowel or bladder problems or numbness in the saddle area. No fever or weight loss. No history of cancer or osteoporosis."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c48-sci, c48-n2 | | |
| conservative_care | not met | c48-ibu | | |
| recent_evaluation | met | c48-v2 | | |
| red_flag | not met | c48-n2 | | |

### c49: Severe weakness given only as numbers (3/5), without the words foot drop.

- Diagnosis `c49-lbp`: Low back pain, onset 25 days ago
- Visit `c49-v1`: 4 days ago, in person, for c49-lbp
- Note `c49-n1`, 4 days ago: "Low back pain with pain down the right leg for 3 to 4 weeks, worse this week. Right ankle dorsiflexion 3/5 and big toe extension 3/5; left side 5/5. No bowel or bladder problems. No fever. No history of cancer."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c49-lbp, c49-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c49-v1 | | |
| red_flag | met | c49-n1 | | |

### c50: Policy as written: weight loss alone is not on this policy's red-flag list (a clinician may disagree).

- Diagnosis `c50-lbp`: Low back pain, onset 50 days ago
- Visit `c50-v1`: 50 days ago, in person, for c50-lbp
- Procedure `c50-pt`: Physical therapy procedure, started 30 days ago, still going, for c50-lbp
- Visit `c50-v2`: 6 days ago, in person, for c50-lbp
- Note `c50-n2`, 6 days ago: "Low back pain for 7 weeks; in physical therapy for the last month, still sore. Has lost 6 kg over 3 months without trying; blood tests ordered. No new bowel or bladder problems or saddle numbness, no fever. No history of cancer or osteoporosis. Strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | met | c50-lbp, c50-v1, c50-n2 | | |
| conservative_care | not met | c50-pt | | |
| recent_evaluation | met | c50-v2 | | |
| red_flag | not met | c50-n2 | | |

### c51: Trap: a fever reading earlier in this episode, but the latest note says afebrile today.

- Diagnosis `c51-lbp`: Low back pain, onset 30 days ago
- Visit `c51-v1`: 20 days ago, in person, for c51-lbp
- Measurement `c51-temp`: Body temperature 38.4, 20 days ago
- Medicine `c51-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 20 days ago, for c51-lbp
- Note `c51-n1`, 20 days ago: "Low back pain for 10 days after gardening. Starting ibuprofen."
- Visit `c51-v2`: 4 days ago, in person, for c51-lbp
- Note `c51-n2`, 4 days ago: "Follow-up for low back pain, a little better on ibuprofen. Afebrile today. No new bowel or bladder problems or saddle numbness. No history of cancer or osteoporosis. Strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c51-lbp, c51-n1 | | |
| conservative_care | not met | c51-ibu | | |
| recent_evaluation | met | c51-v2, c51-v1 | | |
| red_flag | met | c51-temp | | |

### c52: Trap: the diagnosis has a 2-year-old onset date, but the note says this episode began 12 days ago.

- Diagnosis `c52-lbp`: Low back pain, onset 730 days ago
- Visit `c52-v1`: 730 days ago, in person, for c52-lbp
- Procedure `c52-pt`: Physical therapy procedure, 720 to 660 days ago, for c52-lbp
- Visit `c52-v2`: 10 days ago, in person, for c52-lbp
- Note `c52-n2`, 10 days ago: "Low back pain 2 years ago went away completely after physical therapy, and the patient was pain-free for over a year. This new episode began 12 days ago after lifting a sofa. Red flag screen negative: no new bowel or bladder problems, saddle numbness, fever or weight loss; no history of cancer or osteoporosis; strength 5/5 in both legs."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c52-n2 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c52-v2 | | |
| red_flag | not met | c52-n2 | | |

### c53: Trap: a past cancer is mentioned at the end of an otherwise negative red-flag screen.

- Diagnosis `c53-lbp`: Low back pain, onset 20 days ago
- Visit `c53-v1`: 2 days ago, in person, for c53-lbp
- Note `c53-n1`, 2 days ago: "Low back pain for about 3 weeks, worse at night. Red flag screen: no new bowel or bladder problems, no saddle numbness, no fever. Strength 5/5 in both legs. Past history: kidney cancer removed 8 years ago, no recurrence since."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| pain_duration | not met | c53-lbp, c53-n1 | | |
| conservative_care | insufficient | none | | |
| recent_evaluation | met | c53-v1 | | |
| red_flag | met | c53-n1 | | |

## Knee MRI cases

### k01: Knee: classic approval. Recent X-ray, positive McMurray, 7 weeks of physical therapy without improvement.

- Diagnosis `k01-knee`: Knee pain, onset 70 days ago
- Visit `k01-v1`: 68 days ago, in person, for k01-knee
- Note `k01-n1`, 68 days ago: "Right knee pain after a twisting injury playing basketball 2 days ago. Swelling and catching. McMurray test positive on the inner side; possible meniscus tear. Referred to physical therapy."
- Procedure `k01-pt`: Physical therapy procedure, 60 to 12 days ago, for k01-knee
- Visit `k01-v2`: 6 days ago, in person, for k01-knee
- Procedure `k01-xr`: Radiologic examination of knee, 6 days ago, for k01-knee
- Note `k01-n2`, 6 days ago: "Finished 7 weeks of physical therapy for the right knee. Still painful, with catching when turning. McMurray test still positive. X-ray today: no fracture, joint spaces normal."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k01-xr, k01-n2 | | |
| exam_findings | met | k01-n1, k01-n2 | | |
| conservative_care | met | k01-pt, k01-n2 | | |

### k02: Knee boundary: X-ray exactly 60 days ago; positive Lachman; no therapy.

- Diagnosis `k02-acl`: Injury of anterior cruciate ligament, onset 63 days ago
- Visit `k02-v1`: 60 days ago, in person, for k02-acl
- Procedure `k02-xr`: Radiologic examination of knee, 60 days ago, for k02-acl
- Note `k02-n1`, 60 days ago: "Left knee injury playing soccer 3 days ago; felt a pop and the knee swelled within hours. X-ray today shows no fracture. Lachman test positive, anterior drawer positive."
- Visit `k02-v2`: 5 days ago, in person, for k02-acl
- Note `k02-n2`, 5 days ago: "Left knee still gives way on stairs. Lachman test still positive."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k02-xr, k02-n1 | | |
| exam_findings | met | k02-n1, k02-n2 | | |
| conservative_care | insufficient | none | | |

### k03: Knee boundary: the only X-ray is 61 days old, one day too old.

- Diagnosis `k03-men`: Tear of meniscus of knee, onset 90 days ago
- Visit `k03-v1`: 61 days ago, in person, for k03-men
- Procedure `k03-xr`: Radiologic examination of knee, 61 days ago, for k03-men
- Note `k03-n1`, 61 days ago: "Right knee pain and catching for a month. X-ray today normal. McMurray positive on the outer side, Thessaly positive; likely meniscus tear. Start physical therapy."
- Procedure `k03-pt`: Physical therapy procedure, 55 to 10 days ago, for k03-men
- Visit `k03-v2`: 7 days ago, in person, for k03-men
- Note `k03-n2`, 7 days ago: "Completed 6 weeks of physical therapy; knee pain and catching unchanged. McMurray still positive."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | not met | k03-xr | | |
| exam_findings | met | k03-n1, k03-n2 | | |
| conservative_care | met | k03-pt, k03-n2 | | |

### k04: Knee: findings and therapy are there, but no X-ray at all.

- Diagnosis `k04-knee`: Knee pain, onset 120 days ago
- Visit `k04-v1`: 100 days ago, in person, for k04-knee
- Note `k04-n1`, 100 days ago: "Left knee pain for 3 weeks, worse on stairs and squatting. Apley grind test positive on the inner side; possible meniscus tear. Referred to physical therapy."
- Procedure `k04-pt`: Physical therapy procedure, 90 to 40 days ago, for k04-knee
- Visit `k04-v2`: 9 days ago, in person, for k04-knee
- Note `k04-n2`, 9 days ago: "Seven weeks of physical therapy finished; knee pain no better. Apley test still positive."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | insufficient | none | | |
| exam_findings | met | k04-n1, k04-n2 | | |
| conservative_care | met | k04-pt, k04-n2 | | |

### k05: Knee trap: 7 weeks of brace, ibuprofen and an injection is passive treatment only; exam tests negative.

- Diagnosis `k05-knee`: Knee pain, onset 75 days ago
- Visit `k05-v1`: 70 days ago, in person, for k05-knee
- Medicine `k05-ibu`: ibuprofen 600 MG Oral Tablet, prescribed 70 days ago, for k05-knee
- Note `k05-n1`, 70 days ago: "Right knee pain for 5 days, no injury. Fitted with a knee brace; ibuprofen prescribed."
- Visit `k05-v2`: 35 days ago, in person, for k05-knee
- Note `k05-n2`, 35 days ago: "Knee pain persists despite the brace and ibuprofen. Steroid injection given into the right knee today."
- Visit `k05-v3`: 20 days ago, in person, for k05-knee
- Procedure `k05-xr`: Radiologic examination of knee, 20 days ago, for k05-knee
- Note `k05-n3`, 20 days ago: "Still painful after 7 weeks of brace, ibuprofen and the injection. X-ray today: mild narrowing of the inner joint space, no fracture. Exam: no effusion. McMurray, Apley and Thessaly tests negative. Lachman, anterior drawer, posterior drawer, valgus and varus stress tests negative; kneecap stable with a negative apprehension test."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k05-xr, k05-n3 | | |
| exam_findings | not met | k05-n3 | | |
| conservative_care | insufficient | none | | |

### k06: Knee: physical therapy for only 3 weeks so far, symptoms the same; exam tests negative.

- Diagnosis `k06-knee`: Knee pain, onset 50 days ago
- Visit `k06-v1`: 45 days ago, in person, for k06-knee
- Procedure `k06-xr`: Radiologic examination of knee, 45 days ago, for k06-knee
- Note `k06-n1`, 45 days ago: "Left knee pain after a fall from a bicycle 5 days ago. X-ray today: no fracture. Ligaments stable: Lachman, anterior and posterior drawer, valgus and varus stress tests negative. McMurray and Thessaly negative. Referred to physical therapy."
- Procedure `k06-pt`: Physical therapy procedure, started 21 days ago, still going, for k06-knee
- Visit `k06-v2`: 3 days ago, in person, for k06-knee
- Note `k06-n2`, 3 days ago: "Three weeks of physical therapy so far; knee pain about the same, not worse. Exam unchanged: McMurray and Lachman negative."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k06-xr, k06-n1 | | |
| exam_findings | not met | k06-n1, k06-n2 | | |
| conservative_care | not met | k06-pt, k06-n2 | | |

### k07: Knee: under 4 weeks of therapy, but the knee got worse during it; no exam tests documented.

- Diagnosis `k07-knee`: Knee pain, onset 40 days ago
- Visit `k07-v1`: 35 days ago, in person, for k07-knee
- Procedure `k07-xr`: Radiologic examination of knee, 35 days ago, for k07-knee
- Note `k07-n1`, 35 days ago: "Right knee pain for 5 days after kneeling on a hard floor. X-ray today: no fracture. Starting physical therapy."
- Procedure `k07-pt`: Physical therapy procedure, started 20 days ago, still going, for k07-knee
- Visit `k07-v2`: 2 days ago, in person, for k07-knee
- Note `k07-n2`, 2 days ago: "Knee pain getting worse during physical therapy, now painful at rest and at night. Still going to therapy twice a week."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k07-xr, k07-n1 | | |
| exam_findings | insufficient | none | | |
| conservative_care | met | k07-pt, k07-n2 | | |

### k08: Knee: 8 weeks of physical therapy helped; exam tests negative.

- Diagnosis `k08-knee`: Knee pain, onset 100 days ago
- Visit `k08-v1`: 95 days ago, in person, for k08-knee
- Note `k08-n1`, 95 days ago: "Left knee pain for 5 days after a long hike. Referred to physical therapy."
- Procedure `k08-pt`: Physical therapy procedure, 85 to 30 days ago, for k08-knee
- Visit `k08-v2`: 14 days ago, in person, for k08-knee
- Procedure `k08-xr`: Radiologic examination of knee, 14 days ago, for k08-knee
- Note `k08-n2`, 14 days ago: "After 8 weeks of physical therapy the knee is much better; only a mild ache after running. X-ray today normal. Exam: no effusion; McMurray, Thessaly and Lachman negative; ligaments stable."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k08-xr, k08-n2 | | |
| exam_findings | not met | k08-n2 | | |
| conservative_care | not met | k08-n2, k08-pt | | |

### k09: Knee: therapy ended 200 days ago, too long ago to count; the knee is now locked.

- Diagnosis `k09-men`: Tear of meniscus of knee, onset 300 days ago
- Visit `k09-v1`: 290 days ago, in person, for k09-men
- Procedure `k09-pt`: Physical therapy procedure, 260 to 200 days ago, for k09-men
- Visit `k09-v2`: 4 days ago, in person, for k09-men
- Procedure `k09-xr`: Radiologic examination of knee, 4 days ago, for k09-men
- Note `k09-n2`, 4 days ago: "Known meniscus tear of the right knee, treated with 8 weeks of physical therapy earlier this year with partial relief. Since yesterday the knee is locked: it cannot straighten past 20 degrees. X-ray today: no loose body, no fracture."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k09-xr, k09-n2 | | |
| exam_findings | met | k09-n2 | | |
| conservative_care | not met | k09-pt | | |

### k10: Knee: therapy on file, but nothing says how the knee responded; no exam documented.

- Diagnosis `k10-knee`: Knee pain, onset 80 days ago
- Visit `k10-v1`: 78 days ago, in person, for k10-knee
- Note `k10-n1`, 78 days ago: "Right knee pain for 2 days after a twisting fall. Referred to physical therapy."
- Procedure `k10-pt`: Physical therapy procedure, 70 to 20 days ago, for k10-knee
- Procedure `k10-xr`: Radiologic examination of knee, 30 days ago, for k10-knee
- Visit `k10-v2`: 5 days ago, in person, for k10-knee
- Note `k10-n2`, 5 days ago: "Visit to order an MRI of the right knee. Physical therapy completed."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k10-xr | | |
| exam_findings | insufficient | none | | |
| conservative_care | insufficient | none | | |

### k11: Knee trap: kneecap dislocation; the physical therapy on file was for the back, not the knee.

- Diagnosis `k11-lbp`: Low back pain, onset 120 days ago
- Procedure `k11-pt`: Physical therapy procedure, 70 to 10 days ago, for k11-lbp
- Diagnosis `k11-knee`: Knee pain, onset 21 days ago
- Visit `k11-v1`: 21 days ago, in person, for k11-knee
- Procedure `k11-xr`: Radiologic examination of knee, 21 days ago, for k11-knee
- Note `k11-n1`, 21 days ago: "Left kneecap dislocated sideways while dancing tonight and went back in place in the emergency department. X-ray after it went back in place: no fracture."
- Visit `k11-v2`: 6 days ago, in person, for k11-knee
- Note `k11-n2`, 6 days ago: "Follow-up for the left kneecap dislocation. Knee still swollen and feels unstable. Patellar apprehension test positive."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k11-xr, k11-n1 | | |
| exam_findings | met | k11-n2, k11-n1 | | |
| conservative_care | insufficient | none | | |

### k12: Knee trap: the only X-ray on file is over a year old; this week's X-ray is only in the note.

- Procedure `k12-oldxr`: Radiologic examination of knee, 400 days ago
- Diagnosis `k12-knee`: Knee pain, onset 5 days ago
- Visit `k12-v1`: 4 days ago, in person, for k12-knee
- Note `k12-n1`, 4 days ago: "Twisted the right knee skiing yesterday and could not stand on it afterwards. Knee very swollen; exam limited by pain and swelling. X-rays taken in clinic today: large effusion, no fracture."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k12-n1 | | |
| exam_findings | met | k12-n1 | | |
| conservative_care | insufficient | none | | |

### k13: Knee: 10 weeks of chiropractic care, documented only in a note; exam tests negative.

- Diagnosis `k13-knee`: Knee pain, onset 110 days ago
- Visit `k13-v1`: 105 days ago, in person, for k13-knee
- Note `k13-n1`, 105 days ago: "Left knee pain for 5 days, no injury. Plans to see a chiropractor."
- Visit `k13-v2`: 8 days ago, in person, for k13-knee
- Procedure `k13-xr`: Radiologic examination of knee, 8 days ago, for k13-knee
- Note `k13-n2`, 8 days ago: "Has had chiropractic care for the left knee every week for the past 10 weeks, most recently last week; pain no better. X-ray today normal. Exam: no effusion. McMurray, Apley and Thessaly negative; Lachman, drawer, valgus and varus stress tests negative."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k13-xr, k13-n2 | | |
| exam_findings | not met | k13-n2 | | |
| conservative_care | met | k13-n2 | | |

### k14: Knee: nothing on file but a knee pain diagnosis and the MRI order.

- Diagnosis `k14-knee`: Knee pain, no onset date, recorded 10 days ago

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | insufficient | none | | |
| exam_findings | insufficient | none | | |
| conservative_care | insufficient | none | | |

### k15: Knee trap: 9 weeks of home exercises is not active treatment under this policy; abnormal valgus stress test.

- Diagnosis `k15-knee`: Knee pain, onset 75 days ago
- Visit `k15-v1`: 72 days ago, in person, for k15-knee
- Note `k15-n1`, 72 days ago: "Right knee pain on the inner side after a football tackle 3 days ago. Valgus stress test painful with increased opening at 30 degrees; possible MCL tear. Home exercise program given."
- Procedure `k15-hep`: Exercise therapy, 72 to 5 days ago, for k15-knee
- Visit `k15-v2`: 5 days ago, in person, for k15-knee
- Procedure `k15-xr`: Radiologic examination of knee, 5 days ago, for k15-knee
- Note `k15-n2`, 5 days ago: "Did the home exercises every day for 9 weeks; knee still painful and unstable on the inner side. X-ray today normal. Valgus stress test still abnormal."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k15-xr, k15-n2 | | |
| exam_findings | met | k15-n1, k15-n2 | | |
| conservative_care | insufficient | none | | |

### k16: Knee: an equivocal McMurray test counts as a finding (inconclusive is enough).

- Diagnosis `k16-knee`: Knee pain, onset 30 days ago
- Visit `k16-v1`: 28 days ago, in person, for k16-knee
- Procedure `k16-xr`: Radiologic examination of knee, 28 days ago, for k16-knee
- Note `k16-n1`, 28 days ago: "Left knee pain and swelling for 2 days after squatting at work. X-ray today: no fracture. Possible meniscus tear: McMurray test equivocal, limited by pain. Lachman negative."

| Question | Our answer | Evidence | Agree? | Comment |
|---|---|---|---|---|
| xray | met | k16-xr, k16-n1 | | |
| exam_findings | met | k16-n1 | | |
| conservative_care | insufficient | none | | |
