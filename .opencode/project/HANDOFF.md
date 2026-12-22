# Project Handoff

- Updated: 2026-12-22
- Branch: dev（完整 7 页）；工厂分支 `Factory-DIP` / `Factory-Manual`
- Commits: dev `2f927e3`、Factory-Manual `5952f6f`、Factory-DIP `2520a41`（总览电源分排；均已推送）
- Session focus: I2C 迁移到相机页 + 相机/I2C Ser 标签备注 V 编号（三版本）

## Current Objective

报文页已修复：无 conversion 通道的报文也显示解析值，选中行下方显示完整解析值；三版本已用仓库最新 DBC（Hdmi 4 bit）重新打包；等待现场用真实 MES 联调。

## Completed

- 总览页电源电压改为 4 列分排：主供电 `VBATT_P/VBATT_SOC_P/IGN/TBOX_WP`；MCU 域 `VCC_12V/VCC_3V3/VDD_1V25/CAN0_INH`；SOC 域 `DC17V/DC17VHV/DV12VGMSL/DC5V/DC5V0S/DC5VMV/DC3V3/DC3V3S/DC1V8S/SYS_VIN_SV`（4 列）；`AD1/AD2` 单独一行；`tests/check_overview_layout.py` 校验位置。
- IO 页「以太网链路状态」标签增加端口/连接位置备注：`ETH0.1 (P1 / T1-1--1&2)` … `ETH0.9 (P9 / T1-2--5&6)`、`ETH0.7 (P7 / MCU)`、`ETH0.8 (P8 / SOC)`、`ETH1.1 (10G)`；映射在 `ETH_LABELS`，仅显示不改判定。
- 相机页「I2C 链路状态」Serdes 标签增加 V 编号备注：`I2C0 Ser (V1)`、`I2C1 Ser (V2)`、`I2C2 Ser (V3)`、`I2C3 Ser (V5)`、`I2C4 Ser (V6)`、`I2C5 Ser (V7)`、`I2C6 Ser (V9)`、`I2C7 Ser (V10)`、`I2C8 Ser (V11)`、`I2C9 Ser (V13)`、`I2C10 Ser (V14)`；Des 标签保持 `I2C0~3 Des`。
- 相机页状态矩阵列标题备注 V 编号（`Cam0 (V1)`、`Cam1 (V2)`、`Cam2 (V3)`、`Cam3 (V5)`、`Cam4 (V6)`、`Cam5 (V7)`、`Cam6 (V9)`、`Cam7 (V10)`、`Cam8 (V11)`、`Cam9 (V13)`、`Cam10 (V14)`）；映射在 `CAM_VERSION_LABELS`，仅显示，不改信号名/判定。
- I2C 链路状态（`I2cDes0-3` + `I2cSer0-10`，15 路 LED）从 IO 状态页移到相机页 FPS 行下方、辅助状态上方；IO 页不再显示 I2C；自动判定与 MES 上报不变（仍按 `SocTXStatus2` 状态位参与判定）。
- 三版本 DBC 同步为 MCU 261217 版本（`SocTXStatus2` 新增 `USB : 27|1@1+`）；其余差异仅为属性重排与 `VFrameFormat` 1624 2→0 元数据，无其他信号/报文变更。
- USB 检查仅完整版 `dev` 与 `Factory-DIP`：`config/signals.json` 增加 USB 描述与 status（0=异常/1=正常），IO 页 SOC 状态组增加 USB，仿真器发 `USB=1`；`Factory-Manual` 仅更新 DBC，不检查也不显示 USB。
- 三版本 DBC 统一为 MCU 261214 版本：移除 CAN1TEST~4，新增 `SocTXStatus4.SN`（64 位）、`SocTXStatus2.Pps/SwiQE/Hdmi`。
- `config/signals.json` 增加 Pps/SwiQE/Hdmi 描述与 status（0=异常/1=正常），三路纳入自动判定；SN 只加描述，不参与判定。
- `ui/panel_io.py` Row3 Col1 新增「SOC 状态」组与 SN 十进制显示（`str(raw)`）。
- `can_driver/simulator.py` 补发 Pps/SwiQE/Hdmi=1 与 `SocTXStatus4(SN=0x260917000320)`。
- 完整版 `dev` 已同步工厂版公共逻辑：自动上传、SN 严格校验、扫码枪任意焦点、每件独立开始时间、失败重传；保留曲线/报文/发送三页。
- 曲线页支持 80h 长时监控：新增 SQLite `curve_buckets` 分钟桶（min/max/avg/n，保留 96h），avg + min/max 包络、超限标红、每通道高/低/超限统计、全部/24h/6h/1h、滚轮/拖动、绝对时间轴、悬停分钟值；重启加载，清空时清曲线。 曲线页只保留板温/SOC温度，CPU 负载曲线已移除（2026-12-15）。
- 报文页「解析值」列对 `SocTXStatus*` 及所有无 conversion 通道报文（`McuCanStatus`、`McuLSDStatus`、`Mcu_USV_Status`、`DVtest_Switch`、`HSD_PORT_Status` 等）逐信号解码展示：状态位显示正常/异常，非 0/1 显示 `raw(文本)`（如 `Hdmi=3(正常)`），`SN` 显示十进制；有 conversion 的报文保留数值通道摘要。
- 报文页表格下方新增「选中行完整解析值」只读面板，选中行显示时间/ID/报文、数据(hex) 与完整解析值，解决长解析值被单行省略的问题。
- DBC 以仓库最新 `dbc/DVtest.dbc` 为准（`Hdmi : 44|4@1+`），三版本 DBC 已同步。
- 导出报文 CSV：`*_frames.csv` 增 `data_bin`、`parsed` 列（`data_hex` 大写），hex/bin/解析值与报文页共用 `data/frame_format.py:summarize_frame()`；`MainWindow.on_export()` 传 decoder 回调，三版本导出均带解析值。
- CSV 写入统一 `utf-8-sig`（带 BOM），修复 Windows Excel 打开导出文件中文解析值乱码；`tests/test_logpanel.py` 校验 BOM 并用 `utf-8-sig` 读取。
- 导出 CSV 默认基础文件名带本地日期时间 `dvtest_YYYYMMDD_HHMMSS`（`default_export_name()`），生成 `dvtest_YYYYMMDD_HHMMSS_signals.csv` / `_frames.csv`；用户手改文件名时按输入名导出；三分支一致。
- `can_monitor.spec` 打包时排除 `~$` Office 临时锁文件。

## Verification

- `tests/check_overview_layout.py` → PASS（三分支，20 张电压卡按 VOLTAGE_ROWS 4 列摆放，AD1/AD2 独立行）。
- `tests/check_io_labels.py` → PASS：dev/Factory-DIP 30 个 IO 标签、Factory-Manual 29 个；相机页 `i2c_grp` 含全部 15 路 key，IO 页无 `i2c_grp`；相机列标题 `CamN (Vx)` 映射全对；以太网 10 路标签备注逐项断言通过；I2C Ser 标签 `I2C0 Ser (V1)`…`I2C10 Ser (V14)` 与 Des 标签 `I2C0~3 Des` 断言通过；喂入 `SocTXStatus2` 后相机页 I2C LED 按 `is_status_normal` 刷新（正常绿/异常红）。
- `tests/test_report.py` → TEST PASS（三分支）。
- `tests/smoke_ui.py` → SMOKE TEST PASS，dev/DIP verdict PASS 145 项（含 USB）；Manual 无 USB 判定（144 项）。
- `tests/test_verdict.py` → TEST PASS（dev/DIP 含 USB 0 异常、1 正常用例）；`Factory-Manual` 验证 USB 不在 status/decoder.statuses。
- `tests/test_logpanel.py` → LOG PANEL RENDER PASS（SocTXStatus2 含 `Hdmi=3(正常)`、`USB=异常`）。
- `tests/mes_ui_check.py` → MES UI CHECK PASS（dev / Factory-Manual）。
- `tests/test_logpanel.py` → LOG PANEL RENDER PASS（SocTXStatus2 含 `Hdmi=3(正常)`，SocTXStatus4 含 `SN=1421226032435`，McuCanStatus 含 `CAN1_Status=正常`，选中行详情面板通过；导出 CSV 列/data_hex/data_bin/parsed 与页面一致；`default_export_name` 输出 `dvtest_20261217_114530`）。
- 两工厂分支：`EXPORT PARSE CHECK PASS`（导出 CSV 含 `Hdmi=3(正常)`、`SN=1421226032435`、大写 hex/bin）+ Windows `smoke_ui.py` → SMOKE TEST PASS。
- `tests/test_verdict.py` / `tests/test_report.py` / `tests/test_curve_buckets.py` → TEST PASS。
- 三个发布包（总览电压分排已打包）：423 / 423 / 570 条目；DBC 均为 `Hdmi : 44|4@1+`；`ui.panel_camera` 含 `CAM_VERSION_LABELS`/`cam_headers`/`I2C_SER_VERSION_LABELS` 及 `I2C0~10 Ser (Vx)` 标签；完整版 `ui.panel_log` 含 `SocTXStatus`/`SN=` 解析、`_update_detail` 与 `detail` 面板。
- 三个发布包内：signals 含 Pps/SwiQE/Hdmi/SN；SN 未进 status；DBC 含 SocTXStatus4；无 `~$` 锁文件；panel_io 含 `soc_grp`/`sn_label`；process/variant 正确。

## Release Packages

- `dist/AICM-NT4K DV监控界面` = DIP 版（可直接运行，含 I2C 迁移）
- `dist_manual` = 手动工厂版（可直接运行，含 I2C 迁移）
- `dist/AICM-NT4K DV监控界面_DIP功能测.zip`
- `dist/AICM-NT4K DV监控界面_手动测试.zip`
- `dist_dev/AICM-NT4K DV监控界面` = 完整版（可直接运行，含 I2C 迁移）
- `dist/AICM-NT4K DV监控界面_完整版.zip`

## Blockers and Risks

- 现场真实 MES 尚未联调：确认工单接受两个工序名、05 过站段位一致。
- `dbc/~$DVtest_output.xlsx` 是 Excel 打开时的临时锁文件，打包已忽略；不要提交。
- 专利交底书 `.docx`/`.md` 仍未跟踪，未纳入本次提交。

## Exact Next Actions

1. 现场分别运行三个包，核对 IO 页 PPS/SwiQE/HDMI/USB 与 SN 显示（USB 仅完整版/DIP）。
2. 用真实 MES 验证 DIP/手动工序的 04/05 报文。
