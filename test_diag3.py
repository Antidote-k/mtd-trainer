# -*- coding: utf-8 -*-
"""诊断 3: 去歧义策略试验。"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink
import numpy as np

link = GameLink()
link.attach()
pm = link.pm
fp = link._fp

cands = fp.scan_candidates()
print('total:', len(cands))

# 1) techLevel 收紧
tight = [c for c in cands if (c['tech'] or 0) <= 10]
print('tech<=10:', len(tight))
for c in tight:
    print(f"   {c['addr']:#x} money={c['money']} rock={c['rock']} tech={c['tech']} kill={c['kill']} vt={c['vtable']:#x}")

# 2) 单例引用计数: 全内存扫一遍, 统计每个候选地址作为 qword 出现的次数
addrs = np.array([c['addr'] for c in cands], dtype=np.uint64)
counts = dict.fromkeys((int(a) for a in addrs), 0)

def pred(base, a64, a32):
    m = np.isin(a64, addrs)
    return np.nonzero(m)[0]

hits = pm.scan(pred)
for h in hits:
    v = pm.read_u64(h)
    if v in counts:
        counts[v] += 1
print('--- ref counts ---')
ranked = sorted(counts.items(), key=lambda kv: -kv[1])
by_addr = {c['addr']: c for c in cands}
for a, n in ranked[:12]:
    c = by_addr[a]
    print(f"   {a:#x} refs={n} money={c['money']} rock={c['rock']} tech={c['tech']} kill={c['kill']}")
