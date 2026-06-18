'''
Notato Bot (Replication)
As reverse-engineered from game logs against Flushed.
Strategy:
- Preflop: Fold < 0.42, mix 0.42-0.51, raise > 0.51 with random amount (65-143).
- Auction: Random low bids (0-50).
- Postflop: Massive scaling overbets (Flop: ~0.7-1.35x, Turn: ~1.8-2.6x, River: ~2.0-3.5x).
'''

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import random
import eval7

RANK_ORDER = "23456789TJQKA"
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}

def mc_equity(hole, board, iterations=100):
    try:
        hole_cards = [eval7.Card(c) for c in hole]
        board_cards = [eval7.Card(c) for c in board]
    except Exception:
        return 0.5
    deck = eval7.Deck()
    for c in hole_cards + board_cards:
        try:
            deck.cards.remove(c)
        except ValueError:
            pass
    wins = 0
    for _ in range(iterations):
        deck.shuffle()
        rem = 5 - len(board_cards)
        draw = deck.cards[:rem + 2]
        opp = draw[:2]
        comm = board_cards + draw[2:]
        my_s = eval7.evaluate(hole_cards + comm)
        op_s = eval7.evaluate(opp + comm)
        if my_s > op_s: wins += 1
        elif my_s == op_s: wins += 0.5
    return wins / iterations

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
    "54o":.418,"53o":.392,"52o":.368,
    "43o":.382,"42o":.358,"32o":.348,
}

def hclass(c):
    r1, r2 = RANK_VAL[c[0][0]], RANK_VAL[c[1][0]]
    hi, lo = max(r1, r2), min(r1, r2)
    s1, s2 = c[0][1], c[1][1]
    if hi == lo: return RANK_ORDER[hi] + RANK_ORDER[lo]
    return RANK_ORDER[hi] + RANK_ORDER[lo] + ('s' if s1 == s2 else 'o')

def eq(c): return PREFLOP_EQ.get(hclass(c), 0.40)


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
            
            # Master Legality Guard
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
        if s.street == 'auction':
            # Notato frequently bids random low amounts (0-50) representing small chunks of pot
            b = random.randint(0, min(50, s.my_chips))
            return ActionBid(b)
            
        if s.street == 'pre-flop':
            e = eq(s.my_hand)
            cost = s.cost_to_call
            
            if cost > 40: # facing raise
                if e > 0.60: return ActionCall()
                return ActionFold()
            
            if e < 0.42:
                return ActionFold() if s.can_act(ActionFold) and cost > 0 else ActionCheck()
            elif e < 0.51:
                # Randomize fold / call to balance
                if random.random() < 0.5:
                    return ActionFold() if cost > 0 else ActionCheck()
                else:
                    return ActionCall() if cost > 0 else ActionCheck()
            else:
                # Raise random integer between 65 and 143
                return self._try_raise(s, random.randint(65, 143))

        # POST-FLOP: Scalling overbets
        pot = s.pot
        cost = s.cost_to_call
        
        # Calculate Monte Carlo Equity (simulate Claude bot's expected hand strength)
        mc_eq = mc_equity(s.my_hand, s.board, iterations=150)
        
        # If the opponent donks or check-raises a massive amount
        if cost > pot * 0.7:
            if mc_eq < 0.75:
                return ActionFold()
            elif s.can_act(ActionCall):
                return ActionCall()
            
        if s.can_act(ActionRaise):
            # Only fire the massive scaling overbets if MC equity is strong enough
            if mc_eq > 0.60:
                multiplier = 0
                if s.street == 'flop': multiplier = random.uniform(0.7, 1.35)
                elif s.street == 'turn': multiplier = random.uniform(1.8, 2.6)
                elif s.street == 'river': multiplier = random.uniform(2.0, 3.5)
                
                desired_bet = int(pot * multiplier)
                
                # 80% chance to just lead the massive bet
                if random.random() < 0.8:
                    return self._try_raise(s, s.my_wager + desired_bet)
                
        if s.can_act(ActionCall) and cost <= pot * 0.7:
            if mc_eq > 0.45:
                return ActionCall()
            
        return ActionCheck() if s.can_act(ActionCheck) else ActionFold()

    def _try_raise(self, s, desired):
        if not s.can_act(ActionRaise):
            return ActionCall() if s.can_act(ActionCall) else ActionFold()
        mn, mx = s.raise_bounds
        amt = max(mn, min(int(desired), mx))
        if amt < mn: return ActionCall()
        return ActionRaise(amt)

if __name__ == '__main__':
    run_bot(Player(), parse_args())
