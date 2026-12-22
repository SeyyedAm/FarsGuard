"""Custom wordlist workflow: add words, import/export files, validation.

Run from the project root:  python examples/custom_wordlist.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard, WordlistError

guard = FarsGuard(load_builtin_lexicon=False)  # start from an empty lexicon

# 1) add entries programmatically
guard.add_word(term="کلمه ممنوع", category="custom", severity="HIGH")
guard.add_word(term="لحن تهدید", category="harassment", severity="MEDIUM")
print("after add:", [w["term"] for w in guard.list_words()])

# 2) import a JSON wordlist
wordlist = {
    "name": "community-words",
    "entries": [
        {"term": "واژه بی‌ادبانه", "category": "insult", "severity": "HIGH"},
        {"term": "اسپم فارسی", "category": "spam", "severity": "MEDIUM"},
    ],
}
tmp = Path(tempfile.mkdtemp())
json_file = tmp / "custom_words.json"
json_file.write_text(json.dumps(wordlist, ensure_ascii=False), encoding="utf-8")
report = guard.load_wordlist(json_file)
print(f"import     : {report}")

# 3) export to CSV and re-import (idempotent)
csv_file = tmp / "exported.csv"
count = guard.export_wordlist(csv_file, format="csv")
print(f"exported   : {count} entries -> {csv_file.name}")
report = guard.load_wordlist(csv_file)  # identical entries are skipped
print(f"re-import  : imported={report.imported}, skipped={report.skipped_duplicates}")

# 4) duplicates are reported, never silently merged
dup_file = tmp / "dup.json"
dup_file.write_text(
    json.dumps([{"term": "اسپم فارسی"}, {"term": "اسپم فارسی"}], ensure_ascii=False),
    encoding="utf-8",
)
try:
    guard.load_wordlist(dup_file)
except WordlistError as exc:
    print("duplicate  :", str(exc).splitlines()[0])

# 5) conflicts are explicit as well
conflict = tmp / "conflict.json"
conflict.write_text(
    json.dumps([{"term": "کلمه ممنوع", "severity": "LOW"}], ensure_ascii=False),
    encoding="utf-8",
)
try:
    guard.load_wordlist(conflict)
except WordlistError as exc:
    print("conflict   :", str(exc).splitlines()[0])

# 6) detection with the custom lexicon
for text in ["این کلمه ممنوع بود", "لحن تهدید داره", "متن معمولی"]:
    print(f"{text!r:40} flagged={guard.check(text)}")
