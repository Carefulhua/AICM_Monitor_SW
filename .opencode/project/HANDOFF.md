# Project Handoff

- Updated: 2026-12-14
- Branch: dev（完整 7 页）；工厂分支 `Factory-DIP` / `Factory-Manual`
- Commits: dev `576a0ca`、Factory-Manual `95fc701`、Factory-DIP `af1ec30`（均已推送）
- Session focus: 三版本同步 MCU 261214 DBC，并在 IO 页展示 SOC 新信号

## Current Objective

三个版本已同步新 DBC 与 SOC 新信号展示，发布包已重建；等待现场用真实 MES 联调。

## Completed

- 三版本 DBC 统一为 MCU 261214 版本：移除 CAN1TEST~4，新增 `SocTXStatus4.SN`（64 位）、`SocTXStatus2.Pps/SwiQE/Hdmi`。
- `config/signals.json` 增加 Pps/SwiQE/Hdmi 描述与 status（0=异常/1=正常），三路纳入自动判定；SN 只加描述，不参与判定。
- `ui/panel_io.py` Row3 Col1 新增「SOC 状态」组与 SN 十进制显示（`str(raw)`）。
- `can_driver/simulator.py` 补发 Pps/SwiQE/Hdmi=1 与 `SocTXStatus4(SN=0x260917000320)`。
- 完整版 `dev` 已同步工厂版公共逻辑：自动上传、SN 严格校验、扫码枪任意焦点、每件独立开始时间、失败重传；保留曲线/报文/发送三页。
- 曲线页支持 80h 长时监控：新增 SQLite `curve_buckets` 分钟桶（min/max/avg/n，保留 96h），avg + min/max 包络、超限标红、每通道高/低/超限统计、全部/24h/6h/1h、滚轮/拖动、绝对时间轴、悬停分钟值；重启加载，清空时清曲线。 曲线页只保留板温/SOC温度，CPU 负载曲线已移除（2026-12-15）。
- `can_monitor.spec` 打包时排除 `~$` Office 临时锁文件。

## Verification

- `tests/test_report.py` → TEST PASS（三分支）。
- `tests/smoke_ui.py` → SMOKE TEST PASS，verdict PASS 144 项。
- `tests/mes_ui_check.py` → MES UI CHECK PASS（dev / Factory-Manual）。
- `tests/test_logpanel.py` → LOG PANEL RENDER PASS。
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
