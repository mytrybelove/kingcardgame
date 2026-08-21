import random
from models.card import Card, RANK_ORDER, SUIT_ORDER, RANKS

# ==========================================
# 0. ГЛАВНЫЙ ДИСПЕТЧЕР ИИ
# ==========================================
def choose_card(
    hand: list[Card],
    lead_suit: str | None,
    current_contract: str = "MINUS_TRICKS",
    difficulty: str = "advanced",
    played_cards: list[Card] = None,
    table_cards: list[Card] = None,
    all_hands: dict[str, list[Card]] = None,
) -> Card:
    """Pick a legal card for a bot based on difficulty tier."""
    from rules.trick import legal_moves # Ленивый импорт во избежание циклических зависимостей
    
    playable = legal_moves(hand, lead_suit, current_contract)
    if not playable:
        return random.choice(hand)  # Системная защита

    if difficulty == "novice":
        return _choose_novice(playable)
    elif difficulty == "advanced":
        return _choose_advanced(playable, lead_suit, current_contract)
    elif difficulty == "expert":
        return _choose_expert(playable, lead_suit, current_contract, played_cards or [], table_cards or [])
    elif difficulty == "cheater":
        return _choose_cheater(playable, lead_suit, current_contract, played_cards or [], table_cards or [], all_hands or {})
    
    return random.choice(playable)


def classify_player_moves(
    hand: list[Card],
    lead_suit: str | None,
    current_contract: str,
    hint_mode: str,
    difficulty: str = "advanced",
    played_cards: list[Card] | None = None,
    table_cards: list[Card] | None = None,
    all_hands: dict[str, list[Card]] | None = None,
) -> dict[Card, str]:
    """Classify each card as best, legal_other, illegal, or none for player hints.

    hint_mode only controls how much is shown:
      - baby: best + other legal + illegal
      - female: best only
      - man: no frames
    The green "best" card comes from bot AI at ``difficulty``. Novice (random)
    is never used for hints — it would re-roll the frame on every refresh.
    """
    from rules.trick import legal_moves

    hand = list(hand)
    if not hand:
        return {}
    if hint_mode == "man":
        return {card: "none" for card in hand}

    # Stable recommendation: novice's random.choice is unsuitable for framing.
    hint_difficulty = "advanced" if difficulty == "novice" else difficulty

    legal = legal_moves(hand, lead_suit, current_contract)
    best = choose_card(
        hand=hand,
        lead_suit=lead_suit,
        current_contract=current_contract,
        difficulty=hint_difficulty,
        played_cards=played_cards or [],
        table_cards=table_cards or [],
        all_hands=all_hands or {},
    )
    result = {}
    for card in hand:
        if card not in legal:
            result[card] = "illegal" if hint_mode == "baby" else "none"
        elif card == best:
            result[card] = "best"
        elif hint_mode == "baby":
            result[card] = "legal_other"
        else:
            result[card] = "none"
    return result

# ==========================================
# 1. УРОВЕНЬ: НОВИЧОК
# ==========================================
def _choose_novice(playable: list[Card]) -> Card:
    """Random legal card."""
    return random.choice(playable)

# ==========================================
# 2. УРОВЕНЬ: ПРОДВИНУТЫЙ
# ==========================================
def _choose_advanced(playable: list[Card], lead_suit: str | None, current_contract: str) -> Card:
    """Minimize strength in minus contracts; maximize in plus contracts."""
    is_negative = "MINUS_" in current_contract

    if is_negative:
        if current_contract in ("MINUS_KING", "MINUS_TOTAL"):
            king_of_hearts = Card("K", "hearts")
            # Если ходим не в черву (или сбрасываем балласт) и на руках есть Кинг — избавляемся от него!
            if king_of_hearts in playable and lead_suit != "hearts" and lead_suit is not None:
                return king_of_hearts
        
        # В Кинге playable отфильтрован в одну масть (если мы отвечаем в масть захода).
        # Благодаря этому min() вернет карту с минимальным рангом этой масти.
        return min(playable)
    else:
        # В плюсовых раундах стремимся забрать взятку самой сильной картой из доступных в масти
        return max(playable)

# ==========================================
# 3. УРОВЕНЬ: СОВЕРШЕННЫЙ (ЭКСПЕРТ)
# ==========================================
def _choose_expert(
    playable: list[Card], 
    lead_suit: str | None, 
    current_contract: str, 
    played_cards: list[Card],
    table_cards: list[Card]
) -> Card:
    """Track remaining higher cards using played history and table context."""
    is_negative = "MINUS_" in current_contract
    
    # Индексируем вышедшие карты по мастям
    played_by_suit = {suit: [] for suit in SUIT_ORDER.keys()}
    for card in played_cards:
        if card.suit in played_by_suit:
            played_by_suit[card.suit].append(card.rank)

    def get_remaining_higher_count(card: Card) -> int:
        """Count ranks still in deck that beat this card in its suit."""
        card_weight = RANK_ORDER.get(card.rank, 0)
        
        # ИСПРАВЛЕНИЕ: Используем готовый глобальный кортеж RANKS вместо локального дубликата
        higher_ranks = [r for r in RANKS if RANK_ORDER.get(r, 0) > card_weight]
        remaining_higher = [r for r in higher_ranks if r not in played_by_suit.get(card.suit, [])]
        return len(remaining_higher)


    if is_negative:
        # Избавляемся от Кинга при первой возможности
        if current_contract in ("MINUS_KING", "MINUS_TOTAL"):
            king_of_hearts = Card("K", "hearts")
            if king_of_hearts in playable and lead_suit != "hearts" and lead_suit is not None:
                return king_of_hearts

        if lead_suit is None:
            # Бот открывает ход: ищет масть, где у него самые безопасные "малки"
            # (над которыми нависает больше всего старших карт у оппонентов)
            return max(playable, key=get_remaining_higher_count)
        else:
            # Бот отвечает: если масть захода отсутствует, скидываем самую опасную карту из других мастей
            # Опасная карта — та, у которой количество старших карт в колоде равно 0 (например, "голый" Туз)
            if playable[0].suit != lead_suit:
                return min(playable, key=get_remaining_higher_count)

            # Если ходим в масть — ювелирно подкладываемся под карты на столе
            suit_on_table = [c for c in table_cards if c.suit == lead_suit]
            if suit_on_table:
                highest_on_table = max(suit_on_table)
                # Ищем карты на руках, которые гарантированно меньше текущего лидера взятки на столе
                safe_under_cards = [c for c in playable if RANK_ORDER.get(c.rank, 0) < RANK_ORDER.get(highest_on_table.rank, 0)]
                if safe_under_cards:
                    # Скидываем максимальную из безопасных карт, сберегая мелкие фоски на будущее
                    return max(safe_under_cards)
                
                # Если все наши карты старше стола — взятка неизбежна. Скидываем самый крупный балласт.
                return max(playable)
                
            return min(playable)
    else:
        # СТРАТЕГИЯ ДЛЯ ПЛЮСОВ
        if lead_suit is None:
            # Ход-прорезка: если карта стала абсолютно старшей в игре (0 карт сильнее её), ходим с неё
            for card in sorted(playable, reverse=True):
                if get_remaining_higher_count(card) == 0:
                    return card
            return max(playable)
        else:
            return max(playable)

# ==========================================
# 4. УРОВЕНЬ: ШУЛЕР (КОМАНДНЫЙ СГОВОР)
# ==========================================
def _choose_cheater(
    playable: list[Card], 
    lead_suit: str | None, 
    current_contract: str, 
    played_cards: list[Card],
    table_cards: list[Card],
    all_hands: dict[str, list[Card]]
) -> Card:
    """Cooperative bots that see all hands and target the human player."""
    is_negative = "MINUS_" in current_contract
    
    if lead_suit is None:
        if is_negative:
            # Ищем масть, в которой у человека ("player") на руках тяжелый балласт (A, K, Q),
            # чтобы заставить его забрать взятку. При этом у самого бота должна быть мелкая карта для ухода под него.
            player_hand = all_hands.get("player", [])
            suit_danger_for_player = {suit: 0 for suit in SUIT_ORDER.keys()}
            
            for card in player_hand:
                if card.rank in ["J", "Q", "K", "A"]:
                    suit_danger_for_player[card.suit] += 5
            
            def leading_cheat_score(card: Card) -> int:
                # Ценность хода: опасность масти для человека минус собственная сила карты бота
                return suit_danger_for_player.get(card.suit, 0) - RANK_ORDER.get(card.rank, 0)
                
            return max(playable, key=leading_cheat_score)
        else:
            # В плюсах: если у напарника-бота есть гарантированный Туз в масти,
            # подыгрываем ему, заходя с мелкой карты этой масти.
            for card in playable:
                for seat, hand in all_hands.items():
                    if seat != "player" and Card("A", card.suit) in hand:
                        return card
            return max(playable)
    else:
        # Бот отвечает на ход. Проверяем, совпадает ли масть нашей playable-группы с мастью захода
        if playable[0].suit != lead_suit:
            if is_negative:
                # Человек берет взятку? Сбрасываем ему Кинга или самый тяжелый балласт
                if current_contract in ("MINUS_KING", "MINUS_TOTAL"):
                    king_of_hearts = Card("K", "hearts")
                    if king_of_hearts in playable:
                        return king_of_hearts
                return max(playable)
            else:
                return min(playable)

        # Отвечаем в масть
        if is_negative:
            return min(playable)
        else:
            return max(playable)
