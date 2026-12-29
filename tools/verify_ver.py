GAME_DIR = GAME_DIR  # 按本机 Steam 库路径修改

import os
data = open(GAME_DIR + r'\Minimalist Tower Defense_Data\globalgamemanagers','rb').read()
idx = data.find(b'1.2.22')
print('offset 0x%X' % idx)
print('before4:', data[idx-8:idx].hex())
print('around:', data[idx-60:idx+20])
i2 = data.find(b'Minimalist Tower Defense')
print('product at 0x%X, dist=%d' % (i2, idx-i2))
base = GAME_DIR + r'\Minimalist Tower Defense_Data'
for fn in ('resources.assets', 'globalgamemanagers.assets'):
    d = open(os.path.join(base, fn),'rb').read()
    j = d.find(b'1.2.22')
    print(fn, 'found' if j>=0 else 'not found', hex(j) if j>=0 else '')
