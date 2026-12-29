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

for td in md.TypeDef:
    if str(td.TypeName) == 'SunTower':
        for mr in td.MethodList:
            m = mr.row
            if str(m.Name) == 'Update':
                body = CilMethodBody(R(pe.get_data(m.Rva, 0x8000)))
                calls = []
                for ins in body.instructions:
                    op = ins.operand
                    tok = op.value if hasattr(op, 'value') else (op if isinstance(op, int) else None)
                    if tok and (tok >> 24) in (0x06, 0x0A, 0x2B):
                        rid = tok & 0xFFFFFF
                        try:
                            if tok >> 24 == 0x06:
                                nm = str(md.MethodDef.rows[rid - 1].Name)
                            elif tok >> 24 == 0x0A:
                                nm = str(md.MemberRef.rows[rid - 1].Name)
                            else:
                                nm = 'MethodSpec'
                        except Exception:
                            nm = '?'
                        calls.append(nm)
                print('SunTower.Update calls (unique):', sorted(set(calls)))

for td in md.TypeDef:
    if str(td.TypeName) == 'GameManager':
        ext = td.Extends
        row = ext.row if hasattr(ext, 'row') else ext
        print('GameManager extends:', type(row).__name__, getattr(row, 'TypeName', '?'))
        if hasattr(row, 'Signature'):
            print('  base blob:', bytes(row.Signature.value).hex())
        for fr in td.FieldList:
            f = fr.row
            if str(f.Name) in ('wudi', 'unlimitedTower', 'useFastAnime', 'forTheWorthy', 'killWithK'):
                print('  field', f.Name, bytes(f.Signature.value).hex())

import re
data = open(GAME_DIR + r'\Minimalist Tower Defense_Data\globalgamemanagers', 'rb').read()
for m in re.finditer(rb'[\x20-\x7e]{3,40}', data[:0x10000]):
    s = m.group().decode()
    if any(k in s.lower() for k in ('version', 'ver', '1.', '2.')):
        print('ggm str:', s)
