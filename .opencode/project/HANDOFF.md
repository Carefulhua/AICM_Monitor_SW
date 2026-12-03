# Project Handoff

- Updated: 2026-12-03
- Branch: Factory-Manual
- Commit: f4ae438（已推送 origin/Factory-Manual）
- Session focus: 工厂版拆成 DIP 功能测 / 手动测试两个版本，判定后自动上传 MES

## Current Objective

双版本工厂包已生成并验证；等待现场用真实 MES（192.168.20.100:8090）分别验证 DIP 与手动测试工序的 04/05 报文。

## Completed

- `Factory-DIP`（f18193d）：判定连续稳定 3 秒自动上传，取消「手动测试MES上传」「DIP功能测上传」两个按钮；工序 `TEST-海思拓DIP功能测试`。
- `Factory-Manual`（f4ae438）：同一套自动上传代码，仅 `config/mes.json.process` 改为 `TEST-海思拓手动测试工序`。
- 两个分支均基于 `Factory`（6b0c483）：只保留判定/总览/相机/IO 四页，删除曲线/报文/发送面板。
- `docs/需求说明书.md`、`docs/decisions.md`、`SPEC.md`、`tools/mes_mock_server.py` 已同步自动上传口径。
- 发布包：
  - `dist/AICM-NT4K DV监控界面` = DIP 版（可直接运行）
  - `dist/AICM-NT4K DV监控界面_DIP功能测.zip`
  - `dist/AICM-NT4K DV监控界面_手动测试.zip`

## Current Changes

- 工作区干净；仅约定排除项未跟踪：`data/mes_upload_sample.json`、`dbc/DVtest-0911.dbc`。

## Decisions and Findings

- 自动上传触发：判定结果（PASS/FAIL + NG 项集合）连续稳定 3 秒；同一 SN 只传一次。
- 网络失败冷却 30 秒后自动重试；重新扫码或重新启动测试解除锁定；停止测试时数据充足则补发一次。
- 工序名称由发布版本固定，不再由按钮选择；两分支仅 `config/mes.json.process` 不同。
- 上传前仍落盘 `data/mes_last_upload.{json,txt}`，发送审计仍写 `data/mes_send.log`。

## Verification

- `python3 tests/test_report.py` → TEST PASS。
- `tests/mes_ui_check.py`（Windows，两个分支各跑一次）→ MES UI CHECK PASS，含自动上传、新 SN 二次上传、NG 分支、慢速非阻塞。
- 包内检查：四页签存在，曲线/报文/发送页签及模块不存在，无两个上传按钮文案，`process` 分别为 DIP/手动，URL 均为工厂地址。

## Blockers and Risks

- 现场 MES 未实测：工单 `DQ2206ZSC0160` 是否接受两个工序名、05 过站段位是否与现场一致，仍需联调确认。
- `tests/smoke_ui.py` 仍有既有 `verdict not PASS` 仿真波动（dev/Factory 均复现），与本次改动无关。
- Jetson Thor HDMI 接触摸屏无信号事项未完结；需用户提供 `card3-HDMI-A-1` 的 `enabled/dpms/modes`、`dmesg`、`edid-decode`。

## Exact Next Actions

1. 现场分别运行 DIP 包与手动包，扫码后等判定稳定，核对 `data/mes_last_upload.txt` 与 MES 返回。
2. 若 MES 拒绝，查 `data/mes_send.log` 的 `SEND`/`RESP`，确认工序名与 05 段位。
3. 视需要把 `dev` 也升级为自动上传（当前 dev 仍保留两个按钮，完整 7 页）。
