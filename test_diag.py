# -*- coding: utf-8 -*-
"""诊断: 直接读 CE 实测地址, 手动跑一遍指纹谓词, 找出误杀点。"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink, PTR_MIN, PTR_MAX

link = GameLink()
link.attach()
pm = link.pm

inst = 0x1E5B9652900        # CE 实测 LevelDataManager 实例
money_addr = 0x1E5B9652928  # inst + 0x28

print('direct read money @0x...928 =', pm.read_i32(money_addr))
print('direct read rock  @0x...92C =', pm.read_i32(money_addr + 4))

print('--- struct dump at instance ---')
for off in (0x00, 0x08, 0x10, 0x18, 0x20, 0x28, 0x2C, 0x30, 0x34, 0x38, 0x40):
    q = pm.read_u64(inst + off)
    i = pm.read_i32(inst + off)
    print(f'  +0x{off:02X}: u64={q:#x}' if q is not None else f'  +0x{off:02X}: <unreadable>',
          f' i32={i}')

def chk(cond, name):
    print(('PASS' if cond else 'FAIL'), name)

vtable = pm.read_u64(inst)
cached = pm.read_u64(inst + 0x10)
so = pm.read_u64(inst + 0x18)
lst = pm.read_u64(inst + 0x20)
money = pm.read_i32(inst + 0x28)
rock = pm.read_i32(inst + 0x2C)
tech = pm.read_i32(inst + 0x30)
kill = pm.read_i32(inst + 0x34)

chk(vtable and PTR_MIN < vtable < PTR_MAX, f'vtable ptr ({vtable:#x})')
chk(cached and PTR_MIN < cached < PTR_MAX, f'm_CachedPtr ({cached:#x})')
chk(so is not None and (so == 0 or (PTR_MIN < so < PTR_MAX)), f'levelData_SO ptr ({so:#x})')
chk(lst and PTR_MIN < lst < PTR_MAX, f'sunnyTowerList ptr ({lst:#x})')
chk(money is not None and 0 <= money <= 1000000, f'money ({money})')
chk(rock is not None and 0 <= rock <= 10000, f'rock ({rock})')
chk(tech is not None and 1 <= tech <= 50, f'techLevel ({tech})')
chk(kill is not None and 0 <= kill <= 10000000, f'killCount ({kill})')

def is_mono(a):
    if not a:
        return False
    v = pm.read_u64(a)
    return v is not None and PTR_MIN < v < PTR_MAX

print('so deref vtable =', hex(pm.read_u64(so)) if so else 'NULL')
print('lst deref vtable =', hex(pm.read_u64(lst)) if lst else 'NULL')
chk(is_mono(so), 'levelData_SO is mono object')
chk(is_mono(lst), 'sunnyTowerList is mono object')
