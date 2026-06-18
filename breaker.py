'''
NEMESIS — General-Purpose Exploitative Bot Breaker
====================================================
A bot designed to profile and exploit ANY opponent using classic bot-breaking
strategies. It phases through:

Phase 1 (Rounds 1-80):  PROBE — play unpredictably, gather data
Phase 2 (Rounds 81+):   EXPLOIT — deploy targeted strategies based on profile

Exploit Arsenal:
  1. BLIND STEAL — shove/raise wide if opponent folds too much preflop
  2. BLUFF CANNON — fire 3-barrel bluffs on scary boards if opponent folds postflop
  3. VALUE TOWN — thin value bet when opponent calls too much
  4. ALL-IN PRESSURE — shove when opponent can't handle big bets
  5. AUCTION SNIPE — exploit opponent's auction patterns (underbid/overbid)
  6. TRAP & SLOW-PLAY — check nuts vs aggressive opponents to let them hang
  7. PROBE BET — small bets to steal pots when opponent checks back
  8. BOARD TEXTURE BLUFFS — bluff flush/straight boards where opponent fears draws

Against specific bots:
  bot.py:  Exploits fixed equity thresholds, C-bet patterns, 30-hand warmup
  abot.py: Exploits no-opponent-modeling, fixed fold thresholds, 20-sim MC noise
'''

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import random
import itertools
from collections import defaultdict

STARTING_STACK = 5000
BIG_BLIND = 20
SMALL_BLIND = 10
RANK_ORDER = "23456789TJQKA"
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}
FULL_DECK = [r + s for r in RANK_ORDER for s in "shdc"]


# ═══════════════════════════════════════════════════════════════════
# HAND EVALUATION (self-contained, no eval7 needed)
# ═══════════════════════════════════════════════════════════════════

def evaluate_five(cards):
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    is_flush = len(set(suits)) == 1
    unique = sorted(set(ranks), reverse=True)
    is_straight = False; sh = -1
    if len(unique) == 5:
        if unique[0] - unique[4] == 4: is_straight, sh = True, unique[0]
        if unique == [12, 3, 2, 1, 0]: is_straight, sh = True, 3
    rc = defaultdict(int)
    for r in ranks: rc[r] += 1
    cts = sorted(rc.values(), reverse=True)
    if is_straight and is_flush: return (8, sh)
    if cts == [4, 1]: return (7, [r for r,c in rc.items() if c==4][0], [r for r,c in rc.items() if c==1][0])
    if cts == [3, 2]: return (6, [r for r,c in rc.items() if c==3][0], [r for r,c in rc.items() if c==2][0])
    if is_flush: return (5,) + tuple(ranks)
    if is_straight: return (4, sh)
    if cts == [3, 1, 1]:
        t = [r for r,c in rc.items() if c==3][0]
        return (3, t) + tuple(sorted([r for r,c in rc.items() if c==1], reverse=True))
    if cts == [2, 2, 1]:
        ps = sorted([r for r,c in rc.items() if c==2], reverse=True)
        return (2,) + tuple(ps) + ([r for r,c in rc.items() if c==1][0],)
    if cts == [2, 1, 1, 1]:
        p = [r for r,c in rc.items() if c==2][0]
        return (1, p) + tuple(sorted([r for r,c in rc.items() if c==1], reverse=True))
    return (0,) + tuple(ranks)


def best_hand(hole, community):
    all_c = [(RANK_VAL[c[0]], c[1]) for c in hole + community]
    best = None
    for combo in itertools.combinations(all_c, 5):
        v = evaluate_five(list(combo))
        if best is None or v > best: best = v
    return best


def fast_strength(hole, board):
    """Returns (category, equity_estimate). Categories: nuts/monster/strong/medium/weak/air"""
    if not board: return ('unknown', 0.5)
    hr = [RANK_VAL[c[0]] for c in hole]
    hs = [c[1] for c in hole]
    br = [RANK_VAL[c[0]] for c in board]
    bs = [c[1] for c in board]
    all_ranks = hr + br
    all_suits = hs + bs
    is_river = len(board) >= 5

    rc = defaultdict(int)
    for r in all_ranks: rc[r] += 1
    h0, h1 = hr[0], hr[1]
    pocket_pair = (h0 == h1)
    board_set = set(br)
    max_board = max(br)
    asc = defaultdict(int)
    for s in all_suits: asc[s] += 1

    hand_val = best_hand(hole, board)
    cat = hand_val[0]

    if cat >= 7: return ('nuts', 0.95)
    if cat == 6: return ('nuts', 0.92)
    if cat == 5:
        flush_suit = None
        for s, c in asc.items():
            if c >= 5: flush_suit = s
        our_fc = [r for r, s in zip(hr, hs) if s == flush_suit] if flush_suit else []
        if our_fc and max(our_fc) >= 12: return ('nuts', 0.93)
        if our_fc and max(our_fc) >= 10: return ('nuts', 0.88)
        return ('monster', 0.82)
    if cat == 4: return ('monster', 0.78)
    if cat == 3:
        if h0 == h1 and rc[h0] >= 3: return ('monster', 0.82)
        if rc[h0] >= 3 or rc[h1] >= 3: return ('monster', 0.76)
        brc = defaultdict(int)
        for r in br: brc[r] += 1
        if any(v >= 3 for v in brc.values()):
            best_kicker = max(h0, h1)
            if best_kicker >= 12: return ('strong', 0.65)
            if best_kicker >= 11: return ('medium', 0.55)
            if best_kicker >= 9: return ('medium', 0.48)
            return ('weak', 0.35)
        return ('strong', 0.68)
    if cat == 2:
        if h0 in board_set and h1 in board_set:
            if h0 >= max_board - 1 or h1 >= max_board - 1: return ('monster', 0.76)
            return ('strong', 0.68)
        if h0 in board_set or h1 in board_set: return ('strong', 0.65)
        return ('medium', 0.52)
    if cat == 1:
        has_fd = False if is_river else any(c >= 4 for c in asc.values())
        if pocket_pair and h0 > max_board:
            if has_fd: return ('nuts', 0.85)
            return ('strong', 0.70)
        if h0 == max_board or h1 == max_board:
            kicker = h1 if h0 == max_board else h0
            if has_fd: return ('monster', 0.75)
            if kicker >= 10: return ('strong', 0.65)
            if kicker >= 7: return ('medium', 0.55)
            return ('medium', 0.50)
        if h0 in board_set or h1 in board_set:
            if has_fd: return ('strong', 0.60)
            return ('medium', 0.46)
        if pocket_pair: return ('medium', 0.46)
        return ('weak', 0.33)
    if not is_river:
        has_fd = any(c >= 4 for c in asc.values())
        unique_all = sorted(set(all_ranks))
        has_oesd = False
        for i in range(len(unique_all)):
            w = [r for r in unique_all if unique_all[i] <= r <= unique_all[i]+4]
            if len(w) >= 4:
                if any(r in hr for r in range(unique_all[i], unique_all[i]+5)):
                    has_oesd = True; break
        if has_fd and has_oesd: return ('strong', 0.48)
        if has_fd:
            our_fd = [r for r, s in zip(hr, hs) if asc.get(s,0) >= 4]
            if our_fd and max(our_fd) >= 12: return ('medium', 0.42)
            return ('medium', 0.38)
        if has_oesd: return ('weak', 0.33)
    overcards = sum(1 for r in hr if r > max_board)
    if overcards == 2 and max(hr) >= 12: return ('weak', 0.28)
    if overcards == 2: return ('weak', 0.25)
    if overcards == 1 and max(hr) >= 12: return ('air', 0.22)
    return ('air', 0.18)


def mc_equity(hole, board, known_opp=None, n=30):
    dead = set(hole) | set(board)
    kl = list(known_opp) if known_opp else []
    dead.update(kl)
    rem = [c for c in FULL_DECK if c not in dead]
    nc = 5 - len(board); on = 2 - len(kl)
    w = t = tot = 0
    for _ in range(n):
        random.shuffle(rem)
        i = 0
        ex = rem[i:i+nc]; i += nc
        opp = kl + rem[i:i+on]; i += on
        fc = board + ex
        mv = best_hand(hole, fc); ov = best_hand(opp, fc)
        if mv > ov: w += 1
        elif mv == ov: t += 1
        tot += 1
    return (w + 0.5*t) / max(tot, 1)


# ═══════════════════════════════════════════════════════════════════
# BOARD TEXTURE ANALYSIS
# ═══════════════════════════════════════════════════════════════════

def board_is_scary(board):
    """Returns (flush_possible, straight_possible, paired)"""
    if not board or len(board) < 3:
        return False, False, False
    suits = defaultdict(int)
    for c in board: suits[c[1]] += 1
    flush_possible = max(suits.values()) >= 3

    ranks = sorted(set(RANK_VAL[c[0]] for c in board))
    straight_possible = False
    for i in range(len(ranks)):
        w = [r for r in ranks if ranks[i] <= r <= ranks[i]+4]
        if len(w) >= 3: straight_possible = True; break

    rank_counts = defaultdict(int)
    for c in board: rank_counts[c[0]] += 1
    paired = any(v >= 2 for v in rank_counts.values())

    return flush_possible, straight_possible, paired


# ═══════════════════════════════════════════════════════════════════
# PREFLOP EQUITY TABLE
# ═══════════════════════════════════════════════════════════════════

PREFLOP_EQ = {
    "AA":.852,"KK":.824,"QQ":.799,"JJ":.774,"TT":.750,
    "99":.720,"88":.691,"77":.662,"66":.633,"55":.604,"44":.575,"33":.547,"22":.502,
    "AKs":.670,"AQs":.660,"AJs":.650,"ATs":.640,"A9s":.610,"A8s":.600,"A7s":.590,
    "A6s":.580,"A5s":.590,"A4s":.580,"A3s":.570,"A2s":.560,
    "KQs":.630,"KJs":.620,"KTs":.610,"K9s":.580,"K8s":.560,"K7s":.550,
    "K6s":.540,"K5s":.530,"K4s":.520,"K3s":.510,"K2s":.500,
    "QJs":.600,"QTs":.590,"Q9s":.570,"Q8s":.540,"Q7s":.520,"Q6s":.510,
    "Q5s":.500,"Q4s":.490,"Q3s":.480,"Q2s":.470,
    "JTs":.580,"J9s":.560,"J8s":.530,"J7s":.510,"J6s":.490,
    "J5s":.480,"J4s":.470,"J3s":.460,"J2s":.450,
    "T9s":.560,"T8s":.530,"T7s":.510,"T6s":.490,"T5s":.460,
    "T4s":.450,"T3s":.440,"T2s":.440,
    "98s":.530,"97s":.510,"96s":.480,"95s":.460,"94s":.440,"93s":.430,"92s":.430,
    "87s":.510,"86s":.490,"85s":.460,"84s":.440,"83s":.420,"82s":.410,
    "76s":.490,"75s":.460,"74s":.440,"73s":.420,"72s":.400,
    "65s":.470,"64s":.450,"63s":.420,"62s":.400,
    "54s":.460,"53s":.430,"52s":.410,"43s":.420,"42s":.400,"32s":.390,
    "AKo":.653,"AQo":.641,"AJo":.630,"ATo":.618,"A9o":.585,"A8o":.573,
    "A7o":.562,"A6o":.550,"A5o":.558,"A4o":.546,"A3o":.535,"A2o":.524,
    "KQo":.610,"KJo":.598,"KTo":.586,"K9o":.553,"K8o":.530,"K7o":.517,
    "K6o":.505,"K5o":.493,"K4o":.482,"K3o":.471,"K2o":.460,
    "QJo":.577,"QTo":.565,"Q9o":.540,"Q8o":.510,"Q7o":.488,"Q6o":.476,
    "Q5o":.465,"Q4o":.452,"Q3o":.441,"Q2o":.430,
    "JTo":.555,"J9o":.530,"J8o":.500,"J7o":.478,"J6o":.456,
    "J5o":.443,"J4o":.431,"J3o":.420,"J2o":.409,
    "T9o":.528,"T8o":.498,"T7o":.476,"T6o":.454,"T5o":.425,
    "T4o":.413,"T3o":.402,"T2o":.395,
    "98o":.500,"97o":.476,"96o":.446,"95o":.424,"94o":.398,"93o":.388,"92o":.383,
    "87o":.478,"86o":.454,"85o":.426,"84o":.398,"83o":.378,"82o":.371,
    "76o":.456,"75o":.428,"74o":.400,"73o":.380,"72o":.358,
    "65o":.436,"64o":.408,"63o":.382,"62o":.360,
    "54o":.418,"53o":.392,"52o":.368,"43o":.382,"42o":.358,"32o":.348,
}

def hand_class(cards):
    r1, r2 = RANK_VAL[cards[0][0]], RANK_VAL[cards[1][0]]
    hi, lo = max(r1, r2), min(r1, r2)
    if hi == lo: return RANK_ORDER[hi] + RANK_ORDER[lo]
    return RANK_ORDER[hi] + RANK_ORDER[lo] + ('s' if cards[0][1] == cards[1][1] else 'o')

def preflop_eq(cards):
    return PREFLOP_EQ.get(hand_class(cards), 0.40)


# ═══════════════════════════════════════════════════════════════════
# OPPONENT PROFILER — The Brain of the Breaker
# ═══════════════════════════════════════════════════════════════════

class OpponentProfile:
    """Tracks everything about the opponent to find exploits."""

    def __init__(self):
        # Action tracking
        self.preflop_folds = 0       # folded preflop (to our open/raise)
        self.preflop_calls = 0       # called preflop
        self.preflop_raises = 0      # raised/3bet preflop
        self.preflop_actions = 0     # total preflop decisions

        self.postflop_folds = 0      # folded to postflop bets
        self.postflop_calls = 0      # called postflop bets
        self.postflop_raises = 0     # raised postflop
        self.postflop_actions = 0

        self.fold_to_allin = 0       # folded to all-in/huge bets
        self.face_allin = 0          # times faced all-in/huge bets
        self.fold_to_cbet = 0        # folded to c-bets on flop
        self.face_cbet = 0           # times faced c-bets
        self.fold_river = 0          # folded on river
        self.face_river_bet = 0      # times faced river bets

        # Auction tracking
        self.opp_bids = []

        # Showdown data
        self.showdowns_won = 0
        self.showdowns_lost = 0
        self.showdowns_total = 0

        # Result tracking
        self.hands_played = 0
        self.our_bankroll_history = []

        # State tracking for current hand
        self.we_raised_preflop = False
        self.we_bet_flop = False
        self.opp_acted_preflop = False
        self.opp_last_action = None
        self.street_bet_count = 0

    # ── Profile Queries ──────────────────────────────────────────

    @property
    def preflop_fold_rate(self):
        if self.preflop_actions < 8: return 0.40  # assume average
        return self.preflop_folds / self.preflop_actions

    @property
    def postflop_fold_rate(self):
        if self.postflop_actions < 8: return 0.35
        return self.postflop_folds / self.postflop_actions

    @property
    def allin_fold_rate(self):
        if self.face_allin < 5: return 0.60  # most bots fold to all-in
        return self.fold_to_allin / self.face_allin

    @property
    def cbet_fold_rate(self):
        if self.face_cbet < 5: return 0.45
        return self.fold_to_cbet / self.face_cbet

    @property
    def river_fold_rate(self):
        if self.face_river_bet < 5: return 0.45
        return self.fold_river / self.face_river_bet

    @property
    def aggression(self):
        total = self.postflop_calls + self.postflop_raises
        if total < 5: return 1.0
        return self.postflop_raises / total

    @property
    def avg_bid(self):
        if not self.opp_bids: return 40
        return sum(self.opp_bids[-30:]) / len(self.opp_bids[-30:])

    @property
    def has_data(self):
        return self.hands_played >= 30

    @property
    def has_good_data(self):
        return self.hands_played >= 60

    # ── Exploit Type Detection ───────────────────────────────────

    def get_exploit_profile(self):
        """Returns the dominant exploit to use."""
        if not self.has_data:
            return 'probe'  # still gathering data

        exploits = []

        # EXPLOIT 1: Preflop fold monster — steal blinds relentlessly
        if self.preflop_fold_rate > 0.55:
            exploits.append(('blind_steal', self.preflop_fold_rate))

        # EXPLOIT 2: Postflop fold monster — bluff cannon
        if self.postflop_fold_rate > 0.50:
            exploits.append(('bluff_cannon', self.postflop_fold_rate))

        # EXPLOIT 3: Can't handle all-ins — shove wide
        if self.allin_fold_rate > 0.65:
            exploits.append(('allin_pressure', self.allin_fold_rate))

        # EXPLOIT 4: Folds to c-bets — always c-bet
        if self.cbet_fold_rate > 0.55:
            exploits.append(('cbet_exploit', self.cbet_fold_rate))

        # EXPLOIT 5: Folds on river — river bluff
        if self.river_fold_rate > 0.55:
            exploits.append(('river_bluff', self.river_fold_rate))

        # EXPLOIT 6: Calling station — value town (never bluff)
        if self.postflop_fold_rate < 0.20 and self.preflop_fold_rate < 0.25:
            exploits.append(('value_town', 1.0 - self.postflop_fold_rate))

        # EXPLOIT 7: Passive — never raises back, pump thin value
        if self.aggression < 0.15:
            exploits.append(('passive_exploit', 1.0 - self.aggression))

        # EXPLOIT 8: Hyper-aggressive — trap with strong hands
        if self.aggression > 0.60:
            exploits.append(('trap', self.aggression))

        if not exploits:
            return 'balanced'  # opponent is tough, play solid

        # Return the strongest exploit
        exploits.sort(key=lambda x: x[1], reverse=True)
        return exploits[0][0]

    # ── Recording ────────────────────────────────────────────────

    def record_opp_preflop(self, action_type):
        """action_type: 'fold', 'call', 'raise'"""
        self.preflop_actions += 1
        if action_type == 'fold': self.preflop_folds += 1
        elif action_type == 'call': self.preflop_calls += 1
        elif action_type == 'raise': self.preflop_raises += 1

    def record_opp_postflop(self, action_type, is_vs_cbet=False, is_river=False, is_vs_allin=False):
        self.postflop_actions += 1
        if action_type == 'fold':
            self.postflop_folds += 1
            if is_vs_cbet: self.fold_to_cbet += 1
            if is_river: self.fold_river += 1
            if is_vs_allin: self.fold_to_allin += 1
        elif action_type == 'call':
            self.postflop_calls += 1
        elif action_type == 'raise':
            self.postflop_raises += 1

        if is_vs_cbet: self.face_cbet += 1
        if is_river: self.face_river_bet += 1
        if is_vs_allin: self.face_allin += 1

    def new_hand(self):
        self.hands_played += 1
        self.we_raised_preflop = False
        self.we_bet_flop = False
        self.opp_acted_preflop = False
        self.opp_last_action = None
        self.street_bet_count = 0


# ═══════════════════════════════════════════════════════════════════
# NEMESIS — THE BOT BREAKER
# ═══════════════════════════════════════════════════════════════════

class Player(BaseBot):

    def __init__(self):
        self.opp = OpponentProfile()
        self.last_street = None
        self.our_last_action = None
        self.prev_opp_wager = 0
        self.prev_pot = 0

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState):
        self.opp.new_hand()
        self.last_street = None
        self.our_last_action = None
        self.prev_opp_wager = 0
        self.prev_pot = 0

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState):
        self.opp.our_bankroll_history.append(game_info.bankroll)
        # Track opponent action from final state
        if current_state.is_terminal and current_state.payoff != 0:
            # Infer if opponent folded (we won without showdown)
            pass

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        try:
            return self._decide(game_info, current_state)
        except Exception:
            if current_state.can_act(ActionCheck): return ActionCheck()
            if current_state.can_act(ActionCall): return ActionCall()
            return ActionFold()

    def _try_raise(self, s, desired):
        if not s.can_act(ActionRaise):
            if s.can_act(ActionCall): return ActionCall()
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()
        mn, mx = s.raise_bounds
        amt = max(mn, min(int(desired), mx))
        return ActionRaise(amt)

    def _allin(self, s):
        """Go all-in."""
        if s.can_act(ActionRaise):
            _, mx = s.raise_bounds
            return ActionRaise(mx)
        if s.can_act(ActionCall): return ActionCall()
        if s.can_act(ActionCheck): return ActionCheck()
        return ActionFold()

    # ── Track opponent's action inferrence ────────────────────────

    def _infer_opponent_action(self, s):
        """Infer what the opponent did based on state changes."""
        cost = s.cost_to_call
        street = s.street

        if street == 'pre-flop':
            if cost > BIG_BLIND and not self.opp.opp_acted_preflop:
                # Opponent raised preflop
                self.opp.record_opp_preflop('raise')
                self.opp.opp_acted_preflop = True
            elif cost > 0 and self.opp.we_raised_preflop and not self.opp.opp_acted_preflop:
                # We raised, and cost > 0 means they either called or re-raised
                if cost > self.prev_opp_wager:
                    self.opp.record_opp_preflop('raise')
                else:
                    self.opp.record_opp_preflop('call')
                self.opp.opp_acted_preflop = True

        elif street in ('flop', 'turn', 'river'):
            if cost > 0 and self.our_last_action not in ('raise', 'bet'):
                # Opponent bet into us
                is_vs_cbet = False
                is_river = (street == 'river')
                self.opp.record_opp_postflop('raise', is_river=is_river)

    # ══════════════════════════════════════════════════════════════
    # MAIN DECISION ENGINE
    # ══════════════════════════════════════════════════════════════

    def _decide(self, gi, s):
        self._infer_opponent_action(s)

        if s.street == 'auction':
            return self._auction(s)

        exploit = self.opp.get_exploit_profile()
        round_num = gi.round_num

        if s.street == 'pre-flop':
            return self._preflop(s, exploit, round_num)
        return self._postflop(s, gi, exploit, round_num)

    # ══════════════════════════════════════════════════════════════
    # AUCTION — Exploit their bidding patterns
    # ══════════════════════════════════════════════════════════════

    def _auction(self, s):
        pot = max(s.pot, 40)
        cat, eq = fast_strength(s.my_hand, s.board)

        if self.opp.has_data and self.opp.opp_bids:
            avg = self.opp.avg_bid
            recent = self.opp.opp_bids[-15:] if len(self.opp.opp_bids) >= 15 else self.opp.opp_bids

            # EXPLOIT: cheap bidder → bid avg + 1 to always steal
            if avg < 15:
                bid = int(max(recent)) + 1
                return ActionBid(max(0, min(bid, s.my_chips // 8)))

            # EXPLOIT: overbidder → bid 0, let them bleed
            if avg > pot * 0.4:
                return ActionBid(0)

            # EXPLOIT: consistent bidder → bid just above their median
            sorted_recent = sorted(recent)
            median = sorted_recent[len(sorted_recent)//2]
            if cat in ('medium', 'weak', 'air'):
                # We WANT info when uncertain → bid above median
                bid = int(median * 1.1) + 1
            else:
                # We already know we're strong → save chips
                bid = int(median * 0.3)

            return ActionBid(max(0, min(bid, s.my_chips // 6)))

        # Default: moderate bid, scaled by uncertainty
        uncertainty = 1.0 - abs(eq - 0.5) * 2.0  # max at eq=0.5
        bid = int(pot * 0.35 * max(uncertainty, 0.2))
        bid = max(20, min(bid, s.my_chips // 6))
        return ActionBid(bid)

    # ══════════════════════════════════════════════════════════════
    # PREFLOP — Wide steals, adapted by exploit profile
    # ══════════════════════════════════════════════════════════════

    def _preflop(self, s, exploit, round_num):
        eq = preflop_eq(s.my_hand)
        cost = s.cost_to_call
        pot = s.pot
        facing_raise = cost > SMALL_BLIND or (cost > 0 and s.is_bb)

        # ── PROBE PHASE: first 80 hands, mix in chaos ────────────
        if exploit == 'probe':
            return self._probe_preflop(s, eq, cost, facing_raise, round_num)

        # ── EXPLOIT: Blind Steal — open ultra-wide, they fold ────
        if exploit == 'blind_steal' and not facing_raise:
            # Open-raise with ANY two cards if they fold > 55%
            self.opp.we_raised_preflop = True
            if eq > 0.60:
                return self._try_raise(s, int(3 * BIG_BLIND))
            return self._try_raise(s, int(2.3 * BIG_BLIND))

        # ── EXPLOIT: All-in Pressure — shove wide ────────────────
        if exploit == 'allin_pressure' and not facing_raise:
            if eq > 0.50:
                self.opp.we_raised_preflop = True
                return self._allin(s)
            if eq > 0.40:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, int(3 * BIG_BLIND))
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()

        # ── EXPLOIT: Value Town — only raise premium, they call ──
        if exploit == 'value_town':
            if facing_raise:
                if eq >= 0.65: return self._try_raise(s, cost * 3 + pot)
                if eq >= 0.55: return ActionCall()
                return ActionFold()
            if eq >= 0.58:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, int(3 * BIG_BLIND))
            if eq >= 0.50:
                if s.can_act(ActionCheck): return ActionCheck()
                if s.can_act(ActionCall): return ActionCall()
                return ActionFold()
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()

        # ── EXPLOIT: Trap — flat-call with monsters vs aggro ─────
        if exploit == 'trap':
            if facing_raise:
                if eq >= 0.75:
                    # FLAT CALL premium to trap
                    if random.random() < 0.65:
                        return ActionCall() if s.can_act(ActionCall) else self._try_raise(s, cost * 3 + pot)
                    return self._try_raise(s, cost * 3 + pot)
                if eq >= 0.55: return ActionCall()
                return ActionFold()
            if eq >= 0.55:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, int(2.5 * BIG_BLIND))
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()

        # ── DEFAULT / BALANCED preflop ───────────────────────────
        return self._default_preflop(s, eq, cost, facing_raise)

    def _probe_preflop(self, s, eq, cost, facing_raise, round_num):
        """Probe phase: unpredictable mix to gather data fast. VERY aggressive."""
        if facing_raise:
            if eq >= 0.70:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, cost * 3 + s.pot)
            if eq >= 0.50:
                if random.random() < 0.35:
                    self.opp.we_raised_preflop = True
                    return self._try_raise(s, cost * 3 + s.pot)
                return ActionCall()
            if eq >= 0.40 and cost <= BIG_BLIND * 3:
                return ActionCall()
            if s.can_act(ActionFold): return ActionFold()
            return ActionCall()
        else:
            # SB or BB with option: ALWAYS play, never fold decent hands
            # Probe = chaos: shove, raise, or limp with wide range
            if eq >= 0.65:
                self.opp.we_raised_preflop = True
                if random.random() < 0.25:
                    return self._allin(s)  # Random shove to test reaction
                return self._try_raise(s, int(3 * BIG_BLIND))
            if eq >= 0.42:
                r = random.random()
                if r < 0.12:
                    self.opp.we_raised_preflop = True
                    return self._allin(s)  # Chaos shove
                if r < 0.55:
                    self.opp.we_raised_preflop = True
                    return self._try_raise(s, int(2.3 * BIG_BLIND))
                # Limp
                if s.can_act(ActionCall): return ActionCall()
                if s.can_act(ActionCheck): return ActionCheck()
                return self._try_raise(s, int(2.3 * BIG_BLIND))
            # Even trash: sometimes raise to probe, otherwise limp or fold
            if random.random() < 0.15:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, int(2.2 * BIG_BLIND))
            if s.can_act(ActionCall): return ActionCall()  # limp
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()

    def _default_preflop(self, s, eq, cost, facing_raise):
        """Solid default preflop strategy. Never fold as SB with playable hands."""
        if facing_raise:
            if s.pot > 300:
                if eq >= 0.80: return self._allin(s)
                if eq >= 0.65: return ActionCall()
                if s.can_act(ActionFold): return ActionFold()
                return ActionCall()
            if eq >= 0.67:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, cost * 3 + s.pot)
            if eq >= 0.52: return ActionCall() if s.can_act(ActionCall) else ActionCheck()
            if eq >= 0.45 and cost <= BIG_BLIND * 2: return ActionCall()
            if s.can_act(ActionFold): return ActionFold()
            return ActionCall()
        else:
            # SB or BB with option to act first
            if eq >= 0.58:
                self.opp.we_raised_preflop = True
                return self._try_raise(s, int(2.8 * BIG_BLIND))
            if eq >= 0.45:
                if random.random() < 0.60:
                    self.opp.we_raised_preflop = True
                    return self._try_raise(s, int(2.3 * BIG_BLIND))
                # Limp instead of fold
                if s.can_act(ActionCall): return ActionCall()
                if s.can_act(ActionCheck): return ActionCheck()
                return self._try_raise(s, int(2.2 * BIG_BLIND))
            # Weak hands: limp or fold (SB can limp cheaply)
            if eq >= 0.35 and s.can_act(ActionCall):
                if random.random() < 0.40: return ActionCall()  # limp some weak hands
            if s.can_act(ActionCheck): return ActionCheck()
            if s.can_act(ActionFold): return ActionFold()
            return ActionCall()

    # ══════════════════════════════════════════════════════════════
    # POSTFLOP — Full exploit arsenal
    # ══════════════════════════════════════════════════════════════

    def _postflop(self, s, gi, exploit, round_num):
        cat, eq = fast_strength(s.my_hand, s.board)
        cost = s.cost_to_call
        pot = s.pot
        is_river = s.street == 'river'
        is_turn = s.street == 'turn'
        is_flop = s.street == 'flop'
        pot_odds = cost / (pot + cost) if (pot + cost) > 0 else 0
        flush_board, straight_board, paired_board = board_is_scary(s.board)

        # ── FACING A BET ──────────────────────────────────────────
        if cost > 0:
            return self._face_bet(s, cat, eq, cost, pot, pot_odds,
                                  is_river, is_turn, is_flop,
                                  flush_board, straight_board, paired_board,
                                  exploit)

        # ── NOT FACING A BET ──────────────────────────────────────
        return self._no_bet(s, cat, eq, pot, is_river, is_turn, is_flop,
                            flush_board, straight_board, paired_board,
                            exploit)

    def _face_bet(self, s, cat, eq, cost, pot, pot_odds,
                  is_river, is_turn, is_flop,
                  flush_board, straight_board, paired_board, exploit):
        """Strategy when facing opponent's bet."""

        # ALWAYS: nuts/monster → raise for max value
        if cat == 'nuts':
            if exploit == 'trap' and not is_river:
                # Slow-play vs aggro — just call to keep them betting
                if random.random() < 0.60:
                    return ActionCall()
            if is_river:
                return self._allin(s)  # Go for max value on river
            return self._try_raise(s, int(pot * random.uniform(0.70, 1.2)))

        if cat == 'monster':
            if exploit == 'trap' and not is_river:
                if random.random() < 0.50:
                    return ActionCall()
            if random.random() < 0.45:
                return self._try_raise(s, int(pot * random.uniform(0.65, 1.0)))
            return ActionCall()

        # Check for all-in type bet
        is_huge_bet = cost >= s.my_chips * 0.35

        if is_huge_bet:
            # Only call all-in with strong+ and good equity
            if cat == 'strong' and eq > 0.60:
                return ActionCall()
            if cat in ('medium', 'weak', 'air'):
                return ActionFold()
            return ActionFold()

        # Strong hands — call, sometimes raise
        if cat == 'strong':
            if is_river:
                if eq > pot_odds + 0.08: return ActionCall()
                return ActionFold()
            if eq > pot_odds + 0.05:
                if exploit == 'passive_exploit' and random.random() < 0.30:
                    return self._try_raise(s, int(pot * 0.65))
                return ActionCall()
            return ActionFold()

        # Medium hands — careful calling
        if cat == 'medium':
            if is_river: return ActionFold()  # standard: fold medium on river
            if is_turn and cost > pot * 0.5: return ActionFold()
            if eq > pot_odds + 0.05 and cost <= pot * 0.40:
                return ActionCall()
            return ActionFold()

        # Weak/draws
        if cat == 'weak':
            if is_river or is_turn: return ActionFold()
            # Flop: call small bets with draws
            if eq > pot_odds and cost <= pot * 0.25:
                return ActionCall()
            # Semi-bluff raise on flop
            if is_flop and exploit in ('bluff_cannon', 'cbet_exploit') and random.random() < 0.15:
                return self._try_raise(s, int(pot * random.uniform(0.65, 0.90)))
            return ActionFold()

        # Air — fold unless we're bluffing
        return ActionFold()

    def _no_bet(self, s, cat, eq, pot, is_river, is_turn, is_flop,
                flush_board, straight_board, paired_board, exploit):
        """Strategy when checked to us (we have initiative)."""

        # NUTS/MONSTER: always bet for value
        if cat == 'nuts':
            if is_river:
                # Polarized sizing: overbet river with nuts
                return self._try_raise(s, int(pot * random.uniform(1.0, 1.5)))
            return self._try_raise(s, int(pot * random.uniform(0.70, 0.95)))

        if cat == 'monster':
            if exploit == 'trap':
                if not is_river and random.random() < 0.40:
                    return ActionCheck()  # Trap: check to let aggro opponent bet
            return self._try_raise(s, int(pot * random.uniform(0.60, 0.85)))

        # ── EXPLOIT: Bluff Cannon — fire 3 barrels on scary boards ──
        if exploit == 'bluff_cannon':
            if cat in ('air', 'weak'):
                if is_flop and random.random() < 0.70:
                    self.opp.we_bet_flop = True
                    return self._try_raise(s, int(pot * random.uniform(0.45, 0.65)))
                if is_turn and self.opp.we_bet_flop and random.random() < 0.55:
                    return self._try_raise(s, int(pot * random.uniform(0.55, 0.75)))
                if is_river and random.random() < 0.40:
                    # Big river bluff
                    return self._try_raise(s, int(pot * random.uniform(0.75, 1.2)))

        # ── EXPLOIT: C-bet exploit — always c-bet ────────────────
        if exploit == 'cbet_exploit' and is_flop and self.opp.we_raised_preflop:
            self.opp.we_bet_flop = True
            if cat in ('strong', 'medium'):
                return self._try_raise(s, int(pot * random.uniform(0.50, 0.67)))
            # Bluff c-bet
            if random.random() < 0.75:
                return self._try_raise(s, int(pot * random.uniform(0.35, 0.50)))

        # ── EXPLOIT: River bluff — big bet on river with air ─────
        if exploit == 'river_bluff' and is_river and cat in ('air', 'weak'):
            if flush_board or straight_board:
                # Represent the nuts on scary boards
                if random.random() < 0.55:
                    return self._try_raise(s, int(pot * random.uniform(0.80, 1.3)))

        # ── EXPLOIT: Passive exploit — thin value bet everything ─
        if exploit == 'passive_exploit':
            if cat == 'strong':
                return self._try_raise(s, int(pot * random.uniform(0.55, 0.80)))
            if cat == 'medium' and eq >= 0.50:
                return self._try_raise(s, int(pot * random.uniform(0.35, 0.55)))
            if cat in ('weak', 'air') and random.random() < 0.20:
                return self._try_raise(s, int(pot * random.uniform(0.40, 0.60)))

        # ── EXPLOIT: Value Town — bet strong only, never bluff ───
        if exploit == 'value_town':
            if cat == 'strong':
                return self._try_raise(s, int(pot * random.uniform(0.55, 0.80)))
            if cat == 'medium' and eq >= 0.55:
                return self._try_raise(s, int(pot * random.uniform(0.35, 0.50)))
            return ActionCheck() if s.can_act(ActionCheck) else ActionCall()

        # ── DEFAULT postflop betting ─────────────────────────────

        # Strong: value bet
        if cat == 'strong':
            return self._try_raise(s, int(pot * random.uniform(0.45, 0.70)))

        # Medium: sometimes bet, sometimes check
        if cat == 'medium':
            if eq >= 0.55:
                if random.random() < 0.50:
                    return self._try_raise(s, int(pot * random.uniform(0.30, 0.50)))
            return ActionCheck() if s.can_act(ActionCheck) else ActionCall()

        # C-bet with air when we were the preflop raiser
        if self.opp.we_raised_preflop and is_flop and cat in ('weak', 'air'):
            if random.random() < 0.45:
                self.opp.we_bet_flop = True
                return self._try_raise(s, int(pot * random.uniform(0.33, 0.50)))

        # Board texture bluff (scary boards)
        if cat in ('air', 'weak') and (flush_board or straight_board) and not is_river:
            if random.random() < 0.20:
                return self._try_raise(s, int(pot * random.uniform(0.50, 0.70)))

        return ActionCheck() if s.can_act(ActionCheck) else ActionCall()


# ═══════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    run_bot(Player(), parse_args())
