# Project Handoff

- Updated: 2026-12-15
- Branch: dev（完整 7 页）；工厂分支 `Factory-DIP` / `Factory-Manual`
- Commits: dev `f1aefd7`、Factory-Manual `0539fb1`、Factory-DIP `9f02bb5`（均已推送）
- Session focus: 报文页显示 SocTXStatus 解析值；DBC Hdmi 改为 2 bit

## Current Objective

报文页已显示 SocTXStatus 逐信号解析值，三版本 DBC 已同步 Hdmi 2 bit，发布包已重建；等待现场用真实 MES 联调。

## Completed

- 三版本 DBC 统一为 MCU 261214 版本：移除 CAN1TEST~4，新增 `SocTXStatus4.SN`（64 位）、`SocTXStatus2.Pps/SwiQE/Hdmi`。
- `config/signals.json` 增加 Pps/SwiQE/Hdmi 描述与 status（0=异常/1=正常），三路纳入自动判定；SN 只加描述，不参与判定。
- `ui/panel_io.py` Row3 Col1 新增「SOC 状态」组与 SN 十进制显示（`str(raw)`）。
- `can_driver/simulator.py` 补发 Pps/SwiQE/Hdmi=1 与 `SocTXStatus4(SN=0x260917000320)`。
- 完整版 `dev` 已同步工厂版公共逻辑：自动上传、SN 严格校验、扫码枪任意焦点、每件独立开始时间、失败重传；保留曲线/报文/发送三页。
- 曲线页支持 80h 长时监控：新增 SQLite `curve_buckets` 分钟桶（min/max/avg/n，保留 96h），avg + min/max 包络、超限标红、每通道高/低/超限统计、全部/24h/6h/1h、滚轮/拖动、绝对时间轴、悬停分钟值；重启加载，清空时清曲线。 曲线页只保留板温/SOC温度，CPU 负载曲线已移除（2026-12-15）。
- 报文页「解析值」列对 `SocTXStatus*` 系列逐信号解码展示：状态位显示正常/异常，非 0/1 显示 `raw(文本)`（如 `Hdmi=3(正常)`），`SN` 显示十进制；其他报文保留数值通道摘要。
- DBC `Hdmi` 由 1 bit 改为 `44|2@1+ [0|3]`，匹配 MCU 把 Hdmi=3 放在 bit44-45 的打包；三版本 DBC 已同步。
- `can_monitor.spec` 打包时排除 `~$` Office 临时锁文件。

## Verification

- `tests/test_report.py` → TEST PASS（三分支）。
- `tests/smoke_ui.py` → SMOKE TEST PASS，verdict PASS 144 项。
- `tests/mes_ui_check.py` → MES UI CHECK PASS（dev / Factory-Manual）。
- `tests/test_logpanel.py` → LOG PANEL RENDER PASS（SocTXStatus2 含 `Hdmi=3(正常)`，SocTXStatus4 含 `SN=1421226032435`）。
- `tests/test_verdict.py` / `tests/test_report.py` / `tests/test_curve_buckets.py` → TEST PASS。
- 三个发布包：420 / 420 / 567 文件；DBC 均为 `Hdmi : 44|2@1+`；完整版 `ui.panel_log` 含 `SocTXStatus` 与 `SN=` 解析逻辑。
- 三个发布包内：signals 含 Pps/SwiQE/Hdmi/SN；SN 未进 status；DBC 含 SocTXStatus4；无 `~$` 锁文件；panel_io 含 `soc_grp`/`sn_label`；process/variant 正确。

## Release Packages

- `dist/AICM-NT4K DV监控界面` = DIP 版（可直接运行）
- `dist/AICM-NT4K DV监控界面_DIP功能测.zip`
- `dist/AICM-NT4K DV监控界面_手动测试.zip`
- `dist_dev/AICM-NT4K DV监控界面` = 完整版（可直接运行）
- `dist/AICM-NT4K DV监控界面_完整版.zip`

## Blockers and Risks

- 现场真实 MES 尚未联调：确认工单接受两个工序名、05 过站段位一致。
- `dbc/~$DVtest_output.xlsx` 是 Excel 打开时的临时锁文件，打包已忽略；不要提交。
- 专利交底书 `.docx`/`.md` 仍未跟踪，未纳入本次提交。

## Exact Next Actions

1. 现场分别运行三个包，核对 IO 页 PPS/SwiQE/HDMI 与 SN 显示。
2. 用真实 MES 验证 DIP/手动工序的 04/05 报文。
