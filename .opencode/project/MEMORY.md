# Project Memory

AICM-NT4K DV 监控上位机（CAN 报文监控 / MES 上报）。Durable, verified project knowledge.

## Architecture and Constraints

- Python 3 + PyQt5 + pyqtgraph + SQLite；无第三方网络库（MES 用 stdlib `urllib.request`，见 DECISIONS）。Spec: [can_monitor.spec](can_monitor.spec)。
- 数据流：`can_driver/`（3 套适配器）→ `data/model.py:record()` 收帧 + `refresh()` 定时快照 → `data/decoder.py` 解码 → `ui/` 面板。
- CAN 适配器：ZLG 官方 WinUSB 库 / ZQWL CDC 库（`zlg_can.py`，`PCAN:` 前缀路由 → [pcan_adapter.py](can_driver/pcan_adapter.py)）。
- MES 链路：`mes/report.py`（数据模型）→ `mes/protocol.py`（commandString 组包/解析）→ `mes/client.py`（编排/重试）→ `mes/transport.py`（urllib HTTP）。04 命令格式见 docs/decisions.md。
- MES 自动上传（2026-12-14，`dev` / `Factory-DIP` / `Factory-Manual` 全部）：扫码并启动测试后，判定结果（PASS/FAIL + NG 项集合）连续稳定 3 秒自动上传；同一 SN 只传一次；网络失败 30 秒后重试，失败结果保留重传队列、换件不丢；每件 04/05 段 8 取该件扫码时间；停止测试数据充足则补发一次。三版界面均无上传按钮：`dev` 保留完整 7 页（含曲线/报文/发送），两个工厂版为 4 页。
- MES 工序由 `config/mes.json.process` 固定，不再由按钮选择：`Factory-DIP` = `TEST-海思拓DIP功能测试`，`Factory-Manual` = `TEST-海思拓手动测试工序`；两分支仅此配置不同，均基于精简后的 `Factory`（判定/总览/相机/IO 四页）。
- MES 上传口径（2026-11-06）：白名单 26 路传原始数值，其余自动判定项按 PASS=1/FAIL=0 追加（约 142 项，7 项/条），MES 结论与判定页一致。
- 替代判限：MES 参数。

## Conventions

- 提交排除项：`dvtest_*.csv`、`data/export_test_*.csv`、`data/shots/*`、`dbc/DVtest-0911.dbc`（见 docs/decisions.md 末行）。
- DBC 的 min/max 是**编码量程不是限值**；限值唯一来源 = 固件 `DV_CAN.c` 窗口 → `tools/gen_limits.py` 生成 `config/limits.json`（工艺值走 `MANUAL_LIMITS`）。
- 电压合格性 = MCU 状态位与 limits 窗口交叉校验（`data/limits.py:judge()`），不单信 bit。
- 空载电压判定（2026-11）：`AD1`/`AD2`/`IGN`/`TBOX_WP` **<1V PASS**（上界开区间），`CAN0_INH` **17~21V PASS**；这 5 路 `ignore_status=true`，忽略固件从未赋值的状态位。限值定义在 `tools/gen_limits.py` 的 `MANUAL_LIMITS`/`EXCLUSIVE_UPPER`/`IGNORE_STATUS`。
- 温度 9 路限值（2026-11-04 起）：**0~85℃**。
- 自动判定（2026-11-04）：`data/verdict.py` 汇总 29 路限值 + 全部健康状态位 + DUT 16 条报文；全 PASS 才 PASS。`ui/panel_verdict.py` 是「判定」页签（置顶），每 1 秒自动刷新、无按钮，明细原地更新以保留滚动/展开状态。排除 0x680 测试开关、`ignore_status` 状态位、`CAN1~4TEST`、Vector 占位报文。`json_msg_missing` 语义为 0=正常。
- 以太网判定范围（2026-11-05）：自动判定只判 `eth0_1`/`eth0_7`/`eth0_8`/`eth1_1`；`eth0_2~6`、`eth0_9` 标 `verdict_skip`，IO 面板仍显示但不参与判定。当前总检查项：dev/DIP 145，Manual 144（USB 仅 dev/DIP）。
- MCU 261214 DBC（2026-12-14）：移除 CAN1TEST~4，新增 `SocTXStatus4.SN`（64 位）与 `SocTXStatus2.Pps/SwiQE/Hdmi`（0=异常/1=正常）；三路纳入自动判定，SN 仅在 IO 页以十进制展示；仿真器补发这些信号。DBC 以仓库 `dbc/DVtest.dbc` 为准（2026-12-15 最新 `Hdmi` 为 `44|4@1+`），判定仍按 >=1 正常。
- MCU 261217 DBC（2026-12-17）：`SocTXStatus2` 新增 `USB : 27|1@1+`（MCU Data[3] bit3），其余为属性重排与 `VFrameFormat` 1624 2→0 元数据。USB 0=异常/1=正常，仅 dev 与 Factory-DIP 纳入判定、IO 页 SOC 状态组与仿真器 `USB=1`；Factory-Manual 仅同步 DBC，不检查 USB。
- 报文页解析（2026-12-15，仅 dev）：`ui/panel_log.py` 对 `SocTXStatus*` 及所有无 conversion 通道的报文（`McuCanStatus` 等）逐信号显示解码值，状态位显示正常/异常、非 0/1 原始值显示 `raw(文本)`，SN 十进制；有 conversion 的报文保留数值摘要；表格下方「选中行完整解析值」面板显示完整解析值。
- 报文 CSV 导出（2026-12-17，三版本）：`*_frames.csv` 列为 `timestamp/frame_id/msg_name/data_hex(大写)/data_bin/parsed`，与报文页共用 `data/frame_format.py:summarize_frame()`；`MainWindow.on_export()` 传 decoder 回调给 `DataStorage.export_csv()`；工厂版虽无报文页，导出同样带 hex/bin/解析值。CSV 统一 `encoding="utf-8-sig"`（BOM），避免 Windows Excel 打开中文乱码；导出对话框默认基础文件名带本地日期时间 `dvtest_YYYYMMDD_HHMMSS`（实际生成 `..._signals.csv`/`..._frames.csv`）。
- I2C 链路状态（2026-12-22，三版本）：`I2cDes0-3`/`I2cSer0-10` 共 15 路 LED 移到相机页（FPS 下方），IO 页不再显示；仅界面迁移，`signals.json` status 与自动判定不变。
- 相机列标题（2026-12-22，三版本）显示 `CamN (Vx)`：Cam0=V1、Cam1=V2、Cam2=V3、Cam3=V5、Cam4=V6、Cam5=V7、Cam6=V9、Cam7=V10、Cam8=V11、Cam9=V13、Cam10=V14；仅显示，不改信号名/判定。
- I2C Ser 标签（2026-12-22，三版本）备注对应 V 编号：`I2C0 Ser (V1)`…`I2C10 Ser (V14)`（V1/V2/V3/V5/V6/V7/V9/V10/V11/V13/V14）；Des 标签不变。
- 以太网链路标签（2026-12-22，三版本）两行显示：`ETH0.1\nP1 / T1-1--1&2` 等，`ETH0.7\nP7 / MCU`、`ETH0.8\nP8 / SOC`、`ETH1.1\n10G`；映射在 `panel_io.ETH_LABELS`，仅显示，不改判定。
- IO 状态页排版（2026-12-22，三版本）：两列对齐 HSD|LSD、RS232+RS485|SPI+SSD、CAN|SOC；以太网跨两列，SN 单独最后一行跨两列；HSD 标题使用与各组一致的字体样式；行不再均分拉伸，内容靠上；1500 宽无横向滚动条。
- 总览页电源电压（2026-12-22，三版本）4 列分排：分组小标题「系统电源」`VBATT_P/VBATT_SOC_P/IGN/TBOX_WP`；「MCU域」`VCC_12V/VCC_3V3/VDD_1V25/CAN0_INH`；「SOC 域」`DC17V/DC17VHV/DV12VGMSL/DC5V/DC5V0S/DC5VMV/DC3V3/DC3V3S`；末行合并 `DC1V8S/SYS_VIN_SV/AD1/AD2`。
- 曲线长时监控（2026-12-14，仅 dev）：`curve_buckets` 分钟桶（min/max/avg/n）持久化 SQLite，保留 96h；面板画 avg + min/max 包络、超限标红、每通道高/低/超限统计、全部/24h/6h/1h、滚轮/拖动、绝对时间轴、悬停分钟值；重启加载；清空时清曲线。 曲线页仅保留温度（板温/SOC温度），CPU 负载不画曲线（2026-12-15）。
- 启动测试（2026-11-05）：主界面无独立测试模式按钮；「启动测试」同时开始接收并每秒下发 0x680（DV 开关+HSD 使能），「停止」下发全 0 并停发。
- 判定前必须收到首帧（SOC 发出报文）才开始；清空后回到“等待数据”。
- SPI 判定门槛（2026-11-05）：SPI_Status 不通过时不进行判定；SPI pass 后才判。
- 未接 HSD 放行（2026-11-04）：`signals.json` 中 P230/P234 标 `unconnected`，开路 3 判 PASS；U1000/U1001 的 6/8 仅在其 `excused_by` 通道开路时放行，过载/短路仍 FAIL。接负载后删除对应标记。

## Important Commands

```bash
# UI/协议验证（Windows anaconda，offscreen）
/mnt/c/ProgramData/anaconda3/python.exe tests/mes_ui_check.py   # MES 自动上传全链路（判定稳定→04/05）
/mnt/c/ProgramData/anaconda3/python.exe tests/smoke_ui.py       # 解码/故障注入/CSV/自动判定冒烟
python3 tests/test_limits.py                                     # 限值判定单测
python3 tests/test_verdict.py                                    # 自动判定汇总单测
/mnt/c/ProgramData/anaconda3/python.exe tools/mes_demo.py       # 04 组包/编排单测
python3 tools/gen_limits.py                                      # 从固件 DV_CAN.c 再生 limits.json
```

## Recurring Pitfalls

- `BusModel.refresh()` 是快照方法**不收帧**；喂帧必须 `model.record(can_id, data, ts)`。
- `DVTestSimulator(db)` 要 `load_dbc()` 的 **Database** 对象，不是 Decoder。
- `config/limits.json` 是三层结构，通道表在 `limits.limits` 下。
- MES 上报时间取 `self._t_start`（录制开始），不是当前时间。
- mes_ui_check monkeypatch 要改模块全局 `main_window.mes_send`，改类属性无效。
- offscreen 渲染 `QMessageBox.warning` 会直接崩溃（rc=5）；测试里切仿真源用 `source_cb.setCurrentIndex(1)` + `on_connect()`。

## Verified Lessons

- CAN3/CAN4 互联报错根因 = 该对无终端电阻（6 对中唯一两端都无端接），非固件问题。
- MES 04 分隔符：字段间 `;`、检测项内 `,`（曾两次弄错，详见 docs/decisions.md）。

Source: docs/decisions.md + git history; MES 自动上传部分 verified 2026-12-03.
