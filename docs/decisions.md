# 决策日志

一行一条，只记**不可从代码/commit 直接推出**的决策与理由。新增追加在末尾。
格式：`日期 | 决策 | 理由/依据 | 影响`

| 日期 | 决策 | 理由/依据 | 影响 |
|---|---|---|---|
| 2026-09-18 | 保留两套 DLL：官方 x64 WinUSB 为默认，ZQWL 的 CDC 兼容库另存 `zlgcan_zqwl.dll` | 官方库不含串口代码、CDC 库不含 WinUsb，不能互换（早期踩坑：ZQWL 库对 200U 永远打不开） | `zlg_can.py` `_DEVICE_LIB`；v1.3.0 |
| 2026-09-18 | 报文栏新增 Bin 列，复制改为单元格级（Ctrl+C 复制光标列） | 原来整行复制包含时间戳/解析值，贴不进别的工具 | `panel_log.py`；v1.3.1 |
| 2026-09-18 | 适配器路由统一走 `make_adapter(cfg, device)`，PCAN 用 `PCAN:` 前缀 | 上层 UI 零改动；三套库 API 不同但要同接口 | `zlg_can.py`/`pcan_adapter.py`；v1.4.0 |
| 2026-10 | 曲线页删除电压曲线，改 8000 点自适应抽稀 + HH:MM:SS 时间轴 | 用户要"长期记录看温度/负载变化"；40s 翻页太短 | `panel_curves.py`；v1.6.0 |
| 2026-09-18 | MES 上报不引 requests/zeep，用 stdlib urllib | 项目依赖刻意精简；打包体积约束 | `mes/transport.py` |
| 2026-09-18 | SN 用扫码枪（键盘模拟）输入，回车即触发上传；上报为手动按钮触发 | 测试员要先看结果再传 | `main_window.py` `sn_edit`/`mes_btn` |
| 2026-09-18 | MES 上报粒度为「综合判定 + 关键项」而非全信号明细 | 用户选择 | `mes.json` `channels` 白名单 |
| 2026-10 | 04 报文 9 段：`04;工号;序;工序;资源;设备;治具;yyyyMMddHHmmss;项:值,...;` | MES 权威文档；检测项内英文逗号、字段间英文分号（**曾两次弄错分隔符，以本文为准**） | `mes/protocol.py` |
| 2026-10 | 每命令最多 7 项，超出拆多条；无检测项不发 04 | MES 文档"有就传，否则可以不用" | `protocol.py MAX_ITEMS_PER_COMMAND=7` |
| 2026-10 | 拆条后某条返 NG → 不发后续；网络失败 → 整组重发（默认 3 次，2^n 退避） | 用户明确决策；允许 MES 侧重复数据 | `client.upload` |
| 2026-10 | SN 原样透传，上位机不校验格式 | MES 侧可能是主工单条码或 MAC，由 MES 自己解析 | `protocol.build_test_results` |
| 2026-10 | 响应判定用字符串：首段 `OK`=成功，`NG;原因`=拒绝取原因；兼容 SOAP 信封/裸串 | 用户选择"字符串判断"，不解析 XML | `protocol.parse_response` |
| 2026-10 | mes.json `process="DIP-下线"`，工号/资源/设备/治具留空，`enabled=false` | 现场别人家代码工序名；防误传，车间联调通过后再开 | `config/mes.json` |
| 2026-10 | MES URL 用 HTTPS 自签证书，`verify_tls=false` 必须保留 | 现场同款链路 `verify=False` 才连得上 | `transport.py` |
| 2026-10 | 白名单 26 项 = 20 电压 + 4 温度(SOC_TEMP/TEMP5152/TempCpu/TempGpu) + CPU0/CPU1_Load | 用户选"关键项白名单"未列举，暂按此定；改 `mes.json` 即生效 | `config/mes.json` |
| 2026-10 | 电压合格性=MCU 状态位 + limits 窗口**交叉校验**，不单信 bit | MCU status 是单 bit，漏判/误判都无法察觉（5 路固件从未赋值 → 恒红） | `data/limits.py`；v1.8.0 |
| 2026-10 | 交叉校验规则：一致→绿/红；MCU 异常但窗口内→黄；MCU 正常但超窗→红（强制 NG）；无状态位按窗口判 | 抓 MCU 漏判的过压/欠压，同时区分"产品红/固件黄" | `limits.py judge()` |
| 2026-10 | 温度 9 路（SOC_TEMP/TEMP5152/TempCpu/TempGpu/TempSoc012/TempSoc345/TempSsd01/TempSsd02/TempTj）统一 -50~150℃，不需要 MCU 状态位 | 用户明确"在上下限就直接绿灯"；MCU 本来不发温度状态 | `config/limits.json` |
| 2026-10 | limits.json 由 `tools/gen_limits.py` 从固件 `DV_CAN.c` 窗口**生成**，工艺输入走 `MANUAL_LIMITS` | 防止两份限值漂移；改固件窗口后重跑一次即可 | `tools/gen_limits.py` |
| 2026-10 | ADC 5 路无状态电压（AD1/AD2/IGN/CAN0_INH/TBOX_WP）、Adc_Monitor.c 欠压笔误：**暂不修固件** | 用户原话"暂时不更新，先保持原样"；待硬件/固件团队另行排期 | 实机这 5 张卡仍恒红 |
| 2026-10 | Cache Read 不追求清零（命中缓存本就降价 ~90%），目标砍总上下文体积 | 用户问减少 Cache Read | 工作方式：一任务一会话/主动 compress/派子代理 |
| 2026-10 | 过站 05 暂不实现：MES 文档 5 段 vs 现场代码 7 段冲突，待 MES 方给准确段位 | 段位布局未确认，实现=赌 | 待用户指令 |
| 2026-10 | `dvtest_*.csv`、`data/export_test_*.csv`、`data/shots/*`、`dbc/DVtest-0911.dbc` 不提交 | 运行导出/截图产物/旧 DBC 备份 | .git 提交范围 |
| 2026-10 | MES 04 分隔符教训（字段间 `;`、检测项内 `,`，曾两次弄错）**保留在 decisions.md，不晋升 AGENTS.md** | 用户拍板；理由是协议事实而非行为规则，AGENTS.md 管行为 | docs/decisions.md |
| 2026-10 | 初始化 `.opencode/project/`（INDEX/MEMORY/HANDOFF），sessions/ 入 .gitignore | instructions 注入的 MEMORY/HANDOFF 此前不存在=静默失效；claude-mem 插件负责自动沉淀，本目录负责权威状态 | `.opencode/project/` |
| 2026-11 | 空载电压判定：`AD1`/`AD2`/`IGN`/`TBOX_WP` <1V 判 PASS（上界开区间），`CAN0_INH` 17~21V 判 PASS | 用户指令：这 4 路暂不接负载、实测 ~0V；CAN0_INH 为抑制电压。固件这 5 路状态位从未赋值，判定改为只信窗口（`ignore_status`） | `tools/gen_limits.py` `MANUAL_LIMITS`/`EXCLUSIVE_UPPER`/`IGNORE_STATUS`；`limits.py` 新增 `upper_exclusive`/`ignore_status` |
| 2026-11-04 | 温度 9 路上下限改为 **0~85℃** | 用户指令（原 -50~150℃ 来自工艺占位） | `tools/gen_limits.py` `MANUAL_LIMITS`；`config/limits.json` |
| 2026-11-04 | 新增「判定」页签：一键汇总全部检查项，全 PASS 绿框、任意 FAIL 红框 | 用户要求“所有功能 PASS 才显示绿框 PASS，只要有 Fail 都报红 Fail”；默认口径=限值 + 全量健康状态位 + DUT 报文接收 | `data/verdict.py`、`ui/panel_verdict.py`；判定页签置顶 |
| 2026-11-04 | 自动判定只要求 DUT 上报的 16 条报文；排除 `CAN1~4TEST`、`DVtest_Switch`、Vector 占位 | CAN1~4TEST 是外部节点测试帧，0x680 是上位机下发回读，都不是 DUT 健康状态 | `data/verdict.py:expected_message_names()` |
| 2026-11-04 | `json_msg_missing` 语义修正为 **0=正常、1=缺失** | 相机面板与仿真器一直按 0 正常处理；原 `signals.json`/DBC `VAL_` 标反，导致自动判定误报 | `config/signals.json` status；相机面板逻辑不变 |
| 2026-11-04 | HSD 状态值映射改为固件枚举：**0 正常 / 1 异常 / 2 过载 / 3 开路 / 4 对 VS 短路** | 实机抓包 `0x65F=03000300...` + `0x65C=8800...`：P230/P234 原始值 3、ADC=0，是**开路**不是过载；原 `signals.json` 沿用 DBC 旧 `VAL_`（3=过载），把开路显示成过载 | `config/signals.json` 7 个 `HSD_Status_P23x`；DBC 未改，仅影响 DBC 自带文本 |
| 2026-11-04 | `U1000_Test_Status`/`U1001_Test_Status` 支持 `normal_values`：判定接受 **0 启动 / 1 运行 / 2 换通道**，3 待机及以上算异常 | 原配置 `normal: 1` 把正常换通道瞬间判红；它本身是状态机状态，不是布尔健康位 | `data/decoder.py:is_status_normal()` + `config/signals.json` |
| 2026-11-04 | HSD 开路仍计入自动判定 FAIL，不因“外部未接”放行 | 开路是真实负载回路异常；是否允许空载需工艺明确规则后再改 | `data/verdict.py`、`config/signals.json` |
| 2026-11-04 | **未接 HSD 通道开路放行**（推翻上一条“开路仍 FAIL”）：P230/P234（两个芯片的 CH0）标记 `unconnected`，开路 3 判 PASS；`U1000/U1001_Test_Status` 的 6/8 仅在 `excused_by` 通道当前为开路时放行，过载/短路仍 FAIL | 用户指令：“目前未接负载，按未接通道放行” | `config/signals.json` `unconnected`/`excused_by`；`data/decoder.py:StatusDef`；`data/verdict.py` |
| 2026-11-04 | `gen_signals.py` 增加 `STATUS_OVERRIDES`，重跑生成器不会丢失 HSD 固件枚举、`normal_values`、`unconnected`、`excused_by` | DBC `VAL_` 仍是旧枚举，手工配置会被无提示覆盖 | `tools/gen_signals.py` |
| 2026-11-05 | 自动判定中的以太网只覆盖 `eth0_1/0_7/0_8/1_1`，其余 6 路标 `verdict_skip`（IO 面板仍显示） | 当前功能只做到这 4 路，未实现通道不应阻断整机 PASS | `config/signals.json`、`data/verdict.py` |
| 2026-11-05 | 判定改为**每秒自动刷新**，移除「一键判定」按钮和快照提示；明细原地更新，保留滚动位置与展开状态 | 操作员无需记得手动触发，避免看到过期结论；每秒重建树会让正在查看的失败项跳动 | `ui/panel_verdict.py`、`ui/main_window.py` |
| 2026-11-05 | 移除独立「测试模式」按钮；「启动」改为「启动测试」，点击后自动进入测试模式（1s 周期 0x680），「停止」时下发全 0 复位 | 操作员只需一个启动动作，避免忘记开测试模式；断开/关闭时先停测试模式，防止残留周期发送 | `ui/main_window.py` |
| 2026-11-05 | 判定改为在收到第一帧后才开始，清空后再次等待首帧 | 收到首帧前不判「无报文 FAIL」，直接灰框等待 | `ui/panel_verdict.py`、`ui/main_window.py` |
| 2026-11-05 | 判定增加 SPI_STATUS 门槛：SPI_Status 不通过时不进行判定 | 用户要求：SPI status pass 后才判定 | `ui/panel_verdict.py` |
| 2026-11-06 | MES 04 上传改为"白名单数值项 + 其余自动判定项 0/1"：白名单 26 路仍传原始数值，状态位/报文接收等按 PASS=1/FAIL=0 追加，使 MES 整机结论与判定页一致（约 142 项，7 项/条拆 21 条） | 用户指令："按照整机判定一致的结果上传"；此前 MES 只传白名单 26 项，可能出现判定页 FAIL 而 MES OK | `ui/main_window.py:_collect_mes_items()`、`tests/mes_ui_check.py` |
| 2026-11-06 | MES 上传地址改为 `http://192.168.20.100:8090/WebService/MesATEApi.asmx/ATECommandCode`（HTTP，form POST 字段 commandString） | 用户指令：现场 MES 系统地址变更 | `config/mes.json`、`docs/需求说明书.md` 5.2 |
| 2026-11-06 | MES JSON 输出简化为 `items["名称:数值"]` + 顶层 `verdict`（OK/NG），不再输出 lower/upper/normal/item_sep | 用户要求：JSON 太复杂，只要名称和数值 + 最终判定；04 上传内容本就是 `名称:数值`，不受影响 | `mes/report.py:TestResult.to_dict()`、`tests/test_report.py`、`data/mes_upload_sample.json` |
| 2026-11-06 | MES 上传启用（`enabled=true`）并新增离线核对手段：上传前落盘 `data/mes_last_upload.json`/`.txt`，另加 `tools/mes_mock_server.py` 本地桩 | 用户不在工厂网络，需要看到实际发出去的内容 | `ui/main_window.py:_dump_mes_payload()`、`tools/mes_mock_server.py`、`tests/mes_ui_check.py` |
| 2026-11-06 | MES 上传移到后台线程（`threading.Thread` + `pyqtSignal` 回传），上传中禁用按钮并显示「MES 上传中…」 | 缺陷：上传在 GUI 线程同步执行，MES 不可达时 SYN 超时 + 3 次退避（15s×4 + 1+2+4s）导致界面卡死约 1 分钟（现场 netstat 抓到 app 进程对 192.168.20.100:8090 长期 SYN_SENT） | `ui/main_window.py:on_upload_mes/_run_mes_upload/_on_mes_upload_done`、`tests/mes_ui_check.py`（慢速桩断言 <0.3s 返回） |
| 2026-11-06 | 本机 MES 桩配 `tools/start_mes_mock.bat` 一键启动；URL 指向 127.0.0.1 且连接被拒时状态栏提示先启动桩 | 现场 `http://127.0.0.1:8090/...` 报拒绝访问，实为桩未运行（Windows 侧无监听）；在 WSL 里启动对 Windows 的 127.0.0.1 也不可达 | `tools/start_mes_mock.bat`、`ui/main_window.py:_mes_local_hint` |
| 2026-11-06 | 本地桩 `tools/mes_mock_server.py` 对不带 `commandString` 的 GET 改为返回状态页（最近 50 条 04、累计条数、日志路径），不再只回一句 OK；新增 `tools/mes_url_switch.py --local/--factory` 同时切换源码与发布包内 MES 地址 | 用户看到浏览器只有 "OK" 误以为没内容；且发布包地址仍是工厂 192.168.20.100，本机无该网段导致"上传失败" | `tools/mes_mock_server.py`、`tools/mes_url_switch.py` |
| 2026-11-08 | MES 04 恢复“每条最多 7 项”拆条（段 1-7 固化、段 8 时间、段 9 检测项）；05 过站在 OK/NG 都发送，段 1-8 与 04 字面完全相同，NG 时段 10 带上位机 NG 检测项；段 1「工单号」固定 DQ2206ZSC0160，段 2「序号」取上位机输入的 SN 号 | 用户明确：04=上传测试结果，05=过站；MES 限制单条 04 最多 7 项，NG 也需过站并带回不良项 | `mes/protocol.py`、`mes/client.py`、`ui/main_window.py`、`tests/test_report.py`、`tools/mes_demo.py`、`tests/mes_ui_check.py` |

## 2026-11-08 MES 发送审计与中转桩
- 上传时把 `BEGIN`/`SEND`/`RESP`/`FAIL` 追加到 `data/mes_send.log`，现场连真实 MES 也能事后核对（`mes/audit.py`，写盘失败静默）。
- 新增 `tools/mes_relay_server.py`（默认 8091）：先落盘 `data/mes_relay_*.log`，再原样转发到 `--upstream`，把 MES 响应原样回传；转发失败返回 `NG;中转桩转发失败:...;`（HTTP 502），便于现场判断是网络还是业务问题。

## 2026-11-16 扫码枪接入方式
- 现场扫码枪按 **USB-HID 键盘模拟**接入：扫码字符直接进入 SN 输入框，末尾回车只做「去空白 + 全选」，**不自动上传**；上传仍由「上传MES(04)」按钮触发。**（2026-12-14 已取代：完整版也改为判定稳定后自动上传，见下）**
- 上传结束后焦点与全选回到 SN 框，下一件扫码直接覆盖，不需要手动清空。
- 不在上位机侧做 SN 格式校验（长度/前缀规则由 MES 定义，格式错误由 MES 返回 `NG;...`）；若现场是串口/USB-COM 扫码枪，需另加 `pyserial` 读取线程。

## 2026-12-03 MES 上传按钮拆分
- 原「上传MES(04)」改名为「手动测试MES上传」，工序固定 `TEST-海思拓手动测试工序`。
- 新增「DIP功能测上传」，上传逻辑完全相同（04 按 7 项拆条 + 05 过站），工序固定 `TEST-海思拓DIP功能测试`。
- `mes/protocol.py` 的 `build_test_results` / `build_test_results_05` 增加 `process` 参数（默认手动工序）；`mes/client.py` 的 `upload` / `upload_transit` 透传该参数；上传期间两个按钮同时禁用，结束后同时恢复。

## 2026-12-14 完整版同步工厂版公共逻辑
- `dev` 完整版保留「曲线」「报文」「发送」三页（以及 `ui/panel_curves.py`、`ui/panel_log.py`、`ui/panel_send.py`、`tests/test_logpanel.py`），其余行为与工厂版一致。
- 取消「手动测试MES上传」「DIP功能测上传」两个按钮；扫码并启动测试后，判定结果连续稳定 3 秒自动上传 04+05。
- SN 严格校验：去空白后必须纯数字且正好 12 位、前 6 位有效 `YYMMDD`；非法时状态栏红字 + 蜂鸣 + 非阻塞「SN 无效」框，不上传。
- USB 扫码枪在任意焦点下输入自动转入 SN 框；窗口标题与工具栏显示 variant（完整版 `dev`）。
- 每件扫码独立记录测试开始时间；网络失败结果保留重传队列，换件不丢，30 秒冷却后后台重传。
- 完整版 `config/mes.json.process` 固定 `TEST-海思拓手动测试工序`，保留原本机 MES URL；`config/app.json.variant` 为 `dev`。

## 2026-12-14 新增 SOC Pps/SwiQE/Hdmi 与 SN 展示
- MCU 261214 DBC 在 `SocTXStatus2` 新增 `Pps`/`SwiQE`/`Hdmi` 三路健康位（0=异常、1=正常），新增 `SocTXStatus4.SN`（64 位）。
- `config/signals.json` 增加三路描述与 status 定义，纳入自动判定；`SN` 只加描述，不进 status，避免 64 位标识参与 PASS/FAIL。
- IO 页 Row3 Col1 新增「SOC 状态」组（PPS/SwiQE/HDMI）与 SN 十进制显示（`str(raw)`，不再显示十六进制），三版本一致。
- 仿真器补发 `Pps/SwiQE/Hdmi=1` 和 `SocTXStatus4(SN=0x260917000320)`，避免仿真下误判“未收到状态位/报文”。

## 2026-12-14 HDMI 判定改为 >=1 正常
- `Hdmi` 状态位按原始值 `>=1` 判正常，只有 0 异常；不再按 `raw == 1` 严格比较。
- `data/decoder.py` 的 `StatusDef` 新增通用 `normal_min` 字段，`is_status_normal`/`status_text` 优先按 `raw >= normal_min` 判定；未配置时仍走 `normal_values`/`normal`。
- IO 页 HDMI 文本同步：`>=1` 显示“正常”，0 显示“异常”。

## 2026-12-14 曲线 80 小时持久化
- 曲线不再用 8000 点均值折半，改为每通道每 1 分钟一个桶，保存 `min/max/avg/n` 到 SQLite `curve_buckets`。
- 保留最近 96 小时；启动自动加载，「清空」时与 frames/samples 一起清除；启动/停止测试不再清曲线，支持连续换件、跨测试 80h 记录。
- 曲线显示 avg 主线 + min/max 包络，超限桶标红；每通道显示最高/最低/超限次数；悬停显示该分钟高/低/均。
- 横轴改为绝对本地时间；范围按钮 全部/24h/6h/1h，支持滚轮缩放与拖动；仅 dev 完整版有曲线页，工厂版不受影响。

## 2026-12-15 曲线页移除 CPU 负载
- 曲线页只保留温度监控：板温（`MCUTempData`）与 SOC 温度（`SocTXStatus3`），两张图并排一行。
- 删除 CPU 负载通道选择、第三张 CPU 负载图与相关统计；`curve_buckets` 旧 CPU 历史不再加载（按温度通道过滤）。
- CPU 负载仍保留在总览/判定/MES 数值项中，只是不画曲线。

## 2026-12-15 报文页显示 SocTXStatus 解析值
- 完整版报文页「解析值」列对 `SocTXStatus*` 系列调用 `decoder.decode()` 逐信号展示：status 信号用 `status_text`（0/1 显示正常/异常，其它原始值显示 `raw(文本)`，如 `Hdmi=3(正常)`），`SN` 十进制，其余信号显示 phys+单位。
- 无 conversion 通道的报文同样逐信号解码显示（`DVtest_Switch`、`McuCanStatus`、`McuLSDStatus`、`Mcu_USV_Status`、`HSD_PORT_Status` 等）；其它有 conversion 的报文保留原有数值通道摘要。
- 表格下方新增「选中行完整解析值」只读面板：选中一行显示时间/ID/报文、数据(hex) 与完整解析值，解决长解析值在表格单行被省略的问题。
- 同步把 DBC `Hdmi` 以仓库最新 `dbc/DVtest.dbc` 为准（`44|4@1+`），三版本同步；判定仍按 `normal_min=1`（>=1 正常）。

## 2026-12-17 报文CSV与报文页同口径
- `*_frames.csv` 增加 `data_bin`、`parsed` 两列，连同 `data_hex`（大写）与报文页「数据(hex)/数据(bin)/解析值」一致；`timestamp/frame_id/msg_name` 保留。
- 解析值与报文页共用 `data/frame_format.py:summarize_frame()`：对 `SocTXStatus*` 和无 conversion 报文逐信号展示（状态位正常/异常，非 0/1 为 `raw(文本)`，SN 十进制），对有 conversion 的报文按实际帧数据计算数值通道，不依赖当前最新帧缓存。
- 导出仍按「导出CSV」选择的全部/最近 N 秒范围（先裁剪 SQLite），由 `MainWindow.on_export()` 将 `LogPanel.summarize_frame` 传给 `DataStorage.export_csv()`。
- CSV 统一用 `utf-8-sig`（UTF-8 带 BOM）写入（`CSV_ENCODING`），`*_frames.csv` 与 `*_signals.csv` 均带 BOM，Windows Excel 双击打开中文解析值不再乱码。
- 导出 CSV 对话框默认基础文件名带本地日期时间 `dvtest_YYYYMMDD_HHMMSS`，实际生成 `dvtest_YYYYMMDD_HHMMSS_signals.csv` / `..._frames.csv`；用户手改文件名时按输入名导出。

## 2026-12-17 DBC 261217 与 SOC USB 检查
- DBC 以仓库 `dbc/DVtest.dbc`（与 MCU 261217 发布一致）为准：`SocTXStatus2` 新增 `USB : 27|1@1+`（MCU 打包在 `Data[3]` bit3）；其余差异仅为属性块顺序调整与 `VFrameFormat` 元数据由 2 改为 0，无其他信号/报文变更。
- `USB` 按健康位纳入自动判定：0=异常、1=正常；仅完整版 `dev` 与 `Factory-DIP` 启用（`config/signals.json` status + IO 页 SOC 状态组 + 仿真器 `USB=1`）；`Factory-Manual` 只同步 DBC，不加入 USB 检查与界面显示。

## 2026-12-22 I2C 链路状态移到相机页
- 「I2C 链路状态」组（`I2cDes0`～`I2cDes3`、`I2cSer0`～`I2cSer10`，共 15 路 LED）从「IO 状态」页移到「相机」页，位于 FPS 下方、辅助状态上方；`ui/panel_camera.py` 新增 `I2C_DES_COUNT`/`I2C_SER_COUNT`/`I2C_KEYS` 与 `CameraPanel.i2c_grp`，刷新仍用 `decoder.is_status_normal`（0=异常/1=正常）。
- `ui/panel_io.py` 删除 `i2c_grp`、I2C 布局及刷新；其余 IO 状态组不变。
- 仅界面位置调整，`config/signals.json` 中 I2C status 与自动判定逻辑不变，I2C 状态位仍参与判定和 MES 上报。

## 2026-12-22 相机列标题备注 V 编号
- 相机页状态矩阵列标题改为 `CamN (Vx)`：Cam0=V1、Cam1=V2、Cam2=V3、Cam3=V5、Cam4=V6、Cam5=V7、Cam6=V9、Cam7=V10、Cam8=V11、Cam9=V13、Cam10=V14；映射定义在 `ui/panel_camera.py:CAM_VERSION_LABELS`，仅显示用，不改变信号名/判定。

## 2026-12-22 I2C Ser 标签备注 V 编号
- 相机页「I2C 链路状态」中 Serdes 链路标签增加相机 V 编号备注：`I2C0 Ser (V1)`、`I2C1 Ser (V2)`、`I2C2 Ser (V3)`、`I2C3 Ser (V5)`、`I2C4 Ser (V6)`、`I2C5 Ser (V7)`、`I2C6 Ser (V9)`、`I2C7 Ser (V10)`、`I2C8 Ser (V11)`、`I2C9 Ser (V13)`、`I2C10 Ser (V14)`；Des 标签保持不变（`I2C0~3 Des`）。
- 复用 `CAM_VERSION_LABELS`（`I2C_SER_VERSION_LABELS`），仅显示用，不改变信号名/判定。

## 2026-12-22 以太网链路标签备注端口/连接位置
- IO 页「以太网链路状态」标签改为 `ETHx.y (端口 / 连接位置)`：ETH0.1 (P1 / T1-1--1&2)、ETH0.2 (P2 / T1-1--5&6)、ETH0.3 (P3 / T1-2--1&2)、ETH0.4 (P4 / T1-2--7&8)、ETH0.5 (P5 / T1-1--3&4)、ETH0.6 (P6 / T1-1--7&8)、ETH0.7 (P7 / MCU)、ETH0.8 (P8 / SOC)、ETH0.9 (P9 / T1-2--5&6)、ETH1.1 (10G)。
- 映射集中在 `ui/panel_io.py:ETH_LABELS`，仅显示用，不改变信号名/判定（eth0_1/0_7/0_8/1_1 仍参与判定，其余 verdict_skip）。

## 2026-12-22 总览页电源电压分排
- 电源电压卡片改为 4 列布局：第一行 `VBATT_P`、`VBATT_SOC_P`、`IGN`、`TBOX_WP`；第二行 MCU 域 `VCC_12V`、`VCC_3V3`、`VDD_1V25`、`CAN0_INH`；第三/四行及末项为 SOC 域 4 列 `DC17V`、`DC17VHV`、`DV12VGMSL`、`DC5V`、`DC5V0S`、`DC5VMV`、`DC3V3`、`DC3V3S`、`DC1V8S`、`SYS_VIN_SV`；`AD1`、`AD2` 单独一行。
- 仅在 `ui/panel_overview.py` 调整 `VOLTAGE_ROWS` 与网格列数（5→4），不改变通道、限值与判定。

## 2026-12-22 总览电压分组小标题与末行合并
- 在电压卡网格中加入小行备注：`系统电源`（第一行卡前）、`MCU域`（第二行卡前）、`SOC 域`（第三行卡前）；小标题样式 9pt 灰色，横跨 4 列。
- 原 SOC 末行 `DC1V8S`/`SYS_VIN_SV` 与原 AD 行 `AD1`/`AD2` 合并为一行 4 列：`DC1V8S`、`SYS_VIN_SV`、`AD1`、`AD2`。
- `VOLTAGE_GROUPS` 定义分组与行；`tests/check_overview_layout.py` 改为校验小标题行/跨列与卡片位置。

## 2026-12-22 IO 状态页排版对齐
- 页面改为两列紧凑对齐：行 0 HSD | LSD；行 1 RS232/RS485 | SPI/SSD；行 2 CAN | SOC 状态/SN；行 3 以太网链路状态跨两列占满。
- 以太网标签分两行显示（名称 + 端口/连接位置备注），避免单行过长把面板撑宽；`ETH_LABELS` 用 `\n` 分隔。
- 行不再均分拉伸，整体靠上排；`tests/check_io_labels.py` 增加无横向滚动条与 SOC/CAN 同行、以太网在下方断言。

## 2026-12-22 IO 页 SN 单独置底与 HSD 标签一致
- SN 从 SOC 状态组移出，改为独立卡片行 `sn_wrap`，跨两列放在 IO 页最后一行（以太网下方）；SOC 组仅保留状态位。
- 高边驱动 HSD 标题标签改用与 `StatusGroup` 标题一致的字体样式（Microsoft YaHei 10pt 粗体、#dddddd），不再使用临时内联样式。

## 2026-12-22 以太网标签改回单行格式
- 以太网链路标签统一为单行 `ETH0.1 (P1/T1-1--1&2)` 格式（端口/连接位置用 `/` 连接，位置沿用原映射），不再用 `\n` 两行显示。
- `ETH_LABELS` 值改为单行；`tests/check_io_labels.py` 同步断言，并继续校验 IO 页无横向滚动条。
