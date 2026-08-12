---
name: sales-coach
description: A complete sales-closer training system in three modes. SETUP interviews you about your company's offer and rewrites it with value-based pricing (transformation, emotional ROI, time saved, tangible ROI, anchored price). SCRIPT turns the offer into a full sales-call script (opening, discovery, pitch, price drop, objection handling, seven closes). WEEKLY then coaches your closer automatically: every week it reads the week's AI meeting notes (Gemini / Otter emails), analyzes every sales call against YOUR script — missed and unexpressed objections with the exact line to say, emotional arc, core-needs read, marketing psychology levers, script adherence, follow-up drafts — and emails the closer one coaching card per call plus weekly patterns and a drill. Invoke with /sales-coach setup, /sales-coach script, /sales-coach (weekly report on demand).
---

# Sales Coach

Train a closer the way a great sales manager would: fix the offer first,
then the script, then review every call every week, forever.

**Guardrails that apply to every mode:** never fabricate quotes (summaries
are not transcripts — only text inside quotation marks in the notes may be
quoted as the prospect's words); no flattery; no generic advice — every
recommendation must fit THIS company's offer and script.

## Mode 1: `/sales-coach setup` — build the offer

Interview the founder/closer, one question at a time, then write the offer
document. Ask (in this order, adapting to answers):

1. What is the main transformation or result your offer delivers? (Push
   until it can be said in one breath and instantly understood.)
2. Who is the ideal client? (demographics, income/revenue, professional
   goals)
3. What is the duration or structure? (sessions, program length, membership)
4. What additional benefits or bonuses are included?
5. What price range are you currently considering, if any?

Then produce `coach-config/offer.md` with these sections:

- **The One Big Result** — the transformation in a single sentence, plus
  why it commands a premium (who the clients are, what the stakes are,
  what the access level is).
- **Value-Based Pricing Breakdown**:
  - *Emotional ROI* — the trial-and-error years avoided, the confidence
    and life impact, with an estimated dollar range for the intangible
    value.
  - *Time Saved* — a conservative hours-saved calculation priced at the
    client's own earning potential (X hrs/week × weeks × $/hr).
  - *Tangible ROI* — direct financial outcomes and avoided costs, with
    real numbers.
- **Recommended Investment Range** — anchored to the value above, with a
  one-line rationale the closer can say out loud.
- **Offer Stack** — everything included, each item with the pain it kills.

Also write `coach-config/company.json` (copy `company.example.json` and
fill in: company_name, closer_name, closer_email, cc list, timezone,
exclude_title_patterns for internal meeting names).

## Mode 2: `/sales-coach script` — build the sales script

Requires `offer.md`. Produce `coach-config/sales-script.md`:

1. **Opening (first 2 minutes)** — frame, agenda, permission to ask
   questions.
2. **Discovery — three buckets** — Current State (pain), Desired State
   (dream outcome), Cost of Inaction (what staying put costs, in their
   numbers). Write 3-5 exact questions per bucket. Rule: the prospect
   talks 80% of the call. Pre-empt the two most likely objections during
   discovery, before they can surface at the end.
3. **Pitch** — the one-breath transformation, then the offer stack, each
   item tied to a pain heard in discovery.
4. **Price drop** — transition line: "Where do you want to go from here?"
   Micro-commitment first, then tell them what happens after yes (steps,
   timeline — this calms them BEFORE the number), then anchor the
   investment to the transformation and its dollar value, state the
   investment, and go silent. Whoever speaks first loses. Include the
   exact anchoring sentence for THIS offer.
5. **Objection handling** — for each of the 6 most likely objections for
   this offer: surface line / deeper concern / exact response. Response
   pattern: "I hear you. Can I challenge that?" Frame: closer + prospect
   vs the objection. For "too expensive": "The investment, or the cost of
   staying where you are? You pay one of them either way."
6. **Close arsenal with reads** — Summary / Sharp Angle / Question /
   Assumptive / Takeaway / Now-or-Never / Soft, each with the tell that
   calls for it and a one-line delivery in this company's voice.
7. **Pro moves** — silence after the investment; the glass-of-water break
   when the prospect needs space to think; expect payment friction at the
   close (card declines, paperwork) and stay calm.

## Mode 3: weekly coaching (automatic or on demand)

`python3 sales_coach.py` — reads the closer's Gmail for this week's
Gemini/Otter meeting-note emails, coaches every call against the offer +
script, emails the report. `--dry-run` prints instead of sending.

Schedule it weekly (Friday afternoon recommended) — see `schedule/`.

Run `/sales-coach` in a Claude session for the same report interactively,
or `/sales-coach <prospect name>` to deep-dive one call: fetch that call's
notes, run the full 7-section analysis, then offer to draft the follow-up
email and role-play the missed objection using the company's script.

## Files

- `sales_coach.py` — weekly engine (IMAP → filter → Anthropic API → SMTP)
- `coach-config/` — YOUR data, gitignored: `company.json`, `offer.md`,
  `sales-script.md`, `.env` (secrets)
- `coach-config/company.example.json` — template, safe to commit
- `schedule/` — cron + launchd templates
