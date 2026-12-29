# -*- coding: utf-8 -*-
"""极简塔防 修改器 - 内存核心 (v2)
直接读写游戏进程内存，不依赖 Cheat Engine。

定位策略 (已对 v1.2.22 实测):
  LevelDataManager (Singleton<LevelDataManager> : MonoBehaviour) 结构布局:
    +0x00 MonoVTable*, +0x10 m_CachedPtr*, +0x18 levelData_SO*, +0x20 sunnyTowerList*,
    +0x28 money(i32, 0..1e6), +0x2C rock(i32, 0..1e4), +0x30 techLevel, +0x34 killCount
  去歧义: MonoBehaviour.m_CachedPtr 解引用得到 Unity 原生对象, 其 vtable 必落在
  UnityPlayer.dll 模块区间; levelData_SO 同为 UnityEngine.Object, 其 m_CachedPtr
  同样满足该性质。随机堆对象命中此条件的概率可忽略。
  快速重定位: 首次定位缓存 MonoVTable* (类级唯一), 重扫描仅匹配该值。
"""
import ctypes
import ctypes.wintypes as wt
import struct
import time

import numpy as np

# ---------------------------------------------------------------- Win32 基础
k32 = ctypes.WinDLL('kernel32', use_last_error=True)

PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100
TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wt.DWORD), ('cntUsage', wt.DWORD),
        ('th32ProcessID', wt.DWORD),
        ('th32DefaultHeapID', ctypes.POINTER(ctypes.c_ulong)),
        ('th32ModuleID', wt.DWORD), ('cntThreads', wt.DWORD),
        ('th32ParentProcessID', wt.DWORD), ('pcPriClassBase', ctypes.c_long),
        ('dwFlags', wt.DWORD), ('szExeFile', ctypes.c_wchar * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wt.DWORD), ('th32ModuleID', wt.DWORD),
        ('th32ProcessID', wt.DWORD), ('GlblcntUsage', wt.DWORD),
        ('ProccntUsage', wt.DWORD), ('modBaseAddr', ctypes.POINTER(ctypes.c_byte)),
        ('modBaseSize', wt.DWORD), ('hModule', ctypes.c_void_p),
        ('szModule', ctypes.c_wchar * 256),
        ('szExePath', ctypes.c_wchar * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ('BaseAddress', ctypes.c_ulonglong),
        ('AllocationBase', ctypes.c_ulonglong),
        ('AllocationProtect', wt.DWORD),
        ('__pad', wt.DWORD),
        ('RegionSize', ctypes.c_ulonglong),
        ('State', wt.DWORD),
        ('Protect', wt.DWORD),
        ('Type', wt.DWORD),
        ('__pad2', wt.DWORD),
    ]


def find_process(name):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE:
        return []
    pids = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile.lower() == name.lower():
                    pids.append(entry.th32ProcessID)
                if not k32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)
    return pids


def module_range(pid, mod_name):
    """返回 (base, size) 或 None。"""
    snap = k32.CreateToolhelp32Snapshot(
        TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE:
        return None
    try:
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(MODULEENTRY32W)
        if k32.Module32FirstW(snap, ctypes.byref(entry)):
            while True:
                if entry.szModule.lower() == mod_name.lower():
                    base = ctypes.cast(entry.modBaseAddr, ctypes.c_void_p).value
                    return base, entry.modBaseSize
                if not k32.Module32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)
    return None


class ProcessMemory:
    def __init__(self, pid):
        self.pid = pid
        access = (PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_VM_OPERATION
                  | PROCESS_QUERY_INFORMATION)
        self.handle = k32.OpenProcess(access, False, pid)
        if not self.handle:
            raise OSError(f'OpenProcess({pid}) 失败, err={ctypes.get_last_error()}')

    def close(self):
        if self.handle:
            k32.CloseHandle(self.handle)
            self.handle = None

    def read(self, addr, size):
        buf = (ctypes.c_ubyte * size)()
        n = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(self.handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(n))
        if not ok:
            return None
        return bytes(buf[:n.value])

    def write(self, addr, data):
        n = ctypes.c_size_t(0)
        ok = k32.WriteProcessMemory(self.handle, ctypes.c_void_p(addr), data, len(data), ctypes.byref(n))
        return bool(ok) and n.value == len(data)

    def read_i32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack('<i', b)[0] if b and len(b) == 4 else None

    def write_i32(self, addr, val):
        return self.write(addr, struct.pack('<i', int(val)))

    def read_u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack('<Q', b)[0] if b and len(b) == 8 else None

    def regions(self):
        addr = 0
        mbi = MEMORY_BASIC_INFORMATION()
        size = ctypes.sizeof(mbi)
        while addr < 0x800000000000:
            res = k32.VirtualQueryEx(self.handle, ctypes.c_void_p(addr), ctypes.byref(mbi), size)
            if not res:
                break
            base, rsize = mbi.BaseAddress, mbi.RegionSize
            if rsize == 0:
                break
            if (mbi.State == MEM_COMMIT and mbi.Type == MEM_PRIVATE
                    and not (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD))
                    and (mbi.Protect & 0xFF) != 0):
                yield base, rsize
            addr = base + rsize

    def scan(self, predicate, chunk=4 * 1024 * 1024):
        """在 8 字节对齐位置扫描。predicate(base, arr64, arr32) -> 索引数组。"""
        hits = []
        for base, rsize in self.regions():
            off = 0
            carry = b''
            while off < rsize:
                want = min(chunk, rsize - off)
                data = self.read(base + off, want)
                if not data:
                    off += want
                    continue
                buf = carry + data
                aligned = len(buf) & ~7
                arr64 = np.frombuffer(buf[:aligned], dtype=np.uint64)
                arr32 = np.frombuffer(buf[:aligned], dtype=np.int32)
                if len(arr64):
                    idxs = predicate(base + off - len(carry), arr64, arr32)
                    for i in np.atleast_1d(idxs):
                        hits.append(base + off - len(carry) + int(i) * 8)
                carry = buf[aligned:]
                off += want
        return hits


PTR_MIN = 0x10000
PTR_MAX = 0x800000000000
OFF_MONEY = 0x28
OFF_ROCK = 0x2C


def _valid_ptr(x):
    return (x > PTR_MIN) & (x < PTR_MAX)


class Fingerprint:
    """LevelDataManager 结构指纹 + Unity 原生 vtable 去歧义。"""

    def __init__(self, pm, unity_base, unity_size):
        self.pm = pm
        self.unity_lo = unity_base
        self.unity_hi = unity_base + unity_size

    def _valid_vtable(self, vt):
        """MonoVTable 深校验: vtable 可读且 +0x00 (MonoClass*) 是合法指针。"""
        if not vt or vt < PTR_MIN or vt >= PTR_MAX:
            return False
        if vt & 7:
            return False
        klass = self.pm.read_u64(vt)
        return klass is not None and PTR_MIN < klass < PTR_MAX

    def _native_vtable_ok(self, cached_ptr):
        """m_CachedPtr -> Unity 原生对象 -> vtable 是否在 UnityPlayer.dll 内。"""
        if not cached_ptr or cached_ptr < PTR_MIN:
            return False
        native_vt = self.pm.read_u64(cached_ptr)
        return native_vt is not None and self.unity_lo <= native_vt < self.unity_hi

    def _class_name(self, vtable):
        """vtable -> MonoClass -> name 字符串 (实测 klass+0x48)。"""
        if not vtable or vtable < PTR_MIN or vtable >= PTR_MAX or (vtable & 7):
            return None
        klass = self.pm.read_u64(vtable)
        if not klass or klass < PTR_MIN or klass >= PTR_MAX or (klass & 7):
            return None
        for off in (0x48, 0x50, 0x40):
            name_ptr = self.pm.read_u64(klass + off)
            if not name_ptr or name_ptr < PTR_MIN or name_ptr >= PTR_MAX:
                continue
            b = self.pm.read(name_ptr, 48)
            if not b:
                continue
            txt = b.split(b'\x00')[0]
            if txt and all(32 <= c < 127 for c in txt):
                return txt.decode('ascii')
        return None

    def check(self, addr):
        """精确校验一个候选地址，返回 (ok, info)。"""
        pm = self.pm
        vtable = pm.read_u64(addr)
        cached = pm.read_u64(addr + 0x10)
        so = pm.read_u64(addr + 0x18)
        lst = pm.read_u64(addr + 0x20)
        money = pm.read_i32(addr + OFF_MONEY)
        rock = pm.read_i32(addr + OFF_ROCK)
        tech = pm.read_i32(addr + 0x30)
        kill = pm.read_i32(addr + 0x34)
        name = self._class_name(vtable)
        ok = (
            name == 'LevelDataManager'
            and cached is not None and self._native_vtable_ok(cached)
            and so is not None and PTR_MIN < so < PTR_MAX
            and lst is not None and PTR_MIN < lst < PTR_MAX
            and money is not None and 0 <= money <= 1000000
            and rock is not None and 0 <= rock <= 10000
            and tech is not None and 1 <= tech <= 50
            and kill is not None and 0 <= kill <= 10000000
        )
        return ok, dict(addr=addr, vtable=vtable, name=name, money=money,
                        rock=rock, tech=tech, kill=kill)

    def scan_candidates(self, money_hint=None, rock_hint=None, known_vtable=None):
        """宽扫 + 逐个精校。known_vtable: 单例 vtable 快速路径。"""
        pm = self.pm

        def pred(base, a64, a32):
            n = len(a64)
            w = n - 6
            if w <= 0:
                return np.array([], dtype=np.int64)
            vtable = a64[0:w]
            cached = a64[2:2 + w]
            so = a64[3:3 + w]
            lst = a64[4:4 + w]
            money = a32[10:10 + 2 * w:2]
            rock = a32[11:11 + 2 * w:2]
            tech = a32[12:12 + 2 * w:2]
            kill = a32[13:13 + 2 * w:2]
            m = (_valid_ptr(vtable) & _valid_ptr(cached) & _valid_ptr(so) & _valid_ptr(lst)
                 & (money >= 0) & (money <= 1000000)
                 & (rock >= 0) & (rock <= 10000)
                 & (tech >= 1) & (tech <= 50)
                 & (kill >= 0) & (kill <= 10000000))
            if known_vtable is not None:
                m &= (vtable == known_vtable)
            if money_hint is not None:
                m &= (money == money_hint)
            if rock_hint is not None:
                m &= (rock == rock_hint)
            return np.nonzero(m)[0]

        out = []
        for addr in pm.scan(pred):
            ok, info = self.check(addr)
            if ok:
                out.append(info)
        return out


class GameLink:
    """游戏连接与资源读写。状态机: detached -> locating -> ready。"""

    PROCESS_NAME = 'Minimalist Tower Defense.exe'
    UNITY_MODULE = 'UnityPlayer.dll'

    def __init__(self):
        self.pm = None
        self.pid = None
        self.base = None
        self.vtable = None          # 单例类 vtable 缓存 (快速重定位)
        self.money = None
        self.rock = None
        self.status = 'detached'
        self.note = ''
        self.candidates = []
        self._fp = None

    # ---------------------------------------------------------- 连接
    def attach(self):
        if self.pm:
            return True
        pids = find_process(self.PROCESS_NAME)
        if not pids:
            self.status = 'detached'
            self.note = '未找到游戏进程，请先启动游戏'
            return False
        try:
            self.pm = ProcessMemory(pids[0])
        except OSError as e:
            self.note = str(e)
            return False
        self.pid = pids[0]
        rng = module_range(self.pid, self.UNITY_MODULE)
        if not rng:
            self.pm.close()
            self.pm = None
            self.note = '未找到 UnityPlayer.dll'
            return False
        self._fp = Fingerprint(self.pm, *rng)
        self.status = 'locating'
        self.note = f'已连接 pid={self.pid}'
        return True

    def detach(self):
        if self.pm:
            self.pm.close()
        self.pm = None
        self.pid = None
        self.base = None
        self._fp = None
        self.status = 'detached'
        self.note = ''

    def alive(self):
        return bool(self.pm and self.pm.handle)

    # ---------------------------------------------------------- 定位
    def locate(self, progress=None):
        """定位 LevelDataManager。优先 vtable 快速路径, 否则全量指纹扫描。"""
        if not self.attach():
            return False
        self.status = 'locating'
        t0 = time.time()

        # 快速路径: 已知类 vtable (跨关卡/重启有效, Mono 类 vtable 不变)
        if self.vtable:
            self.note = '快速重定位中…'
            cands = self._fp.scan_candidates(known_vtable=self.vtable)
            if len(cands) == 1:
                self._set_base(cands[0])
                self.note = f'重定位成功 ({time.time()-t0:.1f}s)'
                return True

        self.note = '扫描游戏内存中…'
        cands = self._fp.scan_candidates()
        dt = time.time() - t0
        self.candidates = cands
        if not cands:
            self.status = 'locating'
            self.note = f'未找到资源对象 ({dt:.1f}s)，请确认已进入关卡'
            return False
        if len(cands) == 1:
            self._set_base(cands[0])
            self.note = f'定位成功 ({dt:.1f}s)'
            return True
        # 多候选: 按 techLevel/kill 合理性排序, 但保留选择权
        cands.sort(key=lambda c: (-(c['tech'] or 0), -(c['kill'] or 0)))
        self.status = 'ambiguous'
        self.note = f'发现 {len(cands)} 个候选，请选择'
        return False

    def pick(self, addr):
        for c in self.candidates:
            if c['addr'] == addr:
                self._set_base(c)
                self.note = '已选择候选'
                return True
        return False

    def _set_base(self, info):
        self.base = info['addr']
        self.vtable = info['vtable']
        self.status = 'ready'
        self.refresh()

    # ---------------------------------------------------------- 读写
    def refresh(self):
        if not self.base:
            return False
        m = self.pm.read_i32(self.base + OFF_MONEY)
        r = self.pm.read_i32(self.base + OFF_ROCK)
        if m is None or r is None:
            self.detach()
            self.note = '读取失败，连接已断开'
            return False
        self.money, self.rock = m, r
        return True

    def set_money(self, val):
        val = max(0, min(1000000, int(val)))
        if self.base and self.pm.write_i32(self.base + OFF_MONEY, val):
            self.money = val
            return True
        return False

    def set_rock(self, val):
        val = max(0, min(10000, int(val)))
        if self.base and self.pm.write_i32(self.base + OFF_ROCK, val):
            self.rock = val
            return True
        return False

    def snapshot(self):
        return {
            'status': self.status, 'pid': self.pid, 'base': self.base,
            'money': self.money, 'rock': self.rock, 'note': self.note,
            'candidates': self.candidates,
        }


if __name__ == '__main__':
    link = GameLink()
    print('attach:', link.attach())
    t0 = time.time()
    ok = link.locate()
    print(f'locate: {ok} in {time.time()-t0:.1f}s')
    snap = link.snapshot()
    print('status:', snap['status'], '| note:', snap['note'])
    print('base:', hex(snap['base']) if snap['base'] else None,
          '| money:', snap['money'], '| rock:', snap['rock'])
    for c in snap['candidates'][:10]:
        print(f"  cand {c['addr']:#x} vtable={c['vtable']:#x} "
              f"money={c['money']} rock={c['rock']} tech={c['tech']} kill={c['kill']}")
