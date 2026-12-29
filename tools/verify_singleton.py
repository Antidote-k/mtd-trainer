GAME_DIR = GAME_DIR  # 按本机 Steam 库路径修改

import dnfile
from dncil.cil.body import CilMethodBody
from dncil.cil.body.reader import CilMethodBodyReaderBase

pe = dnfile.dnPE(GAME_DIR + r'\Minimalist Tower Defense_Data\Managed\Assembly-CSharp.dll')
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

# 1) Singleton`1.instance field flags (raw bytes of Flags column)
for td in md.TypeDef:
    if str(td.TypeName) == "Singleton`1":
        for fr in td.FieldList:
            f = fr.row
            print('field', f.Name, 'sig', bytes(f.Signature.value).hex())
            flags = f.Flags
            print('  repr flags:', flags)
            for attr in ('fdStatic', 'fdLiteral', 'fdPrivate', 'fdPublic'):
                print('  ', attr, '=', getattr(flags, attr, 'N/A'))

# 2) get_Instance IL — expect ldsfld of instance
for td in md.TypeDef:
    if str(td.TypeName) != "Singleton`1":
        continue
    for mr in td.MethodList:
        m = mr.row
        if str(m.Name) not in ('get_Instance', 'Awake'):
            continue
        print(f'=== Singleton`1::{m.Name} ===')
        body = CilMethodBody(R(pe.get_data(m.Rva, 0x2000)))
        for ins in body.instructions:
            op = ins.operand
            tok = op.value if hasattr(op, 'value') else None
            extra = ''
            if tok and (tok >> 24) == 0x04:
                rid = tok & 0xFFFFFF
                extra = ' ; Field::' + str(md.Field.rows[rid - 1].Name)
            print(f'  IL_{ins.offset:04X}: {ins.opcode.name} {op if op is not None else ""}{extra}')
