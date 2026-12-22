# AICM-NT400 DVtest CAN 监控上位机规格文档

## 1. 项目概述

- **项目名称**: AICM-NT400 DVtest 监控上位机
- **项目类型**: 桌面监控软件（纯监控 + 曲线 + 记录导出，不发送报文）
- **用途**: 博雷顿控制器 Ares AICM-NT400 设计验证测试（DVtest）期间的 CAN 总线实时监控
- **协议来源**: `dbc/DVtest.dbc`（14 条报文 / 191 信号）
- **参考实现**: CANoe 工程 `DV_TEST`（.xvp 面板布局）

## 2. 技术栈

- **语言**: Python 3.12+
- **GUI框架**: PyQt5 5.15 + Fusion 深色主题
- **图表库**: PyQtGraph 0.14（实时滚动曲线）
- **CAN通信**: 仿真器（无硬件自测）/ ZLG USB-CAN 接口库（硬件模式）
- **数据存储**: SQLite（WAL）+ CSV 导出

## 3. CAN 通讯协议

### 3.1 报文总览

14 条报文全部为 ADCU→总线 TX，8 字节，100ms 周期：

| CAN ID | 报文名 | 内容 |
|--------|--------|------|
| 0x650 | MCUVoltageData1 | AD1/IGN/CAN0_INH/TBOX_WP 电压 |
| 0x651 | MCUVoltageData2 | VCC_12V/AD2/VCC_3V3/VDD_1V25 电压 |
| 0x652 | MCUVoltageData3 | VBATT_P/DC17V/DC5V/DV12VGMSL 电压 |
| 0x653 | MCUVoltageData4 | DC3V3/VBATT_SOC_P/SYS_VIN_SV/DC3V3S 电压 |
| 0x654 | MCUVoltageData5 | DC17VHV/DC5VMV/DC1V8S/DC5V0S 电压 |
| 0x655 | MCUTempData | SOC_TEMP/TEMP5152 温度 + 全部电压状态位(22个) |
| 0x656 | SocTXStatus | Cam0-2 三状态+FPS、json_msg_missing |
| 0x657 | SocTXStatus1 | Cam3-10 FPS |
| 0x658 | SocTXStatus2 | I2C Des/Ser(11路)、SpiR、Rs232、RS485、SsdRw、Rc 计数 |
| 0x659 | SocTXStatus3 | TempTj/TempGpu/TempCpu/TempSoc/TempSsd、error_count |
| 0x65A | McuLSDStatus | LSD P32.2-5 状态、BTT3050/BTS3410 错误计数 |
| 0x65B | Mcu_USV_Status | RS485/SPI 状态与收发错误计数、MCU/SOC 电压状态 |
| 0x65C | McuHSDStatus | HSD P23.0-6 状态 + HSD1-7 电流（4bit+4bit 编码） |
| 0x65D | McuCanStatus | CAN1-4 状态与错误计数 |

### 3.2 数值编码

| 类型 | 编码 | 物理值公式 |
|------|------|-----------|
| 电压/温度 | `XXX_AI_i`（整数字节）+ `XXX_AI_f`（小数字节） | `V = i + f/256` |
| HSD 电流 | `HSDn_adc_i`（低 4 位）+ `HSDn_adc_f`（高 4 位） | `A = i + f/16` |
| Rc 滚动计数 | 16bit 无符号 | 直接读取 |

### 3.3 状态位语义

| 信号族 | 0 | 1 | 2 |
|--------|---|---|---|
| 电压状态（AD1_Status 等） | 异常 | 正常 | - |
| HSD_Status_P23x | 正常 | 异常 | 2=过载 3=开路 4=对VS短路 |
| Cam*Linklock/Videolock/Crc | 异常 | 正常 | - |
| json_msg_missing | 正常 | 缺失 | - |
| LSD_Status_P32x | **正常** | 异常 | - |
| CAN1-4_Status | **正常** | 异常 | - |
| MCU_V_Status / SOC_V_Status | - | 正常(仅1位) | - |
| RS485_Status / SPI_Status | 正常 | 接收异常 | 发送异常 |

`U1000_Test_Status`/`U1001_Test_Status` 是 HSD 诊断**状态机状态**，不是健康位：0 启动、1 运行、2 换通道、3 待机、4 过载、5 过载判定、6 开路、7 对 VS 短路、8 错误。判定接受 0/1/2；3 及以上通常为异常。枚举以固件 `DV_HSD.h:HSD_Status_t` 为准（2/3/4 = 过载/开路/对 VS 短路）；`dbc/DVtest.dbc` 的 `VAL_` 仍是旧映射（3=过载），仅影响 DBC 自带文本，界面以 `config/signals.json` 为准。

**未接负载例外**：`config/signals.json` 中标记 `"unconnected": true` 的 HSD 通道（当前 P230/P234，即 U1000/U1001 的 CH0；其余通道尚未轮到测试），开路状态 3 判定放行。`U1000/U1001_Test_Status` 的 6 开路 / 8 错误，仅当 `excused_by` 列出的通道当前确实为开路 3 时放行；过载 4/5、对 VS 短路 7 仍判 FAIL。接上负载后应删除对应通道的 `unconnected` 标记。

> 反相语义（LSD/CAN/USV 0=正常）由 `tools/gen_signals.py` 依据 VAL_ 定义自动推导，写入 `config/signals.json` 的 `status` 表。

### 3.x 电压合格性交叉校验

MCU 只在 `0x655 MCUTempData` 里给 20 个 `xx_Status` 位（`DV_CAN.c` 的 `Generate_ADC_CANMsg()`，窗口内置 1）。上位机除采信该位外，另用 `config/limits.json` 的窗口按**收到的数值**复算一遍，两者比对：

| MCU 位 | 数值判定 | 界面灯 | 上报 MES |
|---|---|---|---|
| 正常 | 窗口内 | 绿 | PASS |
| 异常 | 窗口外 | 红 | NG |
| 正常 | **窗口外** | 红（强制 NG，不信位） | NG |
| 异常 | **窗口内** | 黄（疑似固件漏判，判合格） | PASS |
| 无状态位 | 窗口内 | 绿 | PASS |
| 固件状态位未赋值（`ignore_status`） | 窗口内 | 绿 | PASS |

限值表由 `tools/gen_limits.py` 从 `DV_CAN.c` 源码解析生成（15 路：`VCC_12V` 11.4~12.64、`VBATT_P` 22.8~25.2 等），**固件改窗口后需重跑**：`python tools/gen_limits.py`。固件不设窗口的通道由 `MANUAL_LIMITS`（工艺）补充：温度 9 路 **0~85℃**；`AD1`/`AD2`/`IGN`/`TBOX_WP` **小于 1V 合格**（上界开区间，且 `ignore_status` 忽略固件从未赋值的状态位）；`CAN0_INH` **17~21V 合格**。`HSD1~7`、CPU 负载仍回退为纯 MCU 状态位判定。判定实现见 `data/limits.py:Limits.judge()`。

MES 04 上传口径：白名单 26 路继续上传原始数值；其余自动判定项（状态位、报文接收）按 PASS=1 / FAIL=0 追加，保证 MES 整机结论与「判定」页一致（当前约 142 项，按 7 项/条自动拆条）。`TestResult.to_json()` 对外只输出 `{..., "items": ["名称:数值", ...], "verdict": "OK"|"NG"}`（`mes/report.py`），上下限/逐项判定仅供内部计算，不进 JSON。04 `commandString` 为 9 段：`04;DQ2206ZSC0160;{SN};{工序名称};;;;{时间};项:值,...`，工序名称由发布版本固定（`config/mes.json.process`：`TEST-海思拓手动测试工序` / `TEST-海思拓DIP功能测试`），每条最多 7 项、超限拆条；05 过站 `05;` 同前缀，段 9 为 `OK`/`NG`，NG 时段 10 带上位机 NG 项。界面不再提供上传按钮：扫码并启动测试后，判定连续稳定 3 秒自动上传一次，同一 SN 只传一次；网络失败 30 秒后重试，重新扫码或重启测试解除锁定。窗口标题显示 `AICM-NT4K DV监控界面 - <variant>`，工具栏显示 `<variant> · <工序短名> · 自动上传`；`variant` 由 `config/app.json` 固定（`Factory-DIP` / `Factory-Manual`），仅用于界面区分，不进入 MES 报文。USB 扫码枪为 HID 键盘输入：主窗口安装应用级事件过滤器，焦点在按钮/页签等非输入控件时，可打印字符与回车自动转入 SN 框；窗口启动即聚焦 SN 框，弹窗打开时不拦截。扫码回车只更新 SN 并重置判定周期，不立即上传。连续换件时每件 04/05 段 8 取该件扫码时间；上传失败的完整结果保留在重传队列，换件后仍按 30 秒冷却后台重传，不会因扫入新 SN 而丢弃。SN 严格校验：去空白后必须全部是数字且正好 12 位（6 位 `YYMMDD` 日期 + 6 位序列号，如 `260917000320`）；含 `#`/`$`/`￥`/字母等其它字符说明扫到别的条码，不截取数字，直接弹「SN 无效」框并在状态栏红字提示；不足 12 位或日期非法同样报错，不启动新判定周期。自动上传与停止补发前都会再次读取并校验 SN 框，非法 SN 不上传。

### 3.y 自动判定

「判定」页签把所有检查项汇总成一个结论：**全部通过显示绿框 PASS，任意一项失败显示红框 FAIL**。页面每 1 秒自动按当前数据重新判定，无需手动触发，顶部结论和分组明细始终反映最新状态；启动后或点「清空」后尚未收到任何报文时显示灰框“等待数据，每秒自动判定”，不会直接报红；判定只在收到首帧后开始，之后每 1 秒自动刷新；SPI 状态（SPI_Status）不通过时，不进行判定。

| 检查类别 | 范围 | PASS 条件 |
|---|---|---|
| 电压/温度 | `config/limits.json` 全部 29 路 | `Limits.judge()` 非红灯（黄灯按合格） |
| 状态位 | `signals.json` 全部健康状态位（以太网仅 `eth0_1/0_7/0_8/1_1`） | 已收到且等于 `normal`；未收到算 FAIL；未接 HSD 通道开路及其引起的测试状态 6/8 按 `unconnected`/`excused_by` 放行 |

`SocTXStatus2` 新增的 `Pps`/`SwiQE` 按健康位纳入判定（0=异常、1=正常）；`Hdmi` 按原始值 `>=1` 判正常（0 异常）；`USB`（bit27，DBC 261217 新增）按健康位纳入判定（0=异常、1=正常），**本分支 `Factory-DIP` 与完整版 `dev` 启用，`Factory-Manual` 手动测试版不检查 USB**；`SocTXStatus4.SN`（64 位）仅在 IO 页以十进制展示，不参与判定。
| 报文接收 | DUT 上报的 16 条报文（排除 `CAN1~4TEST`、`DVtest_Switch`、Vector 占位） | 已收到且未超时（默认 3×100ms）；未收到算 FAIL |

不参与判定的项：0x680 回读的 10 个测试开关（操作状态，不是健康状态）、固件未赋值的 5 个电压状态位（`ignore_status`，由窗口判定替代）、以太网暂未实现的 6 路（`eth0_2~eth0_6/eth0_9`，`verdict_skip`，IO 面板仍显示）。`HSD1~7` 电流、CPU 负载、错误计数只显示，当前没有合格窗口，不计入自动判定。未接 HSD 通道的开路不排除检查，而是带“已放行”说明计为 PASS。

## 4. 架构

```
main.py                    入口（加载配置、构建 Decoder/BusModel/MainWindow）
config/app.json            运行配置（dbc/signals/波特率/超时/仿真开关/数据库）
config/signals.json        生成配置（191信号/29合并通道/100状态定义）
config/limits.json         电压合格窗口（tools/gen_limits.py 从 DV_CAN.c 生成，交叉校验用）
tools/gen_signals.py       配置生成器（输入 DVtest_output.xlsx + dbc）
tools/gen_limits.py        限值表生成器（输入 DV_CAN.c，输出 config/limits.json）
tools/mes_mock_server.py   本地 MES 桩（浏览器打开地址可看最近收到的 04 与累计条数，并写 data/mes_received_*.log，离线核对用）
mes/audit.py               MES 发送审计日志（data/mes_send.log: BEGIN/SEND/RESP/FAIL）
tools/mes_relay_server.py   MES 中转桩：记录后原样转发到真实 MES，并可浏览器查看（默认 8091）
tools/mes_url_switch.py    切换 MES 地址：--local(127.0.0.1:8090) / --factory(192.168.20.100:8090)，同时改源码与 dist 内配置
data/
  dbc_parser.py            DBC 解析（14 报文/191 信号）
  decoder.py               信号解码 + 状态语义判定
  limits.py                限值交叉校验（MCU 状态位 vs 数值窗口 → 三态灯）
  verdict.py               自动判定汇总（限值 + 状态位 + 报文接收）
  model.py                 BusModel：跨报文融合 + 超时/帧统计（线程安全）
  storage.py               SQLite 落库 + CSV 导出
can_driver/
  simulator.py             无硬件仿真器（100ms 周期 + 周期性故障注入）
  zlg_can.py               ZLG USB-CAN 硬件驱动（仿真/硬件双模式）
ui/
  main_window.py           主窗口（连接/启动测试/记录/导出控制 + 状态栏）
  widgets.py               通用控件（Led/ValueCard/LedCell/StatusGroup/CounterCard）
  panel_overview.py        总览（20 电压卡 4 列，分行备注「系统电源」「MCU域」「SOC 域」；末行 DC1V8S/SYS_VIN_SV/AD1/AD2 合并一行 + 2 温度卡 + 报文健康 LED + 异常计数）
  panel_verdict.py         自动判定（全 PASS 绿框 / 任意 FAIL 红框 + 分组明细）
  panel_camera.py          相机（11 路 × 3 状态 LED + FPS + I2C 链路状态 + Rc + json 缺失；列标题标注 CamN (Vx)：Cam0→V1、Cam1→V2、Cam2→V3、Cam3→V5、Cam4→V6、Cam5→V7、Cam6→V9、Cam7→V10、Cam8→V11、Cam9→V13、Cam10→V14；I2C Ser 标签同步备注 `I2C0 Ser (V1)` … `I2C10 Ser (V14)`）
  panel_io.py              IO 状态两列紧凑排版（HSD|LSD、UART|SPI/SSD、CAN|SOC，底部以太网跨两列，SN 单独最后一行跨两列；HSD 标题样式与各组一致；不含 I2C；以太网标签单行：`ETH0.1 (P1/T1-1--1&2)` 格式）
  panel_curves.py          曲线（电压/板温/FPS 三子图，通道勾选）
  panel_log.py             报文日志（时间/ID/报文/hex/解析值，超时红显）
```

**线程模型**: CAN 接收线程只调用 `BusModel.record()`（纯数据操作）；Qt 控件与 SQLite 仅在主线程 100ms 定时器 `on_refresh` 中访问（帧经队列排空）。

## 5. 运行

```bash
./run.sh                      # 按 config/app.json 的 simulation 字段预选数据源（false=硬件, true=仿真）
./run.sh --dbc <path>         # 指定 DBC
```

- **数据源切换**: 主界面「数据源」下拉选「ZLG CAN 硬件」；无 DLL/设备时自动回退仿真。
- **故障演示**: 仿真器每 30s 的第 12~15s 注入故障（IGN 电压异常、Cam3 链路断、HSD P23.2、LSD P32.5、BTS3410_LSD2_EC=3），LED 变红、异常计数上升。
- **启动测试**: 点「启动测试」开始接收，并自动按 1s 周期下发 0x680（DV 开关 + HSD 使能）；点「停止」停止接收并下发全 0 复位。独立「测试模式」按钮已移除。
- **记录/导出**: 「记录」开关控制落库；「导出CSV」输出 `*_signals.csv`（解码通道）与 `*_frames.csv`（报文：`timestamp, frame_id, msg_name, data_hex, data_bin, parsed`）；hex/bin/解析值与报文页同口径（共用 `data/frame_format.py`）；CSV 均为 UTF-8 带 BOM（`utf-8-sig`），Windows Excel 直接打开中文不乱码；导出对话框默认基础文件名 `dvtest_YYYYMMDD_HHMMSS`（本地时间），如 `dvtest_20261217_114530_frames.csv`。

## 5.1 硬件物理通讯

支持三套适配器（由 UI「适配器」下拉选择）：

### 5.1.1 周立功 / 智嵌 ZQWL（ZCAN API）

采用**两套可切换的驱动库**（由 UI「适配器」下拉选择，见下）：周立功**官方 x64 二次开发库** `can_driver/zlgcan.dll`（PE32+ x86-64，310272 B，md5 `a1f52874118ef3c0b799cd2d569e796c`）+ `can_driver/kerneldlls/`（官方 x64，含 `devices_property/`），取自官方「CAN(FD)接口卡二次开发接口函数库」`CAN_lib.zip`（zlg.cn 下载页 id/223，2025-08-15）；以及智嵌物联 ZQWL 适配器用的 `can_driver/zlgcan_zqwl.dll`（103936 B，md5 `0d8b9ba207b781eed79695845757b6ff`，USB-CDC/串口，自包含）。设备参数表为 `can_driver/dev_info.json`。

> **历史坑（务必不要回退）**：本仓库早期捆绑的 64 位 `zlgcan.dll`（103936 B）不是周立功官方库，而是第三方（智嵌物联 ZQWL）为 USB-CDC/虚拟串口适配器写的 ZCAN 兼容库——导入表只有串口 API（`BuildCommDCBW`/`SetCommState`/`PurgeComm`/`ReadFile`/`WriteFile`）+ SetupAPI，**没有任何 `WinUsb_*`**。而 USBCANFD 系列是 WinUSB 设备（`Service=WINUSB`，无厂商 `.sys`），所以那份 DLL 对 200U 永远 `OpenDevice` 失败：枚举不到设备 → 退化为打开 `\\.\COM0` → `m_hComm == INVALID_HANDLE_VALUE` → 打印 `Device Open Error.`。官方库则通过 `kerneldlls/USBCANFD.dll`（导入 `WINUSB.DLL` + `WinUsb_Initialize/ReadPipe/WritePipe/...`）真实驱动设备。该库现已另存为 `can_driver/zlgcan_zqwl.dll` 专供 ZQWL 适配器使用（型号→库映射见 `zlg_can.py` 的 `_DEVICE_LIB`），不要再把它当官方库用。

- 驱动: `can_driver/zlg_can.py`（本驱动）+ `can_driver/zlgcan_sdk.py`（官方接口封装，结构 ABI 与官方一致）。
- 二进制: `can_driver/zlgcan.dll`（官方 x64）、`can_driver/kerneldlls/`（官方 x64，`zlgcan.dll` 用 `LoadLibraryA`+`GetModuleFileNameA` 按自身目录加载，必须与 DLL 同目录）、`can_driver/zlgcan_zqwl.dll`（ZQWL 库，自包含、不加载 kerneldlls，但依赖同目录的 140 系列运行库）、`can_driver/msvcr120.dll` + `can_driver/msvcp120.dll`（官方库依赖的 VS2013 运行库；`kerneldlls/ZPSCANFD.dll` 另需已随包的 140 系列）、`can_driver/dev_info.json`。实测：把 DLL 自己的目录放一份无效 `msvcr120.dll` 会导致加载失败（`WinError 193`），证明依赖确实按 DLL 自身目录解析——故随包分发即可，无需目标机预装运行库。
- 流程（与官方 demo 一致）：`OpenDevice(dev_type, idx) -> SetValue(通道参数) -> InitCAN -> StartCAN -> GetReceiveNum/Receive`。
- 通道参数 key（取自 `zlgcan.dll` 属性表，通道 0-3）：CANFD 设备为 `{chn}/canfd_standard`、`{chn}/canfd_abit_baud_rate`、`{chn}/canfd_dbit_baud_rate`（bps 字符串，数据域不能复用仲裁域的值）；CAN 设备为 `{chn}/baud_rate`。任一步 SetValue 返回非 1 即中止连接并记录具体 key。
- `InitCAN` 配置：`acc_code=0`、`acc_mask=0xFFFFFFFF`（手册：屏蔽码全 1 = 全部接收）；USBCANFD-200U 会忽略 `acc_code/acc_mask`，过滤由 GetIProperty 负责。
- 终端电阻不在属性表内，由 `ZCAN_SetResistanceEnable` 单独控制，本工程不改动设备默认值。
- 接收：经典帧走 `GetReceiveNum(chn, ZCAN_TYPE_CAN)` + `Receive`（CANFD 通道同样适用，DBC 全部为 8 字节经典帧）。
- 配置: `config/app.json` 的 `zlg` 块（device/device_index/channel/baudrate/data_baudrate），`device` 同时决定启动时「适配器」下拉的初始选中项。型号→库映射在 `zlg_can.py` 的 `_DEVICE_LIB`（`ZQWL-*` → ZQWL 库，其余 → 官方库）；`ADAPTERS` 定义下拉项（自动探测 / 周立功 USBCANFD-200U / 智嵌 ZQWL-UCANFD-100E），`AUTO_DEVICES` 定义自动探测顺序（先官方库、后 ZQWL 库，后者 OpenDevice 会向控制台打印调试串）。`ZLGCANDevice.connect(device)` 传 `None` 时依次探测各适配器，每项失败均记日志。
- 支持的设备型号见 `dev_info.json`: USBCANFD-200U/100U/MINI、USBCAN-E/2E-U、USBCAN-I/II。

Windows 上物理连通自检（连好 USB-CAN，装好 ZLG 驱动后执行）:
```
venv\Scripts\python tools/can_self_test.py --device USBCANFD-200U --baud 500000
```
自检逐步报告：加载驱动库 → 打开设备 → 初始化通道 → 接收报文，末尾打印"自检通过"；`--device auto` 可自动探测适配器。

### 5.1.2 PEAK PCAN（PCAN-Basic API）

PEAK-System PCAN-USB 适配器走独立的 `PCANBasic.dll`（用户需提供 x64 版放入 `can_driver/`），通过 ctypes 加载，不依赖 ZCAN API。

- 驱动: `can_driver/pcan_adapter.py`（`PCANAdapter` 类，实现与 `ZLGCANDevice` 相同的接口）。
- 二进制: `can_driver/PCANBasic.dll`（PEAK 官方 x64，用户随盘提供）。
- 流程：`CAN_Initialize(channel, baud)` / `CAN_InitializeFD(channel, bitrate_str)` → `CAN_Read/Write` → `CAN_Uninitialize`。
- 通道：默认 `PCAN_USBBUS1`（0x51），驱动按插入顺序自动分配。
- 波特率：经典 CAN 用 BTR0BTR1 寄存器值（500K=0x001C）；CAN FD 用字符串格式（`f_clock_mhz=80,nom_brp=10,...`）。
- 配置: `config/app.json` 的 `pcan` 块（channel/baudrate/fd）。
- 自检: `tools/can_self_test.py --device PCAN:PCAN_USBBUS1 --baud 500000`。
- 注意：PCAN 设备以 `PCAN:` 前缀标识，不走 ZLG 的 `dev_info.json` 和 `_DEVICE_LIB` 映射。

## 6. 测试

```bash
venv/bin/python tests/smoke_ui.py     # 无头冒烟：解码/故障注入/恢复/CSV导出
venv/bin/python tests/render_ui.py    # offscreen 渲染各页截图为 data/shots/*.png
venv/bin/python tests/analyze_shots.py # 像素级验证（LED 颜色/曲线/深色主题）
```

## 7. 已知限制

- **硬件模式需在 Windows 上运行**：zlgcan.dll / PCANBasic.dll 为 Windows 动态库；Linux/WSL 下驱动优雅失败并回退仿真。
- **USB-CAN 驱动**：周立功 USBCANFD 系列需安装官方 WinUSB 驱动（本机 inf 为 `oem42.inf`）；PEAK PCAN-USB 需安装 PEAK 驱动（`PCANBasic.dll` 随驱动安装到 System32）。驱动均为系统级，**不能**随 exe 内嵌分发，换机器需单独安装。
- **部署**：`can_driver/` 必须整体随 exe 分发（`zlgcan.dll` 按自身目录查找 `kerneldlls/` 与 VC 运行库；`PCANBasic.dll` 需与 `pcan_adapter.py` 同目录）；如 Python 为 32 位需改用官方 `zlgcan_x86`。
- `index.html` 为早期 HTML 演示，与本应用无关，保留未动。
