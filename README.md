# 极简塔防修改器（Minimalist Tower Defense Trainer）

针对 Unity 单机游戏《极简塔防》（Minimalist Tower Defense，Steam appid 2617400，实测版本 v1.2.22）的独立内存修改器。

**不依赖 Cheat Engine**：直接读写游戏进程内存，通过结构指纹在运行时定位 `LevelDataManager` 单例并自适应解析字段偏移，跨重开局可快速重定位。同时附带重构后的 Cheat Engine 表（脚本明文、可复现构建）与完整的逆向审查报告。

## 功能

- 金币 / 水晶实时显示（0.3 秒刷新）
- 数值写入与锁定（持续写入，消耗秒回）
- 一键拉满：金币 1,000,000 + 水晶 10,000（与游戏 `GainMoney`/`GainRock` 钳制一致）
- 重开局后一键重新定位（缓存 MonoVTable 指针，比首次快）

## 使用步骤

1. 启动游戏《极简塔防》，**进入任意关卡**（天数走起来）
2. 运行修改器（Release 页下载 exe，或 `python mtd_app.py`）
3. 点 **「连接并定位」**（自动进行，约 10–30 秒，只需一次）
4. 定位成功后：改数值 → 「写入」/回车；「锁定」持续写入；「一键拉满」直接补满
5. 重开新一局后点「重新定位」

## 仓库结构

| 路径 | 说明 |
|---|---|
| `mtd_core.py` | 内存核心：进程读写 + 结构指纹定位（Win32 API + numpy） |
| `mtd_app.py` | CustomTkinter 图形界面 |
| `test_*.py` | 实测脚本（定位 / 写读回 / 诊断） |
| `spec/` | PyInstaller 打包配置（windowed / console 两版） |
| `cheat-table/` | 重构版 CE 表 v1.2.22（脚本明文，无加密块） |
| `tools/build_ct.py` | CE 表生成脚本（可复现构建） |
| `tools/verify*.py`、`tools/il_dump.py`、`tools/layout_scan.py` | 静态取证脚本（IL / 布局 / 版本） |
| `docs/审查报告.md` | 原表深度审查与重构报告（含内嵌 Lua 安全审计） |
| Release | [`MTD-Trainer.exe`](https://github.com/Antidote-k/mtd-trainer/releases/latest)（即 `极简塔防修改器.exe`，单文件免安装） |

## 定位原理（v1.2.22 实测）

`LevelDataManager (Singleton<LevelDataManager> : MonoBehaviour)` 结构布局：

```
+0x00 MonoVTable*   +0x10 m_CachedPtr*    +0x18 levelData_SO*
+0x20 sunnyTowerList*  +0x28 money(i32)  +0x2C rock(i32)  +0x30 techLevel  +0x34 killCount
```

- 去歧义：`MonoBehaviour.m_CachedPtr` 解引用得到 Unity 原生对象，其 vtable 必落在 `UnityPlayer.dll` 模块区间，随机堆对象命中概率可忽略
- 类名验证：经 `MonoVTable → MonoClass → name` 读出 `"LevelDataManager"` 精确比对，唯一命中
- 快速重定位：首次定位缓存 MonoVTable 指针（类级唯一），重扫描仅匹配该值

## 从源码构建

```bash
pip install customtkinter numpy pyinstaller
pyinstaller spec/极简塔防修改器.spec          # 产物在 dist/
python tools/build_ct.py                     # 重新生成 cheat-table/*.CT
```

工具脚本默认按 Steam 库路径 `D:\SteamLibrary\steamapps\common\Minimalist Tower Defense` 读取游戏文件，安装位置不同请修改脚本顶部 `GAME_DIR`。

## 许可与声明

- 代码以 [MIT](LICENSE) 许可开源；Cheat Engine 表与文档随仓库同许可分发。
- **仅限单机使用**，请勿用于联机或竞技场景。
- 本项目与游戏作者无关，仅供学习研究内存机制与逆向分析技术。
