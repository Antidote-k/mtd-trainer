# -*- coding: utf-8 -*-
"""定位策略对比测试：三种锚定的过滤效果。"""
import os
import sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink, find_level_data_managers

link = GameLink()
link.attach()
print('pid =', link.pid)

for hint in ((260, 0), (900, 100), (None, None)):
    t0 = time.time()
    cands = find_level_data_managers(link.pm, hint[0], hint[1])
    print(f'hint={hint} -> {len(cands)} candidates in {time.time()-t0:.1f}s')
    for a, m, r, t, k in cands[:8]:
        print(f'   {a:#x} money={m} rock={r} tech={t} kill={k}')
