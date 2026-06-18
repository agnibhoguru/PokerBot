'''
Shovebot: The 75% Shove Exploit
As requested by the user:
- Fold the bottom 25% of hands pre-flop
- Win the auction by bidding higher than opponents typically bid
- Go all-in unconditionally post-flop with the remaining 75% of hands
'''

from pkbot.actions import ActionFold, ActionCall, ActionCheck, ActionRaise, ActionBid
from pkbot.states import GameInfo, PokerState
from pkbot.base import BaseBot
from pkbot.runner import parse_args, run_bot

import random

RANK_ORDER = "23456789TJQKA"
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}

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
            # Guarantee a win on the auction. Opponents rarely bid over 150 early.
            # We bid 250, but because this is second-price sealed bid, we only pay
            # whatever the opponent bid, so it's a completely safe overbid without 
            # ruining our actual chip stack!
            bid = min(s.my_chips, 250)
            return ActionBid(bid)
            
        if s.street == 'pre-flop':
            eq = preflop_eq(s.my_hand)
            # The bottom 25% of absolute hands have preflop equity ~< 0.41
            if eq < 0.41:
                return ActionFold()
                
            # For the top 75%, we want to reach the auction and the flop to SHOVE.
            # We call any preflop raises. We don't want to shove preflop because
            # we want to exploit post-flop pot odds.
            return ActionCall() if s.can_act(ActionCall) else ActionCheck()

        # POST-FLOP: The 75% All-in Shove
        # If we reach here, we are in our top 75% starting hands, we just won the
        # auction, and we now shove our entire stack into the opponent's face to
        # force them to make an impossible decision.
        
        if s.can_act(ActionRaise):
            mn, mx = s.raise_bounds
            return ActionRaise(mx) # MAXIMUM OVERDRIVE (All-In)
            
        # If we can't raise (already all-in or opponent all-in), just call.
        if s.can_act(ActionCall): return ActionCall()
        
        return ActionCheck()


if __name__ == '__main__':
    run_bot(Player(), parse_args())
