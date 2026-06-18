'''
Standalone Professional CFR Poker Bot for Submission
Consolidates:
- pkbot engine (actions, states, base, runner)
- CFR Node logic
- Enhanced Heuristic strategy
- CFR lookup strategy (external loading for 2GB models)
'''
import sys
import os
import random
import time
import pickle
import argparse
import socket
import zlib
import base64
from collections import namedtuple

try:
    import eval7
except ImportError:
    # Most poker engine environments have eval7 installed.
    pass

# ============================================================================
# PKBOT ENGINE CORE (CONSOLIDATED)
# ============================================================================
GameInfo = namedtuple('GameInfo', ['bankroll', 'time_bank', 'round_num'])
HandResult = namedtuple('HandResult', ['payoffs', 'bids', 'parent_state'])

NUM_ROUNDS = 1000
STARTING_STACK = 5000
BIG_BLIND = 20
SMALL_BLIND = 10

ActionFold = namedtuple('ActionFold', [])
ActionCall = namedtuple('ActionCall', [])
ActionCheck = namedtuple('ActionCheck', [])
ActionRaise = namedtuple('ActionRaise', ['amount'])
ActionBid = namedtuple('ActionBid', ['amount'])

class GameState(namedtuple('_GameState', ['dealer', 'street', 'auction', 'bids', 'wagers', 'chips', 'hands', 'opp_hands', 'community_cards', 'parent_state'])):
    def get_street_name(self):
        if self.auction: return 'auction'
        return {0: 'pre-flop', 3: 'flop', 4: 'turn', 5: 'river'}[self.street]

    def calculate_result(self):
        score0 = eval7.evaluate(self.community_cards + self.hands[0])
        score1 = eval7.evaluate(self.community_cards + self.hands[1])
        if score0 > score1: delta = STARTING_STACK - self.chips[1]
        elif score0 < score1: delta = self.chips[0] - STARTING_STACK
        else: delta = (self.chips[0] - self.chips[1]) // 2
        return HandResult([delta, -delta], self.bids, self)

    def get_valid_actions(self):
        if self.auction: return {ActionBid}
        active_idx = self.dealer % 2
        cost = self.wagers[1-active_idx] - self.wagers[active_idx]
        if cost == 0:
            cannot_bet = (self.chips[0] == 0 or self.chips[1] == 0)
            return {ActionCheck} if cannot_bet else {ActionCheck, ActionRaise}
        cannot_raise = (cost == self.chips[active_idx] or self.chips[1-active_idx] == 0)
        return {ActionFold, ActionCall} if cannot_raise else {ActionFold, ActionCall, ActionRaise}

    def get_raise_limits(self):
        active_idx = self.dealer % 2
        cost = self.wagers[1-active_idx] - self.wagers[active_idx]
        max_bet = min(self.chips[active_idx], self.chips[1-active_idx] + cost)
        min_bet = min(max_bet, cost + max(cost, BIG_BLIND))
        return (self.wagers[active_idx] + min_bet, self.wagers[active_idx] + max_bet)

    def next_street(self):
        if self.street == 5: return self.calculate_result()
        if self.street == 0: return GameState(1, 3, True, self.bids, [0, 0], self.chips, self.hands, self.opp_hands, self.community_cards, self)    
        return GameState(1, self.street+1, False, self.bids, [0, 0], self.chips, self.hands, self.opp_hands, self.community_cards, self)

    def apply_action(self, action):
        active = self.dealer % 2
        if isinstance(action, ActionFold):
            delta = self.chips[0] - STARTING_STACK if active == 0 else STARTING_STACK - self.chips[1]
            return HandResult([delta, -delta], self.bids, self)
        if isinstance(action, ActionCall):
            if self.dealer == 0:
                return GameState(1, 0, self.auction, self.bids, [BIG_BLIND] * 2, [STARTING_STACK - BIG_BLIND] * 2, self.hands, self.opp_hands, self.community_cards, self)
            next_wagers = list(self.wagers)
            next_chips = list(self.chips)
            amt = next_wagers[1-active] - next_wagers[active]
            next_chips[active] -= amt
            next_wagers[active] += amt
            state = GameState(self.dealer + 1, self.street, self.auction, self.bids, next_wagers, next_chips, self.hands, self.opp_hands, self.community_cards, self)
            return state.next_street()
        if isinstance(action, ActionCheck):
            if (self.street == 0 and self.dealer > 0) or self.dealer > 1: return self.next_street()
            return GameState(self.dealer + 1, self.street, self.auction, self.bids, self.wagers, self.chips, self.hands, self.opp_hands, self.community_cards, self)
        if isinstance(action, ActionBid):
            next_bids = list(self.bids)
            next_bids[active] = action.amount
            if None not in next_bids: 
                new_chips = list(self.chips)
                new_opp_hands = [list(h) for h in self.opp_hands]
                if next_bids[0] == next_bids[1]:
                    new_opp_hands[0].append(self.hands[1][0])
                    new_opp_hands[1].append(self.hands[0][0])
                    new_chips[0] -= next_bids[0]
                    new_chips[1] -= next_bids[1]
                else:
                    winner = 0 if next_bids[0] > next_bids[1] else 1
                    loser = 1 - winner
                    new_opp_hands[winner].append(self.hands[loser][0])
                    new_chips[winner] -= next_bids[loser]
                return GameState(1, self.street, False, next_bids, self.wagers, new_chips, self.hands, new_opp_hands, self.community_cards, self)
            return GameState(self.dealer + 1, self.street, self.auction, next_bids, self.wagers, self.chips, self.hands, self.opp_hands, self.community_cards, self)
        next_wagers = list(self.wagers); next_chips = list(self.chips)
        added = action.amount - next_wagers[active]
        next_chips[active] -= added; next_wagers[active] += added
        return GameState(self.dealer + 1, self.street, self.auction, self.bids, next_wagers, next_chips, self.hands, self.opp_hands, self.community_cards, self)

class PokerState:
    def __init__(self, state, active):
        self.is_terminal = isinstance(state, HandResult)
        current_state = state.parent_state if self.is_terminal else state
        self.street = current_state.get_street_name()
        self.my_hand = current_state.hands[active]
        self.board = current_state.community_cards
        self.opp_revealed_cards = current_state.opp_hands[active]
        self.my_chips = current_state.chips[active]
        self.opp_chips = current_state.chips[1-active]
        self.my_wager = current_state.wagers[active]
        self.opp_wager = current_state.wagers[1-active]
        self.pot = (STARTING_STACK - self.my_chips) + (STARTING_STACK - self.opp_chips)
        self.cost_to_call = self.opp_wager - self.my_wager
        self.is_bb = active == 1
        self.bids = list(current_state.bids)
        if self.is_terminal:
            self.legal_actions = set(); self.payoff = state.payoffs[active]; self.raise_bounds = (0, 0)
        else:
            self.legal_actions = current_state.get_valid_actions(); self.payoff = 0; self.raise_bounds = current_state.get_raise_limits()
    def can_act(self, action_cls): return action_cls in self.legal_actions

class BaseBot():
    def on_hand_start(self, game_info: GameInfo, current_state: PokerState) -> None: pass
    def on_hand_end(self, game_info: GameInfo, current_state: PokerState) -> None: pass
    def get_move(self, game_info: GameInfo, current_state: PokerState) -> ActionFold | ActionCall | ActionCheck | ActionRaise | ActionBid: pass

class Runner():
    def __init__(self, pokerbot, socketfile): self.pokerbot = pokerbot; self.socketfile = socketfile
    def receive(self):
        while True:
            packet = self.socketfile.readline().strip().split(' ')
            if not packet: break
            yield packet
    def send(self, action):
        if isinstance(action, ActionFold): code = 'F'
        elif isinstance(action, ActionCall): code = 'C'
        elif isinstance(action, ActionCheck): code = 'K'
        elif isinstance(action, ActionBid): code = 'A' + str(action.amount)
        else: code = 'R' + str(action.amount)
        self.socketfile.write(code + '\n'); self.socketfile.flush()
    def run(self):
        game_info = GameInfo(0, 0., 1); state = None; active = 0; round_flag = True
        for packet in self.receive():
            for clause in packet:
                if clause[0] == 'T': game_info = GameInfo(game_info.bankroll, float(clause[1:]), game_info.round_num)
                elif clause[0] == 'P': active = int(clause[1:])
                elif clause[0] == 'H':
                    hands = [[], []]; hands[active] = clause[1:].split(','); wagers = [SMALL_BLIND, BIG_BLIND]
                    chips = [STARTING_STACK - SMALL_BLIND, STARTING_STACK - BIG_BLIND]
                    state = GameState(0, 0, False, [None, None], wagers, chips, hands, [[], []], [], None)
                    if round_flag: self.pokerbot.on_hand_start(game_info, PokerState(state, active)); round_flag = False
                elif clause[0] == 'F': state = state.apply_action(ActionFold())
                elif clause[0] == 'C': state = state.apply_action(ActionCall())
                elif clause[0] == 'K': state = state.apply_action(ActionCheck())
                elif clause[0] == 'R': state = state.apply_action(ActionRaise(int(clause[1:])))
                elif clause[0] == 'A': state = state.apply_action(ActionBid(int(clause[1:])))
                elif clause[0] == 'N':
                    chips, bids, opp_hands = clause[1:].split('_'); bids = [int(x) for x in bids.split(',')]
                    chips = [int(x) for x in chips.split(',')]; hands_active = [card for card in opp_hands.split(',') if card != '']
                    revised_hands = list(state.hands); revised_hands[active] = hands_active
                    state = GameState(state.dealer, state.street, state.auction, bids, state.wagers, chips, revised_hands, [[],[]], state.community_cards, state)
                elif clause[0] == 'B': state = GameState(state.dealer, state.street, state.auction, state.bids, state.wagers, state.chips, state.hands, state.opp_hands, clause[1:].split(','), state.parent_state)
                elif clause[0] == 'O':
                    state = state.parent_state; revised_hands = list(state.hands); revised_hands[1-active] = clause[1:].split(',')
                    revised_opp_hands = list(state.opp_hands); revised_opp_hands[active] = clause[1:].split(',')
                    state = GameState(state.dealer, state.street, state.auction, state.bids, state.wagers, state.chips, revised_hands, revised_opp_hands, state.community_cards, state.parent_state)
                    state = HandResult([0, 0], state.bids, state)
                elif clause[0] == 'D':
                    assert isinstance(state, HandResult); delta = int(clause[1:]); payoffs = [-delta, -delta]; payoffs[active] = delta
                    state = HandResult(payoffs, state.bids, state.parent_state); game_info = GameInfo(game_info.bankroll + delta, game_info.time_bank, game_info.round_num)
                    self.pokerbot.on_hand_end(game_info, PokerState(state, active)); game_info = GameInfo(game_info.bankroll, game_info.time_bank, game_info.round_num + 1); round_flag = True
                elif clause[0] == 'Q': return
            if round_flag: self.send(ActionCheck())
            else:
                action = self.pokerbot.get_move(game_info, PokerState(state, active))
                self.send(action)

# ============================================================================
# CFR DEFINITIONS & UTILS
# ============================================================================
class CFRNodeSimplified:
    def __init__(self, avg_strategy):
        self.avg_strategy = avg_strategy
    def get_average_strategy(self):
        return self.avg_strategy

PREFLOP_EQUITY = {
    'AA': 0.852, 'KK': 0.824, 'QQ': 0.799, 'JJ': 0.774, 'TT': 0.750, '99': 0.720, '88': 0.691, '77': 0.662, '66': 0.633, '55': 0.605,
    '44': 0.577, '33': 0.550, '22': 0.524, 'AKs': 0.670, 'AQs': 0.660, 'AJs': 0.650, 'ATs': 0.640, 'KQs': 0.634, 'KJs': 0.624, 'KTs': 0.615,
}

def canonicalize_hand_simple(card1_str, card2_str):
    ranks = '23456789TJQKA'; r_val = {r: i for i, r in enumerate(ranks)}
    r1, s1, r2, s2 = card1_str[0], card1_str[1], card2_str[0], card2_str[1]
    if r_val[r1] < r_val[r2]: r1, r2 = r2, r1
    if r1 == r2: return r1 + r2
    return r1 + r2 + ('s' if s1 == s2 else 'o')

def get_preflop_equity_simple(c1, c2):
    return PREFLOP_EQUITY.get(canonicalize_hand_simple(c1, c2), 0.45)

def board_wetness(board):
    if not board or len(board) < 3: return 0.0
    ranks = sorted(['23456789TJQKA'.index(c[0]) for c in board])
    suits = [c[1] for c in board]
    score = 0.0
    if len(set(suits)) == 1: score += 2.0
    if max(ranks) - min(ranks) <= 4: score += 2.0
    return score

def monte_carlo_equity(my_hand, board_cards, opp_known_cards=None, iterations=100, time_limit=None):
    my_cards = [eval7.Card(c) for c in my_hand]; board = [eval7.Card(c) for c in board_cards] if board_cards else []
    opp_known = [eval7.Card(c) for c in opp_known_cards] if opp_known_cards else []
    used = set(my_cards + board + opp_known); all_cards = [c for c in eval7.Deck().cards if c not in used]
    wins = 0; total = 0; deadline = time.perf_counter() + time_limit if time_limit else 999
    while total < iterations and time.perf_counter() < deadline:
        sample = random.sample(all_cards, (5 - len(board)) + (2 - len(opp_known)))
        opp_hand = opp_known + sample[:(2 - len(opp_known))]; sim_board = board + sample[(2 - len(opp_known)):]
        my_s = eval7.evaluate(my_cards + sim_board); opp_s = eval7.evaluate(opp_hand + sim_board)
        if my_s > opp_s: wins += 1
        elif my_s == opp_s: wins += 0.5
        total += 1
    return wins / total if total > 0 else 0.5

# ============================================================================
# BOT PLAYER
# ============================================================================
class Player(BaseBot):
    def __init__(self):
        self.round_equity = 0.5
        self.node_map = {}
        self.cfr_enabled = False
        self.ehs_lookup = {}
        self.num_buckets = 50
        self.auction_options = [0, 25, 100, 300, 600]
        self.bet_fractions = [0.33, 0.66, 1.0, 1.5]
        
        # In this standalone script, we look for data files, but ideally, 
        # a 2MB compressed blob would be embedded here as base64.
        self._load_data()

    def _load_data(self):
        # Look for the best model available
        for model in ["poker_cfr_model_final.pkl", "poker_model_compressed.bin"]:
            if os.path.exists(model):
                try:
                    with open(model, 'rb') as f:
                        raw = f.read()
                        if model.endswith('.bin'):
                            data = pickle.loads(zlib.decompress(raw))
                        else:
                            data = pickle.load(f)
                            if isinstance(data, dict): data = data.get('node_map', data)
                        
                        # Pack into Simplified Nodes if raw data is strategy list
                        for k, v in data.items():
                            if isinstance(v, list): self.node_map[k] = CFRNodeSimplified(v)
                            else: self.node_map[k] = v
                    self.cfr_enabled = True
                    break
                except: pass
        
        if os.path.exists("cfr/ehs_lookup.pkl"):
            try:
                with open("cfr/ehs_lookup.pkl", 'rb') as f:
                    self.ehs_lookup = pickle.load(f).get('preflop', {})
            except: pass

    def get_ehs(self, hand, board):
        if not board:
            key = canonicalize_hand_simple(hand[0], hand[1])
            if key in self.ehs_lookup: return self.ehs_lookup[key]
        return monte_carlo_equity(hand, board, iterations=40, time_limit=0.1)

    def get_info_set(self, state: PokerState):
        ehs = self.get_ehs(state.my_hand, state.board)
        hand_bucket = min(self.num_buckets - 1, int(ehs * self.num_buckets))
        known_opp = tuple(sorted([str(c) for c in state.opp_revealed_cards]))
        active_idx = 1 if state.is_bb else 0
        info = (state.street.lower(), hand_bucket, tuple(state.board), known_opp, 
                (state.my_wager, state.opp_wager), (state.my_chips, state.opp_chips), 
                (state.bids[active_idx], state.bids[1-active_idx]))
        return str(info)

    def get_move(self, game_info, state):
        if state.board: self.round_equity = self.get_ehs(state.my_hand, state.board)
        
        if self.cfr_enabled:
            info_set = self.get_info_set(state)
            if info_set in self.node_map:
                strat = self.node_map[info_set].get_average_strategy()
                actions = self._get_discretized_actions(state)
                if actions and len(actions) == len(strat):
                    return random.choices(actions, weights=strat)[0]

        # Heuristic Fallback
        if state.street == 'auction':
            bid = int(state.pot * 0.2 * (1.0 - abs(self.round_equity - 0.5)*2))
            return ActionBid(max(0, min(bid, state.my_chips // 20)))
        
        if self.round_equity > 0.75 and state.can_act(ActionRaise):
            return ActionRaise(min(state.raise_bounds[1], state.my_wager + int(state.pot * 0.75)))
        if self.round_equity > 0.5 and state.can_act(ActionCall): return ActionCall()
        if state.can_act(ActionCheck): return ActionCheck()
        return ActionFold() if state.can_act(ActionFold) else ActionCall()

    def _get_discretized_actions(self, state):
        actions = []
        if state.street == 'auction':
            for b in self.auction_options:
                if b <= state.my_chips: actions.append(ActionBid(b))
            return actions
        if state.can_act(ActionFold): actions.append(ActionFold())
        if state.can_act(ActionCheck): actions.append(ActionCheck())
        if state.can_act(ActionCall): actions.append(ActionCall())
        if state.can_act(ActionRaise):
            mn, mx = state.raise_bounds; pot = state.pot
            for f in self.bet_fractions:
                amt = int(state.my_wager + pot * f)
                if mn <= amt <= mx: actions.append(ActionRaise(amt))
            actions.append(ActionRaise(mn)); actions.append(ActionRaise(mx))
        unique = []; seen = set()
        for a in actions:
            if str(a) not in seen: unique.append(a); seen.add(str(a))
        return unique

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', type=str, default='localhost')
    parser.add_argument('port', type=int)
    args = parser.parse_args()
    bot = Player()
    run_bot(bot, args)
