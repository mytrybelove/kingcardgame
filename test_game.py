import unittest

from models.card import Card
from models.deck import KingDeck
from models.game_controller import GameController, Phase
from models.game_state import GameState
from rules.trick import (
    legal_moves,
    evaluate_trick,
    calculate_scores,
    KingContract,
    scoring_material_remains,
    contract_round_over,
)
from ai.bot import choose_card, classify_player_moves


class TestKingGameArchitecture(unittest.TestCase):

    # ==========================================
    # 1. ТЕСТИРОВАНИЕ КЛАССА CARD И СОРТИРОВКИ
    # ==========================================
    def test_card_creation_and_methods(self):
        """Проверяет создание карты, конвертацию и её красивое строковое представление."""
        card = Card("A", "hearts")
        self.assertEqual(card.rank, "A")
        self.assertEqual(card.suit, "hearts")
        
        # Проверка обратной совместимости с кортежами
        self.assertEqual(card.as_tuple(), ("A", "hearts"))
        
        # Проверка создания из кортежа
        from_tuple = Card.from_tuple(("10", "spades"))
        self.assertEqual(from_tuple, Card("10", "spades"))
        
        # Проверка строкового представления (наш красивый __str__)
        self.assertEqual(str(card), "A♥")

    def test_card_sorting_logic(self):
        """Проверяет, что оператор __lt__ правильно сравнивает карты по силе и мастям."""
        card_low = Card("2", "spades")
        card_high = Card("A", "spades")
        card_other_suit = Card("2", "clubs")

        # Внутри одной масти Туз сильнее Двойки
        self.assertTrue(card_low < card_high)
        
        # Проверка порядка мастей (spades: 0 < clubs: 2)
        self.assertTrue(card_low < card_other_suit)

        # Тестируем автоматическую веерную сортировку списка карт (функция sorted)
        dirty_hand = [Card("A", "hearts"), Card("10", "spades"), Card("2", "clubs")]
        
        # КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: 
        # Согласно новому SUIT_ORDER (spades:0 -> hearts:1 -> clubs:2), 
        # карты должны отсортироваться именно в таком порядке:
        expected_hand = [Card("10", "spades"), Card("A", "hearts"), Card("2", "clubs")]
        self.assertEqual(sorted(dirty_hand), expected_hand)


    # ==========================================
    # 2. ТЕСТИРОВАНИЕ КОЛОДЫ (KINGDECK)
    # ==========================================
    def test_deck_generation_and_dealing(self):
        """Проверяет, что колода полная для Кинга и раздача делит её ровно на 4 равные части."""
        deck = KingDeck()
        # ИСПРАВЛЕНИЕ: В Кинге используется колода из 32 карт (от 7 до Туза)
        self.assertEqual(len(deck.cards), 32)
        self.assertIsInstance(deck.cards[0], Card)

        # Раздача на четверых
        hands = deck.deal_to_four()
        self.assertEqual(len(hands), 4) # 4 игрока
        for hand in hands:
            # ИСПРАВЛЕНИЕ: Каждому игроку раздается строго по 8 карт
            self.assertEqual(len(hand), 8) 
            self.assertIsInstance(hand[0], Card)


    # ==========================================
    # 3. ТЕСТИРОВАНИЕ ПРАВИЛ ХОДОВ И КОНТРАКТОВ
    # ==========================================
    def test_legal_moves_restrictions(self):
        """Проверяет правила Кинга: обязательность масти и запрет червей на первом ходу."""
        # Ситуация А: Игрок ходит первым в раунде "Не брать червей". Червей разыгрывать нельзя.
        hand = [Card("A", "hearts"), Card("10", "spades")]
        allowed = legal_moves(hand, lead_suit=None, current_contract="MINUS_HEARTS")
        self.assertEqual(allowed, [Card("10", "spades")])

        # Ситуация Б: Ход не первый. Игрок обязан ходить в масть захода.
        hand = [Card("2", "hearts"), Card("Q", "spades")]
        allowed = legal_moves(hand, lead_suit="spades", current_contract="MINUS_TRICKS")
        self.assertEqual(allowed, [Card("Q", "spades")])

        # Ситуация В: Масти захода нет, но в контракте "Не брать Кинга" есть Король червей. Обязан сбросить его.
        hand = [Card("K", "hearts"), Card("2", "diamonds")]
        allowed = legal_moves(hand, lead_suit="spades", current_contract="MINUS_KING")
        self.assertEqual(allowed, [Card("K", "hearts")])


    # ==========================================
    # 4. ТЕСТИРОВАНИЕ ОПРЕДЕЛЕНИЯ ПОБЕДИТЕЛЯ И ОЧКОВ
    # ==========================================
    def test_trick_evaluation_and_scoring(self):
        """Проверяет, кто забирает взятку и как начисляются штрафы/очки."""
        # Имитируем стол: Бот2 зашел с 10 Пик, Игрок кинул Валета Пик, Бот1 скинул Туза Червей (не в масть)
        table = {
            "bot2": Card("10", "spades"),
            "player": Card("J", "spades"),
            "bot1": Card("A", "hearts")
        }
        # Победить должен игрок, так как у него старшая карта В МАСТЬ ЗАХОДА
        winner = evaluate_trick(table, lead_suit="spades")
        self.assertEqual(winner, "player")

        # MINUS_BOYS: J and K cost 4 each (see calculate_scores / king_rules ROUND_1).
        boys_table = {
            "player": Card("J", "spades"),
            "bot1": Card("K", "clubs"),
            "bot2": Card("2", "diamonds")
        }
        points = calculate_scores(boys_table, current_contract="MINUS_BOYS", trick_number=1)
        self.assertEqual(points, -8)

    def test_contract_scoring_scale(self):
        """Scores match the compact King table (2/4/8/16), not the old 50-point scale."""
        hearts = {
            "player": Card("7", "hearts"),
            "bot1": Card("9", "hearts"),
            "bot2": Card("A", "spades"),
            "bot3": Card("K", "hearts"),
        }
        self.assertEqual(calculate_scores({"a": Card("7", "spades")}, "MINUS_TRICKS", 1), -2)
        self.assertEqual(calculate_scores({"a": Card("7", "spades")}, "PLUS_TRICKS", 1), 2)
        self.assertEqual(calculate_scores(hearts, "MINUS_HEARTS", 1), -6)
        self.assertEqual(calculate_scores(hearts, "MINUS_BOYS", 1), -4)
        self.assertEqual(
            calculate_scores(
                {"a": Card("Q", "spades"), "b": Card("Q", "hearts")}, "MINUS_GIRLS", 1
            ),
            -16,
        )
        self.assertEqual(
            calculate_scores({"a": Card("K", "hearts")}, "MINUS_KING", 3),
            -16,
        )
        self.assertEqual(
            calculate_scores({"a": Card("7", "spades")}, "MINUS_KING", 3),
            0,
        )
        self.assertEqual(calculate_scores({"a": Card("7", "spades")}, "MINUS_LAST_TWO", 8), -8)
        self.assertEqual(calculate_scores({"a": Card("7", "spades")}, "PLUS_LAST_TWO", 8), 8)
        self.assertEqual(calculate_scores({"a": Card("7", "spades")}, "MINUS_LAST_TWO", 3), 0)


    # ==========================================
    # 5. ТЕСТИРОВАНИЕ ИГРОВОГО СОСТОЯНИЯ (GAMESTATE)
    # ==========================================
    def test_game_state_loop(self):
        """Имитирует один сыгранный круг взятки внутри хранилища данных State."""
        state = GameState()
        
        # Искусственно загружаем раздачу (всего по 1 карте для скорости теста)
        mock_hands = [[Card("Q", "spades")], [Card("2", "spades")], [Card("5", "spades")], [Card("A", "spades")]]
        state.load_deal(mock_hands)

        # Проверяем, что карты загрузились и автоматически отсортировались
        self.assertEqual(state.hand_count("player"), 1)
        self.assertEqual(state.trick_count, 0)

        # Игрок делает ход
        player_card = Card("Q", "spades")
        state.play_card("player", player_card)
        self.assertTrue(state.seat_has_played("player"))
        self.assertEqual(state.lead_suit, "spades")

        # Ходят остальные (заполняем стол)
        state.play_card("bot1", Card("2", "spades"))
        state.play_card("bot2", Card("5", "spades"))
        state.play_card("bot3", Card("A", "spades"))

        # Взятка завершена?
        self.assertTrue(state.trick_complete())

        # Фиксируем итог взятки. Победить должен bot3 (у него Туз Пик)
        # Раунд 1 (индекс 0) — MINUS_TRICKS: −2 за взятку (king_rules ROUND_1).
        winner = state.process_trick_end()
        self.assertEqual(winner, "bot3")
        self.assertEqual(state.scores["bot3"], -2)
        self.assertEqual(state.trick_count, 1)

        # Очищаем стол
        is_round_over = state.clear_trick()
        self.assertEqual(len(state.table), 0)
        self.assertIsNone(state.lead_suit)
        self.assertFalse(is_round_over) # Раунд не окончен, сыграна только 1 взятка из 8

        # Следующая раздача не обнуляет накопительный счёт.
        state.trick_count = 8
        self.assertTrue(state.clear_trick())
        state.load_deal([[Card("7", "hearts")] * 8 for _ in range(4)])
        self.assertEqual(state.scores["bot3"], -2)
        self.assertEqual(sum(state.scores.values()), -2)

        state.reset_match()
        self.assertTrue(all(v == 0 for v in state.scores.values()))
        self.assertEqual(state.current_round_index, 0)

    def test_scoring_material_remains_helpers(self):
        """Early-end contracts look only at remaining hands; tricks/total always continue."""
        empty = {seat: [] for seat in ("player", "bot1", "bot2", "bot3")}
        with_king = {
            "player": [Card("K", "hearts")],
            "bot1": [Card("7", "spades")],
            "bot2": [],
            "bot3": [],
        }
        with_heart = {
            "player": [Card("9", "hearts")],
            "bot1": [Card("7", "spades")],
            "bot2": [],
            "bot3": [],
        }
        with_boy = {
            "player": [Card("J", "clubs")],
            "bot1": [],
            "bot2": [],
            "bot3": [],
        }
        with_girl = {
            "player": [Card("Q", "diamonds")],
            "bot1": [],
            "bot2": [],
            "bot3": [],
        }

        self.assertTrue(scoring_material_remains(with_king, "MINUS_KING"))
        self.assertFalse(scoring_material_remains(empty, "PLUS_KING"))
        self.assertTrue(scoring_material_remains(with_heart, "MINUS_HEARTS"))
        self.assertFalse(scoring_material_remains(empty, "PLUS_HEARTS"))
        self.assertTrue(scoring_material_remains(with_boy, "MINUS_BOYS"))
        self.assertFalse(scoring_material_remains(empty, "PLUS_BOYS"))
        self.assertTrue(scoring_material_remains(with_girl, "MINUS_GIRLS"))
        self.assertFalse(scoring_material_remains(empty, "PLUS_GIRLS"))
        # No early end for these — material check stays True.
        self.assertTrue(scoring_material_remains(empty, "MINUS_TRICKS"))
        self.assertTrue(scoring_material_remains(empty, "PLUS_LAST_TWO"))
        self.assertTrue(scoring_material_remains(empty, "MINUS_TOTAL"))

        self.assertTrue(contract_round_over(empty, "MINUS_KING", 1))
        self.assertFalse(contract_round_over(with_king, "MINUS_KING", 1))
        self.assertTrue(contract_round_over(with_king, "MINUS_KING", 8))

    def test_clear_trick_ends_early_after_king(self):
        """MINUS_KING finishes as soon as K♥ has been played, before trick 8."""
        state = GameState()
        state.current_round_index = list(KingContract).index(KingContract.MINUS_KING)
        state.load_deal([
            [Card("K", "hearts"), Card("7", "spades")],
            [Card("8", "clubs"), Card("9", "clubs")],
            [Card("10", "clubs"), Card("J", "clubs")],
            [Card("Q", "clubs"), Card("A", "clubs")],
        ])
        state.play_card("player", Card("K", "hearts"))
        state.play_card("bot1", Card("8", "clubs"))
        state.play_card("bot2", Card("10", "clubs"))
        state.play_card("bot3", Card("Q", "clubs"))
        self.assertEqual(state.process_trick_end(), "player")
        self.assertEqual(state.scores["player"], -16)
        self.assertEqual(state.trick_count, 1)
        self.assertTrue(state.clear_trick())
        self.assertEqual(state.current_round_index, list(KingContract).index(KingContract.MINUS_KING) + 1)

    def test_clear_trick_ends_early_when_hearts_gone(self):
        """Hearts contract ends once no hearts remain in hands."""
        state = GameState()
        state.current_round_index = list(KingContract).index(KingContract.MINUS_HEARTS)
        state.load_deal([
            [Card("A", "hearts"), Card("7", "spades")],
            [Card("8", "spades"), Card("9", "spades")],
            [Card("10", "spades"), Card("J", "spades")],
            [Card("Q", "spades"), Card("K", "spades")],
        ])
        state.play_card("player", Card("A", "hearts"))
        state.play_card("bot1", Card("8", "spades"))
        state.play_card("bot2", Card("10", "spades"))
        state.play_card("bot3", Card("Q", "spades"))
        self.assertEqual(state.process_trick_end(), "player")
        self.assertEqual(state.scores["player"], -2)
        self.assertTrue(state.clear_trick())

    def test_clear_trick_does_not_end_early_for_tricks_contract(self):
        """MINUS_TRICKS always runs all eight tricks."""
        state = GameState()
        state.load_deal([
            [Card("7", "spades")],
            [Card("8", "spades")],
            [Card("9", "spades")],
            [Card("10", "spades")],
        ])
        state.play_card("player", Card("7", "spades"))
        state.play_card("bot1", Card("8", "spades"))
        state.play_card("bot2", Card("9", "spades"))
        state.play_card("bot3", Card("10", "spades"))
        state.process_trick_end()
        self.assertFalse(state.clear_trick())

    def test_load_deal_clears_fouled_trick(self):
        """Foul replay deals again without clear_trick; leftover table must not block the lead."""
        state = GameState()
        state.load_deal([
            [Card("Q", "spades")],
            [Card("2", "spades")],
            [Card("5", "spades")],
            [Card("A", "spades")],
        ])
        state.play_card("player", Card("Q", "spades"))
        state.play_card("bot1", Card("2", "spades"))
        state.play_card("bot2", Card("5", "spades"))
        state.play_card("bot3", Card("A", "spades"))
        self.assertTrue(state.trick_complete())

        state.load_deal([
            [Card("7", "clubs")],
            [Card("K", "hearts")],
            [Card("8", "clubs")],
            [Card("9", "clubs")],
        ])
        self.assertEqual(len(state.table), 0)
        self.assertIsNone(state.lead_suit)
        self.assertFalse(state.seat_has_played("bot1"))
        self.assertEqual(state.trick_count, 0)
        self.assertIn(Card("K", "hearts"), state.hands["bot1"])

    def test_foul_replay_resets_broken_round_keeps_match_totals(self):
        """Foul replay drops this contract's points and leaves earlier totals intact."""
        state = GameState()
        state.begin_contract()

        state.load_deal([
            [Card("Q", "spades")],
            [Card("2", "spades")],
            [Card("5", "spades")],
            [Card("A", "spades")],
        ])
        state.play_card("player", Card("Q", "spades"))
        state.play_card("bot1", Card("2", "spades"))
        state.play_card("bot2", Card("5", "spades"))
        state.play_card("bot3", Card("A", "spades"))
        self.assertEqual(state.process_trick_end(), "bot3")
        self.assertEqual(state.scores["bot3"], -2)

        # First contract is finished; snapshot totals before the next deal.
        state.trick_count = 8
        self.assertTrue(state.clear_trick())
        self.assertEqual(state.current_round_index, 1)
        prior = state.scores.copy()
        self.assertEqual(prior["bot3"], -2)
        self.assertEqual(sum(prior.values()), -2)
        state.begin_contract()

        # Broken second contract: a hearts trick scores, then a foul aborts the round.
        state.hands = {
            "player": [Card("A", "hearts")],
            "bot1": [Card("7", "clubs")],
            "bot2": [Card("8", "clubs")],
            "bot3": [Card("9", "clubs")],
        }
        state.play_card("player", Card("A", "hearts"))
        state.play_card("bot1", Card("7", "clubs"))
        state.play_card("bot2", Card("8", "clubs"))
        state.play_card("bot3", Card("9", "clubs"))
        self.assertEqual(state.process_trick_end(), "player")
        self.assertEqual(state.scores["player"], -2)
        self.assertEqual(state.scores["bot3"], -2)

        state.rewind_contract()
        state.load_deal([
            [Card("7", "clubs")],
            [Card("K", "hearts")],
            [Card("8", "clubs")],
            [Card("9", "clubs")],
        ])
        self.assertEqual(state.scores, prior)
        self.assertEqual(state.current_round_index, 1)
        self.assertEqual(state.trick_count, 0)
        self.assertEqual(sum(state.scores.values()), -2)

    def test_foul_replay_first_round_rewinds_to_zero(self):
        """A foul in the opening contract wipes that round and leaves match totals at zero."""
        state = GameState()
        state.begin_contract()
        state.load_deal([
            [Card("Q", "spades")],
            [Card("2", "spades")],
            [Card("5", "spades")],
            [Card("A", "spades")],
        ])
        state.play_card("player", Card("Q", "spades"))
        state.play_card("bot1", Card("2", "spades"))
        state.play_card("bot2", Card("5", "spades"))
        state.play_card("bot3", Card("A", "spades"))
        state.process_trick_end()
        self.assertEqual(state.scores["bot3"], -2)

        state.rewind_contract()
        self.assertTrue(all(value == 0 for value in state.scores.values()))
        self.assertEqual(state.current_round_index, 0)


    # ==========================================
    # 6. ТЕСТИРОВАНИЕ КОНТРОЛЛЕРА ФАЗ И UI КЛИКОВ
    # ==========================================
    def test_controller_phases_and_turns(self):
        """Проверяет жесткую смену фаз при ходах и блокировку интерфейса анимацией."""
        controller = GameController()
        
        # Имитируем, что при раздаче Кинг достался игроку
        controller.state.hands["player"] = [Card("K", "hearts"), Card("7", "clubs")]
        
        # Вызываем начало раунда, контроллер найдет Кинга у игрока и передаст ему ход
        controller.start_round()
        controller.on_dealing_done()
        
        self.assertEqual(controller.phase, Phase.WAITING_FOR_PLAY)
        self.assertEqual(controller.current_seat, "player") # Тест успешно пройдет!
        
        

        # Подсовываем карту в руку игрока через state
        controller.state.hands["player"] = [Card("7", "clubs")]

        # Игрок пытается сделать некорректный ход (карты нет в руке)
        can_move = controller.can_play("player", Card("A", "hearts"))
        self.assertFalse(can_move)

        # --- КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ ПОРЯДКА ТЕСТИРОВАНИЯ ---
        
        # Игрок делает правильный ход (try_play вызывается в фазе WAITING_FOR_PLAY)
        success = controller.try_play("player", Card("7", "clubs"))
        self.assertTrue(success)
        
        # Сразу после успешного хода интерфейс Kivy включает анимацию полета карты
        controller.set_animating()
        self.assertEqual(controller.phase, Phase.ANIMATING)
        
        # Во время анимации никто ходить не может (интерфейс заблокирован)
        self.assertFalse(controller.can_play("player", Card("7", "clubs")))

        # Анимация завершилась, визуальный колбэк возвращает фазу игры
        controller.on_play_complete("player")
        self.assertEqual(controller.phase, Phase.WAITING_FOR_PLAY)
        
        # Ход успешно перешел к следующему игроку (bot1)
        self.assertEqual(controller.current_seat, "bot1")

    def test_controller_player_errata_noticed(self):
        """Illegal human play is accepted, but bots may notice and flag it."""
        from unittest.mock import patch

        error_controller = GameController()
        error_controller.on_dealing_done()
        error_controller.state.lead_suit = "spades"
        error_controller.state.hands["player"] = [Card("7", "spades"), Card("A", "hearts")]
        for seat in error_controller.state.bot_difficulties:
            error_controller.state.bot_difficulties[seat] = "expert"

        with patch("models.game_controller.random.random", return_value=0.0):
            self.assertTrue(error_controller.try_play("player", Card("A", "hearts")))
        self.assertTrue(error_controller.player_erred)

    def test_controller_player_errata_missed(self):
        """Weak bots often miss fouls — play continues without a restart flag."""
        from unittest.mock import patch

        error_controller = GameController()
        error_controller.on_dealing_done()
        error_controller.state.lead_suit = "spades"
        error_controller.state.hands["player"] = [Card("7", "spades"), Card("A", "hearts")]
        for seat in error_controller.state.bot_difficulties:
            error_controller.state.bot_difficulties[seat] = "novice"

        with patch("models.game_controller.random.random", return_value=0.99):
            self.assertTrue(error_controller.try_play("player", Card("A", "hearts")))
        self.assertFalse(error_controller.player_erred)

    def test_controller_replay_after_foul_allows_bot_lead(self):
        """After a noticed foul, a new deal must let the King holder play."""
        controller = GameController()
        controller.on_dealing_done()
        controller.state.table = {
            "player": Card("A", "hearts"),
            "bot1": Card("7", "spades"),
            "bot2": Card("8", "spades"),
            "bot3": Card("9", "spades"),
        }
        controller.state.lead_suit = "hearts"
        controller.player_erred = True

        controller.state.load_deal([
            [Card("7", "clubs")],
            [Card("K", "hearts")],
            [Card("8", "clubs")],
            [Card("9", "clubs")],
        ])
        controller.start_round()
        controller.on_dealing_done()

        self.assertEqual(controller.current_seat, "bot1")
        self.assertFalse(controller.state.seat_has_played("bot1"))
        self.assertTrue(controller.try_play("bot1", Card("K", "hearts")))


    def test_expert_ai_calculation(self):
        """Проверяет стратегические решения Экспертного ИИ на основе вышедших карт."""
        # У бота на руках Туз Пик и Восьмерка Пик
        hand = [Card("8", "spades"), Card("A", "spades")]
        
        # Имитируем, что Король Пик уже вышел в прошлой взятке
        history_cards = [Card("K", "spades"), Card("J", "spades")]
        
        # В контракте PLUS_TRICKS эксперт должен понять, что Туз Пик (A) — 
        # теперь абсолютно старшая и безопасная карта для захода
        chosen = choose_card(hand, lead_suit=None, current_contract="PLUS_TRICKS", difficulty="expert", played_cards=history_cards)
        self.assertEqual(chosen, Card("A", "spades"))

    def test_cheater_ai_cooperation(self):
        """Проверяет командное шулерство: бот атакует уязвимую масть человека в минусах."""
        # Рука текущего бота-шулера (bot1)
        bot_hand = [Card("7", "spades"), Card("8", "clubs")]
        
        # Скрытое состояние рук всех игроков на столе
        all_hands = {
            "player": [Card("A", "spades"), Card("K", "spades"), Card("7", "clubs")], # У человека тяжелые Пики!
            "bot1": bot_hand,
            "bot2": [Card("9", "spades"), Card("Q", "clubs")],
            "bot3": [Card("10", "spades"), Card("J", "clubs")]
        }
        
        # Бот ходит ПЕРВЫМ (lead_suit=None) в штрафном раунде "MINUS_TRICKS"
        # Передаем скрытый параметр all_hands
        chosen = choose_card(
            hand=bot_hand,
            lead_suit=None,
            current_contract="MINUS_TRICKS",
            difficulty="cheater",
            played_cards=[],
            table_cards=[],
            all_hands=all_hands
        )
        
        # ОЖИДАЕМЫЙ РЕЗУЛЬТАТ: Бот-шулер должен проанализировать руку человека, 
        # увидеть там опасных Туза и Короля Пик, и зайти со своей СЕМЕРКИ ПИК (7 spades), 
        # чтобы вынудить человека забрать эту штрафную взятку!
        self.assertEqual(chosen, Card("7", "spades"))

    def test_cheater_ai_dump_ballast(self):
        """Проверяет сброс балласта шулером: скидывает Кинга под взятку человека."""
        # Бот отвечает не в масть (масть захода - Бубны, у бота на руках только Черви)
        bot_hand = [Card("K", "hearts"), Card("7", "hearts")]
        
        # На столе уже лежат карты. Человек ("player") лидирует во взятке с Тузом Бубен
        table_cards = [Card("A", "diamonds"), Card("8", "diamonds")] 
        
        # Раунд — Минус Кинг (Король червей)
        chosen = choose_card(
            hand=bot_hand,
            lead_suit="diamonds",
            current_contract="MINUS_KING",
            difficulty="cheater",
            played_cards=[],
            table_cards=table_cards
        )
        
        # ОЖИДАЕМЫЙ РЕЗУЛЬТАТ: Бот видит, что взятку забирает человек (старший Туз Бубен на столе).
        # Так как ход не в масть бота, шулер обязан сбросить Короля червей (Кинга) прямо на голову человеку!
        self.assertEqual(chosen, Card("K", "hearts"))

    def test_bot_portrait_mapping(self):
        """bot1.png..bot12.png map to 3 seats × 4 levels, level-major."""
        from config import (
            bot_avatar_uri,
            bot_portrait_index,
            bot_portrait_key,
            player_avatar_uri,
            player_portrait_key,
        )

        self.assertEqual(bot_portrait_index("bot1", "novice"), 1)
        self.assertEqual(bot_portrait_index("bot3", "novice"), 3)
        self.assertEqual(bot_portrait_index("bot1", "advanced"), 4)
        self.assertEqual(bot_portrait_index("bot3", "cheater"), 12)
        self.assertEqual(bot_portrait_key("bot2", "expert"), "bot2_expert")
        self.assertEqual(bot_avatar_uri("bot1", "novice"), "atlas://images/bots/bot1_novice")
        self.assertEqual(player_portrait_key("baby"), "player_baby")
        self.assertEqual(player_avatar_uri("female"), "atlas://images/bots/player_female")

        state = GameState()
        self.assertEqual(state.cycle_bot_difficulty("bot1"), "advanced")
        self.assertEqual(state.bot_difficulties["bot1"], "advanced")
        self.assertEqual(state.bot_difficulties["bot2"], "novice")
        self.assertEqual(state.cycle_bot_difficulty("bot2"), "advanced")
        self.assertEqual(state.bot_difficulties["bot2"], "advanced")
        self.assertEqual(state.bot_difficulties["bot3"], "novice")

        state.bot_difficulties["bot1"] = "expert"
        state.bot_difficulties["bot2"] = "expert"
        state.bot_difficulties["bot3"] = "advanced"
        self.assertEqual(state.cycle_bot_difficulty("bot2"), "cheater")
        self.assertEqual(state.bot_difficulties["bot1"], "cheater")
        self.assertEqual(state.bot_difficulties["bot2"], "cheater")
        self.assertEqual(state.bot_difficulties["bot3"], "cheater")
        self.assertEqual(state.cycle_bot_difficulty("bot1"), "novice")
        self.assertEqual(state.bot_difficulties["bot1"], "novice")
        self.assertEqual(state.bot_difficulties["bot2"], "novice")
        self.assertEqual(state.bot_difficulties["bot3"], "novice")
        self.assertEqual(state.player_mode, "man")
        self.assertEqual(state.cycle_player_mode(), "baby")
        self.assertEqual(state.cycle_player_mode(), "female")

    def test_game_state_menu_flags(self):
        """Training mode and auto-turn live on GameState, not UI labels."""
        state = GameState()
        self.assertFalse(state.training_mode)
        self.assertFalse(state.auto_turn)
        self.assertTrue(state.toggle_training_mode())
        self.assertTrue(state.training_mode)
        self.assertFalse(state.toggle_training_mode())
        self.assertTrue(state.toggle_auto_turn())
        self.assertTrue(state.auto_turn)

    def test_open_hands_follows_training_mode(self):
        """Training mode shows opponent hands; cheater is not required."""
        state = GameState()
        self.assertFalse(state.open_hands())
        state.training_mode = True
        self.assertTrue(state.open_hands())
        state.bot_difficulties["bot1"] = "novice"
        self.assertTrue(state.open_hands())
        state.training_mode = False
        self.assertFalse(state.open_hands())

    def test_player_deal_face_up_training_or_cheater(self):
        """Player cards fly face-up during the deal only in training or cheater."""
        state = GameState()
        self.assertFalse(state.player_deal_face_up())
        state.training_mode = True
        self.assertTrue(state.player_deal_face_up())
        state.training_mode = False
        self.assertFalse(state.player_deal_face_up())
        state.bot_difficulties["bot1"] = "cheater"
        self.assertTrue(state.is_cheater())
        self.assertTrue(state.player_deal_face_up())
        self.assertFalse(state.open_hands())

    def test_player_hand_fits_between_avatar_and_edge(self):
        """Player fan uses desired group gaps but never exceeds the avatar–edge slot."""
        from layout import (
            PLAYER_HAND,
            SEATS_LAYOUT,
            card_pixel_size,
            fit_player_hand_steps,
            player_fan_offsets,
            player_hand_bounds,
        )

        width = 1000
        card_w, _h = card_pixel_size(width)
        left, right = player_hand_bounds(width)
        slot = right - left
        self.assertGreater(slot, card_w)

        intra, group = fit_player_hand_steps(4, 2, card_w, slot)
        self.assertGreater(group, intra)
        self.assertAlmostEqual(group / card_w, PLAYER_HAND.group, places=5)
        self.assertAlmostEqual(intra / card_w, PLAYER_HAND.intra, places=5)

        squeezed = fit_player_hand_steps(6, 3, card_w, card_w * 3.2)
        self.assertLess(squeezed[1], card_w * PLAYER_HAND.group)
        self.assertGreater(squeezed[1], squeezed[0])

        suits = ["spades", "spades", "hearts", "hearts", "clubs", "diamonds", "diamonds", "diamonds"]
        start_x, offsets, total = player_fan_offsets(suits, card_w, width)
        self.assertLessEqual(total, slot + 0.5)
        self.assertGreaterEqual(start_x, left - 0.5)
        self.assertLessEqual(start_x + total, right + 0.5)
        self.assertGreater(offsets[2] - offsets[1], offsets[1] - offsets[0])

    def test_card_size_grows_until_seat_gap(self):
        """Hand cards scale with window; trick cards use table size_hint."""
        from layout import CARD_ASPECT, DESIGN_CARD_WIDTH, card_pixel_size

        w, h = card_pixel_size(1000, 700)
        self.assertAlmostEqual(w, DESIGN_CARD_WIDTH, delta=2.0)
        self.assertAlmostEqual(h, w * CARD_ASPECT, places=5)

    def test_font_for_box_tracks_widget(self):
        """Caption size follows its box; design height keeps the design font."""
        from layout import SEAT_FONT_SIZE, font_for_box

        self.assertAlmostEqual(font_for_box(50, 50, SEAT_FONT_SIZE), SEAT_FONT_SIZE, places=5)
        self.assertGreater(font_for_box(100, 50, SEAT_FONT_SIZE), SEAT_FONT_SIZE)
        self.assertLess(font_for_box(25, 50, SEAT_FONT_SIZE), SEAT_FONT_SIZE)

    def test_hand_fan_positions_computed_once_per_hand(self):
        """Fan builder returns one (x,y) per card without needing per-card recalculation."""
        from layout import hand_fan_positions
        from models.card import Card

        cards = [
            Card("7", "spades"), Card("8", "spades"),
            Card("9", "hearts"), Card("A", "clubs"),
        ]
        positions = hand_fan_positions(
            "player", cards, 1000.0, 700.0, suit_gaps=True
        )
        self.assertEqual(len(positions), 4)
        xs = [p[0] for p in positions]
        self.assertEqual(xs, sorted(xs))
        self.assertTrue(all(p[1] == positions[0][1] for p in positions))

        bot = hand_fan_positions("bot1", cards, 1000.0, 700.0, suit_gaps=False)
        self.assertEqual(len(bot), 4)
        self.assertLess(bot[0][0], bot[-1][0])

    def test_trick_slots_compass_with_overlap(self):
        """Plus: same size as hands, N-S/E-W sliver closes the center, no shrink."""
        from layout import (
            TRICK_OVERLAP_MAX,
            TRICK_SEATS,
            compute_layout,
            table_trick_layout,
            trick_adjacent_overlap,
            trick_axis_overlap,
            trick_overlap_fractions,
        )

        for ww, wh in ((1000.0, 700.0), (1600.0, 1200.0), (2566.0, 1914.0), (5120.0, 2880.0)):
            f = compute_layout(ww, wh)
            trick_size, pos = table_trick_layout(
                f.table_width, f.table_height, f.card_width, f.card_height,
            )
            self.assertEqual(set(pos), set(TRICK_SEATS))
            tcw, tch = trick_size
            self.assertAlmostEqual(tcw, f.card_width, delta=0.5, msg=f"{ww} same width")
            self.assertAlmostEqual(tch, f.card_height, delta=0.5, msg=f"{ww} same height")
            self.assertAlmostEqual(pos["player"][0], pos["bot2"][0])
            self.assertAlmostEqual(pos["bot1"][1], pos["bot3"][1])
            o_w, o_h = trick_overlap_fractions(tcw, tch)
            ns, ew = trick_axis_overlap(f.table_width, f.table_height, tcw, tch)
            en_w, en_h = trick_adjacent_overlap(f.table_width, f.table_height, tcw, tch)
            self.assertGreater(ns, 0.0, msg=f"{ww} no N-S hole")
            self.assertGreater(ew, 0.0, msg=f"{ww} no E-W hole")
            self.assertLessEqual(o_w, TRICK_OVERLAP_MAX + 0.001)
            self.assertAlmostEqual(en_w / tcw, (1.0 + o_w) / 2.0, places=2, msg=f"{ww} plus E-N")
            self.assertAlmostEqual(en_h / tch, (1.0 + o_h) / 2.0, places=2, msg=f"{ww} plus E-N h")

    def test_trick_cross_en_overlap_is_half_plus(self):
        """A plus that closes the center always piles E-N at (1+axis)/2."""
        from layout import (
            compute_layout,
            table_trick_layout,
            trick_adjacent_overlap,
            trick_overlap_fractions,
        )

        f = compute_layout(1600, 1200)
        (tcw, tch), _pos = table_trick_layout(
            f.table_width, f.table_height, f.card_width, f.card_height,
        )
        o_w, o_h = trick_overlap_fractions(tcw, tch)
        en_w, en_h = trick_adjacent_overlap(f.table_width, f.table_height, tcw, tch)
        self.assertAlmostEqual(en_w / tcw, (1.0 + o_w) / 2.0, places=2)
        self.assertAlmostEqual(en_h / tch, (1.0 + o_h) / 2.0, places=2)
        self.assertGreater(en_w / tcw, 0.50)
        self.assertLess(en_w / tcw, 0.65)

    def test_trick_five_percent_is_a_visual_gap(self):
        """Document why a raw 5% widget overlap fails: corners eat it."""
        from layout import (
            TRICK_OVERLAP_TARGET,
            card_pixel_size,
            trick_face_corner_px,
            trick_overlap_fractions,
        )

        cw, ch = card_pixel_size(1600, 1200)
        corner = trick_face_corner_px(cw, ch)
        painted_if_5 = TRICK_OVERLAP_TARGET * ch - 2 * corner
        self.assertLess(painted_if_5, 0.0, "5% of height is smaller than two corner radii")
        o_w, o_h = trick_overlap_fractions(cw, ch)
        self.assertGreater(o_h, TRICK_OVERLAP_TARGET)
        self.assertGreater(o_w, TRICK_OVERLAP_TARGET)

    def test_trick_compass_stays_inside_table(self):
        """Every live style (and the default plus) must fit table_layout at any size."""
        from layout import (
            TRICK_LIVE_STYLES,
            TRICK_SEATS,
            compute_layout,
            table_trick_layout,
            trick_compass_span,
            trick_effective_overlaps,
        )

        for ww, wh in ((1000, 700), (1600, 1200), (2566, 1914), (5120, 2880)):
            f = compute_layout(ww, wh)
            for style in (None,) + TRICK_LIVE_STYLES:
                name = style.name if style else "plus_default"
                trick_size, pos = table_trick_layout(
                    f.table_width, f.table_height, f.card_width, f.card_height, style=style,
                )
                tcw, tch = trick_size
                for seat in TRICK_SEATS:
                    x, y = pos[seat]
                    self.assertGreaterEqual(x, -0.5, msg=f"{ww}x{wh} {name} {seat} x")
                    self.assertGreaterEqual(y, -0.5, msg=f"{ww}x{wh} {name} {seat} y")
                    self.assertLessEqual(
                        x + tcw, f.table_width + 0.5, msg=f"{ww}x{wh} {name} {seat} right",
                    )
                    self.assertLessEqual(
                        y + tch, f.table_height + 0.5, msg=f"{ww}x{wh} {name} {seat} top",
                    )
            # A plus of hand-sized cards fits TABLE_*_HINT — no shrinking needed.
            o_w, o_h = trick_effective_overlaps(f.card_width, f.card_height)
            span_w, span_h = trick_compass_span(f.card_width, f.card_height, o_w, o_h)
            self.assertLessEqual(span_w, f.table_width, msg=f"{ww}x{wh} plus width")
            self.assertLessEqual(span_h, f.table_height, msg=f"{ww}x{wh} plus height")

    def test_trick_cards_match_hand_size(self):
        """Hands and trick cards use one size — the table plus does not shrink."""
        from layout import layout_snapshot

        for ww, wh in ((1000, 700), (1600, 1200), (2566, 1914), (5120, 2880)):
            snap = layout_snapshot(ww, wh)
            self.assertAlmostEqual(
                snap["trick_size"][0], snap["card_size"][0], delta=0.5, msg=f"{ww} width",
            )
            self.assertAlmostEqual(
                snap["trick_size"][1], snap["card_size"][1], delta=0.5, msg=f"{ww} height",
            )

    def test_trick_live_styles_ns_overlap_and_full_size(self):
        """Accepted visual-test styles: full-size cards, painted N-S sliver, no center hole."""
        from layout import (
            TRICK_LIVE_STYLES,
            compute_layout,
            table_trick_layout,
            trick_axis_overlap,
            trick_face_corner_px,
        )

        # The user-approved set (visual-test winners 02, 03, 08–11, 13).
        self.assertEqual(len(TRICK_LIVE_STYLES), 7)
        for style in TRICK_LIVE_STYLES:
            self.assertIn(style.kind, {"plus", "hybrid"})
            self.assertLessEqual(style.overlap_w, 0.35, msg=f"{style.name} rank must stay readable")
        for ww, wh in ((1000, 700), (1600, 1200), (2566, 1914), (5120, 2880)):
            f = compute_layout(ww, wh)
            corner = trick_face_corner_px(f.card_width, f.card_height)
            for style in TRICK_LIVE_STYLES:
                (tcw, tch), _pos = table_trick_layout(
                    f.table_width, f.table_height, f.card_width, f.card_height, style=style,
                )
                self.assertAlmostEqual(tcw, f.card_width, delta=0.5, msg=f"{style.name} width")
                self.assertAlmostEqual(tch, f.card_height, delta=0.5, msg=f"{style.name} height")
                ns, _ew = trick_axis_overlap(
                    f.table_width, f.table_height, tcw, tch, style=style,
                )
                self.assertGreater(ns, 0.0, msg=f"{style.name} @{ww} N-S must meet")
                # Rounded corners eat ~8% per edge: the sliver must still be painted.
                self.assertGreater(
                    ns - 2 * corner, 0.0, msg=f"{style.name} @{ww} N-S sliver is corner-only",
                )

    def test_trick_style_bag_cycles_all_before_repeat(self):
        """TrickStyleBag draws all seven once, then reshuffles (pure — no GameState)."""
        import random

        from layout import TRICK_LIVE_STYLES, TrickStyleBag

        bag = TrickStyleBag(rng=random.Random(7))
        first = [bag.draw().name for _ in range(len(TRICK_LIVE_STYLES))]
        self.assertEqual(sorted(first), sorted(s.name for s in TRICK_LIVE_STYLES))
        self.assertEqual(bag.remaining, 0)
        second = [bag.draw().name for _ in range(len(TRICK_LIVE_STYLES))]
        self.assertEqual(sorted(second), sorted(first))

    def test_trick_style_is_ui_state_not_game_state(self):
        """The compass is a view choice — GameState must not carry it."""
        from models.game_state import GameState

        state = GameState()
        self.assertFalse(hasattr(state, "trick_style"))
        self.assertFalse(hasattr(state, "draw_trick_style"))

    def test_trick_style_stays_put_until_table_is_cleared(self):
        """One style per trick: stable on every read (resize), reset by clear_tricks."""
        from ui.playfield import begin_trick_style, clear_tricks, live_trick_style

        class FakeRoot:
            def __init__(self):
                self.children = []
                self.trick_style = None
                self.trick_style_bag = None

        root = FakeRoot()
        self.assertIsNone(live_trick_style(root))
        drawn = begin_trick_style(root)
        for _ in range(5):
            self.assertIs(live_trick_style(root), drawn)
        clear_tricks(root)
        self.assertIsNone(live_trick_style(root))
        # Bag survives the clear so the next trick keeps cycling, not reshuffling.
        self.assertIsNotNone(root.trick_style_bag)

    def test_trick_cross_clear_of_hand_fans(self):
        """No live style may land a trick card on top of a hand fan."""
        from layout import (
            TRICK_LIVE_STYLES,
            hand_card_window_rects,
            rects_overlap,
            trick_cross_window_rects,
        )

        for ww, wh in ((1000, 700), (1600, 1200), (2566, 1914), (5120, 2880)):
            hands = hand_card_window_rects(ww, wh)
            for style in (None,) + TRICK_LIVE_STYLES:
                name = style.name if style else "plus_default"
                cross = trick_cross_window_rects(ww, wh, style=style)
                for trick_seat, (tx, ty, tw, th) in cross.items():
                    for hand_seat, rects in hands.items():
                        for hx, hy, hw, hh in rects:
                            self.assertFalse(
                                rects_overlap(tx, ty, tw, th, hx, hy, hw, hh),
                                msg=(
                                    f"{ww}x{wh} {name}: trick {trick_seat} "
                                    f"overlaps {hand_seat} hand"
                                ),
                            )

    def test_hand_cards_grow_to_2x_on_fullscreen_resize(self):
        """Resize must grow hand cards well past the old 2× atlas stall."""
        from layout import CARD_MAX_WIDTH, card_pixel_size

        w_hd, _ = card_pixel_size(1600, 1200)
        w_fs, _ = card_pixel_size(5120, 2880)
        self.assertAlmostEqual(w_hd, 200.0, delta=2.0)
        self.assertGreater(w_fs, w_hd * 1.5)
        self.assertAlmostEqual(w_fs, CARD_MAX_WIDTH, delta=1.0)

    def test_card_size_caps_at_atlas(self):
        """Cards scale with window up to CARD_MAX_WIDTH (4× atlas)."""
        from layout import CARD_MAX_WIDTH, card_pixel_size, layout_scale

        w, _h = card_pixel_size(1600, 1200)
        self.assertAlmostEqual(layout_scale(1600, 1200), 1.6, places=4)
        self.assertAlmostEqual(w, 200.0, delta=2.0)
        w_fs, h_fs = card_pixel_size(5120, 2880)
        self.assertAlmostEqual(w_fs, CARD_MAX_WIDTH, delta=1.0)
        self.assertGreater(h_fs, 350.0)
        w_design, _ = card_pixel_size(1000, 700)
        self.assertAlmostEqual(w_design, 125.0, delta=1.0)

    def test_trick_cross_centered_in_table(self):
        """Compass is symmetric about table center (N/S share x, E/W share y)."""
        from layout import TRICK_SEATS, layout_snapshot

        for ww, wh in ((1600, 1200), (5120, 2880)):
            snap = layout_snapshot(ww, wh)
            tcx, tcy = snap["table_center"]
            centers = {}
            for seat in TRICK_SEATS:
                x, y, w, h = snap["trick_cross"][seat]
                centers[seat] = (x + w / 2.0, y + h / 2.0)
            self.assertAlmostEqual(centers["player"][0], tcx, delta=2.0, msg=f"{ww} S x")
            self.assertAlmostEqual(centers["bot2"][0], tcx, delta=2.0, msg=f"{ww} N x")
            self.assertAlmostEqual(centers["bot1"][1], tcy, delta=2.0, msg=f"{ww} W y")
            self.assertAlmostEqual(centers["bot3"][1], tcy, delta=2.0, msg=f"{ww} E y")
            mx = sum(c[0] for c in centers.values()) / 4.0
            my = sum(c[1] for c in centers.values()) / 4.0
            self.assertAlmostEqual(mx, tcx, delta=2.0)
            self.assertAlmostEqual(my, tcy, delta=2.0)

    def test_trick_cross_clear_of_seat_widgets(self):
        """Window trick rects must not overlap seat avatar boxes (catches South overlap)."""
        from layout import (
            SEATS_LAYOUT,
            TRICK_LIVE_STYLES,
            rects_overlap,
            seat_pixel_rect,
            trick_cross_window_rects,
        )

        for ww, wh in ((1000, 700), (1600, 1200), (2566, 1914), (5120, 2880)):
            for style in (None,) + TRICK_LIVE_STYLES:
                name = style.name if style else "plus_default"
                cross = trick_cross_window_rects(ww, wh, style=style)
                for trick_seat, (tx, ty, tw, th) in cross.items():
                    for seat in SEATS_LAYOUT:
                        sx, sy, sw, sh = seat_pixel_rect(seat, ww, wh)
                        self.assertFalse(
                            rects_overlap(tx, ty, tw, th, sx, sy, sw, sh, margin=4.0),
                            msg=f"{ww}x{wh} {name}: trick {trick_seat} overlaps seat {seat}",
                        )

    def test_live_table_box_uses_compute_layout_not_widget_origin(self):
        """Trick math must ignore a stuck table_layout at (0,0) — compute_layout owns the box."""
        from layout import compute_layout, live_table_box

        class _Table:
            x = 0.0
            y = 0.0
            width = 704.0
            height = 576.0

        f = compute_layout(1600, 1200)
        tx, ty, tw, th = live_table_box(_Table(), 1600, 1200)
        self.assertAlmostEqual(tx, f.table_x, delta=1.0)
        self.assertAlmostEqual(ty, f.table_y, delta=1.0)
        self.assertAlmostEqual(tw, f.table_width, delta=1.0)
        self.assertAlmostEqual(th, f.table_height, delta=1.0)

    def test_apply_table_layout_geometry_clears_hints(self):
        """Pinning the table must clear size_hint/pos_hint so FloatLayout cannot reset to (0,0)."""
        from layout import apply_table_layout_geometry, compute_layout

        class _Table:
            def __init__(self):
                self.pos_hint = {"x": 0.28, "y": 0.30}
                self.size_hint = (0.44, 0.48)
                self.x = 0.0
                self.y = 0.0
                self.width = 1.0
                self.height = 1.0

            @property
            def pos(self):
                return (self.x, self.y)

            @pos.setter
            def pos(self, value):
                self.x, self.y = value

            @property
            def size(self):
                return (self.width, self.height)

            @size.setter
            def size(self, value):
                self.width, self.height = value

        table = _Table()
        f = compute_layout(1600, 1200)
        box = apply_table_layout_geometry(table, 1600, 1200)
        self.assertEqual(table.pos_hint, {})
        self.assertEqual(table.size_hint, (None, None))
        self.assertAlmostEqual(table.x, f.table_x, delta=1.0)
        self.assertAlmostEqual(table.y, f.table_y, delta=1.0)
        self.assertEqual(box, f.table_box)

    def test_trick_at_unpositioned_table_overlaps_south_seat(self):
        """Documents runtime bug: table_layout at (0,0) places trick on South seat."""
        from layout import compute_layout, rects_overlap, seat_pixel_rect, trick_card_positions

        ww, wh = 1600, 1200
        f = compute_layout(ww, wh)
        trick_size = (f.card_width, f.card_height)
        lx, ly = trick_card_positions(f.table_width, f.table_height, *trick_size)["player"]
        sx, sy, sw, sh = seat_pixel_rect("player", ww, wh)
        # Bug: parent table never moved from origin — local pos == window pos.
        self.assertTrue(
            rects_overlap(lx, ly, trick_size[0], trick_size[1], sx, sy, sw, sh, margin=4.0),
            "unpositioned table reproduces South overlap",
        )
        wx, wy = f.table_x + lx, f.table_y + ly
        self.assertFalse(
            rects_overlap(wx, wy, trick_size[0], trick_size[1], sx, sy, sw, sh, margin=4.0),
            "synced table origin clears South seat",
        )

    def test_layout_headless_limits(self):
        """Document what unit tests cannot catch — Kivy layout timing and widget state."""
        # Covered headlessly: card scale math, table box fractions, compass geometry,
        # trick-vs-hand size parity, seat overlap vs computed rects, resize recomputation,
        # table-at-origin vs synced-origin overlap regression.
        # Not covered without a Kivy harness: pos_hint vs explicit pos on FloatLayout,
        # animation using window coords while trick children use parent-local coords,
        # one-frame gap before reflow_table_trick_cards runs.
        from layout import layout_snapshot

        self.assertIn("trick_cross", layout_snapshot(1600, 1200))

    def test_player_hand_clears_south_seat(self):
        """South fan sits at PLAYER_HAND_Y with x right of the avatar box."""
        from layout import (
            PLAYER_HAND_Y,
            SEATS_LAYOUT,
            SEAT_WIDGET,
            hand_fan_positions,
            player_hand_bounds,
        )
        from models.card import Card

        ww, wh = 1000.0, 700.0
        cards = [Card("7", "spades"), Card("8", "hearts"), Card("9", "clubs")]
        positions = hand_fan_positions("player", cards, ww, wh, suit_gaps=True)
        hand_y = wh * PLAYER_HAND_Y
        left, _right = player_hand_bounds(ww)
        seat_right = ww * (SEATS_LAYOUT["player"].x + SEAT_WIDGET.width)
        self.assertTrue(all(abs(y - hand_y) < 0.01 for _, y in positions))
        self.assertGreaterEqual(positions[0][0], left - 0.5)
        self.assertGreater(left, seat_right)

    def test_layout_controller_window_sizes(self):
        """LayoutFrame: UI scale grows; cards cap at CARD_MAX_WIDTH (4× atlas)."""
        from layout import (
            CARD_MAX_WIDTH,
            PLAYER_HAND_Y,
            compute_layout,
            layout_scale,
            layout_snapshot,
        )

        design = layout_snapshot(1000, 700)
        hd = layout_snapshot(1600, 1200)
        retina = layout_snapshot(5120, 2880)

        self.assertAlmostEqual(layout_scale(1000, 700), 1.0)
        self.assertAlmostEqual(layout_scale(1600, 1200), 1.6)
        self.assertAlmostEqual(layout_scale(5120, 2880), 2880 / 700, places=2)

        self.assertFalse(design["letterboxed"])
        self.assertFalse(hd["letterboxed"])
        self.assertFalse(retina["letterboxed"])

        # Full window is always the playfield — no letterbox shrink on fullscreen.
        self.assertEqual(retina["playfield"], (0.0, 0.0, 5120.0, 2880.0))

        # Cards cap at atlas; chrome scale keeps growing.
        self.assertAlmostEqual(design["card_size"][0], 125.0, delta=1.0)
        self.assertAlmostEqual(hd["card_size"][0], 200.0, delta=2.0)
        self.assertAlmostEqual(retina["card_size"][0], CARD_MAX_WIDTH, delta=1.0)
        self.assertGreater(retina["status_font"], hd["status_font"])
        self.assertGreater(hd["scale"], design["scale"])

        f_hd = compute_layout(1600, 1200)
        f_rt = compute_layout(5120, 2880)
        self.assertGreater(f_rt.table_width, f_hd.table_width)
        self.assertAlmostEqual(hd["player_hand_y"], 1200 * PLAYER_HAND_Y, delta=1.0)

    def test_layout_controller_cache(self):
        """compute_layout caches per rounded window size."""
        from layout import compute_layout, invalidate_layout_cache

        invalidate_layout_cache()
        a = compute_layout(1600, 1200)
        b = compute_layout(1600, 1200)
        self.assertIs(a, b)
        invalidate_layout_cache()

    def test_hand_positions_inside_window(self):
        """Hands stay within window bounds at fullscreen."""
        from layout import hand_fan_positions
        from models.card import Card

        cards = [Card("7", "spades"), Card("8", "spades"), Card("9", "hearts")]
        ww, wh = 5120.0, 2880.0
        positions = hand_fan_positions("player", cards, ww, wh, suit_gaps=True)
        for x, y in positions:
            self.assertGreaterEqual(x, 0.0)
            self.assertLessEqual(x, ww)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(y, wh)

    def test_seat_and_table_inside_window(self):
        """Table zone and seats stay inside the window at every test size."""
        from layout import SEATS_LAYOUT, layout_snapshot, seat_pixel_pos, seat_pixel_size

        for ww, wh in ((1000, 700), (1600, 1200), (5120, 2880)):
            snap = layout_snapshot(ww, wh)
            tx, ty, tw, th = snap["table"]
            self.assertGreaterEqual(tx, 0.0)
            self.assertGreaterEqual(ty, 0.0)
            self.assertLessEqual(tx + tw, ww + 0.5)
            self.assertLessEqual(ty + th, wh + 0.5)
            sw, sh = seat_pixel_size(ww, wh)
            for seat in SEATS_LAYOUT:
                sx, sy = seat_pixel_pos(seat, ww, wh)
                self.assertGreaterEqual(sx, 0.0)
                self.assertGreaterEqual(sy, 0.0)
                self.assertLessEqual(sx + sw, ww + 0.5)
                self.assertLessEqual(sy + sh, wh + 0.5)

    def test_status_font_scales_with_window(self):
        """Status type grows with window height."""
        from layout import STATUS_FONT_SIZE, status_font_size

        self.assertAlmostEqual(status_font_size(1000, 700), STATUS_FONT_SIZE, places=4)
        self.assertGreater(status_font_size(2000, 1400), STATUS_FONT_SIZE)
        self.assertGreater(status_font_size(5120, 2880), status_font_size(1600, 1200))

    def test_seat_layout_records(self):
        """Seat layout is a typed record, not a leftover image dict."""
        from layout import TRICK_SEATS, SEATS_LAYOUT, SeatLayout

        self.assertEqual(set(SEATS_LAYOUT), {"player", "bot1", "bot2", "bot3"})
        self.assertEqual(set(TRICK_SEATS), set(SEATS_LAYOUT))
        for layout in SEATS_LAYOUT.values():
            self.assertIsInstance(layout, SeatLayout)
            self.assertIn("x", layout.pos_hint())
            self.assertTrue(layout.name)

    def test_rules_popup_predefined_text(self):
        """Rules copy lives in king_rules; RulesPopup is a thin UI shell."""
        from rules.king_rules import DESCRIPTION, ROUND_1, ROUND_2, RULES_TEXT
        from ui.rules_popup import RulesPopup

        self.assertIn("Кинг", DESCRIPTION)
        self.assertIn("Штрафной", ROUND_1)
        self.assertIn("Отыгрыш", ROUND_2)
        self.assertEqual(RULES_TEXT, f"{DESCRIPTION}\n\n{ROUND_1}\n\n{ROUND_2}")
        self.assertEqual(RulesPopup.rules_text.defaultvalue, RULES_TEXT)

    def test_player_hint_classification_modes(self):
        """Player hint modes expose best/legal/illegal cards as requested."""
        hand = [Card("7", "spades"), Card("8", "spades"), Card("A", "hearts")]

        baby = classify_player_moves(
            hand=hand,
            lead_suit="spades",
            current_contract="MINUS_TRICKS",
            hint_mode="baby",
            difficulty="advanced",
        )
        self.assertEqual(baby[Card("7", "spades")], "best")
        self.assertEqual(baby[Card("8", "spades")], "legal_other")
        self.assertEqual(baby[Card("A", "hearts")], "illegal")

        female = classify_player_moves(
            hand=hand,
            lead_suit="spades",
            current_contract="MINUS_TRICKS",
            hint_mode="female",
            difficulty="advanced",
        )
        self.assertEqual(female[Card("7", "spades")], "best")
        self.assertEqual(female[Card("8", "spades")], "none")
        self.assertEqual(female[Card("A", "hearts")], "none")

        man = classify_player_moves(
            hand=hand,
            lead_suit="spades",
            current_contract="MINUS_TRICKS",
            hint_mode="man",
            difficulty="advanced",
        )
        self.assertTrue(all(value == "none" for value in man.values()))

        # Novice AI is random; hints must stay deterministic when only the frame mode changes.
        first = classify_player_moves(
            hand=hand,
            lead_suit="spades",
            current_contract="MINUS_TRICKS",
            hint_mode="female",
            difficulty="novice",
        )
        second = classify_player_moves(
            hand=hand,
            lead_suit="spades",
            current_contract="MINUS_TRICKS",
            hint_mode="baby",
            difficulty="novice",
        )
        self.assertEqual(first[Card("7", "spades")], "best")
        self.assertEqual(second[Card("7", "spades")], "best")
        self.assertEqual(second[Card("8", "spades")], "legal_other")

    def test_shared_card_atlas_and_theme_backs(self):
        """All themes share one card atlas; backs match dark vs light felt."""
        import importlib.util
        import json
        from pathlib import Path

        from config import CARD_ATLAS_STEM, IMAGES_DIR

        theme_path = Path(__file__).resolve().parent / "ui" / "theme.py"
        spec = importlib.util.spec_from_file_location("theme_module", theme_path)
        theme = importlib.util.module_from_spec(spec)
        import sys

        sys.modules[spec.name] = theme
        spec.loader.exec_module(theme)

        self.assertEqual(CARD_ATLAS_STEM, "cards")
        self.assertEqual(
            theme.THEMES["classic"].face_uri("A", "hearts"),
            "atlas://images/cards/A_hearts",
        )
        self.assertEqual(theme.THEMES["classic"].back_uri(), "atlas://images/cards/back_dark")
        self.assertEqual(theme.THEMES["green"].back_uri(), "atlas://images/cards/back_dark")
        self.assertEqual(theme.THEMES["gold"].back_uri(), "atlas://images/cards/back_light")

        atlas = json.loads((IMAGES_DIR / "cards.atlas").read_text(encoding="utf-8"))
        regions = next(iter(atlas.values()))
        self.assertIn("back_dark", regions)
        self.assertIn("back_light", regions)

    def test_about_credentials_template(self):
        """About text covers app identity and Cursor agent contribution."""
        from rules.king_rules import about_text

        text = about_text("0.1.0", year=2026)
        self.assertIn("Кинг", text)
        self.assertIn("0.1.0", text)
        self.assertIn("Kivy", text)
        self.assertIn("Cursor", text)
        self.assertIn("агент", text.lower())
        self.assertIn("2026", text)

    def test_game_archive_pickle_roundtrip(self):
        """Finished games store date, SEATS-ordered scores, and trick history."""
        import tempfile
        from datetime import datetime
        from pathlib import Path

        from config import SEATS
        from models.game_archive import (
            append_finished_game,
            load_games,
            record_tricks_for_ui,
        )

        tricks = [{
            "leader": "Вы (Юг)",
            "winner": "Игрок 1 (Запад)",
            "cards": [Card("A", "spades"), Card("7", "spades"), Card("8", "spades"), Card("9", "spades")],
        }]
        scores = {"player": 4, "bot1": -2, "bot2": 0, "bot3": -2}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games_history.pkl"
            append_finished_game(
                scores,
                tricks,
                path=path,
                finished_at=datetime(2026, 8, 21, 11, 22),
                seat_names={seat: seat for seat in SEATS},
            )
            append_finished_game(
                {"player": 0, "bot1": 0, "bot2": 0, "bot3": 0},
                [],
                path=path,
                finished_at=datetime(2026, 8, 22, 9, 0),
            )
            append_finished_game(
                {"player": 1, "bot1": 1, "bot2": 1, "bot3": 1},
                [],
                path=path,
                finished_at=datetime(2026, 8, 23, 10, 0),
            )
            games = load_games(path)
            self.assertEqual(len(games), 3)
            self.assertEqual(
                [g["finished_at"] for g in games],
                ["2026-08-23 10:00", "2026-08-22 09:00", "2026-08-21 11:22"],
            )
            self.assertEqual(games[2]["scores"], [4, -2, 0, -2])
            restored = record_tricks_for_ui(games[2])
            self.assertEqual(restored[0]["cards"][0], Card("A", "spades"))

            from models.game_archive import total_scores_by_seat

            self.assertEqual(total_scores_by_seat(games), [5, -1, 1, -1])

    def test_game_archive_load_repairs_scrambled_file(self):
        """A pickle written by the old reverse+insert-0 bug still loads newest-first."""
        import tempfile
        from datetime import datetime
        from pathlib import Path

        from models.game_archive import load_games, make_game_record, save_games

        zero = {"player": 0, "bot1": 0, "bot2": 0, "bot3": 0}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games_history.pkl"
            # File order after the third append of the old bug: newest, oldest, middle.
            save_games(
                [
                    make_game_record(zero, [], finished_at=datetime(2026, 8, 22, 9, 0)),
                    make_game_record(zero, [], finished_at=datetime(2026, 8, 20, 9, 0)),
                    make_game_record(zero, [], finished_at=datetime(2026, 8, 21, 9, 0)),
                ],
                path,
            )
            games = load_games(path)
            self.assertEqual(
                [g["finished_at"] for g in games],
                ["2026-08-22 09:00", "2026-08-21 09:00", "2026-08-20 09:00"],
            )

    def test_trick_history_contract_headers(self):
        """Every block of eight tricks maps to the matching KingContract title."""
        from ui.trick_history import contract_title_for_trick
        from rules.king_rules import KingContract

        contracts = list(KingContract)
        self.assertEqual(
            contract_title_for_trick({}, 1),
            contracts[0].value,
        )
        self.assertEqual(
            contract_title_for_trick({}, 9),
            contracts[1].value,
        )
        self.assertEqual(
            contract_title_for_trick({"contract": "Не брать Кинга"}, 3),
            "Не брать Кинга",
        )
        self.assertEqual(
            contract_title_for_trick({"round_index": 4}, 1),
            contracts[4].value,
        )


if __name__ == "__main__":
    unittest.main()
