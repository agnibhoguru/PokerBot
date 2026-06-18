'''
Competitive Auction Hold'em Poker Bot v2
Upgraded with log-analysis insights:
- Disciplined auction (cheap bids, save chips)
- Tighter river calling (opponents mostly value-bet river)
- More value betting (opponents pay off)
- Reduced bluffing (opponents call with pot-odds)
- Better c-bet discipline (only with real equity)
- Counter-exploit: detect cheap auction bidders, read opponent bet sizing
'''
from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import eval7
import random
import time
import pickle
import os

# ============================================================================
# CONSTANTS
# ============================================================================
STARTING_STACK = 5000
BIG_BLIND = 20
SMALL_BLIND = 10
NUM_ROUNDS = 1000

# ============================================================================
# PREFLOP EQUITY TABLE
# ============================================================================
PREFLOP_EQUITY = {
    'AA': 0.852, 'KK': 0.824, 'QQ': 0.799, 'JJ': 0.774, 'TT': 0.750,
    '99': 0.720, '88': 0.691, '77': 0.662, '66': 0.633, '55': 0.605,
    '44': 0.577, '33': 0.550, '22': 0.524,
    'AKs': 0.670, 'AQs': 0.660, 'AJs': 0.650, 'ATs': 0.640, 'A9s': 0.610,
    'A8s': 0.600, 'A7s': 0.590, 'A6s': 0.580, 'A5s': 0.590, 'A4s': 0.580,
    'A3s': 0.570, 'A2s': 0.560,
    'KQs': 0.634, 'KJs': 0.624, 'KTs': 0.615, 'K9s': 0.585, 'K8s': 0.565,
    'K7s': 0.555, 'K6s': 0.545, 'K5s': 0.535, 'K4s': 0.525, 'K3s': 0.515,
    'K2s': 0.505,
    'QJs': 0.608, 'QTs': 0.598, 'Q9s': 0.572, 'Q8s': 0.550, 'Q7s': 0.530,
    'Q6s': 0.525, 'Q5s': 0.515, 'Q4s': 0.505, 'Q3s': 0.495, 'Q2s': 0.485,
    'JTs': 0.590, 'J9s': 0.565, 'J8s': 0.542, 'J7s': 0.520, 'J6s': 0.505,
    'J5s': 0.495, 'J4s': 0.485, 'J3s': 0.475, 'J2s': 0.465,
    'T9s': 0.564, 'T8s': 0.540, 'T7s': 0.518, 'T6s': 0.498, 'T5s': 0.480,
    'T4s': 0.470, 'T3s': 0.460, 'T2s': 0.450,
    '98s': 0.536, '97s': 0.514, '96s': 0.494, '95s': 0.474, '94s': 0.455,
    '93s': 0.445, '92s': 0.435,
    '87s': 0.514, '86s': 0.492, '85s': 0.472, '84s': 0.452, '83s': 0.432,
    '82s': 0.425,
    '76s': 0.492, '75s': 0.472, '74s': 0.452, '73s': 0.432, '72s': 0.415,
    '65s': 0.472, '64s': 0.454, '63s': 0.434, '62s': 0.418,
    '54s': 0.456, '53s': 0.436, '52s': 0.420,
    '43s': 0.418, '42s': 0.402,
    '32s': 0.400,
    'AKo': 0.653, 'AQo': 0.641, 'AJo': 0.631, 'ATo': 0.619, 'A9o': 0.586,
    'A8o': 0.574, 'A7o': 0.562, 'A6o': 0.550, 'A5o': 0.558, 'A4o': 0.547,
    'A3o': 0.536, 'A2o': 0.525,
    'KQo': 0.613, 'KJo': 0.602, 'KTo': 0.591, 'K9o': 0.558, 'K8o': 0.536,
    'K7o': 0.524, 'K6o': 0.514, 'K5o': 0.503, 'K4o': 0.493, 'K3o': 0.483,
    'K2o': 0.473,
    'QJo': 0.586, 'QTo': 0.575, 'Q9o': 0.546, 'Q8o': 0.521, 'Q7o': 0.500,
    'Q6o': 0.493, 'Q5o': 0.482, 'Q4o': 0.471, 'Q3o': 0.461, 'Q2o': 0.450,
    'JTo': 0.568, 'J9o': 0.540, 'J8o': 0.514, 'J7o': 0.490, 'J6o': 0.474,
    'J5o': 0.463, 'J4o': 0.452, 'J3o': 0.441, 'J2o': 0.430,
    'T9o': 0.539, 'T8o': 0.513, 'T7o': 0.488, 'T6o': 0.466, 'T5o': 0.447,
    'T4o': 0.436, 'T3o': 0.425, 'T2o': 0.415,
    '98o': 0.510, '97o': 0.485, '96o': 0.463, '95o': 0.441, '94o': 0.420,
    '93o': 0.409, '92o': 0.399,
    '87o': 0.487, '86o': 0.463, '85o': 0.441, '84o': 0.418, '83o': 0.397,
    '82o': 0.388,
    '76o': 0.464, '75o': 0.442, '74o': 0.418, '73o': 0.397, '72o': 0.378,
    '65o': 0.443, '64o': 0.422, '63o': 0.400, '62o': 0.381,
    '54o': 0.425, '53o': 0.404, '52o': 0.385,
    '43o': 0.384, '42o': 0.365,
    '32o': 0.363,
}

RANK_ORDER = '23456789TJQKA'
RANK_VALUE = {r: i for i, r in enumerate(RANK_ORDER)}
TOP_35_PERCENT = {k for k, v in PREFLOP_EQUITY.items() if v >= 0.50}


def canonicalize_hand(card1_str, card2_str):
    r1, s1 = card1_str[0], card1_str[1]
    r2, s2 = card2_str[0], card2_str[1]
    suited = 's' if s1 == s2 else 'o'
    if RANK_VALUE[r1] < RANK_VALUE[r2]:
        r1, r2 = r2, r1
    if r1 == r2:
        return r1 + r2
    return r1 + r2 + suited


def get_preflop_equity(card1_str, card2_str):
    key = canonicalize_hand(card1_str, card2_str)
    return PREFLOP_EQUITY.get(key, 0.45)


def is_top_range_hand(card1, card2):
    key = canonicalize_hand(str(card1), str(card2))
    return key in TOP_35_PERCENT


# ============================================================================
# CFR DEFINITIONS
# ============================================================================

class CFRNode:
    def __init__(self, num_actions):
        self.num_actions = num_actions
        self.regret_sum = [0.0] * num_actions
        self.strategy_sum = [0.0] * num_actions
        self.strategy = [0.0] * num_actions

    def get_average_strategy(self):
        avg_strategy = [0.0] * self.num_actions
        normalizing_sum = sum(self.strategy_sum)
        for a in range(self.num_actions):
            if normalizing_sum > 0:
                avg_strategy[a] = self.strategy_sum[a] / normalizing_sum
            else:
                avg_strategy[a] = 1.0 / self.num_actions
        return avg_strategy


# ============================================================================
# BOARD TEXTURE ANALYSIS
# ============================================================================

def board_wetness(board):
    if not board or len(board) < 3:
        return 0.0
    suits = [c[1] for c in board]
    ranks = sorted([RANK_VALUE[c[0]] for c in board])
    score = 0.0
    suit_counts = {}
    for s in suits:
        suit_counts[s] = suit_counts.get(s, 0) + 1
    max_suit = max(suit_counts.values())
    if max_suit >= 3:
        score += 2.0
    elif max_suit >= 2:
        score += 1.0
    unique_ranks = sorted(set(ranks))
    if len(unique_ranks) >= 3:
        if max(ranks) - min(ranks) <= 4:
            score += 2.0
        else:
            gaps = [unique_ranks[i+1] - unique_ranks[i] for i in range(len(unique_ranks)-1)]
            if min(gaps) <= 2:
                score += 1.0
    high_cards = sum(1 for r in ranks if r >= 9)
    score += high_cards * 0.3
    return score


def has_draw(hole_cards, board):
    if not board or len(board) < 3:
        return False
    all_cards = list(hole_cards) + list(board)
    suits = [c[1] for c in all_cards]
    suit_counts = {}
    for s in suits:
        suit_counts[s] = suit_counts.get(s, 0) + 1
    if any(v >= 4 for v in suit_counts.values()):
        return True
    ranks = sorted(set(RANK_VALUE[c[0]] for c in all_cards))
    for i in range(len(ranks) - 3):
        if ranks[i+3] - ranks[i] <= 4:
            return True
    return False


# ============================================================================
# MONTE CARLO EQUITY ENGINE (range-weighted)
# ============================================================================

def monte_carlo_equity(my_hand, board_cards, opp_known_cards=None, iterations=200,
                       time_limit=None, opp_raised=False):
    my_cards = [eval7.Card(c) for c in my_hand]
    board = [eval7.Card(c) for c in board_cards] if board_cards else []
    opp_known = []
    if opp_known_cards:
        opp_known = [eval7.Card(c) for c in opp_known_cards]
    used = set(my_cards + board + opp_known)
    all_cards = [c for c in eval7.Deck().cards if c not in used]
    wins = 0
    ties = 0
    total = 0
    cards_to_deal_board = 5 - len(board)
    opp_cards_to_deal = 2 - len(opp_known)

    if time_limit is not None:
        deadline = time.perf_counter() + time_limit
        while time.perf_counter() < deadline and total < iterations:
            sample = random.sample(all_cards, cards_to_deal_board + opp_cards_to_deal)
            opp_hand = opp_known + sample[:opp_cards_to_deal]
            if opp_raised and opp_cards_to_deal == 2:
                if not is_top_range_hand(opp_hand[0], opp_hand[1]):
                    continue
            sim_board = board + sample[opp_cards_to_deal:]
            my_score = eval7.evaluate(my_cards + sim_board)
            opp_score = eval7.evaluate(opp_hand + sim_board)
            if my_score > opp_score:
                wins += 1
            elif my_score == opp_score:
                ties += 1
            total += 1
    else:
        for _ in range(iterations):
            sample = random.sample(all_cards, cards_to_deal_board + opp_cards_to_deal)
            opp_hand = opp_known + sample[:opp_cards_to_deal]
            if opp_raised and opp_cards_to_deal == 2:
                if not is_top_range_hand(opp_hand[0], opp_hand[1]):
                    continue
            sim_board = board + sample[opp_cards_to_deal:]
            my_score = eval7.evaluate(my_cards + sim_board)
            opp_score = eval7.evaluate(opp_hand + sim_board)
            if my_score > opp_score:
                wins += 1
            elif my_score == opp_score:
                ties += 1
            total += 1
    if total == 0:
        return 0.5
    return (wins + 0.5 * ties) / total


# ============================================================================
# OPPONENT MODEL
# ============================================================================

class OpponentModel:
    def __init__(self):
        self.hands_played = 0
        self.folds = 0
        self.calls = 0
        self.raises = 0
        self.checks = 0
        self.total_actions = 0
        self.fold_to_raise = 0
        self.raise_faced = 0
        self.bids = []
        self.showdown_hands = []
        self.recent_payoffs = []

    @property
    def fold_rate(self):
        if self.total_actions < 10:
            return 0.3
        return self.folds / self.total_actions

    @property
    def aggression_factor(self):
        passive = self.calls + self.checks
        if passive == 0:
            return 2.0
        return self.raises / passive

    @property
    def fold_to_raise_rate(self):
        if self.raise_faced < 5:
            return 0.35
        return self.fold_to_raise / self.raise_faced

    @property
    def avg_bid(self):
        if not self.bids:
            return 50
        return sum(self.bids) / len(self.bids)

    def has_enough_data(self):
        return self.hands_played >= 30

    def record_hand_end(self, payoff):
        self.hands_played += 1
        self.recent_payoffs.append(payoff)
        if len(self.recent_payoffs) > 100:
            self.recent_payoffs.pop(0)

    def record_opp_action(self, action_str, we_raised_before=False):
        self.total_actions += 1
        if action_str == 'fold':
            self.folds += 1
            if we_raised_before:
                self.fold_to_raise += 1
        elif action_str == 'call':
            self.calls += 1
        elif action_str == 'raise':
            self.raises += 1
        elif action_str == 'check':
            self.checks += 1
        if we_raised_before:
            self.raise_faced += 1

    def record_bid(self, bid_amount):
        self.bids.append(bid_amount)

    @property
    def recent_trend(self):
        if len(self.recent_payoffs) < 20:
            return 0
        return sum(self.recent_payoffs[-50:]) / len(self.recent_payoffs[-50:])


# ============================================================================
# THE BOT
# ============================================================================

class Player(BaseBot):
    """
    v2 Competitive poker bot — disciplined, value-heavy, low-bluff strategy.
    
    Key principles:
    - Win the poker, not the auction (cheap bids)
    - Value bet relentlessly (opponents pay off)
    - Rarely bluff (opponents use pot-odds)
    - Tight river calls (big river bets = usually value)
    - Position-aware preflop ranges
    - C-bet only with equity backing
    """

    def __init__(self):
        self.opponent = OpponentModel()
        self.round_equity = 0.5
        self.hand_start_time = 0
        self.we_raised_this_street = False
        self.we_raised_preflop = False
        self.opp_raised_preflop = False
        self.opp_checked_flop_as_aggressor = False  # META-EXPLOIT 3: probe bet detection
        self.pre_auction_my_chips = None
        self.pre_auction_opp_chips = None
        self.our_bid_this_hand = None
        self.auction_resolved = False

        # CFR Model Initialization
        self.node_map = {}
        self.cfr_enabled = False
        self.num_buckets = 50
        self.auction_options = [0, 25, 100, 300, 600]
        self.bet_fractions = [0.33, 0.66, 1.0, 1.5]
        
        # Performance Turbo
        self.ehs_cache = {}
        self.preflop_lookup = {}
        
        # Look for lookups
        for lookup in ["cfr/ehs_lookup.pkl", "ehs_lookup.pkl"]:
            if os.path.exists(lookup):
                try:
                    with open(lookup, 'rb') as f:
                        data = pickle.load(f)
                        self.preflop_lookup = data.get('preflop', {})
                    break
                except: pass

        # Look for the best model available
        for model in ["poker_cfr_model_final.pkl", "poker_cfr_model.pkl"]:
            if os.path.exists(model):
                try:
                    with open(model, 'rb') as f:
                        data = pickle.load(f)
                        if isinstance(data, dict) and 'node_map' in data:
                            self.node_map = data['node_map']
                        else:
                            self.node_map = data
                    self.cfr_enabled = True
                    print(f"DEBUG: CFR enabled using {model}")
                    break
                except Exception as e:
                    print(f"DEBUG: Failed to load {model}: {e}")

    def canonicalize_hand_eval7(self, hand_strs):
        ranks = '23456789TJQKA'
        hand = [eval7.Card(c) for c in hand_strs]
        r1, r2 = hand[0].rank, hand[1].rank
        s1, s2 = hand[0].suit, hand[1].suit
        if r1 < r2: r1, r2 = r2, r1
        r1_s, r2_s = ranks[r1], ranks[r2]
        if r1 == r2: return r1_s + r2_s
        suited = 's' if s1 == s2 else 'o'
        return r1_s + r2_s + suited

    def get_ehs(self, hand_strs, board_strs, iterations=40):
        # 1. Pre-flop Lookup
        if not board_strs:
            key = self.canonicalize_hand_eval7(hand_strs)
            if key in self.preflop_lookup:
                return self.preflop_lookup[key]

        # 2. Post-flop Cache
        board_key = tuple(sorted(board_strs))
        hand_key = tuple(sorted(hand_strs))
        cache_key = (hand_key, board_key)
        if cache_key in self.ehs_cache:
            return self.ehs_cache[cache_key]

        # 3. MC Fallback
        hand = [eval7.Card(c) for c in hand_strs]
        board = [eval7.Card(c) for c in board_strs]
        deck = eval7.Deck()
        for card in hand + board:
            deck.cards.remove(card)
        
        wins = 0
        mc_iters = iterations if len(board) < 5 else iterations // 2
        for _ in range(mc_iters):
            deck.shuffle()
            opp_hand = [deck.cards[0], deck.cards[1]]
            rem_board = []
            if len(board) < 5:
                rem_board = [deck.cards[i] for i in range(2, 2 + (5 - len(board)))]
            
            full_board = board + rem_board
            my_score = eval7.evaluate(hand + full_board)
            opp_score = eval7.evaluate(opp_hand + full_board)
            
            if my_score > opp_score:
                wins += 1
            elif my_score == opp_score:
                wins += 0.5
        
        ehs = wins / mc_iters if mc_iters > 0 else 0.5
        self.ehs_cache[cache_key] = ehs
        return ehs

    def get_hand_bucket(self, hand, board):
        ehs = self.get_ehs(hand, board)
        return min(self.num_buckets - 1, int(ehs * self.num_buckets))

    def get_info_set(self, state: PokerState):
        hand_bucket = self.get_hand_bucket(state.my_hand, state.board)
        known_opp = tuple(sorted([str(c) for c in state.opp_revealed_cards]))
        
        street_label = {
            'pre-flop': 'pre-flop',
            'preflop': 'pre-flop',
            'flop': 'flop',
            'auction': 'auction',
            'turn': 'turn',
            'river': 'river'
        }.get(state.street.lower(), state.street)
        
        # Perspective-based wagers, chips, and bids
        my_wager = state.my_wager
        opp_wager = state.opp_wager
        my_chips = state.my_chips
        opp_chips = state.opp_chips
        
        # Handle bid indexing correctly
        active_idx = 1 if state.is_bb else 0
        my_bid = state.bids[active_idx]
        opp_bid = state.bids[1 - active_idx]
        
        # Format must match PokerTrainer.get_info_set exactly
        info = (street_label, hand_bucket, tuple(state.board), known_opp, 
                (my_wager, opp_wager), (my_chips, opp_chips), (my_bid, opp_bid))
        return str(info)

    def get_cfr_move(self, state: PokerState):
        info_set = self.get_info_set(state)
        if info_set not in self.node_map:
            return None
        
        node = self.node_map[info_set]
        avg_strat = node.get_average_strategy()
        actions = self._get_discretized_actions(state)
        
        if not actions or len(actions) != len(avg_strat):
            return None
            
        action = random.choices(actions, weights=avg_strat)[0]
        return action

    def _get_discretized_actions(self, state: PokerState):
        actions = []
        if state.street == 'auction':
            for b in self.auction_options:
                if b <= state.my_chips:
                    actions.append(ActionBid(b))
            return actions

        if state.can_act(ActionFold): actions.append(ActionFold())
        if state.can_act(ActionCheck): actions.append(ActionCheck())
        if state.can_act(ActionCall): actions.append(ActionCall())
        
        if state.can_act(ActionRaise):
            mn, mx = state.raise_bounds
            pot = state.pot
            for f in self.bet_fractions:
                amount = int(state.my_wager + pot * f)
                if mn <= amount <= mx:
                    actions.append(ActionRaise(amount))
            actions.append(ActionRaise(mn))
            actions.append(ActionRaise(mx))
                
        unique_actions = []
        seen = set()
        for a in actions:
            s = str(a)
            if s not in seen:
                unique_actions.append(a)
                seen.add(s)
        return unique_actions

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState):
        self.hand_start_time = time.perf_counter()
        self.we_raised_this_street = False
        self.we_raised_preflop = False
        self.opp_raised_preflop = False
        self.opp_checked_flop_as_aggressor = False
        self.pre_auction_my_chips = None
        self.pre_auction_opp_chips = None
        self.our_bid_this_hand = None
        self.auction_resolved = False

        if len(current_state.my_hand) >= 2:
            self.round_equity = get_preflop_equity(
                current_state.my_hand[0], current_state.my_hand[1]
            )

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState):
        self.opponent.record_hand_end(current_state.payoff)
        if current_state.opp_revealed_cards:
            self.opponent.showdown_hands.append(list(current_state.opp_revealed_cards))

    def _get_mc_equity(self, current_state: PokerState, game_info: GameInfo):
        time_remaining = game_info.time_bank
        street = current_state.street
        if time_remaining < 0.2:
            return self.round_equity

        round_multiplier = 0.5 + 0.5 * (game_info.round_num / NUM_ROUNDS)
        base_iters = int(150 * round_multiplier)

        eq = self.round_equity
        if 0.40 <= eq <= 0.60:
            importance_mult = 3.0
        elif eq < 0.20 or eq > 0.80:
            importance_mult = 0.33
            base_iters = max(base_iters, 50)
        elif 0.30 <= eq <= 0.70:
            importance_mult = 1.5
        else:
            importance_mult = 1.0

        pot = current_state.pot
        my_chips = current_state.my_chips
        pot_ratio = pot / max(my_chips, 1)
        if pot_ratio > 0.5:
            pot_mult = 2.0
        elif pot_ratio > 0.2:
            pot_mult = 1.5
        elif pot_ratio > 0.1:
            pot_mult = 1.2
        else:
            pot_mult = 1.0

        max_iters = int(base_iters * importance_mult * pot_mult)
        if street == 'river':
            max_iters = int(max_iters * 2.0)
        elif street == 'turn':
            max_iters = int(max_iters * 1.3)
        max_iters = max(50, min(max_iters, 2000))

        time_slice = min(time_remaining * 0.05, 0.5)
        time_slice = min(time_slice, time_remaining * 0.10)

        board = current_state.board if current_state.board else []
        opp_known = current_state.opp_revealed_cards if current_state.opp_revealed_cards else []

        try:
            equity = monte_carlo_equity(
                current_state.my_hand, board,
                opp_known if opp_known else None,
                iterations=max_iters, time_limit=time_slice,
                opp_raised=self.opp_raised_preflop
            )
            self.round_equity = equity
            return equity
        except Exception:
            return self.round_equity

    def _infer_opponent_bid(self, current_state: PokerState):
        if self.auction_resolved or self.pre_auction_my_chips is None:
            return
        self.auction_resolved = True
        my_chips_lost = self.pre_auction_my_chips - current_state.my_chips
        opp_chips_lost = self.pre_auction_opp_chips - current_state.opp_chips
        our_bid = self.our_bid_this_hand if self.our_bid_this_hand is not None else 0
        we_won = len(current_state.opp_revealed_cards) > 0
        if my_chips_lost > 0 and opp_chips_lost > 0:
            opp_bid = opp_chips_lost
        elif we_won:
            opp_bid = my_chips_lost
        else:
            opp_bid = max(our_bid, opp_chips_lost)
        self.opponent.record_bid(opp_bid)

    def _get_auction_bid(self, current_state: PokerState, game_info: GameInfo):
        """
        META-EXPLOIT 1: Auction Bid-Shaving.
        - Cheap bidders (avg < 10): bid exactly avg_bid + 1 to steal the card
        - Overbidders (avg > 20% pot): bid 0, let them bleed chips
        - Unknown: use info-value fallback
        """
        equity = self.round_equity
        pot = current_state.pot
        my_chips = current_state.my_chips
        self.pre_auction_my_chips = my_chips
        self.pre_auction_opp_chips = current_state.opp_chips

        # Exploitative bid-shaving when we have data
        if self.opponent.has_enough_data() and self.opponent.bids:
            opp_avg = self.opponent.avg_bid
            recent_bids = self.opponent.bids[-20:]
            recent_avg = sum(recent_bids) / len(recent_bids)

            if recent_avg < 10:
                # Cheap bidder — steal the card for avg + 1
                bid = int(recent_avg) + 1
                self.our_bid_this_hand = max(0, bid)
                return max(0, bid)

            if recent_avg > pot * 0.20:
                # Overbidder — bid 0, let them waste chips
                self.our_bid_this_hand = 0
                return 0

            # Moderate bidder — bid just above to win when info is valuable
            if equity > 0.42 and equity < 0.58:
                bid = int(recent_avg * 1.05) + 1
            else:
                bid = int(recent_avg * 0.5)

            hard_cap = min(my_chips, int(my_chips * 0.04), max(int(pot * 0.30), 1))
            bid = max(0, min(bid, hard_cap))
            self.our_bid_this_hand = bid
            return bid

        # Fallback for unknown opponents: info-value model
        info_value = 1.0 - abs(equity - 0.5) * 2.0
        info_value = max(info_value, 0.0)
        bid = int(pot * 0.20 * info_value)
        hard_cap = min(my_chips, int(my_chips * 0.04), max(int(pot * 0.30), 1))
        bid = max(0, min(bid, hard_cap))
        self.our_bid_this_hand = bid
        return bid

    def _get_bet_action(self, current_state: PokerState, game_info: GameInfo):
        street = current_state.street
        equity = self.round_equity
        pot = current_state.pot
        my_chips = current_state.my_chips
        opp_chips = current_state.opp_chips

        # Bankroll risk: late game
        equity_adjust = 0.0
        if game_info.round_num > 900:
            chip_lead = my_chips - opp_chips
            if chip_lead > 500:
                equity_adjust = 0.07
            elif chip_lead < -500:
                equity_adjust = -0.03

        # Survival mode
        if game_info.round_num > 150 and self.opponent.recent_trend < -30:
            if street == 'pre-flop':
                if equity < 0.53 + equity_adjust:
                    if current_state.can_act(ActionFold):
                        return ActionFold()
                    return ActionCheck()
            else:
                if equity < 0.50 + equity_adjust:
                    if current_state.can_act(ActionCheck):
                        return ActionCheck()
                    if current_state.can_act(ActionFold):
                        return ActionFold()
                    return ActionCall()

        if street == 'pre-flop':
            return self._preflop_action(current_state, equity, equity_adjust)
        return self._postflop_action(current_state, game_info, equity, equity_adjust)

    def _preflop_action(self, state, equity, equity_adjust=0.0):
        """
        Position-aware preflop:
        - SB: open at 0.40 (wide to steal)
        - BB: defend at 0.45 (wide to exploit wide opens)
        - Pot-odds calling
        - Selective 3-betting
        """
        is_bb = state.is_bb
        can_raise = state.can_act(ActionRaise)
        can_check = state.can_act(ActionCheck)
        can_call = state.can_act(ActionCall)
        can_fold = state.can_act(ActionFold)
        cost = state.cost_to_call
        pot = state.pot

        required_equity = cost / (pot + cost) if (pot + cost) > 0 else 1.0

        # Exploitative bluff threshold — higher for more aggression
        bluff_threshold = 0.14
        if self.opponent.has_enough_data():
            if self.opponent.fold_to_raise_rate > 0.55:
                bluff_threshold = 0.25
            elif self.opponent.fold_to_raise_rate > 0.45:
                bluff_threshold = 0.18

        # ================================================================
        # BB WITH OPTION TO CHECK
        # ================================================================
        if is_bb and can_check:
            if equity > (0.62 + equity_adjust) and can_raise:
                min_r, max_r = state.raise_bounds
                raise_amt = min(max_r, max(min_r, int(pot * 1.5)))
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            if equity > (0.50 + equity_adjust) and can_raise and random.random() < 0.20:
                min_r, max_r = state.raise_bounds
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(min_r)
            return ActionCheck()

        # ================================================================
        # BB FACING A RAISE
        # META-EXPLOIT 2: Lower 3-bet threshold vs high-frequency openers
        # ================================================================
        if is_bb and cost > 0:
            self.opp_raised_preflop = True
            defend_threshold = 0.45 + equity_adjust

            # Detect high-frequency SB openers and 3-bet more aggressively
            value_3bet_threshold = 0.70 + equity_adjust
            if self.opponent.has_enough_data() and self.opponent.aggression_factor > 1.5:
                value_3bet_threshold = 0.62 + equity_adjust  # much wider 3-bet range

            if equity > value_3bet_threshold:
                if can_raise:
                    min_r, max_r = state.raise_bounds
                    raise_amt = min(max_r, max(min_r, int(pot * 2.0)))
                    self.we_raised_preflop = True
                    self.we_raised_this_street = True
                    return ActionRaise(raise_amt)
                return ActionCall() if can_call else ActionCheck()

            elif equity > (0.55 + equity_adjust):
                if can_raise and random.random() < 0.45:
                    min_r, max_r = state.raise_bounds
                    raise_amt = min(max_r, max(min_r, int(pot * 1.3)))
                    self.we_raised_preflop = True
                    self.we_raised_this_street = True
                    return ActionRaise(raise_amt)
                return ActionCall() if can_call else ActionCheck()

            elif equity > defend_threshold:
                if can_call and equity > required_equity:
                    return ActionCall()
                if can_raise and random.random() < bluff_threshold * 0.5:
                    min_r, max_r = state.raise_bounds
                    self.we_raised_preflop = True
                    self.we_raised_this_street = True
                    return ActionRaise(min_r)
                if can_fold:
                    return ActionFold()
                return ActionCall()

            elif equity > 0.38 + equity_adjust:
                if can_call and cost <= BIG_BLIND and equity > required_equity:
                    return ActionCall()
                if can_fold:
                    return ActionFold()
                return ActionCall()

            else:
                if can_fold:
                    return ActionFold()
                return ActionCall()

        # ================================================================
        # SB — open at 0.40 (wide to steal)
        # ================================================================
        open_threshold = 0.40 + equity_adjust

        if equity > (0.70 + equity_adjust):
            if can_raise:
                min_r, max_r = state.raise_bounds
                raise_amt = min(max_r, max(min_r, int(pot * 2.0)))
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            return ActionCall() if can_call else ActionCheck()

        elif equity > (0.55 + equity_adjust):
            if can_raise and random.random() < 0.60:
                min_r, max_r = state.raise_bounds
                raise_amt = min(max_r, max(min_r, int(pot * 1.3)))
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            return ActionCall() if can_call else ActionCheck()

        elif equity > open_threshold:
            if can_raise and random.random() < 0.50:
                min_r, max_r = state.raise_bounds
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(min_r)
            if can_call and equity > required_equity:
                return ActionCall()
            if can_check:
                return ActionCheck()
            if can_fold:
                return ActionFold()
            return ActionCall()

        elif equity > 0.33 + equity_adjust:
            if can_check:
                return ActionCheck()
            if can_call and cost <= SMALL_BLIND and equity > required_equity:
                return ActionCall()
            if can_raise and random.random() < bluff_threshold * 0.5:
                min_r, max_r = state.raise_bounds
                self.we_raised_preflop = True
                self.we_raised_this_street = True
                return ActionRaise(min_r)
            if can_fold:
                return ActionFold()
            return ActionCall()

        else:
            if can_check:
                return ActionCheck()
            if can_fold:
                return ActionFold()
            return ActionCall()

    def _postflop_action(self, state, game_info, equity, equity_adjust=0.0):
        """
        Meta-exploit postflop:
        - Probe bet when opponent checks as preflop aggressor (META-EXPLOIT 3)
        - Polarized river sizing (META-EXPLOIT 4)
        - Value bet aggressively, tight river calls
        - C-bet with equity backing
        """
        street = state.street
        can_raise = state.can_act(ActionRaise)
        can_check = state.can_act(ActionCheck)
        can_call = state.can_act(ActionCall)
        can_fold = state.can_act(ActionFold)
        cost = state.cost_to_call
        pot = state.pot
        my_chips = state.my_chips

        board = state.board if state.board else []
        wetness = board_wetness(board)
        is_wet = wetness >= 2.5
        is_dry = wetness <= 1.0

        # Moderate bluff frequency — pressure opponents into tough spots
        bluff_mult = 1.0
        if is_wet:
            bluff_mult = 0.5
        elif is_dry:
            bluff_mult = 1.4

        extra_bluff = 0.0
        extra_value = 0.0
        if self.opponent.has_enough_data():
            if self.opponent.fold_to_raise_rate > 0.55:
                extra_bluff = 0.15
            elif self.opponent.fold_to_raise_rate > 0.40:
                extra_bluff = 0.06
            if self.opponent.aggression_factor < 0.5:
                extra_value = 0.08

        # ================================================================
        # FACING A BET
        # ================================================================
        if cost > 0:
            pot_odds = cost / (pot + cost) if pot > 0 else 1.0
            bet_ratio = cost / max(pot - cost, 1)

            # River: TIGHTER calling — big bets are usually value
            call_adjust = 0.0
            if street == 'river':
                if bet_ratio > 1.0:
                    call_adjust = 0.07  # very tight vs overbet
                elif bet_ratio > 0.6:
                    call_adjust = 0.04  # tighter vs big bets
                # Loosen only vs truly aggressive opponents
                if self.opponent.has_enough_data() and self.opponent.aggression_factor > 2.0:
                    call_adjust -= 0.05

            effective_eq = equity - call_adjust

            # Monster — raise for max value
            if effective_eq > (0.82 + equity_adjust) and can_raise:
                min_r, max_r = state.raise_bounds
                raise_amt = min(max_r, max(min_r, int(state.my_wager + pot * random.uniform(0.65, 1.0))))
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)

            # Strong — raise or call
            if effective_eq > (0.72 + equity_adjust):
                if can_raise and random.random() < 0.45:
                    min_r, max_r = state.raise_bounds
                    raise_amt = min(max_r, max(min_r, int(state.my_wager + pot * 0.55)))
                    self.we_raised_this_street = True
                    return ActionRaise(raise_amt)
                return ActionCall() if can_call else ActionCheck()

            # Good — call with pot odds
            if effective_eq > pot_odds + 0.05:
                return ActionCall() if can_call else ActionCheck()

            # Marginal — only call small bets
            if effective_eq > pot_odds and bet_ratio < 0.5:
                return ActionCall() if can_call else ActionCheck()

            # Draws — call with implied odds
            if street != 'river' and has_draw(state.my_hand, board):
                implied_odds = cost / (pot + min(my_chips * 0.3, pot * 2))
                if equity > implied_odds and can_call:
                    return ActionCall()

            # Semi-bluff raise
            if equity > 0.30 and can_raise and random.random() < (0.06 + extra_bluff * 0.35) * bluff_mult:
                min_r, max_r = state.raise_bounds
                self.we_raised_this_street = True
                return ActionRaise(min_r)

            if can_fold:
                return ActionFold()
            return ActionCheck() if can_check else ActionCall()

        # ================================================================
        # NOT FACING A BET
        # ================================================================

        # META-EXPLOIT 3: PROBE BET on turn
        # If opponent was preflop aggressor but checked flop, they gave up.
        # Bet 33% pot on turn regardless of equity.
        if street == 'turn' and self.opp_checked_flop_as_aggressor and can_raise:
            min_r, max_r = state.raise_bounds
            probe_amt = min(max_r, max(min_r, int(pot * 0.33)))
            self.we_raised_this_street = True
            return ActionRaise(probe_amt)

        # Detect opponent checking as aggressor on flop (for turn probe)
        if street == 'flop' and self.opp_raised_preflop and not self.we_raised_preflop:
            # If we reach "not facing a bet" on the flop and opp was aggressor,
            # they checked — mark it for turn probe
            self.opp_checked_flop_as_aggressor = True

        # META-EXPLOIT 4: POLARIZED RIVER SIZING
        # Overbet (1.25x pot) for monsters and bluffs — breaks pot-odds callers
        # Thin value (0.30x pot) for medium hands — gets paid by wide calls
        if street == 'river' and can_raise:
            min_r, max_r = state.raise_bounds

            # Monster overbet — 1.25x pot
            if equity > (0.85 + equity_adjust):
                overbet = min(max_r, max(min_r, int(pot * 1.25)))
                self.we_raised_this_street = True
                return ActionRaise(overbet)

            # Bluff overbet — 1.25x pot, ~15% frequency with weak hands
            if equity < (0.28 + equity_adjust) and random.random() < 0.15 * bluff_mult:
                overbet = min(max_r, max(min_r, int(pot * 1.25)))
                self.we_raised_this_street = True
                return ActionRaise(overbet)

            # Thin value — small bet (0.30x pot), gets called by wide range
            if equity > (0.55 + equity_adjust) and equity < (0.70 + equity_adjust):
                thin_bet = min(max_r, max(min_r, int(pot * 0.30)))
                self.we_raised_this_street = True
                return ActionRaise(thin_bet)

        # C-BET: with equity backing + bluff c-bets on dry boards
        if street == 'flop' and self.we_raised_preflop:
            if is_dry and equity > 0.35:
                if can_raise and random.random() < 0.75:
                    min_r, max_r = state.raise_bounds
                    raise_amt = min(max_r, max(min_r, int(pot * random.uniform(0.45, 0.65))))
                    self.we_raised_this_street = True
                    return ActionRaise(raise_amt)
            elif equity > 0.45:
                if can_raise and random.random() < 0.55:
                    min_r, max_r = state.raise_bounds
                    raise_amt = min(max_r, max(min_r, int(pot * random.uniform(0.40, 0.55))))
                    self.we_raised_this_street = True
                    return ActionRaise(raise_amt)

        # Monster — bet big for value (non-river, river handled above)
        if equity > (0.82 + equity_adjust):
            if can_raise:
                min_r, max_r = state.raise_bounds
                bet_frac = random.uniform(0.65, 0.90)
                raise_amt = min(max_r, max(min_r, int(pot * bet_frac)))
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            return ActionCheck()

        # Strong — value bet frequently
        if equity > (0.65 + equity_adjust):
            if can_raise and random.random() < 0.78:
                min_r, max_r = state.raise_bounds
                bet_frac = random.uniform(0.45, 0.68)
                raise_amt = min(max_r, max(min_r, int(pot * bet_frac)))
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            return ActionCheck()

        # Good — thin value bet
        if equity > (0.53 + equity_adjust):
            if can_raise and random.random() < (0.48 + extra_value):
                min_r, max_r = state.raise_bounds
                bet_frac = random.uniform(0.30, 0.50)
                raise_amt = min(max_r, max(min_r, int(pot * bet_frac)))
                self.we_raised_this_street = True
                return ActionRaise(raise_amt)
            return ActionCheck()

        # Marginal — bluff more on dry boards
        if equity > (0.30 + equity_adjust):
            if can_raise and random.random() < (0.12 + extra_bluff) * bluff_mult:
                min_r, max_r = state.raise_bounds
                self.we_raised_this_street = True
                return ActionRaise(min_r)
            return ActionCheck()

        # Weak — occasional bluff
        if can_raise and random.random() < 0.05 * bluff_mult:
            min_r, max_r = state.raise_bounds
            self.we_raised_this_street = True
            return ActionRaise(min_r)
        return ActionCheck()

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        # 0. INFER EQUITY (Needed for both CFR bucketing and Heuristic fallback)
        if current_state.board:
            # We use a faster equity calculation for CFR bucketing to stay within time limits
            self.round_equity = self._get_mc_equity(current_state, game_info)
        
        # 1. CFR STRATEGY (Primary)
        if self.cfr_enabled:
            cfr_action = self.get_cfr_move(current_state)
            if cfr_action is not None:
                # print(f"DEBUG: Using CFR action: {cfr_action}")
                if isinstance(cfr_action, ActionBid):
                    self.our_bid_this_hand = cfr_action.amount
                    self.pre_auction_my_chips = current_state.my_chips
                    self.pre_auction_opp_chips = current_state.opp_chips
                return cfr_action

        # 2. HEURISTIC FALLBACK (If CFR unknown or disabled)
        # AUCTION
        if current_state.street == 'auction':
            bid = self._get_auction_bid(current_state, game_info)
            return ActionBid(bid)

        # INFER OPPONENT BID (Only if we didn't use CFR for the auction)
        if not self.auction_resolved and self.pre_auction_my_chips is not None:
            self._infer_opponent_bid(current_state)

        # Detect opponent preflop raise
        if current_state.street == 'pre-flop' and current_state.cost_to_call > BIG_BLIND:
            self.opp_raised_preflop = True

        # TIME CHECK
        if game_info.time_bank < 1.0:
            if current_state.can_act(ActionCheck):
                return ActionCheck()
            if self.round_equity > 0.5 and current_state.can_act(ActionCall):
                return ActionCall()
            if current_state.can_act(ActionFold):
                return ActionFold()
            return ActionCall()

        # MAIN DECISION
        action = self._get_bet_action(current_state, game_info)
        if isinstance(action, ActionRaise):
            self.we_raised_this_street = True
        return action


if __name__ == '__main__':
    run_bot(Player(), parse_args())
