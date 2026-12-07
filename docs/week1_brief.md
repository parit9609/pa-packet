# Week 1 brief: what payers require for a lumbar spine MRI

As of 2026-12-07. Three public guidelines agree on the core rule. A lumbar MRI for low back pain is approved after about 6 weeks of failed treatment, or right away if a red flag is present. eviCore adds a recent in-person visit. These rules are the basis of [criteria/lumbar_mri_sample.json](../criteria/lumbar_mri_sample.json).

## Sources read

| Source | Who uses it | Scope |
| --- | --- | --- |
| [eviCore Spine Imaging Guidelines V1.0.2023](https://www.evicore.com/sites/default/files/clinical-guidelines/2023-06/Cigna-Spine-Imaging-Guideline-v102023-eff04012023_pub04242023.pdf), sections SP-1 and SP-5.1 | Cigna, effective 2023-04-01 | MRI and CT of the spine |
| [Washington L&I, Imaging Guidelines: Lumbar Spine MRI](https://www.lni.wa.gov/patient-care/treating-patients/treatment-guidelines-and-resources/_docs/LBchecklist.pdf) (2010) | Washington State workers' comp | Lumbar MRI |
| [Anthem CG-RAD-29 X-rays for Low Back Pain](https://anthem.com/medpolicies/abc/active/gl_pw_f007822.html) (reviewed 2026-08-13) | Anthem | Lumbar x-rays only; uses the same 6-week and red-flag logic |

A fourth source, the NIA/Carelon lumbar MRI guideline published by Louisiana Medicaid, blocked automated download and was not read.

## Where they agree

- **No imaging for new, uncomplicated pain.** Pain under about 6 weeks with no red flags does not justify an MRI (WA L&I, Anthem).
- **About 6 weeks of treatment first.** The treatment must have failed. eviCore requires it to be "recent (within 3 months)".
- **Red flags skip the wait.** The common ones: cauda equina signs (new bladder or bowel trouble, saddle numbness), severe or worsening weakness, cancer, infection (fever, IV drug use, weak immune system), and suspected fracture (trauma, osteoporosis).

## Where they differ

| Topic | eviCore (Cigna) | WA L&I | Anthem |
| --- | --- | --- | --- |
| Visit before imaging | In-person exam within 60 days, plus a follow-up after treatment (phone or email counts for the follow-up) | Not stated | Not stated |
| What counts as treatment | Long list: education, activity changes, NSAIDs and other pain medicine, steroids, home exercise, PT, manipulation, injections | "Medical/conservative treatment" | "Optimal medical management", not defined |
| Cancer red flag | Known metastatic cancer, or suspicion plus night pain, weight loss, or age over 70 | History of cancer, or 2 of: weight loss, no improvement after a month, age over 50 | Personal history of cancer; age over 50 is listed as a red flag on its own |
| Infection red flag | Suspicion of infection plus a risk factor; diabetes counts as one | Fever, immune suppression, IV drug use, bacteremia, high sedimentation rate | Fever, IV drug use, immune compromise |

## What we built from this

A composite policy with four criteria: pain duration, conservative care, recent in-person evaluation and red flags. An MRI is approved when the in-person visit is met and either a red flag is met, or both pain duration and conservative care are met. Each criterion defines met, not met and insufficient precisely, so labels can be checked by hand. It is simplified and is not any payer's real policy.

## What will be hard for the agent

- **Date math against the request date:** 41 days versus 42, a visit 60 versus 61 days ago.
- **Evidence that lives only in free-text notes:** "PT for 8 weeks", or saddle numbness described without the medical term.
- **No evidence versus a negative screen:** a missing red-flag screen is "insufficient", not "not met".
- **Episode boundaries:** therapy for the knee or for an earlier back pain episode does not count, and neither does a fever from months before.
- **Phone and video visits:** they do not satisfy the in-person rule.

## Billing staff interviews (not done yet)

These have to be done by a person. Questions to ask 2 billing or prior-auth staff:

1. Walk me through the last lumbar MRI prior auth you submitted. What did you look up, and where?
2. Which payers and which guidelines (eviCore, Carelon, in-house) do you deal with most?
3. What is the most common reason these requests are denied?
4. How do you find out how long the patient has had pain, and what treatment they tried?
5. How often is the evidence only in a free-text note rather than a structured field?
6. Do payers accept phone or video visits as the recent evaluation?
7. What do you do when a red flag is mentioned but not clearly documented?
8. How long does one request take you, start to finish?
9. Would a draft packet with a link to each piece of evidence save you time? What would make you distrust it?
10. Who signs off before submission, and what do they check?

## Open questions

- Which eval score counts as good enough to move on at Week 6?
- Should the policy follow one real payer closely instead of being a composite?
