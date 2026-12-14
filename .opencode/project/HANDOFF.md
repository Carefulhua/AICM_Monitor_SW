# Project Handoff

- Updated: 2026-12-14
- Branch: dev
- Commit: 待提交（完整版同步自动上传/SN 校验/失败重传）
- Session focus: 完整版（7 页）与工厂版公共逻辑对齐

## Current Objective

`dev` 完整版已同步工厂版公共逻辑，等待提交/推送；工厂版发布包保持 2026-12-07 状态。

## Completed

- `dev` 完整版保留「曲线」「报文」「发送」三页与对应面板、`tests/test_logpanel.py`。
- 完整版取消两个上传按钮，改为判定连续稳定 3 秒自动上传 04+05。
- 同步 SN 严格校验（12 位纯数字 + `YYMMDD`）、USB 扫码枪任意焦点自动填入、variant=`dev`。
- 同步每件扫码独立开始时间、网络失败重传队列（换件不丢）。
- `config/mes.json` 固定 `process=TEST-海思拓手动测试工序`，保留本机 MES URL；`config/app.json` 增加 `variant=dev`。
- 工厂版 `Factory-DIP`（`57249d0` + 记忆 `544f3d2`）、`Factory-Manual`（`7735db0` + 记忆 `94e7c47`）均为自动上传、4 页。
- 发布包：`dist/AICM-NT4K DV监控界面`（DIP 版）、`..._DIP功能测.zip`、`..._手动测试.zip`。

## Current Changes

- `dev` 工作区待提交：`ui/main_window.py`、`config/mes.json`、`config/app.json`、`tests/mes_ui_check.py`、`docs/需求说明书.md`、`docs/decisions.md`、`SPEC.md`、`.opencode/project/MEMORY.md`、`.opencode/project/HANDOFF.md`。
- 仅约定排除项未跟踪：`data/mes_upload_sample.json`、`dbc/DVtest-0911.dbc`；另有专利交底书文档未跟踪。

## Decisions and Findings

- 三版公共逻辑一致；差异只在页面数量、`config/mes.json.process`、`config/app.json.variant`。
- 完整版 `variant=dev`、工序手动测试；工厂 DIP/手动分别固定各自工序。
- 网络失败结果保留 `_mes_failed` 队列，30 秒冷却重传；每件扫码独立 `_mes_start_ts`。

## Verification

- `python3 tests/test_report.py` → TEST PASS。
- Windows `tests/test_logpanel.py` → LOG PANEL RENDER PASS。
- Windows `tests/mes_ui_check.py` → MES UI CHECK PASS；含 `non-SN barcode rejected`、`per-unit start time`、`failed upload kept/retried after rescan`。
- 离屏检查：7 页签为 判定/总览/相机/IO 状态/曲线/报文/发送；`variant=dev`、`process=TEST-海思拓手动测试工序`；无 `mes_btn`/`mes_dip_btn`。

## Blockers and Risks

- 真实 MES 未联调：需现场确认 `DQ2206ZSC0160` 接受两个工厂工序名、05 过站段位一致。
- `tests/smoke_ui.py` 仍有既有 `verdict not PASS` 仿真波动。
- Jetson Thor HDMI 接触摸屏无信号事项未完结。

## Exact Next Actions

1. 提交并推送 `dev`（代码 + 文档/记忆）。
2. 现场用真实 MES 验证三个版本的 04/05 报文与工序名。
3. 如完整版需要发布包，再单独打包。
