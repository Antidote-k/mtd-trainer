GAME_DIR = GAME_DIR  # 按本机 Steam 库路径修改

import dnfile, struct, re, datetime, os
from dncil.cil.body import CilMethodBody
from dncil.cil.body.reader import CilMethodBodyReaderBase

base = GAME_DIR
managed = os.path.join(base, 'Minimalist Tower Defense_Data', 'Managed')
pe = dnfile.dnPE(os.path.join(managed, 'Assembly-CSharp.dll'))
md = pe.net.mdtables

class R(CilMethodBodyReaderBase):
    def __init__(self, d):
        self.d = d
        self.p = 0
    def read(self, n):
        b = self.d[self.p:self.p + n]
        self.p += n
        return b
    def tell(self):
        return self.p
    def seek(self, o):
        self.p = o
        return self.p

def method_token_name(tok):
    rid = tok & 0xFFFFFF
    t = tok >> 24
    try:
        if t == 0x06:
            return str(md.MethodDef.rows[rid - 1].Name)
        if t == 0x0A:
            return str(md.MemberRef.rows[rid - 1].Name)
    except Exception:
        pass
    return None

# tokens for GainMoney / GainRock from earlier dump: MethodDef 0x0600022C / 0x0600022D
targets = {}
for td in md.TypeDef:
    tname = str(td.TypeName)
    for mr in td.MethodList:
        m = mr.row
        nm = str(m.Name)
        if tname == 'LevelDataManager' and nm in ('GainMoney', 'GainRock', 'ResetData', 'OnLevelLoadedEvent', 'OnLevelStartEvent', 'set_Money', 'set_Rock'):
            tok = 0x06000000 | (md.MethodDef.rows.index(m) + 1)
            targets[tok] = f'{tname}::{nm}'

print('target tokens:', {hex(k): v for k, v in targets.items()})

# find all callers across all methods
print('--- callers ---')
for td in md.TypeDef:
    tname = str(td.TypeName)
    for mr in td.MethodList:
        m = mr.row
        if not m.Rva:
            continue
        try:
            body = CilMethodBody(R(pe.get_data(m.Rva, 0x8000)))
        except Exception:
            continue
        for ins in body.instructions:
            op = ins.operand
            tok = op.value if hasattr(op, 'value') else (op if isinstance(op, int) else None)
            if tok in targets:
                print(f'  {tname}::{m.Name}  ->  {targets[tok]}  ({ins.opcode.name})')

# IL of ResetData / OnLevelLoadedEvent / OnLevelStartEvent
def dump_il(tname, mname):
    for td in md.TypeDef:
        if str(td.TypeName) != tname:
            continue
        for mr in td.MethodList:
            m = mr.row
            if str(m.Name) != mname:
                continue
            print(f'=== {tname}::{mname} ===')
            body = CilMethodBody(R(pe.get_data(m.Rva, 0x8000)))
            for ins in body.instructions:
                op = ins.operand
                tok = op.value if hasattr(op, 'value') else None
                extra = ''
                if tok and (tok >> 24) in (0x06, 0x0A, 0x04):
                    extra = ' ; ' + (method_token_name(tok) or hex(tok))
                print(f'  IL_{ins.offset:04X}: {ins.opcode.name} {op if op is not None else ""}{extra}')

for mn in ('ResetData', 'OnLevelLoadedEvent', 'OnLevelStartEvent'):
    dump_il('LevelDataManager', mn)

# context around "1.2.22" in globalgamemanagers
data = open(os.path.join(base, 'Minimalist Tower Defense_Data', 'globalgamemanagers'), 'rb').read()
idx = data.find(b'1.2.22')
while idx != -1:
    ctx = data[max(0, idx - 80):idx + 40]
    printable = ''.join(chr(c) if 32 <= c < 127 else '.' for c in ctx)
    print(f'1.2.22 @ 0x{idx:X}: {printable}')
    idx = data.find(b'1.2.22', idx + 1)

# timestamps
for ts in (1797915098, 1798517204):
    print(ts, '->', datetime.datetime.fromtimestamp(ts))

# mono dll export sanity
mono = os.path.join(base, 'MonoBleedingEdge', 'EmbedRuntime', 'mono-2.0-bdwgc.dll')
raw = open(mono, 'rb').read()
for name in (b'mono_compile_method', b'mono_get_jit_info', b'mono_find_method', b'mono_class_get_fields', b'mono_conc_hashtable_lookup'):
    print(name.decode(), 'present' if name in raw else 'MISSING')
