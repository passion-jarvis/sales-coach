# Sales Coach

A complete closer-training system that runs inside [Claude Code](https://claude.com/claude-code):

1. **Setup** — Claude interviews you about your offer and rewrites it with
   value-based pricing (transformation, emotional ROI, time saved, tangible
   ROI, anchored investment range).
2. **Script** — Claude turns that offer into a full sales-call script:
   opening, 80/20 discovery, pitch, price drop with anchoring and silence,
   objection handling, and a seven-close arsenal with reads.
3. **Weekly coaching** — every week, your closer gets an email that reviews
   every sales call they took: missed and unexpressed objections (with the
   exact line they could have said), the prospect's emotional arc, core
   buyer needs, marketing-psychology levers (anchoring, loss aversion,
   social proof, reciprocity, micro-commitments...), script adherence, a
   ready-to-send follow-up snippet per prospect, and one drill for next
   week.

The weekly engine needs no meeting bots of its own: it reads the note
emails that Google Gemini and Otter.ai already send after recorded calls.

## Install

```bash
# inside your project (or clone anywhere and symlink)
git clone <this-repo> .claude/skills/sales-coach
```

Open Claude Code in that project and run:

```
/sales-coach setup     # ~15 min interview → coach-config/offer.md + company.json
/sales-coach script    # → coach-config/sales-script.md
```

Then create `coach-config/.env` (never committed):

```
GMAIL_ADDRESS=closer@yourcompany.com
GMAIL_APP_PASSWORD=xxxxxxxxxxxxxxxx   # Google Account → Security → App passwords
ANTHROPIC_API_KEY=sk-ant-...
```

Requirements: Python 3.9+ (stdlib only), a Gmail/Workspace inbox that
receives Gemini and/or Otter meeting-note emails, an Anthropic API key.

## Test it

```bash
python3 sales_coach.py --dry-run   # prints this week's report, sends nothing
python3 sales_coach.py             # emails the report to the closer
```

## Schedule the weekly email

Pick one (templates in `schedule/`):

- **cron (Linux/anywhere):** `schedule/cron.txt`
- **launchd (macOS):** `schedule/com.salescoach.weekly.plist`
- **Claude Code cloud:** ask Claude to `/schedule` a weekly run of
  `python3 sales_coach.py` — note the cloud runner must have the three
  `.env` values available as environment secrets.

Recommended: Friday afternoon, so the closer reads it before Monday's calls.

## Privacy

Everything specific to your company lives in `coach-config/` which is
gitignored: your offer, your script, your closer's identity, your secrets.
The repo itself contains only the engine and generic sales frameworks.
Call summaries are sent to the Anthropic API for analysis under your own
API key; the report goes only to the recipients you configure.
