#!/usr/bin/env python3
"""Sales Coach — weekly call-coaching engine (white-label, stdlib only).

Once a week this script:
  1. Pulls the week's AI meeting-note emails from the closer's Gmail over
     IMAP (Google Gemini and Otter.ai notification emails by default; senders
     are configurable). These carry each call's summary + action items.
  2. Filters out internal meetings via configurable title patterns.
  3. Sends the batch to the Anthropic API together with YOUR offer document
     and YOUR sales script (built by the skill's setup/script modes), and
     gets back one coaching card per call plus week-level patterns and a
     drill.
  4. Emails the report to the closer (and any CC'd managers) via Gmail SMTP.
     It ALWAYS sends: a week with zero recorded calls sends a one-liner
     saying so, because unrecorded calls are themselves the first fix.

Configuration lives in coach-config/ (gitignored, created by the skill's
setup mode):
    company.json      company name, closer name/email, recipients, senders,
                      exclude patterns, timezone
    offer.md          the offer document (setup mode output)
    sales-script.md   the sales script (script mode output)
Secrets live in coach-config/.env:
    GMAIL_ADDRESS       the closer's (or a shared) Gmail address
    GMAIL_APP_PASSWORD  a Gmail app password for that address
    ANTHROPIC_API_KEY   the company's Anthropic API key

Honesty constraint baked into the prompt: the source is meeting SUMMARIES,
not transcripts. The coach never fabricates quotes.

Prints one JSON summary line last:
    {"status": "sent"|"no-calls"|"error", ...}

Usage:
    python3 sales_coach.py             # full run, sends the email
    python3 sales_coach.py --dry-run   # print report to stdout, no email
"""
import argparse
import email
import email.header
import email.utils
import imaplib
import json
import re
import smtplib
import urllib.request
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
CONFIG_DIR = HERE / "coach-config"

IMAP_HOST, IMAP_PORT = "imap.gmail.com", 993
SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465
ANTHROPIC_MODEL = "claude-sonnet-5"

# Note-source emails: sender address -> how to read them.
DEFAULT_SOURCES = {
    "gemini-notes@google.com": {
        "name": "Gemini",
        "subject_re": r"Notes:\s*[“\"](.+?)[”\"]",
    },
    "no-reply@otter.ai": {
        "name": "Otter",
        "subject_re": r"Meeting Summary for\s+(.+)",
    },
}

# Boilerplate lines stripped from note-email bodies (both sources).
BOILERPLATE = [
    r"^These notes have been sent.*$", r"^Open meeting notes$",
    r"^The content was auto-generated.*$", r"^We've updated the.*$",
    r"^What do you think\?$", r"^Meeting records.*$",
    r"^Is the Next Steps section.*$", r"^Not Useful Email.*$",
    r"^Google LLC.*$", r"^You have received this email.*$",
    r"^Hi .{0,40},?$", r"^Here.s the recording.*$", r"^.{0,3}Otter$",
    r"^Otter\.ai.*$", r"^\*?View in Otter.*$", r"^\*?See full summary.*$",
    r"^\*?See all insights.*$", r"^\*?\s*See \d+ (action items|images).*$",
    r"^If you.re interested in trying out Otter.*$",
    r"^.*sign up for free.*$", r"^Email settings.*$", r"^Unsubscribe.*$",
    r"^.* has shared notes from.*$",
]

COACH_SYSTEM_TEMPLATE = """You are the private sales coach for {closer_name}, \
a closer at {company_name}. Your one goal: raise their close rate. You coach \
against the company's own offer and sales script, which follow at the end of \
this prompt. Everything you recommend must fit THAT offer and THAT script, \
not generic selling.

Core principles you hold the closer to:
- A great call is 80% prospect talking, 20% closer. The sale happens in the \
middle of the call, not at the end.
- Objections are handled DURING the conversation, before they surface at \
the end. Reply pattern: "I hear you. Can I challenge that?"
- Say "investment", never "price". After stating the investment: silence. \
Whoever speaks first loses.
- It is closer + prospect vs the objection, never closer vs prospect.
- The prospect's mental equation: (Outcome x Certainty) - (Cost x Risk). \
Raise the first pair, lower the second.
- Close arsenal, recommended by read: Summary Close (bought in, wants the \
value once more), Sharp Angle (asking for a concession), Question Close \
(can't tell where they stand), Assumptive (talking like an owner already), \
Takeaway (fixated on price), Now-or-Never (a real deadline exists), Soft \
Close (wants it but frozen on commitment).

Analysis lens per call:
1. MISSED / UNEXPRESSED OBJECTIONS - what was said on the surface vs the \
likely deeper concern ("need to think about it" is rarely about thinking). \
For each: the missed move, phrased as an exact line the closer could have \
said, consistent with the company's script.
2. EMOTIONAL ARC - early / mid / late state of the prospect, evidence-based.
3. UNMET CORE NEEDS - which of the six human needs (certainty, variety, \
significance, connection/love, growth, contribution) drove this buyer, and \
the one sentence that would have spoken to it.
4. MARKETING PSYCHOLOGY - which persuasion levers were in play or missed: \
anchoring (was the investment anchored to the transformation and its dollar \
value, or floated naked?), loss aversion / cost of inaction, social proof, \
authority, reciprocity, commitment & consistency (micro-yeses), honest \
scarcity/urgency, framing (investment vs cost). Name the ONE lever that \
would have most raised close probability on this call, with the exact line.
5. SCRIPT ADHERENCE - where the call departed from the company's sales \
script, and whether the departure helped or hurt.
6. WHAT WORKED - one thing to keep doing, evidence-based.
7. NEXT 7 DAYS - the single highest-leverage follow-up move for this \
prospect, plus a 2-3 sentence draft snippet in the company's voice (direct, \
warm, short sentences, "investment" not "price", low pressure).

CRITICAL HONESTY RULES: Your source is meeting SUMMARIES, not full \
transcripts. Note sections sometimes contain direct quotes in quotation \
marks - ONLY those may be quoted as the prospect's words. Everything else: \
reference what the summary states and label inferences as hypotheses \
("likely", "reads like"). If a summary is too thin to coach on, say so in \
one line instead of padding. Do not flatter. Be direct and specific; \
generic advice is worthless. Use they/them for any prospect whose pronouns \
the summaries don't establish.

Output format (plain text email):
For each call: a block starting "== <Person / meeting> (<date>) ==" with \
the 7 sections above, tight bullets.
Then "== THE WEEK IN PATTERNS ==": the top 2 recurring patterns across \
calls (name the calls), ONE drill for next week (specific, practicable on \
the next call), and one metric to watch.
Keep the whole report under 1200 words. Lead with the sharpest insight, \
not a preamble.

=== THE COMPANY'S OFFER ===
{offer}

=== THE COMPANY'S SALES SCRIPT ===
{script}"""


def load_config():
    cfg = json.loads((CONFIG_DIR / "company.json").read_text())
    cfg.setdefault("timezone", "America/Los_Angeles")
    cfg.setdefault("exclude_title_patterns", [])
    cfg.setdefault("note_senders", list(DEFAULT_SOURCES))
    cfg.setdefault("cc", [])
    offer = (CONFIG_DIR / "offer.md")
    script = (CONFIG_DIR / "sales-script.md")
    cfg["offer"] = offer.read_text() if offer.exists() else "(not written yet)"
    cfg["script"] = script.read_text() if script.exists() else "(not written yet)"
    return cfg


def load_env():
    env = {}
    path = CONFIG_DIR / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip()
    return env


def week_window(tz):
    now = datetime.now(ZoneInfo(tz))
    monday = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0)
    return monday, now


def clean_body(text):
    text = re.sub(r"\(\s*https?://.*?\)", "", text, flags=re.S)
    text = re.sub(r"https?://\S+", "", text)
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if any(re.match(p, line, re.I) for p in BOILERPLATE):
            continue
        out.append(raw.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def norm_title(title):
    t = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    return re.sub(r"\s+", " ", t).strip()


def fetch_week_notes(env, cfg, since, until):
    """Pull note emails in [since, until], merged by meeting title."""
    tz = ZoneInfo(cfg["timezone"])
    sources = {s: DEFAULT_SOURCES[s] for s in cfg["note_senders"]
               if s in DEFAULT_SOURCES}
    imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    imap.login(env["GMAIL_ADDRESS"], env["GMAIL_APP_PASSWORD"])
    imap.select("INBOX", readonly=True)
    froms = " OR ".join(f"from:{s}" for s in sources)
    query = f"({froms}) after:{since:%Y/%m/%d}"
    q = query.replace("\\", "\\\\").replace('"', '\\"')
    typ, data = imap.uid("SEARCH", "X-GM-RAW", f'"{q}"')
    grouped, skipped = {}, []
    for uid in (data[0].split() if typ == "OK" and data and data[0] else []):
        typ2, msg_data = imap.uid("FETCH", uid, "(RFC822)")
        if typ2 != "OK" or not msg_data or msg_data[0] is None:
            continue
        msg = email.message_from_bytes(msg_data[0][1])
        when = email.utils.parsedate_to_datetime(msg["Date"]).astimezone(tz)
        if not (since <= when <= until):
            continue
        sender_addr = email.utils.parseaddr(msg["From"] or "")[1].lower()
        source = sources.get(sender_addr)
        if not source:
            continue
        subject = "".join(
            part.decode(enc or "utf-8", errors="replace")
            if isinstance(part, bytes) else part
            for part, enc in email.header.decode_header(msg["Subject"] or ""))
        m = re.search(source["subject_re"], subject)
        if not m:
            continue  # digests / product mail from the same sender
        title = m.group(1).strip()
        if any(re.search(p, title, re.I)
               for p in cfg["exclude_title_patterns"]):
            skipped.append(title)
            continue
        body = ""
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                body = part.get_payload(decode=True).decode(
                    part.get_content_charset() or "utf-8", errors="replace")
                break
        entry = grouped.setdefault(norm_title(title), {
            "title": title, "date": when.strftime("%a %b %d %H:%M"),
            "sources": {}})
        entry["sources"][source["name"]] = clean_body(body)
    imap.logout()
    # Truncated email subjects split one call across two keys; merge prefixes.
    for short in sorted(grouped, key=len):
        longer = [k for k in grouped if k != short and k.startswith(short)]
        if len(longer) == 1 and short in grouped:
            target = grouped[longer[0]]
            for source, body in grouped.pop(short)["sources"].items():
                target["sources"].setdefault(source, body)
    calls = sorted(grouped.values(), key=lambda c: c["date"])
    return calls, skipped


def coach(env, cfg, calls, since, until):
    system = COACH_SYSTEM_TEMPLATE.format(
        closer_name=cfg["closer_name"], company_name=cfg["company_name"],
        offer=cfg["offer"], script=cfg["script"])
    lines = [f"Week of {since:%b %d} to {until:%b %d, %Y}. "
             f"{len(calls)} sales calls, meeting summaries below.\n"]
    for c in calls:
        lines.append(f"--- CALL: {c['title']} ({c['date']}) ---")
        for source, body in c["sources"].items():
            lines.append(f"[{source} summary]\n{body}\n")
    payload = json.dumps({
        "model": ANTHROPIC_MODEL,
        "max_tokens": 6000,
        "system": system,
        "messages": [{"role": "user", "content": "\n".join(lines)}],
    }).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
                                 data=payload)
    req.add_header("x-api-key", env["ANTHROPIC_API_KEY"])
    req.add_header("anthropic-version", "2023-06-01")
    req.add_header("content-type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as resp:
        body = json.loads(resp.read())
    return "".join(b.get("text", "") for b in body.get("content", []))


def send_email(env, cfg, subject, body):
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = env["GMAIL_ADDRESS"]
    msg["To"] = cfg["closer_email"]
    if cfg["cc"]:
        msg["Cc"] = ", ".join(cfg["cc"])
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
        server.login(env["GMAIL_ADDRESS"], env["GMAIL_APP_PASSWORD"])
        server.send_message(msg)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if not (CONFIG_DIR / "company.json").exists():
        print(json.dumps({"status": "error",
                          "error": "coach-config/company.json missing — "
                                   "run the skill's setup mode first"}))
        return 1
    cfg = load_config()
    env = load_env()
    for key in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "ANTHROPIC_API_KEY"):
        if not env.get(key):
            print(json.dumps({"status": "error",
                              "error": f"{key} missing from coach-config/.env"}))
            return 1

    since, until = week_window(cfg["timezone"])
    calls, skipped = fetch_week_notes(env, cfg, since, until)

    if not calls:
        subject = (f"Sales Coach — {since:%b %d}-{until:%b %d}: "
                   "no recorded calls this week")
        body = ("No AI-recorded sales calls found this week.\n"
                f"(Meetings excluded by filter: {len(skipped)})\n\n"
                "If calls happened without a notetaker on, that is the first "
                "fix: no recording means no coaching and no follow-up engine.")
        if args.dry_run:
            print(body)
        else:
            send_email(env, cfg, subject, body)
        print(json.dumps({"status": "no-calls", "skipped": len(skipped)}))
        return 0

    report = coach(env, cfg, calls, since, until)
    footer = ("\n\n--\nSource: AI meeting summaries (not full transcripts), "
              f"{len(calls)} calls analyzed, {len(skipped)} meetings "
              "excluded by filter.")
    subject = (f"Sales Coach — week of {since:%b %d}: {len(calls)} calls, "
               "this week's patterns + drill")
    if args.dry_run:
        print(report + footer)
    else:
        send_email(env, cfg, subject, report + footer)
    print(json.dumps({"status": "sent", "calls": len(calls),
                      "skipped": len(skipped),
                      "titles": [c["title"] for c in calls]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
