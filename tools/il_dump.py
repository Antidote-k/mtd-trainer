GAME_DIR = GAME_DIR  # 按本机 Steam 库路径修改

import dnfile, os
from dncil.cil.body import CilMethodBody
from dncil.cil.body.reader import CilMethodBodyReaderBase

managed = GAME_DIR + r'\Minimalist Tower Defense_Data\Managed'
pe = dnfile.dnPE(os.path.join(managed, 'Assembly-CSharp.dll'))
md = pe.net.mdtables

class Reader(CilMethodBodyReaderBase):
    def __init__(self, data):
        self.data = data
        self.pos = 0
    def read(self, n):
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b
    def tell(self):
        return self.pos
    def seek(self, off):
        self.pos = off
        return self.pos

def find_methods(typename, methodname=None):
    out = []
    for td in md.TypeDef:
        if str(td.TypeName) != typename:
            continue
        for mr in td.MethodList:
            m = mr.row
            if methodname is None or str(m.Name) == methodname:
                out.append((str(td.TypeName), m))
    return out

def resolve_token(tok):
    table = tok >> 24
    rid = tok & 0xFFFFFF
    try:
        if table == 0x0A:
            row = md.MemberRef.rows[rid - 1]
            cls = row.Class
            cname = '?'
            try:
                clsrow = cls.row if hasattr(cls, 'row') else cls
                n = getattr(clsrow, 'TypeName', None) or getattr(clsrow, 'Name', None)
                if n:
                    cname = str(n)
            except Exception:
                pass
            return f'{cname}::{row.Name}'
        if table == 0x06:
            row = md.MethodDef.rows[rid - 1]
            return f'MethodDef::{row.Name}'
        if table == 0x04:
            row = md.Field.rows[rid - 1]
            return f'Field::{row.Name}'
        if table == 0x2B:
            row = md.MethodSpec.rows[rid - 1]
            m = row.Method
            mrow = m.row if hasattr(m, 'row') else m
            n = getattr(mrow, 'Name', None)
            return f'MethodSpec::{n}'
        if table == 0x01:
            row = md.TypeRef.rows[rid - 1]
            return f'TypeRef {row.TypeNamespace}.{row.TypeName}'
        if table == 0x02:
            row = md.TypeDef.rows[rid - 1]
            return f'TypeDef {row.TypeName}'
    except Exception as e:
        return f'tok0x{tok:08X}({e})'
    return f'tok0x{tok:08X}'

def dump(typename, methodname):
    for tn, m in find_methods(typename, methodname):
        print(f'=== {tn}::{methodname} RVA=0x{m.Rva:X} ===')
        raw = pe.get_data(m.Rva, 0x4000)
        body = CilMethodBody(Reader(raw))
        for ins in body.instructions:
            extra = ''
            op = ins.operand
            if hasattr(op, 'value') and isinstance(op.value, int):
                extra = '   ; ' + resolve_token(op.value)
            elif isinstance(op, int) and op > 0xFFFF:
                extra = '   ; ' + resolve_token(op)
            print(f'  IL_{ins.offset:04X}: {ins.opcode.name:12s} {op if op is not None else ""}{extra}')
        print()

dump('LevelDataManager', 'set_Money')
dump('LevelDataManager', 'set_Rock')
dump('LevelDataManager', 'GainMoney')
dump('LevelDataManager', 'GainRock')
dump('MapTowerManager', 'BuildTower')
dump('UpgradeButton', 'OnButtonClicked')

# Singleton base chain
for td in md.TypeDef:
    if str(td.TypeName) == "Singleton`1":
        ext = td.Extends
        row = ext.row if hasattr(ext, 'row') else ext
        print('Singleton`1 extends:', type(row).__name__)
        for attr in ('TypeName', 'TypeNamespace', 'Name'):
            print('  ', attr, getattr(row, attr, 'N/A'))
        if hasattr(row, 'Signature'):
            print('  blob:', bytes(row.Signature.value).hex())
