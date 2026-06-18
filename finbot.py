'''
IIT Pokerbots 2026 — v9 
=========================
v8 rank: #198. NPC48 log analysis revealed critical bug:
  When we see opponent's low card (4s) on a spade board,
  we BOOST aggression. But 4s = they have a flush!
  
v9 fixes:
  1. opp_card_danger(): checks if revealed card gives opponent
     flush, straight, pair, etc. on the current board
  2. When their card is DANGEROUS → fold/check, don't attack
  3. When their card is SAFE → attack hard
  4. Never call all-in with one pair on scary boards
  5. Auction: aggressive bids (v8 level)
'''

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import random
import itertools
import zlib
import base64
import json
from collections import defaultdict
import itertools
from collections import defaultdict

STARTING_STACK = 5000
BIG_BLIND = 20
SMALL_BLIND = 10
RANK_ORDER = "23456789TJQKA"
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}
FULL_DECK = [r + s for r in RANK_ORDER for s in "shdc"]

# ═══════════════════════════════════════════════════════════════════
# CFR STRATEGY AND BUCKETS
# ═══════════════════════════════════════════════════════════════════
STRATEGY_B64 = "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"

NUM_B = 10
BOUNDS = [0.0, 0.15, 0.25, 0.35, 0.45, 0.50, 0.55, 0.65, 0.75, 0.85, 1.01]
def eq2b(eq):
    for i in range(NUM_B):
        if eq < BOUNDS[i+1]: return i
    return NUM_B - 1


# ═══════════════════════════════════════════════════════════════════
# HAND EVALUATION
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


# ═══════════════════════════════════════════════════════════════════
# OPPONENT CARD DANGER — THE KEY v9 INNOVATION
# ═══════════════════════════════════════════════════════════════════

def opp_card_danger(opp_card, board):
    '''
    Evaluate how DANGEROUS the opponent's revealed card is 
    given the current board.
    
    Returns: ('safe', 'draw', 'made', 'scary')
      safe:  their card doesn't connect with board at all
      draw:  their card gives them a flush draw or straight draw
      made:  their card pairs the board (top pair, etc)
      scary: their card completes a flush or straight on the board
    '''
    if not opp_card or not board:
        return 'unknown'

    opp_rank = RANK_VAL[opp_card[0]]
    opp_suit = opp_card[1]
    
    board_ranks = [RANK_VAL[c[0]] for c in board]
    board_suits = [c[1] for c in board]
    max_board = max(board_ranks)
    
    # Count suits on board
    suit_counts = defaultdict(int)
    for s in board_suits: suit_counts[s] += 1
    
    # ── FLUSH CHECK ───────────────────────────────────────────────
    # If board has 3+ of opponent's suit → they have flush draw or made flush
    opp_suit_on_board = suit_counts.get(opp_suit, 0)
    if opp_suit_on_board >= 4:
        return 'scary'  # 4+ same suit + their card = MADE FLUSH
    if opp_suit_on_board >= 3:
        return 'scary'  # 3 on board + their card = flush draw (4 to flush)
    if opp_suit_on_board >= 2 and len(board) >= 4:
        return 'draw'   # 2 on board + their card on turn/river
    
    # ── STRAIGHT CHECK ────────────────────────────────────────────
    all_ranks = sorted(set(board_ranks + [opp_rank]))
    for i in range(len(all_ranks)):
        window = [r for r in all_ranks if all_ranks[i] <= r <= all_ranks[i] + 4]
        if len(window) >= 5:
            return 'scary'  # made straight
        if len(window) >= 4 and opp_rank in range(all_ranks[i], all_ranks[i] + 5):
            return 'draw'  # OESD with their card
    # Wheel check
    if opp_rank <= 3 or opp_rank == 12:
        wheel_ranks = [r for r in all_ranks if r <= 3 or r == 12]
        if len(wheel_ranks) >= 4:
            return 'draw'
    
    # ── PAIR CHECK ────────────────────────────────────────────────
    if opp_rank in board_ranks:
        if opp_rank == max_board:
            return 'made'  # top pair
        return 'draw'  # middle/bottom pair (dangerous but not lethal)
    
    # ── HIGH CARD CHECK ───────────────────────────────────────────
    if opp_rank >= 10:  # J, Q, K, A
        return 'draw'  # overcards = potential
    
    return 'safe'


# ═══════════════════════════════════════════════════════════════════
# FAST HAND STRENGTH
# ═══════════════════════════════════════════════════════════════════

def fast_strength(hole, board):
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
        brc2 = defaultdict(int)
        for r in br: brc2[r] += 1
        if any(v >= 3 for v in brc2.values()):
            best_kicker = max(h0, h1)
            if best_kicker >= 12: return ('strong', 0.65)
            if best_kicker >= 11: return ('medium', 0.55)
            if best_kicker >= 9: return ('medium', 0.48)
            return ('weak', 0.35)
        return ('strong', 0.68)
    if cat == 2:
        board_ranks = [RANK_VAL[c[0]] for c in board]
        board_paired = any(board_ranks.count(r) >= 2 for r in board_ranks)
        
        if board_paired:
            matched = h0 if h0 in board_set else (h1 if h1 in board_set else -1)
            if matched != -1:
                if matched >= max_board - 1: return ('strong', 0.62)
                if matched >= 9: return ('medium', 0.48)
                return ('weak', 0.35)  # Bottom pair on a paired board is very weak
        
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

    # High card — draws only on flop/turn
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


# ═══════════════════════════════════════════════════════════════════
# MC EQUITY (20 sims — only for close spots)
# ═══════════════════════════════════════════════════════════════════

def mc_equity(hole, board, known_opp=None, n=20):
    dead = set(hole) | set(board)
    kl = []
    if known_opp:
        kl = known_opp if isinstance(known_opp, list) else [known_opp]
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
# PREFLOP TABLE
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
# MAIN BOT
# ═══════════════════════════════════════════════════════════════════

class Player(BaseBot):

    def __init__(self):
        self.i_raised_preflop = False
        self.i_cbet_flop = False
        self.streets_called = 0
        self.strategy = {}
        if STRATEGY_B64:
            try:
                data = zlib.decompress(base64.b64decode(STRATEGY_B64))
                self.strategy = json.loads(data.decode())
            except Exception:
                pass

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState):
        self.i_raised_preflop = False
        self.i_cbet_flop = False
        self.streets_called = 0

    def on_hand_end(self, game_info: GameInfo, current_state: PokerState):
        pass

    def get_move(self, game_info: GameInfo, current_state: PokerState):
        try:
            move = self._decide(game_info, current_state)
            if isinstance(move, ActionCheck) and not current_state.can_act(ActionCheck):
                return ActionCall() if current_state.can_act(ActionCall) else ActionFold()
            if isinstance(move, ActionCall) and not current_state.can_act(ActionCall):
                return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()
            if isinstance(move, ActionRaise) and not current_state.can_act(ActionRaise):
                return ActionCall() if current_state.can_act(ActionCall) else ActionFold()
            return move
        except Exception:
            if current_state.can_act(ActionCheck): return ActionCheck()
            if current_state.can_act(ActionCall): return ActionCall()
            return ActionFold()

    def _decide(self, gi, s):
        if s.street == 'auction': return self._auction(s)
        if s.street == 'pre-flop':
            cfr_act = self._cfr_action(s)
            if cfr_act is not None: return cfr_act
            return self._preflop(s)
        return self._postflop(s, gi)

    # ══════════════════════════════════════════════════════════════
    # AUCTION — bid high (second-price: we pay their bid)
    # ══════════════════════════════════════════════════════════════


    def _get_cfr_seq(self, s):
        if s.street == 'pre-flop':
            if not s.is_bb: # SB acts first
                if s.my_wager == 10 and s.opp_wager == 20: return ""
                if s.my_wager > 10 and s.opp_wager > 20: return "br"
                return ""
            else: # BB
                if s.my_wager == 20:
                    if s.opp_wager == 20: return "x"
                    if s.opp_wager > 20: return "B" if s.opp_wager >= 60 else "b"
                return ""
        return ""

    def _cfr_action(self, s):
        if not self.strategy or s.street != 'pre-flop': return None
        bkt = eq2b(preflop_eq(s.my_hand))
        actor_idx = 0 if not s.is_bb else 1
        seq = self._get_cfr_seq(s)
        key = f"0:{bkt}:{seq}:{actor_idx}"
        strat = self.strategy.get(key)
        if not strat: return None

        r = random.random(); cum = 0.0; chosen = len(strat)-1
        for i, p in enumerate(strat):
            cum += p
            if r < cum: chosen = i; break

        if seq in ("", "x"): amap = ['x', 'b', 'B']
        elif seq in ("b", "B", "xb", "xB"): amap = ['f', 'c', 'r']
        elif seq in ("br", "Br", "xbr", "xBr"): amap = ['f', 'c']
        else: return None

        char = amap[chosen]

        if char == 'f': return ActionFold()
        if char == 'c': return ActionCall()
        if char == 'x': 
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionCall()
        
        pot = s.pot
        if char == 'b': return self._try_raise(s, pot // 2 + s.my_wager)
        if char == 'B': return self._try_raise(s, pot + s.my_wager)
        if char == 'r': return self._try_raise(s, s.opp_wager * 2 + s.my_wager)
        return None

    def _auction(self, s):
        pot = max(s.pot, 40)
        cat, eq = fast_strength(s.my_hand, s.board)
        if cat in ('medium', 'weak', 'air'):
            bid = int(pot * random.uniform(0.5, 0.9))
        elif cat == 'strong':
            bid = int(pot * random.uniform(0.3, 0.6))
        else:
            bid = int(pot * random.uniform(0.2, 0.4))
        bid = max(30, bid)
        bid = min(bid, s.my_chips // 5)
        return ActionBid(bid)

    # ══════════════════════════════════════════════════════════════
    # PREFLOP
    # ══════════════════════════════════════════════════════════════

    def _preflop(self, s):
        eq = preflop_eq(s.my_hand)
        cost = s.cost_to_call
        facing_raise = cost > SMALL_BLIND or (cost > 0 and s.is_bb)

        if facing_raise:
            if s.pot > 300:  # 4-bet+
                if eq >= 0.82: return self._try_raise(s, s.my_chips)
                if eq >= 0.65: return ActionCall()
                return ActionFold()
            if eq >= 0.67: return self._try_raise(s, cost * 3 + s.pot)
            if eq >= 0.58:
                if random.random() < 0.35: return self._try_raise(s, cost * 3 + s.pot)
                return ActionCall()
            if eq >= 0.50: return ActionCall()
            return ActionFold()
        else:
            if eq >= 0.67:
                self.i_raised_preflop = True
                return self._try_raise(s, int(3 * BIG_BLIND))
            if eq >= 0.55:
                self.i_raised_preflop = True
                return self._try_raise(s, int(2.5 * BIG_BLIND))
            if eq >= 0.50:
                if random.random() < 0.70:
                    self.i_raised_preflop = True
                    return self._try_raise(s, int(2.3 * BIG_BLIND))
                if s.can_act(ActionCheck): return ActionCheck()
                if s.can_act(ActionCall): return ActionCall()
                return ActionFold()
            if eq >= 0.45:
                if random.random() < 0.25:
                    self.i_raised_preflop = True
                    return self._try_raise(s, int(2.2 * BIG_BLIND))
                if s.can_act(ActionCheck): return ActionCheck()
                return ActionFold()
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()

    # ══════════════════════════════════════════════════════════════
    # POSTFLOP — with opponent card danger analysis
    # ══════════════════════════════════════════════════════════════

    def _postflop(self, s, gi):
        opp_cards = s.opp_revealed_cards if s.opp_revealed_cards else None
        cost = s.cost_to_call
        pot = s.pot
        pot_odds = cost / (pot + cost) if (pot + cost) > 0 else 0
        is_river = s.street == 'river'
        is_turn = s.street == 'turn'

        cat, eq = fast_strength(s.my_hand, s.board)

        # ══════════════════════════════════════════════════════════
        # THE KEY v9 INNOVATION: opponent card danger analysis
        # ══════════════════════════════════════════════════════════
        danger = 'unknown'
        if opp_cards and len(opp_cards) > 0:
            danger = opp_card_danger(opp_cards[0], s.board)
            
            if danger == 'scary':
                # Opponent likely has flush/straight/strong made hand
                # DOWNGRADE everything unless we have nuts
                if cat == 'strong': cat = 'medium'; eq = max(eq - 0.12, 0.20)
                if cat == 'medium': cat = 'weak'; eq = max(eq - 0.12, 0.15)
                if cat == 'weak': cat = 'air'; eq = max(eq - 0.10, 0.10)
            elif danger == 'made':
                # Opponent has at least a pair — be cautious
                if cat == 'medium': eq = max(eq - 0.08, 0.20)
                if cat == 'weak': cat = 'air'; eq = max(eq - 0.08, 0.12)
            elif danger == 'draw':
                # Opponent has draws — moderate caution
                if cat == 'medium' and is_river: eq = max(eq - 0.05, 0.20)
            elif danger == 'safe':
                # Opponent's card doesn't connect — ATTACK
                if cat == 'medium' and cost == 0: cat = 'strong'; eq = min(eq + 0.08, 0.85)
                if cat == 'strong' and cost == 0: eq = min(eq + 0.05, 0.90)

        # ── SPR check: never call all-in with one pair on scary boards ─
        spr = min(s.my_chips, s.opp_chips) / max(pot, 1)
        
        # Board scariness (independent of opponent card info)
        board_suits = defaultdict(int)
        for c in s.board: board_suits[c[1]] += 1
        flush_board = max(board_suits.values()) >= 3 if board_suits else False
        
        board_ranks_c = defaultdict(int)
        for c in s.board: board_ranks_c[RANK_VAL[c[0]]] += 1
        double_paired = sum(1 for v in board_ranks_c.values() if v >= 2) >= 2
        any_paired = any(v >= 2 for v in board_ranks_c.values())
        
        is_scary_board = flush_board or double_paired
        
        b_unique = sorted(set(board_ranks_c.keys()))
        for i in range(len(b_unique)):
            w2 = [r for r in b_unique if b_unique[i] <= r <= b_unique[i]+4]
            if len(w2) >= 4: is_scary_board = True; break

        if cost > 0 and cost >= s.my_chips * 0.4:  # facing huge bet / near all-in
            if cat not in ('nuts', 'monster'):
                if danger in ('scary', 'made'):
                    return ActionFold()
                if is_scary_board and cat in ('strong', 'medium', 'weak', 'air'):
                    return ActionFold()  # fold one/two pair on flush/paired boards vs huge bets
                if cat in ('weak', 'air', 'medium'):
                    return ActionFold()
        
        # Even moderate bets on scary boards with medium hands → fold
        if cost > 0 and is_scary_board and cat == 'medium' and is_river:
            return ActionFold()
        if cost > 0 and double_paired and cat in ('strong', 'medium') and cost > pot * 0.6:
            # Double paired board + big bet = opponent likely has full house
            if cat != 'monster' and cat != 'nuts':
                return ActionFold()

        # ── C-BET flop ────────────────────────────────────────────
        if self.i_raised_preflop and s.street == 'flop' and cost == 0:
            if cat in ('nuts', 'monster', 'strong'):
                self.i_cbet_flop = True
                return self._try_raise(s, int(pot * random.uniform(0.50, 0.67)))
            if cat == 'medium':
                self.i_cbet_flop = True
                return self._try_raise(s, int(pot * random.uniform(0.33, 0.50)))
            if random.random() < 0.30:
                self.i_cbet_flop = True
                return self._try_raise(s, int(pot * random.uniform(0.30, 0.42)))
            return ActionCheck() if s.can_act(ActionCheck) else ActionCall()

        # ── Double barrel turn ────────────────────────────────────
        if self.i_cbet_flop and s.street == 'turn' and cost == 0:
            if cat in ('nuts', 'monster', 'strong'):
                return self._try_raise(s, int(pot * random.uniform(0.55, 0.72)))
            if cat == 'medium' and eq >= 0.55:
                return self._try_raise(s, int(pot * random.uniform(0.40, 0.55)))
            if random.random() < 0.12:
                return self._try_raise(s, int(pot * random.uniform(0.45, 0.58)))

        # ── FACING A BET ──────────────────────────────────────────
        if cost > 0:
            self.streets_called += 1

            if cat in ('nuts', 'monster'):
                if cost > s.my_chips * 0.3:
                    if cat == 'nuts':
                        return self._try_raise(s, int(pot * random.uniform(0.65, 1.0)))
                    return ActionCall()
                if random.random() < 0.55:
                    return self._try_raise(s, int(pot * random.uniform(0.65, 1.0)))
                return ActionCall()

            if cat == 'strong':
                if is_river:
                    if eq > pot_odds + 0.10: return ActionCall()
                    return ActionFold()
                if is_turn and self.streets_called >= 2:
                    if eq > pot_odds + 0.08: return ActionCall()
                    return ActionFold()
                if eq > pot_odds + 0.05:
                    return ActionCall()
                return ActionFold()

            if cat == 'medium':
                if is_river: return ActionFold()
                if is_turn and self.streets_called >= 1: return ActionFold()
                if eq > pot_odds + 0.05 and cost <= pot * 0.40:
                    return ActionCall()
                return ActionFold()

            if cat == 'weak':
                if is_river or is_turn: return ActionFold()
                if self.streets_called >= 2: return ActionFold()
                if eq > pot_odds and cost <= pot * 0.25:
                    return ActionCall()
                return ActionFold()

            return ActionFold()

        # ── NOT FACING A BET ──────────────────────────────────────
        else:
            if cat == 'nuts':
                return self._try_raise(s, int(pot * random.uniform(0.75, 1.15)))
            if cat == 'monster':
                return self._try_raise(s, int(pot * random.uniform(0.60, 0.90)))
            if cat == 'strong':
                return self._try_raise(s, int(pot * random.uniform(0.40, 0.62)))
            if cat == 'medium':
                if eq >= 0.55:
                    return self._try_raise(s, int(pot * random.uniform(0.30, 0.50)))
                if is_river and eq >= 0.50 and random.random() < 0.35:
                    return self._try_raise(s, int(pot * random.uniform(0.28, 0.42)))
                return ActionCheck() if s.can_act(ActionCheck) else ActionCall()
            if random.random() < 0.10:
                return self._try_raise(s, int(pot * random.uniform(0.40, 0.58)))
            return ActionCheck() if s.can_act(ActionCheck) else ActionCall()

    def _try_raise(self, s, desired):
        if not s.can_act(ActionRaise):
            if s.can_act(ActionCall): return ActionCall()
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionFold()
        mn, mx = s.raise_bounds
        amt = max(mn, min(int(desired), mx))
        return ActionRaise(amt)


if __name__ == '__main__':
    run_bot(Player(), parse_args())
