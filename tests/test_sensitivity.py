"""Sensitivity profiles: built-ins, behaviour differences, custom profiles."""

import pytest

from farsguard import FarsGuard
from farsguard.exceptions import SensitivityError
from farsguard.sensitivity.profiles import (
    BUILTIN_PROFILES,
    ProfileManager,
    SensitivityProfile,
)


class TestBuiltins:
    def test_all_four_profiles_exist(self):
        assert set(BUILTIN_PROFILES) == {"LOW", "MEDIUM", "HIGH", "STRICT"}

    def test_threshold_ordering(self):
        assert (
            BUILTIN_PROFILES["LOW"].flag_confidence_threshold
            > BUILTIN_PROFILES["MEDIUM"].flag_confidence_threshold
            > BUILTIN_PROFILES["HIGH"].flag_confidence_threshold
            > BUILTIN_PROFILES["STRICT"].flag_confidence_threshold
        )

    def test_unknown_profile_rejected(self):
        manager = ProfileManager()
        with pytest.raises(SensitivityError, match="unknown sensitivity profile"):
            manager.get("ULTRA")

    def test_descriptions_are_present(self):
        for name, description in ProfileManager().describe_all().items():
            assert description, name


class TestProfileBehaviour:
    def test_low_profile_skips_low_severity_insults(self):
        guard = FarsGuard()
        guard.set_sensitivity("LOW")
        assert not guard.check("تو احمق هستی")          # LOW severity
        assert guard.check("تو حرومزاده هستی")          # HIGH severity

    def test_low_profile_disables_patterns_and_fuzzy(self):
        guard = FarsGuard()
        guard.set_sensitivity("LOW")
        assert not guard.check("ک ص")                    # pattern-based
        assert not guard.check("تو هرومزاده هستی")       # fuzzy-based (ح→ه typo)

    def test_fuzzy_scales_with_sensitivity(self):
        text = "نامرذ است"   # نامرد with a non-confusable د→ذ substitution
        medium = FarsGuard()               # distance 1 allowed only from len 6
        assert not medium.check(text)
        high = FarsGuard()
        high.set_sensitivity("HIGH")       # distance 1 allowed from len 5
        assert high.check(text)

    def test_medium_fuzzy_catches_confusable_typo(self):
        guard = FarsGuard()
        assert guard.check("تو هرومزاده هستی")  # ح→ه confusable, distance 1

    def test_quoted_only_flagged_at_strict(self):
        text = "او گفت «احمق» و رفت"
        results = {}
        for name in ("LOW", "MEDIUM", "HIGH", "STRICT"):
            guard = FarsGuard()
            guard.set_sensitivity(name)
            results[name] = guard.check(text)
        assert results == {
            "LOW": False, "MEDIUM": False, "HIGH": False, "STRICT": True,
        }

    def test_direct_abuse_flagged_everywhere(self):
        text = "تو حرومزاده هستی"
        for name in ("LOW", "MEDIUM", "HIGH", "STRICT"):
            guard = FarsGuard()
            guard.set_sensitivity(name)
            assert guard.check(text), name


class TestCustomProfiles:
    def test_register_and_use_custom_profile(self):
        guard = FarsGuard()
        guard.register_profile(
            SensitivityProfile(
                name="KIDS_CHANNEL",
                description="children channel: catch everything",
                flag_confidence_threshold=0.5,
                min_severity="LOW",
                fuzzy_enabled=True,
                fuzzy_min_similarity=0.8,
                fuzzy_distance_rules=((5, 1), (8, 2)),
                patterns_enabled=True,
                context_weights={"QUOTED": 0.9, "EDUCATIONAL": 0.9, "NEGATED": 0.9},
            )
        )
        guard.set_sensitivity("KIDS_CHANNEL")
        assert guard.sensitivity == "KIDS_CHANNEL"
        assert guard.check("او گفت «احمق» و رفت")  # quoted still caught

    def test_register_from_dict(self):
        manager = ProfileManager()
        profile = manager.register({"name": "DICT_PROF", "flag_confidence_threshold": 0.55})
        assert manager.get("dict_prof") is profile

    def test_cannot_shadow_builtin(self):
        manager = ProfileManager()
        with pytest.raises(SensitivityError, match="built-in"):
            manager.register({"name": "MEDIUM"})

    def test_duplicate_registration_rejected(self):
        manager = ProfileManager()
        manager.register({"name": "X1"})
        with pytest.raises(SensitivityError, match="already registered"):
            manager.register({"name": "X1"})
        manager.register({"name": "X1", "flag_confidence_threshold": 0.5}, replace=True)
        assert manager.get("X1").flag_confidence_threshold == 0.5

    @pytest.mark.parametrize("bad", [
        {"name": "BAD", "flag_confidence_threshold": 1.5},
        {"name": "BAD", "fuzzy_min_similarity": -0.1},
        {"name": "BAD", "context_weights": {"QUOTED": 2.0}},
        {"name": "BAD", "context_weights": {"SIDEWAYS": 0.5}},
        {"name": "BAD", "fuzzy_distance_rules": ((0, 0),)},
        {"name": ""},
    ])
    def test_invalid_profiles_rejected(self, bad):
        with pytest.raises(SensitivityError):
            SensitivityProfile(**bad)

    def test_fuzzy_max_distance_rules(self):
        profile = SensitivityProfile(
            name="R", fuzzy_distance_rules=((5, 1), (9, 2))
        )
        assert profile.fuzzy_max_distance(4) == 0
        assert profile.fuzzy_max_distance(5) == 1
        assert profile.fuzzy_max_distance(8) == 1
        assert profile.fuzzy_max_distance(9) == 2

    def test_context_check_can_be_disabled(self):
        profile = SensitivityProfile(name="NOCTX", require_context_check=False)
        from farsguard.detection.context import ContextLabel

        assert profile.context_weight(ContextLabel.QUOTED) == 1.0

    def test_get_accepts_profile_instance_and_dict(self):
        manager = ProfileManager()
        p = manager.get(BUILTIN_PROFILES["HIGH"])
        assert p.name == "HIGH"
        assert manager.get({"name": "FROMDICT", "flag_confidence_threshold": 0.5})

    def test_set_sensitivity_via_facade(self):
        guard = FarsGuard()
        assert guard.set_sensitivity("strict").name == "STRICT"
        assert guard.sensitivity == "STRICT"
        with pytest.raises(SensitivityError):
            guard.set_sensitivity("NONSENSE")
