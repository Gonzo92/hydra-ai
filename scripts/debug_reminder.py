from app import assistant
from app.db import db

db.connect()
owner = str(db.fetch_one("SELECT id FROM users WHERE role='admin' ORDER BY created_at LIMIT 1")["id"])

samples = [
    "Przypomnij mi za 5 minut, żebym sprawdził pranie.",
    "Dziękuję.",
    "Halo?",
    "Jakie mam przypomnienia?",
]
for text in samples:
    g = assistant._greeting_reply(owner, text)
    d = assistant._deterministic_reply(owner, {}, text)
    print(repr(text))
    print("   greeting:", (g or {}).get("content"))
    print("   deterministic:", (d or {}).get("provider"), repr(((d or {}).get("content") or "")[:70]))
print("GREETING_RE match check:")
for text in samples:
    m = assistant.GREETING_RE.match(text)
    print("  ", bool(m), repr(text))
print("TASK_KEYWORDS:", bool(assistant.TASK_KEYWORDS.search(samples[0])))
print("AUTOMATION_INTENT:", bool(assistant.AUTOMATION_INTENT.search(samples[0])))
