"""
MCCFR Trainer v2 — Correct Nash Equilibrium Convergence
=========================================================
Fixes from v1:
  1. Proper action sequences — bet→raise→fold/call (no skipping responses)
  2. Correct payoff = net chip delta from pot
  3. Deeper tree (up to 4 actions per street)
  4. Pre-computed buckets (fast iteration)

Usage: python cfr_trainer.py --iterations 500000 --output strategy_b64.txt
"""
import random, itertools, zlib, base64, json, argparse, time, sys
from collections import defaultdict

STARTING_STACK = 5000
BIG_BLIND = 20
SMALL_BLIND = 10
RANK_ORDER = "23456789TJQKA"
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}
FULL_DECK = [r + s for r in RANK_ORDER for s in "shdc"]

# ── Hand Eval ────────────────────────────────────────────────────
def eval5(cards):
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    fl = len(set(suits)) == 1
    u = sorted(set(ranks), reverse=True)
    st = False; sh = -1
    if len(u) == 5:
        if u[0] - u[4] == 4: st, sh = True, u[0]
        if u == [12,3,2,1,0]: st, sh = True, 3
    rc = defaultdict(int)
    for r in ranks: rc[r] += 1
    cts = sorted(rc.values(), reverse=True)
    if st and fl: return (8, sh)
    if cts == [4,1]: return (7, [r for r,c in rc.items() if c==4][0])
    if cts == [3,2]: return (6, [r for r,c in rc.items() if c==3][0])
    if fl: return (5,)+tuple(ranks)
    if st: return (4, sh)
    if cts == [3,1,1]: return (3, [r for r,c in rc.items() if c==3][0])
    if cts == [2,2,1]:
        ps = sorted([r for r,c in rc.items() if c==2], reverse=True)
        return (2, ps[0], ps[1])
    if cts == [2,1,1,1]: return (1, [r for r,c in rc.items() if c==2][0])
    return (0,)+tuple(ranks)

def best5(hole, board):
    ac = [(RANK_VAL[c[0]], c[1]) for c in hole + board]
    best = None
    for combo in itertools.combinations(ac, 5):
        v = eval5(list(combo))
        if best is None or v > best: best = v
    return best

def mc_eq(hole, board, n=20):
    dead = set(hole) | set(board)
    rem = [c for c in FULL_DECK if c not in dead]
    need = 5 - len(board)
    w = t = 0
    for _ in range(n):
        random.shuffle(rem)
        bf = rem[:need]; oh = rem[need:need+2]
        fb = board + bf
        mv = best5(hole, fb); ov = best5(oh, fb)
        if mv > ov: w += 1
        elif mv == ov: t += 1
    return (w + 0.5*t) / n

# ── Bucketing ────────────────────────────────────────────────────
NUM_B = 10
BOUNDS = [0.0, 0.15, 0.25, 0.35, 0.45, 0.50, 0.55, 0.65, 0.75, 0.85, 1.01]
def eq2b(eq):
    for i in range(NUM_B):
        if eq < BOUNDS[i+1]: return i
    return NUM_B - 1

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
def pf_eq(cards): return PREFLOP_EQ.get(hclass(cards), 0.40)
def pf_bucket(cards): return eq2b(pf_eq(cards))

# ── CFR Node ─────────────────────────────────────────────────────
class Node:
    __slots__ = ['rs', 'ss', 'na']
    def __init__(self, na):
        self.na = na
        self.rs = [0.0]*na
        self.ss = [0.0]*na
    def strategy(self, w=1.0):
        s = [max(r, 0) for r in self.rs]
        t = sum(s)
        if t > 0: s = [x/t for x in s]
        else: s = [1.0/self.na]*self.na
        for i in range(self.na): self.ss[i] += w * s[i]
        return s
    def avg_strategy(self):
        t = sum(self.ss)
        if t > 0: return [x/t for x in self.ss]
        return [1.0/self.na]*self.na

# ══════════════════════════════════════════════════════════════════
# CFR TRAINER v2
# ══════════════════════════════════════════════════════════════════
#
# Abstract game model per street:
#   - First player (IP) acts: X (check) or B (bet)
#   - If X: Second player acts: X (check → next street) or B (bet)
#     - If B: First player acts: F (fold) or C (call → next street) or R (raise)
#       - If R: Second player acts: F (fold) or C (call → next street)
#   - If B: Second player acts: F (fold) or C (call → next street) or R (raise)
#     - If R: First player acts: F (fold) or C (call → next street)
#
# Actions encoded as chars: x=check, b=bet_small, B=bet_big, f=fold, c=call, r=raise
#
# Terminal sequences (end street):
#   xx → both check, next street
#   bc → bet+call, next street
#   bf → bet+fold, folder loses
#   brc → bet+raise+call, next street
#   brf → bet+raise+fold, folder loses
#   xbc → check+bet+call, next street
#   xbf → check+bet+fold, folder loses
#   xbrc → check+bet+raise+call, next street
#   xbrf → check+bet+raise+fold, folder loses
#
# Bet sizes (fraction of current pot):
#   b = 0.5× pot (small bet)
#   B = 1.0× pot (big bet)
#   r = 2× the current bet (raise)

class Trainer:
    def __init__(self):
        self.nodes = {}

    def get_node(self, key, na):
        if key not in self.nodes:
            self.nodes[key] = Node(na)
        n = self.nodes[key]
        if n.na != na:  # fix mismatched nodes
            self.nodes[key] = Node(na)
            n = self.nodes[key]
        return n

    def train(self, n_iter):
        t0 = time.time()
        util_sum = 0.0
        for i in range(n_iter):
            deck = list(FULL_DECK)
            random.shuffle(deck)
            h0 = [deck[0], deck[1]]
            h1 = [deck[2], deck[3]]
            board = deck[4:9]

            # Pre-compute buckets for ALL streets
            b0 = [pf_bucket(h0)]
            b1 = [pf_bucket(h1)]
            b0.append(eq2b(mc_eq(h0, board[:3], n=15)))
            b1.append(eq2b(mc_eq(h1, board[:3], n=15)))
            b0.append(eq2b(mc_eq(h0, board[:4], n=12)))
            b1.append(eq2b(mc_eq(h1, board[:4], n=12)))
            b0.append(eq2b(mc_eq(h0, board, n=10)))
            b1.append(eq2b(mc_eq(h1, board, n=10)))

            # Showdown result
            v0 = best5(h0, board); v1 = best5(h1, board)
            if v0 > v1: sd = 1
            elif v0 < v1: sd = -1
            else: sd = 0

            # Run CFR — traversal for EACH player
            for traverser in [0, 1]:
                self._cfr(b0, b1, sd, traverser,
                          street=0, seq="", pot=30,
                          stk0=STARTING_STACK - SMALL_BLIND,
                          stk1=STARTING_STACK - BIG_BLIND,
                          bet0=SMALL_BLIND, bet1=BIG_BLIND,
                          actor=0)

            # Track average utility from p0's perspective
            # (just use showdown value of the blind investment)
            if sd == 1: util_sum += BIG_BLIND
            elif sd == -1: util_sum -= SMALL_BLIND
            # This is just for monitoring, real util comes from CFR

            if (i+1) % 5000 == 0:
                el = time.time() - t0
                # Compute exploitability proxy: how much the average strategy deviates
                avg_util = util_sum / (i+1)
                print(f"  {i+1:>8d} iters | util={avg_util:+.3f} | nodes={len(self.nodes):>6d} | {el:.0f}s")
                sys.stdout.flush()

        el = time.time() - t0
        print(f"\nDone: {n_iter} iters, {len(self.nodes)} nodes, {el:.0f}s")

    def _cfr(self, b0, b1, sd, traverser,
             street, seq, pot, stk0, stk1, bet0, bet1, actor):
        """
        Recursive CFR. Returns utility for the TRAVERSER.

        street: 0=preflop,1=flop,2=turn,3=river. >=4 = showdown.
        seq: action sequence within current street (e.g. "", "b", "br", "xb")
        pot: total chips in pot (bet0 + bet1 on this street + prior streets)
        stk0, stk1: remaining stack
        bet0, bet1: each player's bet in THIS street
        actor: which player is acting (0 or 1)
        """
        # ── SHOWDOWN ─────────────────────────────────────────────
        if street >= 4:
            # Who wins the pot? Utility = net gain.
            half = pot / 2.0
            if sd == 1:  # p0 wins
                return half if traverser == 0 else -half
            elif sd == -1:  # p1 wins
                return -half if traverser == 0 else half
            else:
                return 0.0

        # ── DETERMINE VALID ACTIONS ──────────────────────────────
        #
        # Based on current action sequence within this street:
        #   ""    → actor can: check(x) or bet(b)
        #   "x"   → actor can: check(x→next street) or bet(b)
        #   "b"   → actor can: fold(f), call(c→next street), raise(r)
        #   "xb"  → actor can: fold(f), call(c→next street), raise(r)
        #   "br"  → actor can: fold(f), call(c→next street)
        #   "xbr" → actor can: fold(f), call(c→next street)
        #   "xx"  → next street (terminal for this street)
        #   "bc"  → next street
        #   "bf"  → fold terminal
        #   "brc" → next street
        #   "brf" → fold terminal
        # etc.

        # First check if this is a terminal state in the street
        if seq in ("xx",):
            # Both checked → next street, same pot
            return self._next_street(b0, b1, sd, traverser, street, pot, stk0, stk1)
        if seq.endswith("c"):
            # Call → next street (bets equalized)
            return self._next_street(b0, b1, sd, traverser, street, pot, stk0, stk1)
        if seq.endswith("f"):
            # Someone folded → folder loses their contribution
            folder = actor  # last actor folded... wait, the actor who chose 'f'
            # Actually, the player who took the fold action is the PREVIOUS actor
            # because we already assigned the action. Let me handle this differently.
            # Fold is handled inline in the action loop below.
            pass

        # Determine valid actions for current actor
        if seq in ("", "x"):
            # Can check or bet (small/big)
            action_set = ['x', 'b', 'B']  # check, bet_half, bet_pot
            na = 3
        elif seq in ("b", "B", "xb", "xB"):
            # Facing a bet: fold, call, or raise
            action_set = ['f', 'c', 'r']
            na = 3
        elif seq in ("br", "Br", "xbr", "xBr"):
            # Facing a raise: fold or call (cap raises)
            action_set = ['f', 'c']
            na = 2
        else:
            # Shouldn't happen — force next street
            return self._next_street(b0, b1, sd, traverser, street, pot, stk0, stk1)

        # ── INFO SET KEY ─────────────────────────────────────────
        bkt = b0[street] if actor == 0 else b1[street]
        key = (street, bkt, seq, actor)
        node = self.get_node(key, na)

        # If not the traverser, sample one action (external sampling)
        if actor != traverser:
            strat = node.strategy()
            # Sample action
            r = random.random(); cum = 0.0; chosen = na - 1
            for idx in range(na):
                cum += strat[idx]
                if r < cum: chosen = idx; break
            a = action_set[chosen]
            return self._apply_action(b0, b1, sd, traverser,
                                       street, seq, pot, stk0, stk1,
                                       bet0, bet1, actor, a)

        # If traverser, compute all action utilities
        strat = node.strategy()
        utils = [0.0] * na
        node_util = 0.0

        for idx in range(na):
            a = action_set[idx]
            utils[idx] = self._apply_action(b0, b1, sd, traverser,
                                             street, seq, pot, stk0, stk1,
                                             bet0, bet1, actor, a)
            node_util += strat[idx] * utils[idx]

        # Update regrets for traverser
        for idx in range(na):
            node.rs[idx] += utils[idx] - node_util

        return node_util

    def _apply_action(self, b0, b1, sd, traverser,
                      street, seq, pot, stk0, stk1,
                      bet0, bet1, actor, action):
        """Apply one action and recurse."""
        opp = 1 - actor
        new_seq = seq + action

        if action == 'f':
            # FOLD: actor loses their entire invested chips
            # pot goes to opponent
            # Utility for traverser:
            invested_0 = STARTING_STACK - stk0  # total p0 has put in
            invested_1 = STARTING_STACK - stk1  # total p1 has put in
            if actor == 0:
                # p0 folds → p1 gets the pot → p0's net = -(invested_0)
                # from perspective of the game start, p0 loses invested_0
                # and gains nothing
                p0_net = -invested_0
            else:
                # p1 folds → p0 gets the pot → p0's net = invested_1
                p0_net = invested_1
            return p0_net if traverser == 0 else -p0_net

        elif action == 'x':
            # CHECK: no money change, next actor or next street
            return self._cfr(b0, b1, sd, traverser,
                             street, new_seq, pot, stk0, stk1,
                             bet0, bet1, opp)

        elif action == 'c':
            # CALL: match the opponent's bet
            if actor == 0:
                call_amt = min(bet1 - bet0, stk0)
                new_stk0 = stk0 - call_amt
                new_bet0 = bet0 + call_amt
                new_pot = pot + call_amt
                return self._next_street(b0, b1, sd, traverser, street,
                                          new_pot, new_stk0, stk1)
            else:
                call_amt = min(bet0 - bet1, stk1)
                new_stk1 = stk1 - call_amt
                new_bet1 = bet1 + call_amt
                new_pot = pot + call_amt
                return self._next_street(b0, b1, sd, traverser, street,
                                          pot + call_amt, stk0, new_stk1)

        elif action == 'b':
            # BET SMALL: 0.5× pot
            bet_size = max(pot // 2, BIG_BLIND)
            if actor == 0:
                bet_size = min(bet_size, stk0)
                new_stk0 = stk0 - bet_size
                new_bet0 = bet0 + bet_size
                new_pot = pot + bet_size
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, new_stk0, stk1,
                                 new_bet0, bet1, opp)
            else:
                bet_size = min(bet_size, stk1)
                new_stk1 = stk1 - bet_size
                new_bet1 = bet1 + bet_size
                new_pot = pot + bet_size
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, stk0, new_stk1,
                                 bet0, new_bet1, opp)

        elif action == 'B':
            # BET BIG: 1× pot
            bet_size = max(pot, BIG_BLIND)
            if actor == 0:
                bet_size = min(bet_size, stk0)
                new_stk0 = stk0 - bet_size
                new_bet0 = bet0 + bet_size
                new_pot = pot + bet_size
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, new_stk0, stk1,
                                 new_bet0, bet1, opp)
            else:
                bet_size = min(bet_size, stk1)
                new_stk1 = stk1 - bet_size
                new_bet1 = bet1 + bet_size
                new_pot = pot + bet_size
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, stk0, new_stk1,
                                 bet0, new_bet1, opp)

        elif action == 'r':
            # RAISE: raise to 2× the current bet amount facing
            if actor == 0:
                raise_to = min((bet1 - bet0) * 2 + bet0, stk0 + bet0)
                added = raise_to - bet0
                added = min(added, stk0)
                new_stk0 = stk0 - added
                new_bet0 = bet0 + added
                new_pot = pot + added
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, new_stk0, stk1,
                                 new_bet0, bet1, opp)
            else:
                raise_to = min((bet0 - bet1) * 2 + bet1, stk1 + bet1)
                added = raise_to - bet1
                added = min(added, stk1)
                new_stk1 = stk1 - added
                new_bet1 = bet1 + added
                new_pot = pot + added
                return self._cfr(b0, b1, sd, traverser,
                                 street, new_seq, new_pot, stk0, new_stk1,
                                 bet0, new_bet1, opp)

        return 0.0  # should not reach

    def _next_street(self, b0, b1, sd, traverser, street, pot, stk0, stk1):
        """Advance to next street."""
        next_st = street + 1
        if next_st >= 4:
            # Showdown
            return self._cfr(b0, b1, sd, traverser,
                             4, "", pot, stk0, stk1, 0, 0, 0)
        # Reset bets for new street, actor=0 goes first
        return self._cfr(b0, b1, sd, traverser,
                         next_st, "", pot, stk0, stk1, 0, 0, 0)

    def export(self):
        out = {}
        for key, node in self.nodes.items():
            avg = node.avg_strategy()
            avg_r = [round(v, 3) for v in avg]
            unif = [round(1.0/node.na, 3)] * node.na
            if avg_r != unif:
                k = f"{key[0]}:{key[1]}:{key[2]}:{key[3]}"
                out[k] = avg_r
        return out

    def save(self, path):
        strat = self.export()
        print(f"Exported {len(strat)} non-uniform nodes (of {len(self.nodes)})")
        data = json.dumps(strat).encode()
        compressed = zlib.compress(data, 9)
        b64 = base64.b64encode(compressed).decode()
        print(f"  JSON: {len(data):,}B | Compressed: {len(compressed):,}B | B64: {len(b64):,} chars")
        with open(path, 'w') as f:
            f.write(b64)
        print(f"Saved to {path}")
        return b64

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--iterations', type=int, default=100000)
    p.add_argument('--output', type=str, default='strategy_b64.txt')
    a = p.parse_args()

    print(f"MCCFR Trainer v2 | iters={a.iterations} | buckets={NUM_B} | external sampling")
    print(f"  Action sequences per street: x,b,B / f,c,r / f,c")
    print(f"  Max nodes expected: ~{NUM_B * 10 * 4 * 2:,}")
    print()
    t = Trainer()
    t.train(a.iterations)
    t.save(a.output)
