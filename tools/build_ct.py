#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate the reworked Cheat Table for Minimalist Tower Defense v1.2.22 (v3).

v3 fixes vs v2:
  - Locate script writes step-by-step diagnostics to verify_result.txt as it runs,
    so a hang or failure leaves evidence of the exact step.
  - mono_class_getStaticFieldAddress is called with a real domain id (mono_enumDomains()[1])
    instead of '' — the empty-domain form is a suspected pipe-block cause.
  - Instance pointer resolution has two strategies: static field lookup, then
    reflection invoke of get_Instance (mono_invoke_method).
  - No error() calls (modal dialogs); failures are logged and the script returns.
  - A table-load LuaScript auto-runs locate after auto-attaching to the game,
    so enabling works with zero clicks (manual 【1】 remains as re-run).
"""
import os
from xml.sax.saxutils import escape

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cheat-table',
                   'Minimalist Tower Defense v1.2.22 重构版.CT')

LOCATE_CORE = r'''
local REPORT = 'verify_result.txt'
local L = {}
local function log(m)
  if #L < 400 then L[#L + 1] = tostring(m) end
  print('[MTD] ' .. tostring(m))
end
local function flush(tag)
  pcall(function()
    local f = io.open(REPORT, 'w')
    if not f then error('open failed') end
    f:write('MTD locate report ' .. os.date('%Y-%m-%d %H:%M:%S') .. ' [' .. tostring(tag) .. ']\n')
    f:write(table.concat(L, '\n') .. '\n')
    f:close()
  end)
end
local function safe(fn, ...)
  local ok, a, b, c = pcall(fn, ...)
  if not ok then
    log('pcall error: ' .. tostring(a))
    return nil
  end
  return a, b, c
end
local function valid(p)
  p = tonumber(p)
  return p and p ~= 0 and p > 0x10000 and p < 0x800000000000
end
local function hex(p)
  p = tonumber(p)
  return p and string.format('0x%X', p) or 'nil'
end

log('=== locate start ===')
flush('start')

if not mono_findClass then
  log('FAIL: mono_findClass unavailable (CE Mono support not loaded)')
  flush('fail-no-mono')
  return
end

-- attach to the game if not attached
if not getAddressSafe('$process') then
  log('no process attached -> auto attach via UnityWndClass')
  local pid = safe(getWindowProcessID, findWindow('UnityWndClass'))
  log('window pid = ' .. tostring(pid))
  if pid and pid ~= 0 then safe(openProcess, pid) end
end
if not getAddressSafe('$process') then
  log('FAIL: game process not attached. Start the game first.')
  flush('fail-no-process')
  return
end

if not safe(mono_findClass, '', 'LevelDataManager') then
  log('findClass failed -> LaunchMonoDataCollector')
  if LaunchMonoDataCollector then safe(LaunchMonoDataCollector) end
  for i = 1, 5 do
    if safe(mono_findClass, '', 'LevelDataManager') then break end
    log('findClass retry ' .. i)
    sleep(400)
  end
end

-- field offsets (money/rock on LevelDataManager, wudi on GameManager)
local function fieldOffsets(clsName, want)
  local cid = safe(mono_findClass, '', clsName)
  log(clsName .. ' cid = ' .. tostring(cid))
  if not cid or cid == 0 then return nil end
  local flds = safe(mono_class_enumFields, cid, true)
  if type(flds) ~= 'table' then flds = safe(mono_class_enumFields, cid) end
  if type(flds) ~= 'table' then flds = {} end
  log(clsName .. ' field count = ' .. tostring(#flds))
  local out = { cid = cid }
  for i = 1, #flds do
    local f = flds[i]
    local nm = tostring(f.name)
    local off = tonumber(f.offset) or 0
    local st = f.isStatic and 'static' or 'inst'
    if want[nm] or nm == 'instance' then
      log(string.format('  %s::%s %s off=0x%X parent=%s', clsName, nm, st, off, tostring(f.parent)))
    end
    if want[nm] and not f.isStatic then out[nm] = off end
    if nm == 'instance' and f.isStatic then
      out.instField = f
      out.instDecl = f.parent
      out.instOff = off
    end
  end
  return out
end

local ldm = fieldOffsets('LevelDataManager', { money = 1, rock = 1 })
local gm = fieldOffsets('GameManager', { wudi = 1 })
flush('fields')
if not ldm or not gm then flush('fail-class'); return end
if not (ldm.money and ldm.rock and gm.wudi) then
  log('FAIL: offsets missing (money=' .. tostring(ldm.money) .. ' rock=' .. tostring(ldm.rock) .. ' wudi=' .. tostring(gm.wudi) .. ')')
  flush('fail-offsets')
  return
end

-- instance pointer resolution
local function staticBaseOf(cid)
  local doms = safe(mono_enumDomains)
  local d = (type(doms) == 'table') and doms[1] or nil
  log('mono_enumDomains()[1] = ' .. tostring(d))
  if d then
    local b = safe(mono_class_getStaticFieldAddress, d, cid)
    log('staticBase(dom,' .. tostring(cid) .. ') = ' .. hex(b))
    if valid(b) then return b end
  end
  local b2 = safe(mono_class_getStaticFieldAddress, '', cid)
  log('staticBase(empty,' .. tostring(cid) .. ') = ' .. hex(b2))
  return b2
end

local function invokeInstance(info, clsName)
  -- quiet strategy B: call get_Instance() via reflection (proven reliable at runtime)
  local parent = safe(mono_class_getParent, info.cid)
  local mid = parent and safe(mono_class_findMethod, parent, 'get_Instance') or nil
  if not mid or mid == 0 then mid = safe(mono_class_findMethod, info.cid, 'get_Instance') end
  if not mid or mid == 0 then return 0 end
  local res = safe(mono_invoke_method, nil, mid, nil, {})
  local p = tonumber(res)
  if not p and type(res) == 'table' then p = tonumber(res.result) or tonumber(res[1]) end
  return valid(p) and p or 0
end

local function resolveInstance(info, clsName)
  -- strategy A: static field 'instance' on declaring class
  if info.instField then
    local decl = info.instDecl
    if not decl or decl == 0 then decl = safe(mono_class_getParent, info.cid) end
    log(clsName .. ' instance decl class = ' .. tostring(decl))
    local base = decl and staticBaseOf(decl) or nil
    if valid(base) then
      local slot = base + (info.instOff or 0)
      local p = safe(readQword, slot)
      log(string.format('%s strategyA slot=%s ptr=%s', clsName, hex(slot), hex(p)))
      if valid(p) then return p, slot end
    end
  end
  flush('strategyA-' .. clsName)
  -- strategy B: invoke get_Instance()
  local parent = safe(mono_class_getParent, info.cid)
  local mid = parent and safe(mono_class_findMethod, parent, 'get_Instance') or nil
  if not mid or mid == 0 then mid = safe(mono_class_findMethod, info.cid, 'get_Instance') end
  log(clsName .. ' get_Instance method = ' .. tostring(mid))
  if mid and mid ~= 0 then
    local res = safe(mono_invoke_method, nil, mid, nil, {})
    log(clsName .. ' invoke result = ' .. tostring(res) .. ' (type ' .. type(res) .. ')')
    local p = tonumber(res)
    if not p and type(res) == 'table' then p = tonumber(res.result) or tonumber(res[1]) end
    log(clsName .. ' strategyB ptr = ' .. hex(p))
    if valid(p) then return p, 0 end
  end
  flush('strategyB-' .. clsName)
  log(clsName .. ' instance NOT resolved yet (will retry via timer)')
  return 0, 0
end

local ldmPtr, ldmSlot = resolveInstance(ldm, 'LevelDataManager')
local gmPtr, gmSlot = resolveInstance(gm, 'GameManager')
flush('instance')

_G.MTD = _G.MTD or {}
if _G.MTD.timer then pcall(function() _G.MTD.timer.destroy() end); _G.MTD.timer = nil end

local function bind(name, addr)
  if not valid(addr) then return end
  safe(unregisterSymbol, name)
  safe(registerSymbol, name, addr, true)
end

local function bindAll()
  if valid(ldmPtr) then
    bind('MTD_Money', ldmPtr + ldm.money)
    bind('MTD_Rock', ldmPtr + ldm.rock)
    bind('MTD_LDM', ldmPtr)
  end
  if valid(gmPtr) then
    bind('MTD_Wudi', gmPtr + gm.wudi)
    bind('MTD_GM', gmPtr)
  end
end

local function refresh()
  -- quiet periodic refresh: strategy A slot re-read if known, else re-invoke get_Instance
  if ldmSlot ~= 0 then
    local p = safe(readQword, ldmSlot)
    if valid(p) then ldmPtr = p end
  end
  if gmSlot ~= 0 then
    local p = safe(readQword, gmSlot)
    if valid(p) then gmPtr = p end
  end
  if ldmSlot == 0 then
    local p = invokeInstance(ldm, 'LevelDataManager')
    if valid(p) then ldmPtr = p end
  end
  if gmSlot == 0 then
    local p = invokeInstance(gm, 'GameManager')
    if valid(p) then gmPtr = p end
  end
  bindAll()
end

refresh()

local okt, timer = pcall(createTimer, nil)
if not okt or not timer then okt, timer = pcall(createTimer, getMainForm()) end
if okt and timer then
  timer.Interval = 800
  timer.OnTimer = refresh
  _G.MTD.timer = timer
  log('refresh timer started (800ms)')
else
  log('WARN: timer create failed: ' .. tostring(timer))
end

-- final probe
log('--- probe ---')
log('offsets: money=' .. hex(ldm.money) .. ' rock=' .. hex(ldm.rock) .. ' wudi=' .. hex(gm.wudi))
log('LevelDataManager.instance ptr = ' .. hex(ldmPtr) .. ' slot=' .. hex(ldmSlot))
log('GameManager.instance ptr      = ' .. hex(gmPtr) .. ' slot=' .. hex(gmSlot))
if valid(ldmPtr) then
  log('money value = ' .. tostring(safe(readInteger, ldmPtr + ldm.money)))
  log('rock  value = ' .. tostring(safe(readInteger, ldmPtr + ldm.rock)))
else
  log('money/rock values: N/A (instance pending) - 进入关卡后定时器自动补上')
end
if valid(gmPtr) then
  log('wudi value  = ' .. tostring(safe(readByte, gmPtr + gm.wudi)))
end
log('MTD_Money -> ' .. hex(safe(getAddressSafe, 'MTD_Money')))
log('MTD_Rock  -> ' .. hex(safe(getAddressSafe, 'MTD_Rock')))
log('MTD_Wudi  -> ' .. hex(safe(getAddressSafe, 'MTD_Wudi')))
log('=== locate done ===')
flush('done')
'''

LOCATE_ENABLE = '{$lua}\nif syntaxcheck then return end\nlocal core_ok, core_err = xpcall(function()\n' + LOCATE_CORE + '\nend, function(e) return tostring(e) end)\nif not core_ok then\n  print("[MTD] FATAL: " .. tostring(core_err))\n  pcall(function()\n    local f = io.open(\'verify_result.txt\', \'a\')\n    if f then f:write("FATAL: " .. tostring(core_err) .. "\\n"); f:close() end\n  end)\nend\n'

LOCATE_DISABLE = r'''{$lua}
if syntaxcheck then return end
if _G.MTD and _G.MTD.timer then
  pcall(function() _G.MTD.timer.destroy() end)
  _G.MTD.timer = nil
end
pcall(unregisterSymbol, 'MTD_Money')
pcall(unregisterSymbol, 'MTD_Rock')
pcall(unregisterSymbol, 'MTD_Wudi')
'''

# auto-run at table load: plain Lua (no {$lua} directive - LuaScript section is raw Lua)
AUTO_RUN = (
    'local core_ok, core_err = xpcall(function()\n'
    + LOCATE_CORE
    + '\nend, function(e) return tostring(e) end)\n'
    'if not core_ok then\n'
    "  print('[MTD] FATAL: ' .. tostring(core_err))\n"
    '  pcall(function()\n'
    "    local f = io.open('verify_result.txt', 'a')\n"
    "    if f then f:write('FATAL: ' .. tostring(core_err) .. '\\n'); f:close() end\n"
    '  end)\n'
    'end\n'
)


def lock_script(val_sym, target_sym, default, gain_method):
    enable = '''{$lua}
if syntaxcheck then return end
autoAssemble([[alloc(%(vs)s,4)
registersymbol(%(vs)s)
%(vs)s:
dd #%(d)s]])
_G.MTD = _G.MTD or {}
if _G.MTD.lock_%(ts)s then pcall(function() _G.MTD.lock_%(ts)s.destroy() end) end
local lastv = -1
local function tick()
  local a = getAddressSafe('%(ts)s')
  local v = getAddressSafe('%(vs)s')
  if not (a and v and a ~= 0) then return end
  local val = readInteger(v)
  writeInteger(a, val)
  -- 值变化时触发一次游戏内更新事件，让 UI 立即刷新
  if val ~= lastv then
    lastv = val
    pcall(function()
      local cid = mono_findClass('', 'LevelDataManager')
      local mid = mono_findMethod('', 'LevelDataManager', '%(gm)s')
      if mid and mid ~= 0 and cid then
        mono_invoke_method(nil, mid, getAddressSafe('MTD_LDM'), {{type = vtDword, value = 0}})
      end
    end)
  end
end
local okt, t = pcall(createTimer, nil)
if not okt or not t then okt, t = pcall(createTimer, getMainForm()) end
if okt and t then
  t.Interval = 100
  t.OnTimer = tick
  _G.MTD.lock_%(ts)s = t
end
''' % {'vs': val_sym, 'ts': target_sym, 'd': default, 'gm': gain_method}
    disable = '''{$lua}
if syntaxcheck then return end
if _G.MTD and _G.MTD.lock_%(ts)s then
  pcall(function() _G.MTD.lock_%(ts)s.destroy() end)
  _G.MTD.lock_%(ts)s = nil
end
autoAssemble([[unregistersymbol(%(vs)s)
dealloc(%(vs)s)]])
''' % {'vs': val_sym, 'ts': target_sym}
    return enable, disable


gold_en, gold_dis = lock_script('MTD_GoldVal', 'MTD_Money', '1000000', 'GainMoney')
rock_en, rock_dis = lock_script('MTD_RockVal', 'MTD_Rock', '10000', 'GainRock')

UI_SYNC = r'''{$lua}
if syntaxcheck then return end
-- 手动改完数值后点本条目：触发 GainMoney(0)/GainRock(0)，游戏 UI 立即刷新显示
local inst = getAddressSafe('MTD_LDM')
if not inst or inst == 0 then print('[MTD] 请先启用【1】资源定位'); return end
local function fire(methodName)
  pcall(function()
    local mid = mono_findMethod('', 'LevelDataManager', methodName)
    if mid and mid ~= 0 then
      mono_invoke_method(nil, mid, inst, {{type = vtDword, value = 0}})
    end
  end)
end
fire('GainMoney')
fire('GainRock')
print('[MTD] UI refresh triggered')
'''


def aa_entry(desc, en, dis, children=''):
    return f'''    <CheatEntry>
      <Description>{escape(desc)}</Description>
      <Options moActivateChildrenAsWell="1" moDeactivateChildrenAsWell="1"/>
      <VariableType>Auto Assembler Script</VariableType>
      <AssemblerScript>{escape('[ENABLE]' + chr(10) + en + '[DISABLE]' + chr(10) + dis)}</AssemblerScript>
      <CheatEntries>
{children}      </CheatEntries>
    </CheatEntry>
'''


def value_entry(desc, vtype, addr, signed=0):
    return f'''        <CheatEntry>
          <Description>{escape(desc)}</Description>
          <ShowAsSigned>{signed}</ShowAsSigned>
          <VariableType>{escape(vtype)}</VariableType>
          <Address>{escape(addr)}</Address>
        </CheatEntry>
'''


def header(desc):
    return f'''    <CheatEntry>
      <Description>{escape(desc)}</Description>
      <GroupHeader>1</GroupHeader>
      <Address>0</Address>
    </CheatEntry>
'''


WRITE_TEST = r'''{$lua}
if syntaxcheck then return end
local REPORT = 'verify_result.txt'
local function probe(sym, label, testv)
  local a = getAddressSafe(sym)
  if not a or a == 0 then return label .. ': SKIP (符号未解析 - 先启用【1】并在关卡内等待数秒)' end
  local orig = readInteger(a)
  writeInteger(a, testv)
  local got = readInteger(a)
  writeInteger(a, orig)
  local ok = (got == testv)
  return string.format('%s: write %d -> read %d -> restore %d  %s', label, testv, got, orig, ok and 'PASS' or 'FAIL')
end
local lines = {
  'MTD write test ' .. os.date('%Y-%m-%d %H:%M:%S'),
  probe('MTD_Money', 'money', 111222),
  probe('MTD_Rock',  'rock',  3344),
}
print('[MTD] ' .. table.concat(lines, ' | '))
pcall(function()
  local f = io.open(REPORT, 'a')
  if not f then error('open failed') end
  f:write(table.concat(lines, '\n') .. '\n')
  f:close()
end)
'''

entries = []
entries.append(header('"==== 极简塔防 Minimalist Tower Defense  修改器重构版 v3 ===="'))
entries.append(header('"适配 v1.2.22 (buildid 27567234) | 加载本表即自动附加并解析 | 需 CE 7.x Mono 支持"'))
entries.append(header('"改数值后点【8】UI同步让界面立即刷新; 或做任意金币变动(如买塔)自动刷新"'))
entries.append(header('"说明: 脚本明文重构版，由 tools/build_ct.py 可复现构建"'))
entries.append(header('"金币钳制上限 1000000 / 水晶上限 10000 (GainMoney/GainRock)"'))

entries.append(aa_entry('"【1】资源定位 (加载时已自动执行; 勾选=重新解析并刷新日志)"', LOCATE_ENABLE, LOCATE_DISABLE))

entries.append(f'''    <CheatEntry>
      <Description>"【2】金币数量 (双击数值修改 -> 再点【8】UI同步或买座塔即可显示)"</Description>
      <ShowAsSigned>0</ShowAsSigned>
      <VariableType>4 Bytes</VariableType>
      <Address>MTD_Money</Address>
    </CheatEntry>
''')
entries.append(f'''    <CheatEntry>
      <Description>"【3】水晶数量 (双击数值修改 -> 再点【8】UI同步或做次变动即可显示)"</Description>
      <ShowAsSigned>0</ShowAsSigned>
      <VariableType>4 Bytes</VariableType>
      <Address>MTD_Rock</Address>
    </CheatEntry>
''')

entries.append(aa_entry('"【4】锁定金币 - 持续写为下方设定值"', gold_en, gold_dis,
                        value_entry('"锁定值 (可改)"', '4 Bytes', 'MTD_GoldVal')))
entries.append(aa_entry('"【5】锁定水晶 - 持续写为下方设定值"', rock_en, rock_dis,
                        value_entry('"锁定值 (可改)"', '4 Bytes', 'MTD_RockVal')))

entries.append(f'''    <CheatEntry>
      <Description>"【6】免费建造/升级 (填 1 后建造升级不再扣金币水晶; 恢复填 0)"</Description>
      <ShowAsSigned>0</ShowAsSigned>
      <VariableType>Byte</VariableType>
      <Address>MTD_Wudi</Address>
    </CheatEntry>
''')

entries.append(aa_entry('"【7】写读回自检 (瞬时写入测试值并还原，结果追加到 verify_result.txt)"', WRITE_TEST, ''))
entries.append(aa_entry('"【8】UI同步 (手动改完数值后点此，让游戏界面立即刷新显示)"', UI_SYNC, ''))

xml = f'''<?xml version="1.0" encoding="utf-8"?>
<CheatTable CheatEngineTableVersion="45">
  <CheatEntries>
{''.join(entries)}  </CheatEntries>
  <LuaScript>
    <LuaScriptEntry Name="MTD auto locate">{escape(AUTO_RUN)}</LuaScriptEntry>
  </LuaScript>
  <UserdefinedSymbols/>
</CheatTable>
'''

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8', newline='') as f:
    f.write(xml)
print('written:', OUT, os.path.getsize(OUT), 'bytes')

import xml.etree.ElementTree as ET
ET.parse(OUT)
print('XML OK')
