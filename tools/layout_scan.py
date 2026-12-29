GAME_DIR = GAME_DIR  # 按本机 Steam 库路径修改

import dnfile, os, sys

managed = GAME_DIR + r'\Minimalist Tower Defense_Data\Managed'

def load(fn):
    return dnfile.dnPE(os.path.join(managed, fn))

pe_game = load('Assembly-CSharp.dll')
pe_unity = load('UnityEngine.CoreModule.dll')

class TypeInfo:
    def __init__(self, ns, name, base, fields):
        self.ns, self.name, self.base, self.fields = ns, name, base, fields

def collect(pe):
    md = pe.net.mdtables
    types = {}
    for td in md.TypeDef:
        name = str(td.TypeName)
        fields = []
        for fr in td.FieldList:
            f = fr.row
            fields.append((str(f.Name), bytes(f.Signature.value)))
        base = None
        ext = td.Extends
        if ext is not None:
            row = ext.row if hasattr(ext, 'row') else ext
            if row is not None:
                ns = getattr(row, 'TypeNamespace', None)
                nm = getattr(row, 'TypeName', None)
                if nm is not None:
                    base = f'{ns}.{nm}' if ns else str(nm)
                elif row.__class__.__name__ == 'TypeSpec':
                    base = '<TypeSpec>'
        types[name] = TypeInfo(str(td.TypeNamespace), name, base, fields)
    return types

g = collect(pe_game)
u = collect(pe_unity)
alltypes = {**u, **g}

def chain(name, seen=None):
    seen = seen if seen is not None else []
    t = alltypes.get(name)
    if t is None:
        return seen
    seen.append(name)
    if t.base and t.base not in seen and not t.base.startswith('System.'):
        chain(t.base.split('.')[-1], seen)
    return seen

SZ = {0x01:1, 0x02:1, 0x03:2, 0x04:4, 0x05:8, 0x06:4, 0x07:8, 0x08:4,
      0x09:8, 0x0a:4, 0x0b:4, 0x0c:4, 0x0d:8, 0x0e:8, 0x11:8, 0x12:8, 0x1c:1}

def field_size(sig):
    if not sig or sig[0] != 0x06:
        return 8
    t = sig[1]
    return SZ.get(t, 8)

def layout(classname):
    names = chain(classname)
    print(f'--- layout of {classname} chain={names} ---')
    off = 0x10  # MonoObject header 64-bit: vtable* + sync* = 16
    for tn in reversed(names):
        t = alltypes.get(tn)
        if not t:
            print(f'  <unknown base {tn}> assuming +8')
            off += 8
            continue
        for fname, fsig in t.fields:
            sz = field_size(fsig)
            align = 8 if sz >= 8 else 4
            if off % align:
                off += align - (off % align)
            print(f'  +0x{off:02X}  {tn}::{fname}  (size {sz}, sig {fsig.hex()})')
            off += sz
    print(f'  total instance size ~0x{off:X}')

for cls in ('LevelDataManager', 'GameSaveData', 'GameDataManager', 'CoinPanelController',
            'MoneyPanelController', 'MapTowerManager', 'SunTower', 'UpgradeButton'):
    layout(cls)
    print()
