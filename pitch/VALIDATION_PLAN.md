# Validation plan

Real value and problem validation is 20% of the score, and the judges’ January bar
is explicit: **a named user and a real conversation**, honest limits, and a first
idea of who pays. The finals ask for real users over weeks, with results.

Judges score each claim at one of three levels: **explained → demonstrated →
validated**. This plan moves each claim up one level.

| Claim in the deck | Today | By 4 January | By the May final |
|---|---|---|---|
| Parents worry about what children absorb from videos | Explained (sourced stats) | **Validated**: 10 parent interviews, quotes in the deck | Pilot usage data |
| Truthcast gets the facts right | Demonstrated (tests, eval harness) | **Demonstrated**: live eval result published | Validated on real school videos, with error rates |
| Schools would pay | Explained | 2 conversations with school leads; a price they name | **Validated**: one signed pilot or letter of intent |
| It costs what we say | Estimated | **Measured** from run logs | Measured at pilot volume |

## 1. Parent interviews (10, before 4 January)

Who: parents of children aged 8–14 in the UAE, Arabic- and English-speaking.
Where: school WhatsApp groups, friends of friends, community centres.
Length: 15 minutes. Ask permission to quote; anonymise unless they say yes.

Ask about the past, not the future. People are bad at predicting what they will do.

1. What did your child last watch on YouTube that taught them something? Tell me about it.
2. Has your child repeated something from a video as fact that you weren’t sure about? What was it? What did you do?
3. How did you check it, if you did? How long did it take?
4. In Arabic content specifically, where would you go to check a claim?
5. Has a video or a forwarded message ever caused an argument or a worry in your family? What happened?
6. *(Show Truthcast on one of their examples.)* What did you expect it to say? What surprised you?
7. Would you use this again next week? What would stop you?
8. If the school offered this, would you use it? If it cost AED 19 a month, would you pay?

Record per interview: date, child’s age, language, their example video, what they do
today, the exact quote, would they use it again (yes/no/why).

## 2. School conversations (2–3, before 4 January)

Who: heads of digital learning, librarians, or media-literacy leads at UAE schools.

1. How do you teach students to judge what they watch online today?
2. When a class is talking about a viral video, what happens?
3. Walk through a lesson where you would use this. What would you need it to do?
4. What would a safeguarding review need to see before you could use it?
5. Who signs off a tool like this, and from which budget? What do comparable tools cost you?

## 3. Pilot design (January–March, inside the accelerator)

- **2 schools, 3 weeks, 4–6 teachers each.** Each teacher gets an access code.
- Teachers check the videos their classes are discussing, at least two a week.
- **Measured automatically:** checks run, claims checked, claims dropped, corrections shown, flags raised, cost per check (all from run logs and the flag queue).
- **Measured by asking:** a 5-question survey at the end of weeks 1 and 3; one 20-minute debrief per teacher.
- **Success:** ≥ 70% of teachers use it in week 3 without a reminder; flagged-and-upheld errors ≤ 1 per 50 confirmed facts; at least one school asks to continue on a paid plan.

## Honest limits (say them before the judges find them)

- Breaking news checks badly: the web hasn’t caught up, so claims come back unverified and are dropped. That is correct, but the digest will be thin.
- Contested topics come back thin for the same reason.
- Simplifying can shave nuance. The prompts forbid dropping the qualifier that made something true, and every fact carries its sources, but read the full explanation when it matters.
- Arabic reading level is set by the prompt, not measured by a formula.
- Whisper is slow on long audio without a GPU; captioned videos are fast.
