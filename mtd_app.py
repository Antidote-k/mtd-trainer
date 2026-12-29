# -*- coding: utf-8 -*-
"""极简塔防 修改器 - 图形界面
用法: 先启动游戏并进入关卡, 再运行本程序, 点「连接并定位」。
"""
import os
import sys
import traceback

if getattr(sys, 'frozen', False):
    LOG_PATH = os.path.join(os.path.dirname(sys.executable), 'error.log')
else:
    LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'error.log')


def _hook(tp, val, tb):
    try:
        with open(LOG_PATH, 'w', encoding='utf-8') as f:
            f.write(''.join(traceback.format_exception(tp, val, tb)))
    except Exception:
        pass


sys.excepthook = _hook

import threading
import time
import tkinter as tk

import customtkinter as ctk

from mtd_core import GameLink

ctk.set_appearance_mode('dark')
ctk.set_default_color_theme('dark-blue')

ACCENT = '#4f8cff'
ACCENT_HOVER = '#3a6fd8'
BG = '#14161b'
CARD = '#1d2027'
CARD2 = '#232730'
TEXT = '#e8eaed'
MUTED = '#8a9099'
GREEN = '#3ddc84'
RED = '#ff5c5c'
ORANGE = '#ffb340'
FONT = ('Microsoft YaHei UI', 12)
FONT_NUM = ('Consolas', 26, 'bold')
FONT_TITLE = ('Microsoft YaHei UI', 14, 'bold')


class ResourceCard(ctk.CTkFrame):
    """金币/水晶卡片: 实时值 + 输入写入 + 锁定。"""

    def __init__(self, master, title, color, maximum, on_write, on_lock):
        super().__init__(master, fg_color=CARD, corner_radius=14)
        self.maximum = maximum
        self.on_write = on_write
        self.on_lock = on_lock
        self.locked = False
        self.value = 0

        top = ctk.CTkFrame(self, fg_color='transparent')
        top.pack(fill='x', padx=18, pady=(16, 4))
        ctk.CTkLabel(top, text=title, font=FONT_TITLE, text_color=color).pack(side='left')
        self.lock_btn = ctk.CTkButton(
            top, text='锁定', width=64, height=28, corner_radius=8,
            fg_color=CARD2, text_color=MUTED, hover_color='#2c313c',
            font=FONT, command=self._toggle_lock)
        self.lock_btn.pack(side='right')

        self.num_label = ctk.CTkLabel(self, text='--', font=FONT_NUM, text_color=TEXT)
        self.num_label.pack(anchor='w', padx=18, pady=(2, 8))
        self.num_label.bind('<Double-Button-1>', lambda e: self._copy_hint())

        row = ctk.CTkFrame(self, fg_color='transparent')
        row.pack(fill='x', padx=18, pady=(0, 8))
        self.entry = ctk.CTkEntry(
            row, height=36, corner_radius=10, font=FONT,
            fg_color=CARD2, border_color='#31363f', text_color=TEXT,
            placeholder_text=f'输入数值 (0-{maximum})')
        self.entry.pack(side='left', fill='x', expand=True, padx=(0, 10))
        self.entry.bind('<Return>', lambda e: self._do_write())
        ctk.CTkButton(
            row, text='写入', width=80, height=36, corner_radius=10,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, font=FONT,
            command=self._do_write).pack(side='right')

        self.hint = ctk.CTkLabel(self, text='', font=('Microsoft YaHei UI', 10),
                                 text_color=MUTED)
        self.hint.pack(anchor='w', padx=18, pady=(0, 12))

    def _copy_hint(self):
        self.entry.delete(0, 'end')
        self.entry.insert(0, str(self.value))

    def _do_write(self):
        txt = self.entry.get().strip()
        if not txt:
            self.set_hint('请输入数值', ORANGE)
            return
        try:
            val = int(float(txt))
        except ValueError:
            self.set_hint('数值格式不对', RED)
            return
        if not (0 <= val <= self.maximum):
            self.set_hint(f'超出范围 0-{self.maximum}', RED)
            return
        self.on_write(val)

    def _toggle_lock(self):
        self.locked = not self.locked
        if self.locked:
            txt = self.entry.get().strip()
            try:
                val = int(float(txt)) if txt else self.value
            except ValueError:
                val = self.value
            val = max(0, min(self.maximum, val))
            self.entry.delete(0, 'end')
            self.entry.insert(0, str(val))
            self.lock_btn.configure(text='解锁', fg_color=ACCENT, text_color=TEXT,
                                    hover_color=ACCENT_HOVER)
            self.on_lock(True, val)
        else:
            self.lock_btn.configure(text='锁定', fg_color=CARD2, text_color=MUTED,
                                    hover_color='#2c313c')
            self.on_lock(False, 0)

    def set_value(self, val):
        self.value = val
        self.num_label.configure(text=f'{val:,}')

    def set_hint(self, msg, color=MUTED):
        self.hint.configure(text=msg, text_color=color)

    def get_lock_value(self):
        txt = self.entry.get().strip()
        try:
            return max(0, min(self.maximum, int(float(txt))))
        except ValueError:
            return self.value


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('极简塔防 修改器')
        self.geometry('460x720')
        self.minsize(430, 680)
        self.configure(fg_color=BG)

        self.link = GameLink()
        self.locks = {'money': (False, 0), 'rock': (False, 0)}
        self._worker = None
        self._stop = False

        self._build_ui()
        self.after(400, self._tick)
        self.after(600, self.auto_start)

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        head = ctk.CTkFrame(self, fg_color='transparent')
        head.pack(fill='x', padx=20, pady=(22, 6))
        ctk.CTkLabel(head, text='极简塔防 修改器', font=('Microsoft YaHei UI', 20, 'bold'),
                     text_color=TEXT).pack(side='left')
        self.status_dot = ctk.CTkLabel(head, text='●', text_color=MUTED,
                                       font=('Microsoft YaHei UI', 16))
        self.status_dot.pack(side='right', padx=(0, 6))
        self.status_text = ctk.CTkLabel(head, text='未连接', text_color=MUTED, font=FONT)
        self.status_text.pack(side='right')

        self.conn_btn = ctk.CTkButton(
            self, text='连接并定位', height=42, corner_radius=12,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=('Microsoft YaHei UI', 13, 'bold'),
            command=self.connect_clicked)
        self.conn_btn.pack(fill='x', padx=20, pady=(6, 4))

        self.note = ctk.CTkLabel(self, text='先启动游戏并进入关卡，再点上方按钮',
                                 font=('Microsoft YaHei UI', 11), text_color=MUTED,
                                 wraplength=400, justify='left')
        self.note.pack(anchor='w', padx=22, pady=(2, 10))

        self.gold_card = ResourceCard(
            self, '金币', '#ffd75e', 1000000,
            self.write_money, lambda on, v: self.set_lock('money', on, v))
        self.gold_card.pack(fill='x', padx=20, pady=6)

        self.rock_card = ResourceCard(
            self, '水晶', '#7fd4ff', 10000,
            self.write_rock, lambda on, v: self.set_lock('rock', on, v))
        self.rock_card.pack(fill='x', padx=20, pady=6)

        quick = ctk.CTkFrame(self, fg_color='transparent')
        quick.pack(fill='x', padx=20, pady=(10, 4))
        ctk.CTkButton(
            quick, text='一键拉满', height=40, corner_radius=10,
            fg_color='#2a7f4f', hover_color='#236b42', font=FONT,
            command=self.max_all).pack(side='left', fill='x', expand=True, padx=(0, 6))
        ctk.CTkButton(
            quick, text='重新定位', height=40, corner_radius=10,
            fg_color=CARD2, hover_color='#2c313c', text_color=TEXT, font=FONT,
            command=self.relocate).pack(side='right', fill='x', expand=True, padx=(6, 0))

        foot = ctk.CTkFrame(self, fg_color='transparent')
        foot.pack(side='bottom', fill='x', padx=20, pady=(4, 14))
        self.foot = ctk.CTkLabel(foot, text='v1.0 · 仅限单机使用',
                                 font=('Microsoft YaHei UI', 10), text_color='#5b6169')
        self.foot.pack(anchor='w')

    # ---------------------------------------------------------------- 逻辑
    def set_note(self, msg, color=MUTED):
        self.note.configure(text=msg, text_color=color)

    def auto_start(self):
        self.connect_clicked()

    def connect_clicked(self):
        if self._worker and self._worker.is_alive():
            return
        self.conn_btn.configure(state='disabled', text='定位中…')
        self.set_note('正在扫描游戏内存，约需 10-30 秒…', ORANGE)
        self._worker = threading.Thread(target=self._do_locate, daemon=True)
        self._worker.start()

    def relocate(self):
        self.link.vtable = None
        self.connect_clicked()

    def _do_locate(self):
        ok = self.link.locate()
        self.after(0, self._locate_done, ok)

    def _locate_done(self, ok):
        self.conn_btn.configure(state='normal', text='连接并定位')
        if ok:
            self.set_note('定位成功，数值可直接修改', GREEN)
        else:
            self.set_note(self.link.note or '定位失败，请确认游戏已进入关卡', RED)

    def write_money(self, val):
        if self.link.set_money(val):
            self.gold_card.set_value(val)
            self.gold_card.set_hint('已写入', GREEN)
        else:
            self.gold_card.set_hint('写入失败，请重新定位', RED)

    def write_rock(self, val):
        if self.link.set_rock(val):
            self.rock_card.set_value(val)
            self.rock_card.set_hint('已写入', GREEN)
        else:
            self.rock_card.set_hint('写入失败，请重新定位', RED)

    def set_lock(self, which, on, val):
        self.locks[which] = (on, val)
        card = self.gold_card if which == 'money' else self.rock_card
        card.set_hint('锁定中' if on else '', GREEN if on else MUTED)

    def max_all(self):
        if not self.link.base:
            self.set_note('请先连接并定位', RED)
            return
        self.write_money(1000000)
        self.write_rock(10000)

    # ---------------------------------------------------------------- 轮询
    def _tick(self):
        if self._stop:
            return
        link = self.link
        if link.base:
            if link.refresh():
                self.gold_card.set_value(link.money)
                self.rock_card.set_value(link.rock)
                self.status_dot.configure(text_color=GREEN)
                self.status_text.configure(text=f'已连接 pid={link.pid}', text_color=GREEN)
                # 锁定回写
                for which, (on, val) in self.locks.items():
                    if on:
                        if which == 'money':
                            link.set_money(self.gold_card.get_lock_value())
                        else:
                            link.set_rock(self.rock_card.get_lock_value())
            else:
                self.status_dot.configure(text_color=RED)
                self.status_text.configure(text='连接断开', text_color=RED)
                self.set_note('游戏进程退出或对象失效，请点「重新定位」', RED)
        else:
            self.status_dot.configure(text_color=MUTED)
            self.status_text.configure(text='未连接', text_color=MUTED)
        self.after(300, self._tick)

    def on_close(self):
        self._stop = True
        self.link.detach()
        self.destroy()


def main():
    try:
        app = App()
        app.protocol('WM_DELETE_WINDOW', app.on_close)
        app.mainloop()
    except Exception:
        import traceback
        try:
            with open(LOG_PATH, 'w',
                      encoding='utf-8') as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        raise


if __name__ == '__main__':
    main()
