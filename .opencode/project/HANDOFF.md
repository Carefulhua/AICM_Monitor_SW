# Project Handoff

- Updated: 2026-12-07
- Branch: Factory-Manual（`Factory-DIP` 同步）
- Commit: Factory-Manual `7735db0`、Factory-DIP `57249d0`（每件独立开始时间 + 失败重传）
- Session focus: 双工厂版本 + 判定稳定后自动上传 + 界面显示分支名 + USB 扫码枪自动填 SN + SN 严格校验 + 连续换件时间/失败重传

## Current Objective

双版本工厂包已生成并验证，界面可直接区分 DIP / 手动测试；等待现场用真实 MES（192.168.20.100:8090）分别验证两个工序的 04/05 报文。

## Completed

- `Factory-DIP`：自动上传代码 + 工序 `TEST-海思拓DIP功能测试`，`config/app.json.variant=Factory-DIP`。
- `Factory-Manual`：同一套自动上传代码 + 工序 `TEST-海思拓手动测试工序`，`variant=Factory-Manual`。
- 两个分支均基于 `Factory`（6b0c483）：只保留判定/总览/相机/IO 四页，删除曲线/报文/发送面板。
- 界面区分：窗口标题 `AICM-NT4K DV监控界面 - <variant>`；工具栏 `MES <variant> · <工序短名> · 自动上传`。`variant` 仅展示，不进入 MES 报文。
- USB 扫码枪：主窗口启动即聚焦 SN 框；应用级事件过滤器把按钮/页签等非输入控件上的字符与回车自动转入 SN 框，扫完即填入 SN，不需要手动点击或填写。
- SN 规则：去空白后必须全部是数字且正好 12 位（6 位 `YYMMDD` + 6 位序列号，如 `260917000320`）；含 `#`/`$`/`￥`/字母等其它字符视为扫到别的条码，不截取数字，弹非阻塞「SN 无效」框 + 状态栏红字 + 蜂鸣；不足 12 位或日期非法同样报错，不启动新判定周期。
- 上传前二次校验：自动上传、停止补发、`_start_mes_upload` 都重新读取 SN 框并校验；非法 SN 不上传，提示「SN 无效，未上传 MES」或「SN 无效，请重新扫码后再上传」。
- 连续换件（不点停止）：每件 04/05 段 8 的测试开始时间取该件扫码时间（`_mes_start_ts`）；上传失败的完整结果进入重传队列，换件后仍按 30 秒冷却后台重传，不因扫入新 SN 而丢弃；重传成功不会误标新件。
- `docs/需求说明书.md`、`docs/decisions.md`、`SPEC.md`、`tools/mes_mock_server.py` 已同步自动上传与分支名口径。
- 发布包：
  - `dist/AICM-NT4K DV监控界面` = DIP 版（可直接运行）
  - `dist/AICM-NT4K DV监控界面_DIP功能测.zip`
  - `dist/AICM-NT4K DV监控界面_手动测试.zip`

## Current Changes

- 工作区干净；仅约定排除项未跟踪：`data/mes_upload_sample.json`、`dbc/DVtest-0911.dbc`。

## Decisions and Findings

- 自动上传触发：判定结果（PASS/FAIL + NG 项集合）连续稳定 3 秒；同一 SN 只传一次。
- 网络失败冷却 30 秒后自动重试；重新扫码或重新启动测试解除锁定；停止测试时数据充足则补发一次。
- 工序名称由发布版本固定（`config/mes.json.process`），不再由按钮选择；两分支仅 process/variant 不同。
- 版本分支名只用于界面展示，避免现场混用两个软件。

## Verification

- `python3 tests/test_report.py` → TEST PASS（两个分支）。
- `tests/mes_ui_check.py`（Windows，两个分支各跑一次）→ MES UI CHECK PASS，含自动上传、新 SN 二次上传、NG 分支、慢速非阻塞、variant 出现在窗口标题与工具栏、焦点在按钮上扫描仍自动填入 SN 框、SN 12 位与日期校验、复合条码拒绝并弹错误框、非法 SN 在自动上传/停止补发/直接上传三条路径都被拦截、连续换件每件段 8 时间前进、上传失败后换件仍保留并重传。
- 包内检查：419 文件；config process/variant 分别为 DIP/手动；URL 均为工厂地址；仅 4 个页签，无上传按钮文案。

## Blockers and Risks

- 现场 MES 未实测：工单 `DQ2206ZSC0160` 是否接受两个工序名、05 过站段位是否与现场一致，仍需联调确认。
- `tests/smoke_ui.py` 仍有既有 `verdict not PASS` 仿真波动（dev/Factory 均复现），与本次改动无关。
- Jetson Thor HDMI 接触摸屏无信号事项未完结；需用户提供 `card3-HDMI-A-1` 的 `enabled/dpms/modes`、`dmesg`、`edid-decode`。

## Exact Next Actions

1. 现场分别运行 DIP 包与手动包，确认标题/工具栏显示对应分支名，扫码后等判定稳定，核对 `data/mes_last_upload.txt` 与 MES 返回。
2. 若 MES 拒绝，查 `data/mes_send.log` 的 `SEND`/`RESP`，确认工序名与 05 段位。
3. 视需要把 `dev` 也升级为自动上传（当前 dev 仍保留两个按钮，完整 7 页）。
