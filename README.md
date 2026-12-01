# KingCardGame (Кинг)

Клиент карточной игры **Кинг** на [Kivy](https://kivy.org/): четыре игрока, 14 контрактов, боты с уровнями сложности, мягкие фолы с переигровкой раунда.

## Требования

- Python **3.10+** (рекомендуется 3.11)
- ОС: Windows / macOS / Linux 

## Установка
python -m pip install -r requirements.txt
```
## Запуск

```bash
python main.py
```

## Тесты

Быстрый набор (правила, UI-геометрия без окна Kivy где возможно):

```bash
python -m unittest test_game.py -v
```
Долгий Monte Carlo по сложностям ботов + ANOVA :

```bash
python -m unittest test_bot_score_distribution -v
```

## Инструменты (опционально)

Пересборка атласов карт/ботов (нужен Pillow из `requirements.txt`):

```bash
python -m tools.slice_cards_atlas
python -m tools.slice_bots_atlas
```

В репозитории остаются атласы `images/cards.*` и `images/bots.*`. Устаревшие пофайловые спрайты/`classic|gold|green` атласы удалены из дерева.

## Лицензия

MIT — см. [`LICENSE`](LICENSE).
