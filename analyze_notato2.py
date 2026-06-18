import re, glob
from collections import defaultdict

logs = glob.glob(r'c:\Users\agnib\Desktop\bot-engine-2026-main\gamelogs\Notato\*\*.glog')
with open(logs[0], 'r', encoding='utf-8') as f:
    text = f.read()

rounds = text.split('Round #')[1:]

flop_bets = []
turn_bets = []
river_bets = []

for r in rounds:
    streets = re.split(r'(Flop \[.*?\]|Turn \[.*?\]|River \[.*?\])', r)
    for i in range(2, len(streets), 2):
        s_name = streets[i-1]
        s_lines = streets[i].strip().split('\n')
        m = re.findall(r'\((\d+)\)', s_name)
        if m and len(m) >= 2:
            pot = int(m[0]) + int(m[1])
            for l in s_lines:
                if l.startswith('Notato bets '):
                    bet = int(l.split()[-1])
                    if pot > 0:
                        if 'Flop' in s_name: flop_bets.append((pot, bet, bet/pot))
                        elif 'Turn' in s_name: turn_bets.append((pot, bet, bet/pot))
                        elif 'River' in s_name: river_bets.append((pot, bet, bet/pot))

def show_stats(name, bets):
    print(f'--- {name} ({len(bets)} samples) ---')
    ratios = sorted([b[2] for b in bets])
    if ratios:
        print(f'Min: {ratios[0]:.3f}, Max: {ratios[-1]:.3f}, Avg: {sum(ratios)/len(ratios):.3f}')
        print(f'Samples: {[f"{b[1]}/{b[0]}={b[2]:.2f}" for b in bets[:5]]}')

show_stats('Flop', flop_bets)
show_stats('Turn', turn_bets)
show_stats('River', river_bets)
