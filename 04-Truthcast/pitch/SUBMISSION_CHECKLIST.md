# Submission checklist — Create AI Agents Championship

**Submission window: 4 December 2026 → 4 January 2027.** Semi-finalists announced
29 January 2027. Grand final: first week of May 2027, where a fully working agent is
demonstrated live. All materials in English. Questions: createaiagents@bncpublishing.net.

## The three things you submit

| Item | Requirement (from Masterclass 1) | Where it is | Status |
|---|---|---|---|
| **Working prototype judges can test** | A link with a test login, *or* an executable workflow with logs, *or* a recorded run | Deploy the `Dockerfile` (below); one access code per judge | ☐ deploy · ☐ codes issued |
| **Demo video, ≤ 2 minutes** | The real agent doing a real task, start to finish | `pitch/DEMO_VIDEO_SCRIPT.md` | ☐ recorded |
| **Pitch deck** | Problem, market, competitors, how it works, security, business model, validation | Slides artifact (link in the session) | ☐ placeholders filled |
| Agent card | Task, steps, where a person decides, what it never does, edge cases | `pitch/AGENT_CARD.md` | ✅ drafted |

## How judges read an entry — in this order

1. **Try the agent** → it must work first time, behind a login, with no keys to enter.
2. **Watch the video** → must match what they just saw.
3. **Read the deck.**
4. **Check the evidence** → every number has a source on the slide.
5. **Check security** → login, no prompt injection, data protected.

## Scoring — and where Truthcast earns each part

| Criterion | Weight | Our evidence |
|---|---|---|
| Real value & problem validation | 20% | Sourced problem stats (DataReportal, Arab Youth Survey, Decree-Law 34/2021). **Gap: parent interviews** → `VALIDATION_PLAN.md` |
| Technical execution & reliability | 20% | End-to-end agent; run log per job; 122 tests incl. browser; `truthcast-eval` 40-case set. **Gap: publish a live eval run** |
| Business viability & scalability | 20% | Schools → families → API model; bottom-up market; cost per check. **Gap: price from school conversations** |
| Trust, safety & human oversight | 15% | Code-enforced evidence bar, 3-layer injection defence, access codes, per-code privacy and quota, human review queue |
| Innovation & defensibility | 15% | “What gets deleted” design; Arabic + English; eval set; shared-cache moat (roadmap) |
| Pitch & communication | 10% | Deck + 2-minute real-run video |

## Before 4 January — in this order

1. ☐ **Get an Anthropic API key** and put it in `.env` (`cp .env.example .env`).
2. ☐ **Run the eval:** `pip install -e . && truthcast-eval`. Put the numbers into the deck’s *Evidence it works* slide. If anything is UNSAFE, fix it before submitting.
3. ☐ **Deploy** (below) and run 5 real videos through it. Read each agent log; replace the cost estimate in the deck and the agent card with the measured figure.
4. ☐ **10 parent interviews, 2 school conversations** (`VALIDATION_PLAN.md`). Fill the deck’s bracketed fields with real names (with permission), quotes and prices. Remove any bracket you cannot fill.
5. ☐ **Record the demo video** (`DEMO_VIDEO_SCRIPT.md`).
6. ☐ Issue one access code per judge, plus one reviewer code for yourself. Put a code on the submission form, not in the deck.
7. ☐ Fill the team name, live link and contact on the cover and closing slides. Share the deck (its Share menu), then export it as PDF or PowerPoint if the form wants a file.
8. ☐ Final check: log in as a judge on a phone and a laptop; run one video; open the agent log.

## Deploying a judge-facing link

Any host that runs a container works (Render, Railway, Fly.io, Azure Container Apps,
a VM). The container needs about 1 GB of RAM and a persistent volume at `/data`.

```bash
docker build -t truthcast .
docker run -p 8000:8000 -v truthcast-data:/data \
  -e ANTHROPIC_API_KEY=... \
  -e TRUTHCAST_ACCESS_CODES=judge-7f3a,judge-91c2,judge-0d55 \
  -e TRUTHCAST_ADMIN_CODES=reviewer-<long-random> \
  -e TRUTHCAST_SESSION_SECRET=$(python -c "import secrets;print(secrets.token_hex(32))") \
  -e TRUTHCAST_DAILY_JOBS_PER_CODE=15 \
  truthcast
```

- The server **refuses to start** on a public interface without access codes.
- Serve it over **HTTPS** (every host above does this by default); the session cookie is marked `Secure` on HTTPS.
- Set a monthly spend limit on the Anthropic key. With 6 judges × 15 checks × ~$5, the worst case is about $450 a day; lower `TRUTHCAST_DAILY_JOBS_PER_CODE` or `TRUTHCAST_MAX_CLAIMS` (e.g. 10) to cut it.
- Videos without captions need the `asr` extra (`pip install '.[asr]'`), and are slow without a GPU. For judging, demo captioned videos.

## Mistakes the organisers said derail submissions — checked

| Mistake | Status |
|---|---|
| An agent that opens without a login, so anyone can prompt-inject it | ✅ access codes; injection defence tested |
| A login code that comes back in the conversation | ✅ the cookie holds an HMAC, never the code |
| A WhatsApp-only agent judges cannot reach | ✅ web link |
| The final outcome shown before approval, with no human in the loop | ✅ the agent takes no outward action; the review queue is the human checkpoint |
| Keys or credentials visible on screen | ✅ keys server-side only; check the video before export |
| Expecting judges to bring API keys | ✅ none needed |
| Real customer data in tests | ✅ none: public videos only |
