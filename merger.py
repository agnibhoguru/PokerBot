import sys, re

with open("finbot.py", "r", encoding="utf-8") as f:
    finbot_orig = f.read()

with open("currentbot (1).py", "r", encoding="utf-8") as f:
    currentbot = f.read()

match = re.search(r'STRATEGY_B64\s*=\s*\"[^\"]+\"', finbot_orig)
strategy_b64_str = match.group(0)

currentbot = currentbot.replace('import random', 'import random\nimport itertools\nimport zlib\nimport base64\nimport json\nfrom collections import defaultdict')

constants_end = currentbot.find('RANK_VAL =')
constants_end = currentbot.find('\n', currentbot.find('\n', currentbot.find('\n', constants_end) + 1) + 1)

bucket_logic = '''
# ═══════════════════════════════════════════════════════════════════
# CFR STRATEGY AND BUCKETS
# ═══════════════════════════════════════════════════════════════════
''' + strategy_b64_str + '''

NUM_B = 10
BOUNDS = [0.0, 0.15, 0.25, 0.35, 0.45, 0.50, 0.55, 0.65, 0.75, 0.85, 1.01]
def eq2b(eq):
    for i in range(NUM_B):
        if eq < BOUNDS[i+1]: return i
    return NUM_B - 1
'''
currentbot = currentbot[:constants_end] + bucket_logic + currentbot[constants_end:]

init_orig = '''    def __init__(self):
        self.i_raised_preflop = False
        self.i_cbet_flop = False
        self.streets_called = 0'''

init_new = '''    def __init__(self):
        self.i_raised_preflop = False
        self.i_cbet_flop = False
        self.streets_called = 0
        self.strategy = {}
        if STRATEGY_B64:
            try:
                data = zlib.decompress(base64.b64decode(STRATEGY_B64))
                self.strategy = json.loads(data.decode())
            except Exception:
                pass'''
currentbot = currentbot.replace(init_orig, init_new)

get_move_orig = '''    def get_move(self, game_info: GameInfo, current_state: PokerState):
        try:
            return self._decide(game_info, current_state)
        except Exception:
            if current_state.can_act(ActionCheck): return ActionCheck()
            if current_state.can_act(ActionCall): return ActionCall()
            return ActionFold()'''

get_move_new = '''    def get_move(self, game_info: GameInfo, current_state: PokerState):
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
            return ActionFold()'''
currentbot = currentbot.replace(get_move_orig, get_move_new)

decide_orig = '''    def _decide(self, gi, s):
        if s.street == 'auction': return self._auction(s)
        if s.street == 'pre-flop': return self._preflop(s)
        return self._postflop(s, gi)'''

decide_new = '''    def _decide(self, gi, s):
        if s.street == 'auction': return self._auction(s)
        if s.street == 'pre-flop':
            cfr_act = self._cfr_action(s)
            if cfr_act is not None: return cfr_act
            return self._preflop(s)
        return self._postflop(s, gi)'''
currentbot = currentbot.replace(decide_orig, decide_new)

cfr_methods = '''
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
'''
currentbot = currentbot.replace('    def _auction(self, s):', cfr_methods + '\n    def _auction(self, s):')

with open("finbot_merged.py", "w", encoding="utf-8") as f:
    f.write(currentbot)
print("Merge successful.")
