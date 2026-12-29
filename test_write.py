# -*- coding: utf-8 -*-
"""写读回闭环测试 (通过 GameLink)。"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mtd_core import GameLink

link = GameLink()
print('locate:', link.locate())
print('before:', link.money, link.rock)

print('set money 123456 ->', link.set_money(123456), '=> read', link.refresh(), link.money)
print('set rock 789 ->', link.set_rock(789), '=> read', link.refresh(), link.rock)

# 还原到定位时的值
link.set_money(9000)
link.set_rock(100)
link.refresh()
print('restored:', link.money, link.rock)
print('OVERALL PASS' if (link.money == 9000 and link.rock == 100) else 'FAIL')
