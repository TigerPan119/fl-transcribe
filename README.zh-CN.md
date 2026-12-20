# FL Transcribe 中文快速入门

[English](README.md) · [事件格式](references/transcription.md) · [FL Studio 配置](references/fl-studio.md)

这个技能帮助你和编程智能体一起扒谱。先分析录音、校对旋律与和声，再按声部导出可编辑的 MIDI。复杂混音需要逐声部听辨。单旋律分析工具适用于独奏或已隔离的声部。

## 先跑通示例

在仓库根目录使用 Python 3.9 或更高版本。以下命令适用于 macOS，原创示例无需付费音源。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/doctor.py
python examples/demo.py work
python scripts/analyze.py work/lead.wav --guide --low 180 --high 1200 --output work/draft.json
python scripts/score.py examples/lantern.json --midi work/keys.mid --concert work/concert.mid
```

听一下 `work/lantern.wav`，再将 `work/concert.mid` 导入 DAW。八秒的示例包含 3 个声部、43 个音符。可以把单旋律草稿和示例 JSON 中的 17 个主旋律音符对照。最后一条命令从手写的示例谱生成 MIDI。再次运行时换用新的输出路径。

## 作为 Codex 技能使用

按[英文安装步骤](README.md#use-with-codex)将仓库克隆到技能目录。如果已有同名的私人版本，先保留原安装，在独立目录试用公开版。

> 用 $fl-transcribe 扒这个文件夹里的录音。用技能目录下的 Python 虚拟环境，保留弱起和速度变化，分开旋律、贝斯、和声和打击乐。交付分轨 MIDI，说明不确定的小节。原曲只用于分析。

FLP 写入和渲染目前只在 macOS 的 FL Studio 2026、特定 Basic 模板和本机 AudioUnit 上验证过。不兼容时可将 MIDI 导入宿主自行分配音源。只加载可信工程和预置，勿把私人音频、插件或采样库提交到仓库。

[MIT 许可证](LICENSE)
