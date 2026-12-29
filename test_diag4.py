# -*- coding: utf-8 -*-
"""诊断 4: vtable -> MonoClass -> name 类名字符串读取。"""
import os
import sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink

link = GameLink()
link.attach()
pm = link.pm

inst = 0x1E5B9652900
vtable = pm.read_u64(inst)
print(f'vtable = {vtable:#x}')

klass = pm.read_u64(vtable)
print(f'klass  = {klass:#x}')

# 探测 MonoClass 开头若干字段, 找 name 指针
print('--- klass dump (qword) ---')
for off in range(0, 0x60, 8):
    v = pm.read_u64(klass + off)
    s = ''
    if v and 0x10000 < v < 0x800000000000:
        b = pm.read(v, 48)
        if b:
            txt = b.split(b'\x00')[0]
            if txt and all(32 <= c < 127 for c in txt):
                s = repr(txt.decode())
    print(f'  klass+0x{off:02X} = {v:#x} {s}')

# 也看 vtable 本身前几项
print('--- vtable dump (qword) ---')
for off in range(0, 0x40, 8):
    v = pm.read_u64(vtable + off)
    s = ''
    if v and 0x10000 < v < 0x800000000000:
        b = pm.read(v, 48)
        if b:
            txt = b.split(b'\x00')[0]
            if txt and all(32 <= c < 127 for c in txt):
                s = repr(txt.decode())
    print(f'  vtable+0x{off:02X} = {v:#x} {s}')
