# Architecture overview — KingCardGame

Two layers: a reusable **card engine** base and a **King**-specific game on top.

See `.cursor/rules/kingcardgame-polish.mdc` for agent placement rules and polish checklist.

```
main.py                 App entry (Kivy)
config.py               Paths, seats, version, catch rates
layout.py               Seat / trick / hand geometry (Python-owned)

models/                 Domain (prefer no Kivy)
  card.py, deck.py, game_state.py, game_controller.py, game_archive.py

rules/                  King rules text + math (no UI widgets)
  king_rules.py         KingContract, RULES_TEXT, ABOUT_TEXT
  trick.py              legal_moves, evaluate_trick, calculate_scores

ai/                     Bot choosers + player hints
  bot.py                Difficulty tiers + hint classification
  match_sim.py          Headless full-match runner (score studies)
  score_anova.py        One-way ANOVA helpers (stdlib)
ui/                     Kivy widgets, popups, animations, theme
audio/                  SoundManager
tools/                  Offline atlas builders / trick previews (Pillow)
data/                   Local games_history.pkl (gitignored)
kinggame.kv             Widget trees / chrome
test_game.py            Fast unit tests
test_bot_score_distribution.py  Long Monte Carlo + ANOVA
```

Scoring note: king / hearts / boys / girls contracts may end before the 8th trick
once every scoring card has left the hands (`rules.trick.contract_round_over`).

Project folder / suggested GitHub repo name: **KingCardGame** / `kingcardgame`.
