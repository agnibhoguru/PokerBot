import re, glob
from collections import defaultdict

RANK_ORDER = '23456789TJQKA'
RANK_VAL = {r: i for i, r in enumerate(RANK_ORDER)}

PREFLOP_EQ = {
    'AA':.852,'KK':.824,'QQ':.799,'JJ':.774,'TT':.750,
    '99':.720,'88':.691,'77':.662,'66':.633,'55':.604,'44':.575,'33':.547,'22':.502,
    'AKs':.670,'AQs':.660,'AJs':.650,'ATs':.640,'A9s':.610,'A8s':.600,'A7s':.590,
    'A6s':.580,'A5s':.590,'A4s':.580,'A3s':.570,'A2s':.560,
    'KQs':.630,'KJs':.620,'KTs':.610,'K9s':.580,'K8s':.560,'K7s':.550,
    'K6s':.540,'K5s':.530,'K4s':.520,'K3s':.510,'K2s':.500,
    'QJs':.600,'QTs':.590,'Q9s':.570,'Q8s':.540,'Q7s':.520,'Q6s':.510,
    'Q5s':.500,'Q4s':.490,'Q3s':.480,'Q2s':.470,
    'JTs':.580,'J9s':.560,'J8s':.530,'J7s':.510,'J6s':.490,
    'J5s':.480,'J4s':.470,'J3s':.460,'J2s':.450,
    'T9s':.560,'T8s':.530,'T7s':.510,'T6s':.490,'T5s':.460,
    'T4s':.450,'T3s':.440,'T2s':.440,
    '98s':.530,'97s':.510,'96s':.480,'95s':.460,'94s':.440,'93s':.430,'92s':.430,
    '87s':.510,'86s':.490,'85s':.460,'84s':.440,'83s':.420,'82s':.410,
    '76s':.490,'75s':.460,'74s':.440,'73s':.420,'72s':.400,
    '65s':.470,'64s':.450,'63s':.420,'62s':.400,
    '54s':.460,'53s':.430,'52s':.410,'43s':.420,'42s':.400,'32s':.390,
    'AKo':.653,'AQo':.641,'AJo':.630,'ATo':.618,'A9o':.585,'A8o':.573,
    'A7o':.562,'A6o':.550,'A5o':.558,'A4o':.546,'A3o':.535,'A2o':.524,
    'KQo':.610,'KJo':.598,'KTo':.586,'K9o':.553,'K8o':.530,'K7o':.517,
    'K6o':.505,'K5o':.493,'K4o':.482,'K3o':.471,'K2o':.460,
    'QJo':.577,'QTo':.565,'Q9o':.540,'Q8o':.510,'Q7o':.488,'Q6o':.476,
    'Q5o':.465,'Q4o':.452,'Q3o':.441,'Q2o':.430,
    'JTo':.555,'J9o':.530,'J8o':.500,'J7o':.478,'J6o':.456,
    'J5o':.443,'J4o':.431,'J3o':.420,'J2o':.409,
    'T9o':.528,'T8o':.498,'T7o':.476,'T6o':.454,'T5o':.425,
    'T4o':.413,'T3o':.402,'T2o':.395,
    '98o':.500,'97o':.476,'96o':.446,'95o':.424,'94o':.398,'93o':.388,'92o':.383,
    '87o':.478,'86o':.454,'85o':.426,'84o':.398,'83o':.378,'82o':.371,
    '76o':.456,'75o':.428,'74o':.400,'73o':.380,'72o':.358,
    '65o':.436,'64o':.408,'63o':.382,'62o':.360,
    '54o':.418,'53o':.392,'52o':.368,
    '43o':.382,'42o':.358,'32o':.348,
}

def hclass(c1, c2):
    r1, r2 = RANK_VAL[c1[0]], RANK_VAL[c2[0]]
    hi, lo = max(r1, r2), min(r1, r2)
    s1, s2 = c1[1], c2[1]
    if hi == lo: return RANK_ORDER[hi] + RANK_ORDER[lo]
    return RANK_ORDER[hi] + RANK_ORDER[lo] + ('s' if s1 == s2 else 'o')

def eq(c): return PREFLOP_EQ.get(hclass(c[0:2], c[2:4]), 0.40)

logs = glob.glob(r'c:\Users\agnib\Desktop\bot-engine-2026-main\gamelogs\Notato\*\*.glog')
log_path = logs[0]
with open(log_path, 'r', encoding='utf-8') as f:
    text = f.read()

rounds = re.split(r'Round #\d+, ', text)[1:]

folded_eq = []
played_eq = []
pf_raises = []
bids = []
post_bets_to_pot = []
auction_bids_eq = []

# Preflop raise sizing vs pot/BB
# Postflop bet sizing vs pot

for r in rounds:
    lines = [x.strip() for x in r.strip().split('\n')]
    
    hole = None
    player_chips = 0
    opp_chips = 0
    for line in lines:
        if line.startswith('Notato received '):
            m = re.search(r'\[(.*?) (.*?)\]', line)
            if m: hole = m.group(1)+m.group(2)
        if line.startswith('Notato (') or line.startswith('Finbot ('): # Might be Notato or Finbot first
            pass # difficult to parse cleanly without regex, let's skip chips for now
            
    if not hole: continue
    e = eq(hole)
    
    streets = re.split(r'(Flop \[.*?\]|Turn \[.*?\]|River \[.*?\])', r)
    preflop_lines = streets[0].strip().split('\n')
    
    folded_pf = False
    for p_line in preflop_lines:
        if p_line.startswith('Notato folds'):
            folded_pf = True
            break
        if p_line.startswith('Notato raises to '):
            amt = int(p_line.split()[-1])
            pf_raises.append(amt)
            
    if folded_pf:
        folded_eq.append(e)
    else:
        played_eq.append(e)
        
    pot_at_auction = 0
    if len(streets) > 1:
        flop_start = streets[1]
        m = re.findall(r'\((\d+)\)', flop_start)
        if m and len(m) >= 2:
            pot_at_auction = int(m[0]) + int(m[1])
            
        flop_lines = streets[2].strip().split('\n')
        for p_line in flop_lines:
            if p_line.startswith('Notato bids '):
                bid = int(p_line.split()[-1])
                bids.append((bid, pot_at_auction))

    for i in range(2, len(streets), 2):
        if i >= len(streets): break
        s_name = streets[i-1]
        s_lines = streets[i].strip().split('\n')
        
        m = re.findall(r'\((\d+)\)', s_name)
        if m and len(m) >= 2:
            pot = int(m[0]) + int(m[1])
            for p_line in s_lines:
                if p_line.startswith('Notato bets '):
                    bet = int(p_line.split()[-1])
                    if pot > 0:
                        post_bets_to_pot.append(bet / pot)

print(f'Folded Eq Max: {max(folded_eq) if folded_eq else 0:.3f}, Played Eq Min: {min(played_eq) if played_eq else 0:.3f}')
print(f'PF Raises: {set(pf_raises)}')
for i in range(10):
    if i < len(bids):
        print(f'Bid: {bids[i][0]} against pot {bids[i][1]}')
print(f'Post-Flop Bets/Pot: min={min(post_bets_to_pot) if post_bets_to_pot else 0:.3f}, max={max(post_bets_to_pot) if post_bets_to_pot else 0:.3f}, avg={sum(post_bets_to_pot)/len(post_bets_to_pot) if post_bets_to_pot else 0:.3f}')
