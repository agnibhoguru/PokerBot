'''
Antibot: The Exploit Architecture
Focus: Abusing auction mechanics & mathematical heuristics (Mathematical Paralysis)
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
# PREFLOP EVALUATION (Tight, value-oriented)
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
def hclass(cards):
    r1, r2 = RANK_VAL[cards[0][0]], RANK_VAL[cards[1][0]]
    hi, lo = max(r1, r2), min(r1, r2)
    if hi == lo: return RANK_ORDER[hi] + RANK_ORDER[lo]
    return RANK_ORDER[hi] + RANK_ORDER[lo] + ('s' if cards[0][1] == cards[1][1] else 'o')
def preflop_eq(cards): return PREFLOP_EQ.get(hclass(cards), 0.40)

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
    if cts == [4, 1]: return (7, [r for r,c in rc.items() if c==4][0])
    if cts == [3, 2]: return (6, [r for r,c in rc.items() if c==3][0])
    if is_flush: return (5,) + tuple(ranks)
    if is_straight: return (4, sh)
    if cts == [3, 1, 1]: return (3, [r for r,c in rc.items() if c==3][0])
    if cts == [2, 2, 1]:
        ps = sorted([r for r,c in rc.items() if c==2], reverse=True)
        return (2,) + tuple(ps)
    if cts == [2, 1, 1, 1]: return (1, [r for r,c in rc.items() if c==2][0])
    return (0,) + tuple(ranks)

def best_hand(hole, community):
    all_c = [(RANK_VAL[c[0]], c[1]) for c in hole + community]
    best = None
    for combo in itertools.combinations(all_c, 5):
        v = evaluate_five(list(combo))
        if best is None or v > best: best = v
    return best

# ═══════════════════════════════════════════════════════════════════
# BOT LOGIC
# ═══════════════════════════════════════════════════════════════════

class Player(BaseBot):

    def __init__(self):
        pass

    def on_hand_start(self, game_info: GameInfo, current_state: PokerState):
        pass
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
            return ActionCheck() if current_state.can_act(ActionCheck) else ActionFold()

    def _decide(self, gi, s):
        if s.street == 'auction': return self._auction(s)
        if s.street == 'pre-flop': return self._preflop(s)
        return self._postflop(s)

    # ── EXPLOIT 1: INFORMATION STARVATION (AUCTION ABUSE) ────────
    def _auction(self, s):
        # We ALWAYS bid massively. This guarantees we win the auction, ensuring the
        # opponent NEVER sees our card. Their heuristic (which relies on knowing
        # our card to adjust its risk) gets completely blinded.
        # We bid exactly enough to force a win against standard heuristics.
        
        # We bid 3x the max possible standard bid (pot * 2), capping at 30% of our stack
        # since it's second-price, we only pay their bid!
        return ActionBid(min(s.pot * 3, int(s.my_chips * 0.30)))

    # ── PREFLOP: TIGHT AGGRESSIVE ────────────────────────────────
    # We play tight and fast to build the pot early and guarantee we only
    # enter the exploit phase with mathematically sound hands.
    def _preflop(self, s):
        eq = preflop_eq(s.my_hand)
        cost = s.cost_to_call
        
        if cost > 40: # facing a large 3-bet
            if eq > 0.65: return self._try_raise(s, s.pot * 2 + cost)
            if eq > 0.58: return ActionCall()
            return ActionFold()
        
        if eq >= 0.60:
            return self._try_raise(s, cost + 50)
        if eq >= 0.54:
            return ActionCall()
            
        if s.can_act(ActionCheck): return ActionCheck()
        return ActionFold()

    # ── POSTFLOP: MATHEMATICAL PARALYSIS ─────────────────────────
    def _postflop(self, s):
        cost = s.cost_to_call
        pot = s.pot
        
        cat = best_hand(s.my_hand, s.board)[0] # 0: high card, 1: pair, 2: two pair, 3+: strong
        
        opp_cards = s.opp_revealed_cards
        if not opp_cards:
            # We didn't win the auction (very rare, means they shoved all-in on auction)
            if cost > pot * 0.5 and cat < 2: return ActionFold()
            if s.can_act(ActionCheck): return ActionCheck()
            return ActionCall()
            
        opp_card = opp_cards[0]
        opp_rank = RANK_VAL[opp_card[0]]
        board_ranks = [RANK_VAL[c[0]] for c in s.board]
        
        opp_missed = (opp_rank not in board_ranks) and (opp_rank < max(max(board_ranks), 10))

        # EXPLOIT 2: MATHEMATICAL PARALYSIS (The Massive Bluff)
        # If we know their card missed the board, and we are acting first (not facing a huge bet)
        # We fire an immediate 3x overbet.
        # Standard heuristic bots are mathematically programmed to fold medium/strong hands
        # (like top pair) when they have to call 1500 chips into a 500 pot.
        if opp_missed and cost == 0 and s.street == 'flop':
            if cat < 3: # We don't want to overbet our nuts, we want them to call!
                return self._try_raise(s, int(pot * 2.5))
                
        # EXPLOIT 3: FALSE WEAKNESS (The Check-Shove)
        # If we have a monster hand, we NEVER bet. We check, wait for them to probe (c-bet), 
        # and then shove their face in. Heuristics poorly handle check-raises.
        if cat >= 4: # Straight or better
            if cost == 0:
                return ActionCheck() # Trap!
            if cost > 0:
                return self._try_raise(s, s.opp_wager * 3 + pot) # SPRING THE TRAP

        # Standard reactive defensive logic to preserve stack if we didn't trigger exploits
        if cost > pot * 0.60:
            if cat >= 3: return ActionCall()
            return ActionFold()
            
        if cost > 0:
            if cat >= 2: return ActionCall()
            # If they bet small and their card missed, we might call to float
            if opp_missed and cost < pot * 0.3: return ActionCall()
            return ActionFold()
            
        # Give up / check down
        return ActionCheck() if s.can_act(ActionCheck) else ActionCall()

    def _try_raise(self, s, desired):
        if not s.can_act(ActionRaise):
            return ActionCall() if s.can_act(ActionCall) else ActionFold()
        mn, mx = s.raise_bounds
        amt = max(mn, min(int(desired), mx))
        if amt < mn: return ActionCall()
        return ActionRaise(amt)

if __name__ == '__main__':
    run_bot(Player(), parse_args())
