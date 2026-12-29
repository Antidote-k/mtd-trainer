# -*- coding: utf-8 -*-
"""诊断 v2: 真实实例是否通过 check() 各条; 是否在候选列表。"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink, module_range, PTR_MIN, PTR_MAX

link = GameLink()
link.attach()
pm = link.pm
fp = link._fp
inst = 0x1E5B9652900

print('unity module:', hex(fp.unity_lo), '-', hex(fp.unity_hi))

ok, info = fp.check(inst)
print('check(inst) =', ok, info)

# 逐条拆解
cached = pm.read_u64(inst + 0x10)
so = pm.read_u64(inst + 0x18)
lst = pm.read_u64(inst + 0x20)
print('m_CachedPtr -> native vtable =', hex(pm.read_u64(cached)) if cached else None)
print('  in unity range?', cached and fp.unity_lo <= (pm.read_u64(cached) or 0) < fp.unity_hi)
so_c = pm.read_u64(so + 0x10) if so else 0
print('levelData_SO -> m_CachedPtr =', hex(so_c) if so_c else None)
print('  its native vtable =', hex(pm.read_u64(so_c)) if so_c else None)
print('  in unity range?', so_c and fp.unity_lo <= (pm.read_u64(so_c) or 0) < fp.unity_hi)
lst_v = pm.read_u64(lst) if lst else None
print('sunnyTowerList vtable =', hex(lst_v) if lst_v else None)

# 候选列表里找
cands = fp.scan_candidates()
print(f'total candidates: {len(cands)}')
hit = [c for c in cands if c['addr'] == inst]
print('instance in candidates?', bool(hit))
if not hit:
    print('candidates with money>1000:')
    for c in cands:
        if c['money'] and c['money'] > 1000:
            print('  ', hex(c['addr']), c['money'], c['rock'], c['tech'], c['kill'])
