import unittest

from models.card import Card
from models.deck import KingDeck
from models.game_controller import GameController, Phase
from models.game_state import GameState
from rules.trick import legal_moves, evaluate_trick, calculate_scores, KingContract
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

    def test_seat_layout_records(self):
        """Seat and trick layout are typed records, not leftover image dicts."""
        from layout import SEATS_LAYOUT, TRICK_SLOTS, SeatLayout, TrickSlot

        self.assertEqual(set(SEATS_LAYOUT), {"player", "bot1", "bot2", "bot3"})
        for seat, layout in SEATS_LAYOUT.items():
            self.assertIsInstance(layout, SeatLayout)
            self.assertIn("x", layout.pos_hint())
            self.assertTrue(layout.name)
        for seat, slot in TRICK_SLOTS.items():
            self.assertIsInstance(slot, TrickSlot)
            self.assertEqual(set(slot.pos_hint()), {"x", "y"})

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
            games = load_games(path)
            self.assertEqual(len(games), 2)
            self.assertEqual(games[0]["finished_at"], "2026-08-22 09:00")
            self.assertEqual(games[1]["finished_at"], "2026-08-21 11:22")
            self.assertEqual(games[1]["scores"], [4, -2, 0, -2])
            restored = record_tricks_for_ui(games[1])
            self.assertEqual(restored[0]["cards"][0], Card("A", "spades"))

            from models.game_archive import total_scores_by_seat

            self.assertEqual(total_scores_by_seat(games), [4, -2, 0, -2])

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
