# KingCardGame (Кинг)

Клиент карточной игры **Кинг** на [Kivy](https://kivy.org/): четыре игрока, 14 контрактов, боты с уровнями сложности, мягкие фолы с переигровом раунда.

Подробнее по слоям кода — [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Требования

- Python **3.10+** (рекомендуется 3.11)
- ОС: Windows / macOS / Linux (нужен рабочий OpenGL для Kivy)

## Установка

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
python -m pip install -r requirements.txt

# macOS / Linux
source .venv/bin/activate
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

Долгий Monte Carlo по сложностям ботов + ANOVA (десятки секунд):

```bash
python -m unittest test_bot_score_distribution -v
```

## Инструменты (опционально)

Пересборка атласов карт/ботов (нужен Pillow из `requirements.txt`):

```bash
python -m tools.slice_cards_atlas
python -m tools.slice_bots_atlas
```

Превью геометрии взятки → `Logs/trick_cross_previews/` (каталог в `.gitignore`):

```bash
python -m tools.preview_trick_cross
```

## Что не коммитится

| Путь | Зачем |
|------|--------|
| `.venv/` | локальное окружение |
| `Logs/` | `game.log`, превью |
| `data/*.pkl` | история партий на машине игрока |
| `*.lnk` | ярлыки Windows |

В репозитории остаются атласы `images/cards.*` и `images/bots.*`. Устаревшие пофайловые спрайты/`classic|gold|green` атласы удалены из дерева.

## Лицензия

MIT — см. [`LICENSE`](LICENSE).
