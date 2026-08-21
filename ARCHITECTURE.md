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
ui/                     Kivy widgets, popups, animations, theme
audio/                  SoundManager
tools/                  Offline atlas builders (Pillow)
data/                   games_history.pkl
kinggame.kv             Widget trees / chrome
test_game.py            Unit tests
```

Project folder / suggested remote name: **KingCardGame** / `kingcardgame`.
