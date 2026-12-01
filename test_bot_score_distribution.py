"""Score distribution across bot-difficulty combinations (long Monte Carlo test).

11 combos = 10 mixes from combinations_with_replacement({novice, advanced, expert}, 3)
plus the team-wide cheater table.

Run explicitly (not part of the fast test_game suite):

    python -m unittest test_bot_score_distribution -v
"""

from __future__ import annotations

import statistics
import unittest

from ai.match_sim import (
    CHEATER_COMBO,
    DIFFICULTY_COMBOS,
    PLAYABLE_BOT_LEVELS,
    combo_label,
    simulate_combo_batch,
    simulate_match,
)
from ai.score_anova import format_anova, format_group_table, one_way_anova
from config import SEATS


GAMES_PER_COMBO = 21


class TestBotScoreDistribution(unittest.TestCase):
    """Monte Carlo: random human play + foul rewind, ANOVA by difficulty mix."""

    def test_difficulty_combo_count_is_eleven(self):
        """10 independent mixes + team cheater → 11 study arms."""
        self.assertEqual(PLAYABLE_BOT_LEVELS, ("novice", "advanced", "expert"))
        self.assertEqual(len(DIFFICULTY_COMBOS), 11)
        self.assertEqual(DIFFICULTY_COMBOS[0], ("novice", "novice", "novice"))
        self.assertEqual(DIFFICULTY_COMBOS[-1], CHEATER_COMBO)
        self.assertIn(("novice", "advanced", "expert"), DIFFICULTY_COMBOS)
        self.assertIn(("expert", "expert", "expert"), DIFFICULTY_COMBOS)

    def test_single_match_completes_with_zero_sum_scores(self):
        """One seeded match finishes all 14 contracts; King totals sum to zero."""
        result = simulate_match(("novice", "advanced", "expert"), seed=42)
        self.assertEqual(set(result.scores), set(SEATS))
        self.assertEqual(sum(result.scores.values()), 0)
        self.assertGreaterEqual(result.fouls_noticed + result.fouls_missed, 0)

    def test_cheater_team_match_completes(self):
        """Team-wide cheater arm is a valid full match."""
        result = simulate_match(CHEATER_COMBO, seed=7)
        self.assertEqual(sum(result.scores.values()), 0)

    def test_score_distribution_anova_across_difficulty_combos(self):
        """21 games x 11 combos: summary table + one-way ANOVA per seat."""
        by_combo_seat: dict[str, dict[str, list[float]]] = {
            seat: {} for seat in SEATS
        }
        overall_rows: list[tuple[str, dict[str, float], int, int]] = []

        for combo in DIFFICULTY_COMBOS:
            label = combo_label(combo)
            batch = simulate_combo_batch(combo, n_games=GAMES_PER_COMBO)
            self.assertEqual(len(batch), GAMES_PER_COMBO)

            seat_scores = {seat: [m.scores[seat] for m in batch] for seat in SEATS}
            for seat in SEATS:
                by_combo_seat[seat][label] = [float(v) for v in seat_scores[seat]]

            means = {seat: statistics.fmean(seat_scores[seat]) for seat in SEATS}
            fouls_n = sum(m.fouls_noticed for m in batch)
            fouls_m = sum(m.fouls_missed for m in batch)
            overall_rows.append((label, means, fouls_n, fouls_m))

            # Per-combo zero-sum sanity (every finished King match).
            for match in batch:
                self.assertEqual(sum(match.scores.values()), 0, msg=label)

        # --- Report: overall table -------------------------------------------------
        header = (
            f"{'combo':<36} "
            + " ".join(f"{seat:>10}" for seat in SEATS)
            + f" {'foulN':>6} {'foulM':>6}"
        )
        lines = [
            "",
            "=" * len(header),
            f"Bot difficulty score study: {GAMES_PER_COMBO} games x {len(DIFFICULTY_COMBOS)} combos",
            "Human plays a uniformly random hand card; noticed fouls rewind the contract.",
            "=" * len(header),
            header,
            "-" * len(header),
        ]
        for label, means, fouls_n, fouls_m in overall_rows:
            cells = " ".join(f"{means[seat]:+10.2f}" for seat in SEATS)
            lines.append(f"{label:<36} {cells} {fouls_n:6d} {fouls_m:6d}")
        lines.append("-" * len(header))
        print("\n".join(lines))

        # --- Between groups (difficulty combos) for each seat ----------------------
        print("\nANOVA between difficulty combinations (per seat)")
        print(
            f"H0: mean final score is the same across the {len(DIFFICULTY_COMBOS)} bot mixes.\n"
        )
        for seat in SEATS:
            groups = by_combo_seat[seat]
            print(format_group_table(f"[{seat}] group means", groups))
            anova = one_way_anova(groups)
            print(format_anova(f"[{seat}] one-way ANOVA", anova))
            print()
            self.assertEqual(anova.df_between, len(DIFFICULTY_COMBOS) - 1)
            self.assertEqual(
                anova.df_within,
                len(DIFFICULTY_COMBOS) * GAMES_PER_COMBO - len(DIFFICULTY_COMBOS),
            )
            self.assertTrue(anova.f_stat == anova.f_stat)  # not NaN

        # --- Within homogeneous all-equal tables (seats as groups) -----------------
        print("ANOVA within all-equal difficulty tables (seats as groups)")
        print("H0: the four seats share the same mean score under a fixed bot level.\n")
        for combo in (
            *( (level, level, level) for level in PLAYABLE_BOT_LEVELS ),
            CHEATER_COMBO,
        ):
            label = combo_label(combo)
            seat_groups = {seat: by_combo_seat[seat][label] for seat in SEATS}
            print(format_group_table(f"[{label}] seat means", seat_groups))
            anova = one_way_anova(seat_groups)
            print(format_anova(f"[{label}] seats ANOVA", anova))
            print()

        # --- Homogeneous-level subset: between levels for the human seat -----------
        human_by_level = {
            combo_label(combo): by_combo_seat["player"][combo_label(combo)]
            for combo in (
                *( (level, level, level) for level in PLAYABLE_BOT_LEVELS ),
                CHEATER_COMBO,
            )
        }
        print(format_group_table("[player] all-equal mixes only", human_by_level))
        human_anova = one_way_anova(human_by_level)
        print(
            format_anova(
                "[player] ANOVA across all-novice / all-advanced / all-expert / cheater",
                human_anova,
            )
        )
        print()


class TestAnovaHelpers(unittest.TestCase):
    """Smoke-check the stdlib ANOVA against a hand-worked balanced design."""

    def test_anova_separates_shifted_groups(self):
        groups = {
            "low": [1.0, 2.0, 3.0, 2.0, 1.0],
            "mid": [5.0, 6.0, 7.0, 6.0, 5.0],
            "high": [9.0, 10.0, 11.0, 10.0, 9.0],
        }
        result = one_way_anova(groups)
        self.assertGreater(result.f_stat, 50.0)
        self.assertLess(result.p_value, 1e-6)

    def test_anova_near_one_when_groups_identical(self):
        groups = {
            "a": [4.0, 5.0, 6.0],
            "b": [4.0, 5.0, 6.0],
            "c": [4.0, 5.0, 6.0],
        }
        result = one_way_anova(groups)
        self.assertAlmostEqual(result.f_stat, 0.0, places=9)
        self.assertGreater(result.p_value, 0.99)

    def test_f_survival_moderate_value(self):
        from ai.score_anova import f_distribution_sf, regularized_incomplete_beta

        self.assertAlmostEqual(regularized_incomplete_beta(1, 1, 0.5), 0.5, places=6)
        self.assertAlmostEqual(regularized_incomplete_beta(2, 2, 0.5), 0.5, places=6)
        # F(3, 80) = 1.25 → p ≈ 0.297 (not near 1.0)
        p = f_distribution_sf(1.25, 3, 80)
        self.assertGreater(p, 0.25)
        self.assertLess(p, 0.35)


if __name__ == "__main__":
    unittest.main()
