# Kickoff: first-principles rethink (start of a fresh session)

Paste this into a new session in this repo, or say "read docs/retro/kickoff.md and follow it".

## Situation
Health Frontier NYC hackathon, Jason solo. Submit the GitHub repo by **12:30 pm ET Sat Dec 5** (hard 1:00), then a
3-minute screen-share demo. Rubric, each scored 1 to 5: Impact & problem 30%, AI innovation & technical 30%,
Feasibility (working prototype, safety, privacy, deployment) 25%, Presentation & demo 15%.

Friday night's plan did not land. Read, in this order and nothing more before talking to Jason:
1. `docs/retro/README.md`: what works, what failed, what Jason wants, where the last session failed him.
2. `docs/retro/transcript.md`: Jason's 41 messages verbatim. His words are the requirements, not the old docs.
`docs/plan.md`, `docs/context.md` and the code are a previous agent's choices: assets to reuse or drop, not a spec.

## How to run this session
1. **Ask first.** One batch of questions, each one whose answer changes what gets built. Touch nothing until he answers.
   Unknowns worth asking about: the one sentence he wants judges to remember; which existing pieces he wants to keep or
   drop (phone app, on-device MedGemma 2, dashboard, exporters, benchmark harness, LoRA); what "technically interesting"
   means to him (a trained-model result, a new system, a live feat on stage); how many hours he will work before 12:30
   given sleep; whether a volunteer stays in the demo.
2. **Then bring two or three directions, no more**, each on one screen: the product in one sentence; the demo moment in
   the 3 minutes; a 1 to 5 score per rubric criterion with the reason; the core technical claim and the cheapest test of
   it (Mac first, minutes not hours); what it reuses; hours to build; Modal cost. Recommend one. Jason decides.
3. **Before calling anything novel, search for prior work.** Before stating any figure, verify it at the primary source
   (a Haiku or Sonnet subagent is fine). Unverified numbers are what he is angriest about.
4. **Once he picks,** write the plan and a hard Modal dollar cap into `docs/plan.md`, get one yes, then work
   autonomously inside it: launch, relaunch, fix and rerun without re-asking. Stop only to exceed the cap or change the
   goal. The first step of any compute plan is a small run that tests the core claim.
5. Explain plainly as you go: he wants to understand the system, not trust it.

## Constraints
- Modal: about $225 of credits left; usage cap $220, spend limit $0, his card is never charged. A100 40 GB $2.19/hr,
  L4 $0.74/hr. Small things run on his Mac (M4 Pro, 24 GB, about 3 GB free disk).
- Devices: Jason's iPhone 16 Pro only. Never install to "Gavin's iPhone".
- One session. Do not start other sessions or Devin runs without asking; he lost track of ten last night.
- Subagents use `model: "sonnet"` (Haiku for mechanical checks). No git commit unless he asks. No em dashes.
- Scope: defensive public health only; synthetic patients only; never characterize or model pathogens.
- He chooses the product name. He dislikes the current UI and the line "Talk, do not fill in forms."
- Protect his sleep: timebox to the hours he gives you.
