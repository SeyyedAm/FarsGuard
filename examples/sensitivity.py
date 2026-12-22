"""Sensitivity profiles: built-ins, their behaviour differences, and a
custom profile.

Run from the project root:  python examples/sensitivity.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farsguard import FarsGuard, SensitivityProfile

texts = [
    "تو احمق هستی",                 # direct low-severity insult
    "تو حرومزاده هستی",             # direct high-severity insult
    "او گفت «احمق» و خندید",        # quoted usage
    "معنی کص چیست؟",                # educational discussion
    "این ک ص فت رو دیدی؟",          # separated obfuscation
    "تو هرومزاده هستی",             # one-letter typo (fuzzy)
]

guard = FarsGuard()
for profile in ("LOW", "MEDIUM", "HIGH", "STRICT"):
    guard.set_sensitivity(profile)
    flags = [str(guard.check(t))[:1].upper() for t in texts]
    print(f"{profile:8}: " + "  ".join(flags))
print("(columns: low-insult, high-insult, quoted, educational, obfuscated, typo)")

from farsguard.sensitivity.profiles import BUILTIN_PROFILES

for name, profile in BUILTIN_PROFILES.items():
    print(
        f"{name:8} threshold={profile.flag_confidence_threshold:.2f} "
        f"min_severity={profile.severity_floor.name} "
        f"fuzzy={profile.fuzzy_enabled} patterns={profile.patterns_enabled}"
    )

# a custom profile for a children channel: catch even quoted usage
kids = SensitivityProfile(
    name="KIDS_CHANNEL",
    description="children channel: catch everything, even quoted abuse",
    flag_confidence_threshold=0.5,
    context_weights={"QUOTED": 0.9, "EDUCATIONAL": 0.9, "NEGATED": 0.9},
)
guard.register_profile(kids)
guard.set_sensitivity("KIDS_CHANNEL")
print("\nKIDS_CHANNEL on quoted text:", guard.check("او گفت «احمق» و خندید"))
