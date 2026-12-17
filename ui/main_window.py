"""主窗口：连接控制 + 标签页面板 + 状态栏。"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from PyQt5.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox,
                             QFileDialog, QLabel, QLineEdit, QMainWindow, QMessageBox,
                             QPushButton, QTabWidget, QVBoxLayout, QWidget)

from can_driver.simulator import DVTestSimulator
from can_driver.zlg_can import ADAPTERS, AUTO_DEVICES, ZLGCANDevice, make_adapter, is_pcan_device
from data.decoder import Decoder
from data.frame_format import summarize_frame
from data.limits import LED_RED, Limits
from data.model import BusModel
from data.storage import DataStorage
from data.verdict import collect_verdict
from mes import audit as mes_audit
from mes.client import (UploadPolicy, UploadResult, upload as mes_upload,
                        upload_transit as mes_upload_transit)
from mes.protocol import (PROCESS_DIP, PROCESS_MANUAL, build_test_results,
                          build_test_results_05, parse_response)
from mes.report import TestItem, TestResult
from mes.transport import HttpConfig, send as mes_send
from ui.panel_camera import CameraPanel
from ui.panel_curves import CurvesPanel
from ui.panel_io import IOPanel
from ui.panel_log import LogPanel
from ui.panel_overview import OverviewPanel
from ui.panel_send import SendPanel
from ui.panel_verdict import VerdictPanel
from ui.widgets import BLUE, DARK, GREEN, RED, TEXT_DIM, YELLOW

MAX_LOG_PER_TICK = 200
LOG_RENDER_DIV = 5  # 报文日志渲染降频: 每 5 个刷新周期(100ms)渲染一次 = 500ms


def default_export_name(now: float | None = None) -> str:
    """导出 CSV 的默认基础文件名：dvtest_YYYYMMDD_HHMMSS。"""
    stamp = time.time() if now is None else now
    return time.strftime("dvtest_%Y%m%d_%H%M%S", time.localtime(stamp))


def _style_btn(btn: QPushButton, color: str):
    btn.setMinimumSize(110, 34)
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {color}; color: white; border: none;"
        f" border-radius: 5px; font-size: 13px; font-weight: bold; }}"
        f"QPushButton:hover {{ background-color: {color}; }}"
        f"QPushButton:disabled {{ background-color: #555; }}")


class MainWindow(QMainWindow):
    # 后台上传线程 -> GUI 线程回传结果；网络超时/重试不在 GUI 线程里跑
    mes_upload_done = pyqtSignal(object, object)

    # 判定结果连续稳定 N 秒后自动上传；测试可覆盖为更短时间
    MES_STABLE_SECONDS = 3.0
    # 网络失败后的自动重试间隔
    MES_RETRY_COOLDOWN_S = 30.0
    # 扫到新 SN 后至少再收到多少帧才允许上传，避免把上一件的数据传到新 SN
    MES_MIN_FRAMES_AFTER_SCAN = 20

    def __init__(self, decoder: Decoder, model: BusModel, cfg: dict):
        super().__init__()
        self.decoder = decoder
        self.model = model
        self.cfg = cfg
        self.variant = str(cfg.get("variant") or "").strip()
        self.source = None
        self.limits = Limits.load(cfg["limits"]) if cfg.get("limits") else Limits()
        self.storage = DataStorage(cfg.get("database", "data/dvtest.db"))
        self._refresh_count = 0
        self._t_start = None
        self._dropped = 0
        self._log_queue: deque = deque(maxlen=4000)
        self._log_visible = False
        self._testing = False
        self._mes_busy = False
        self._mes_last_sig: tuple | None = None
        self._mes_stable_since: float | None = None
        self._mes_uploaded_sn: str | None = None
        self._mes_scan_ts = 0.0
        self._mes_start_ts = 0.0
        self._mes_scan_frames = 0
        self._mes_pending_sn: str | None = None
        self._mes_pending_http: HttpConfig | None = None
        self._mes_pending_process: str | None = None
        # 上传失败的结果不丢：换件后仍按冷却时间后台重传
        self._mes_failed: list[tuple[TestResult, HttpConfig, str, float]] = []
        self.mes_upload_done.connect(self._on_mes_upload_done)

        self.setWindowTitle("AICM-NT4K DV监控界面"
                            + (f" - {self.variant}" if self.variant else ""))
        avail = QGuiApplication.primaryScreen().availableGeometry()
        w = min(cfg.get("window", {}).get("width", 1500), avail.width() - 80)
        h = min(cfg.get("window", {}).get("height", 900), avail.height() - 80)
        self.setGeometry(80, 80, w, h)
        self.setMinimumSize(700, 480)
        self.statusBar().setSizeGripEnabled(True)
        self.setStyleSheet(
            f"QMainWindow {{ background-color: {DARK}; }}"
            "QToolBar { background-color: #2b2b2b; border: none; spacing: 6px; }"
            "QTabWidget::pane { border: 1px solid #3a3a3a; }"
            "QTabBar::tab { background: #2b2b2b; color: #bbbbbb;"
            " padding: 8px 16px; }"
            "QTabBar::tab:selected { background: #3d3d3d; color: white; }"
            "QMessageBox { background-color: #2b2b2b; }"
            "QMessageBox QLabel { color: #cccccc; font-size: 13px; }"
            "QMessageBox QPushButton { background-color: #4a9eff; color: white;"
            " border: none; border-radius: 4px; padding: 6px 18px;"
            " font-size: 13px; font-weight: bold; min-width: 60px; }"
            "QMessageBox QPushButton:hover { background-color: #5aafff; }"
            "QFileDialog { background-color: #2b2b2b; color: #cccccc; }"
            "QFileDialog QLabel { color: #cccccc; }"
            "QFileDialog QLineEdit { background-color: #3a3a3a; color: #cccccc;"
            " border: 1px solid #555; padding: 4px; }"
        )
        self._build_ui()
        self._init_timers()
        # USB 扫码枪=键盘输入：默认焦点放在 SN 框，任何非输入控件上的按键也转入 SN 框
        self.sn_edit.setFocus()
        QApplication.instance().installEventFilter(self)

    def _build_ui(self):
        tb = self.addToolBar("控制")
        tb.setMovable(False)

        self.connect_btn = QPushButton("连接")
        _style_btn(self.connect_btn, BLUE)
        self.connect_btn.clicked.connect(self.on_connect)
        tb.addWidget(self.connect_btn)

        self.start_btn = QPushButton("启动测试")
        _style_btn(self.start_btn, GREEN)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.on_start)
        tb.addWidget(self.start_btn)

        tb.addWidget(QLabel("  数据源"))
        self.source_cb = QComboBox()
        self.source_cb.addItem("CAN 硬件")
        self.source_cb.addItem("仿真 (无硬件)")
        self.source_cb.setCurrentIndex(1 if self.cfg.get("simulation") else 0)
        tb.addWidget(self.source_cb)

        tb.addWidget(QLabel("  适配器"))
        self.adapter_cb = QComboBox()
        for label, _device in ADAPTERS:
            self.adapter_cb.addItem(label)
        cur_device = self.cfg.get("zlg", {}).get("device")
        self.adapter_cb.setCurrentIndex(
            next((i for i, (_label, d) in enumerate(ADAPTERS) if d == cur_device), 0))
        self.adapter_cb.setEnabled(self.source_cb.currentIndex() == 0)
        self.source_cb.currentIndexChanged.connect(self._on_source_changed)
        tb.addWidget(self.adapter_cb)

        self.export_btn = QPushButton("导出CSV")
        _style_btn(self.export_btn, "#ff9800")
        self.export_btn.clicked.connect(self.on_export)
        tb.addWidget(self.export_btn)

        self.clear_btn = QPushButton("清空")
        _style_btn(self.clear_btn, "#607d8b")
        self.clear_btn.clicked.connect(self.on_clear_all)
        tb.addWidget(self.clear_btn)

        tb.addWidget(QLabel("  SN"))
        self.sn_edit = QLineEdit()
        self.sn_edit.setPlaceholderText("扫描12位SN（YYMMDD+6位序号）")
        self.sn_edit.setFixedWidth(180)
        self.sn_edit.returnPressed.connect(self._on_sn_scan)
        tb.addWidget(self.sn_edit)

        tb.addWidget(QLabel("  MES"))
        self.mes_mode_label = QLabel(
            (f"{self.variant} · " if self.variant else "")
            + f"{self._mes_process_short()} · 自动上传")
        self.mes_mode_label.setStyleSheet(
            f"color: {TEXT_DIM}; padding: 0 8px; font-weight: bold;")
        tb.addWidget(self.mes_mode_label)

        self.tabs = QTabWidget()
        self.overview = OverviewPanel(self.model, self.limits)
        self.camera = CameraPanel(self.model)
        self.io = IOPanel(self.model)
        self.curves = CurvesPanel(self.model, self.storage, self.limits)
        self.log = LogPanel(self.model)
        self.send = SendPanel(self.decoder.db, self._send_can)
        self.verdict = VerdictPanel(self.model, self.limits)
        self.tabs.addTab(self.verdict, "判定")
        self.tabs.addTab(self.overview, "总览")
        self.tabs.addTab(self.camera, "相机")
        self.tabs.addTab(self.io, "IO 状态")
        self.tabs.addTab(self.curves, "曲线")
        self.tabs.addTab(self.log, "报文")
        self.tabs.addTab(self.send, "发送")
        self.setCentralWidget(self.tabs)

        self.status = QLabel("未连接")
        self.status.setStyleSheet(f"color: {TEXT_DIM}; padding: 4px;")
        self.statusBar().addWidget(self.status, 1)

        self.mes_status = QLabel("")
        self.mes_status.setStyleSheet(f"color: {TEXT_DIM}; padding: 4px;")
        self.statusBar().addPermanentWidget(self.mes_status)

    def _init_timers(self):
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.on_refresh)
        self.refresh_timer.start(100)

        self.mes_auto_timer = QTimer(self)
        self.mes_auto_timer.timeout.connect(self._on_mes_auto_tick)
        self.mes_auto_timer.start(500)

        self.test_mode_timer = QTimer(self)
        self.test_mode_timer.timeout.connect(self._on_test_mode_tick)

    def _on_source_changed(self, index: int):
        self.adapter_cb.setEnabled(index == 0)

    # ---- 连接/启动 ----
    def on_connect(self):
        if self.source is not None:
            if self._testing:
                QMessageBox.warning(self, "测试进行中",
                                    "请先点击「停止」结束测试再断开连接。")
                return
            self.source.stop_receiving()
            self.source.close()
            self.source = None
            self._log_visible = False
            self.connect_btn.setText("连接")
            self.connect_btn.setEnabled(True)
            self.start_btn.setEnabled(False)
            self.status.setText("未连接")
            return

        use_hw = self.source_cb.currentIndex() == 0
        if use_hw:
            device = ADAPTERS[self.adapter_cb.currentIndex()][1]
            dev = make_adapter(self.cfg, device)
            if not dev.connect(device):
                if device is None:
                    from can_driver.pcan_adapter import PCANAdapter
                    pcan_dev = device or "PCAN:PCAN_USBBUS1"
                    pcan_cfg = dict(self.cfg.get("pcan", {}))
                    pcan_cfg["channel"] = "PCAN_USBBUS1"
                    pcan = PCANAdapter(pcan_cfg)
                    if pcan.connect(pcan_dev):
                        dev = pcan
                    else:
                        QMessageBox.warning(self, "硬件连接失败",
                                            "CAN 适配器打开失败，已切换到仿真模式。\n"
                                            "尝试的适配器：ZLG / ZQWL / PCAN\n"
                                            "请确认：适配器 USB 已插好、驱动已安装、"
                                            "下拉框选的型号与实际硬件一致。")
                        dev = DVTestSimulator(self.decoder.db)
                        dev.open()
                        self.source_cb.setCurrentIndex(1)
                else:
                    QMessageBox.warning(self, "硬件连接失败",
                                        "CAN 适配器打开失败，已切换到仿真模式。\n"
                                        f"尝试的适配器：{device}\n"
                                        "请确认：适配器 USB 已插好、驱动已安装、"
                                        "下拉框选的型号与实际硬件一致。")
                    dev = DVTestSimulator(self.decoder.db)
                    dev.open()
                    self.source_cb.setCurrentIndex(1)
        elif self.source_cb.currentIndex() == 1:
            dev = DVTestSimulator(self.decoder.db)
            dev.open()
        self.source = dev
        self.connect_btn.setText("断开")
        self.start_btn.setEnabled(True)
        self.status.setText(
            "已连接 (仿真)" if self.source_cb.currentIndex() == 1 else "已连接 (硬件)")

    def on_start(self):
        if self.source is None:
            return
        if not self._testing:
            self._testing = True
            self.model.frame_count = 0
            self.model.recorded = 0
            self._t_start = time.time()
            self.verdict.reset()
            self._reset_mes_cycle(scanned=True)
            # 曲线按绝对时间持久化；启动新测试不清历史，仅「清空」按钮清空
            self.log.clear_rows()
            self._log_visible = True
            self.source.start_receiving(self.on_frame)
            self._start_test_mode()
            self.start_btn.setText("停止")
            _style_btn(self.start_btn, RED)
        else:
            self._stop_test_mode()
            self.source.stop_receiving()
            self._log_visible = False
            self._t_start = None
            self._testing = False
            self.start_btn.setText("启动测试")
            _style_btn(self.start_btn, GREEN)
            self._finalize_mes_on_stop()

    def on_frame(self, frame):
        # 回调运行在仿真/采集线程：只做纯数据层操作，Qt 与 SQLite 留到主线程 on_refresh 处理
        self.model.record(frame.can_id, frame.data, frame.timestamp)
        self._log_queue.append(frame)

    def on_refresh(self):
        self.model.refresh()
        self.overview.refresh()
        self.camera.refresh()
        self.io.refresh()
        if self._t_start is not None:
            rel = time.time() - self._t_start
            self.curves.push(rel)
        # 主线程排空帧队列：落库全部帧，报文日志降频渲染
        batch = []
        while self._log_queue:
            f = self._log_queue.popleft()
            msg = self.decoder.db.get_message(f.can_id)
            name = msg.name if msg else ""
            self.storage.add_frame(f.timestamp, f.can_id, name, f.data)
            batch.append(f)
        if self._log_visible and batch and self._refresh_count % LOG_RENDER_DIV == 0:
            self._dropped += max(0, len(batch) - MAX_LOG_PER_TICK)
            self.log.add_frames(batch[-MAX_LOG_PER_TICK:])
        elif self._log_visible:
            self._dropped += len(batch)
        self._refresh_count += 1
        if self._refresh_count % 5 == 0:
            now = time.time()
            for name, st in self.model.channels.items():
                if st.value is not None:
                    self.storage.add_sample(now, name, st.value, st.unit)
            self.storage.flush()
        self._update_status()

    def _update_status(self):
        timeouts = [m.name for m in self.model.messages.values() if m.timeout]
        n_alarm = sum(1 for name, st in self.model.channels.items()
                      if st.valid
                      and self.limits.judge(name, st.value, st.normal).led == LED_RED)
        if self.source_cb.currentIndex() == 1:
            src = "仿真"
        else:
            model = getattr(self.source, "config", {}).get("device", "")
            if is_pcan_device(model):
                model = model.split(":", 1)[1] if ":" in model else model
            src = f"硬件 {model}" if model else "硬件"
        lost = self.model.frame_count - self.model.recorded
        dropped = f" | 日志丢弃: {self._dropped}" if self._dropped else ""
        self.status.setText(
            f"数据源: {src} | 帧: {self.model.frame_count} | 未解析: {lost}"
            f" | 报文超时: {len(timeouts)}"
            + (f" ({', '.join(timeouts)})" if timeouts else "")
            + f" | 异常通道: {n_alarm}"
            + dropped)

    # ---- 发送面板回调 ----
    def _send_can(self, can_id: int, data: bytes) -> bool:
        if self.source is None:
            return False
        return bool(self.source.send(can_id, data))

    # ---- DV 产线模式 ----
    # 0x680 DVtest_Switch 报文编码: byte0=DV_Switch, byte1=HSD_Mask, 其余默认0
    DV_SWITCH_CAN_ID = 0x680
    TEST_MODE_PERIOD_MS = 1000

    def _start_test_mode(self):
        if self.source is None:
            return
        self._send_test_mode_frame()
        self.test_mode_timer.start(self.TEST_MODE_PERIOD_MS)

    def _stop_test_mode(self):
        was_active = self.test_mode_timer.isActive()
        self.test_mode_timer.stop()
        if was_active and self.source is not None:
            self.source.send(self.DV_SWITCH_CAN_ID, bytes(8))

    def _on_test_mode_tick(self):
        if self.source is None:
            self.test_mode_timer.stop()
            return
        self._send_test_mode_frame()

    def _send_test_mode_frame(self):
        data = bytearray(8)
        data[0] = 0x01
        data[1] = 0x01
        self.source.send(self.DV_SWITCH_CAN_ID, bytes(data))

    # ---- 按钮 ----
    def on_export(self):
        dlg = ExportDialog(self._t_start, self.model.frame_count, self)
        if dlg.exec_() != QDialog.Accepted:
            return
        seconds = dlg.selected_seconds()
        if seconds is not None and self._t_start is not None:
            cutoff = time.time() - seconds
            self.storage.flush()
            self.storage.trim_before(cutoff)
        default_name = default_export_name()
        path, _ = QFileDialog.getSaveFileName(
            self, "导出CSV", default_name, "CSV Files (*.csv)")
        if path:
            self.storage.export_csv(
                path, frame_summarizer=lambda fid, data: summarize_frame(self.decoder, fid, data))
            QMessageBox.information(self, "导出完成",
                                    f"已导出:\n{path}_signals.csv\n{path}_frames.csv")

    def on_clear_all(self):
        self.curves.clear_all()
        self.log.clear_rows()
        self.model.frame_count = 0
        self.model.recorded = 0
        self._dropped = 0
        self._t_start = time.time()
        self.storage.clear_all()
        self.verdict.reset()
        self._reset_mes_cycle(scanned=True)

    def _mes_config(self) -> dict:
        return self.cfg.get("mes") or {}

    def _collect_mes_items(self) -> list[TestItem]:
        """MES 检测项 = 白名单数值项 + 其余自动判定项（PASS=1 / FAIL=0）。

        白名单通道继续上传原始数值，保持 MES 原有接收规则；
        白名单之外的自动判定检查项（状态位、报文接收等）按 0/1 追加，
        使 MES 的整机结论与「判定」页一致。
        """
        whitelist = list(self._mes_config().get("channels") or [])
        names = whitelist or [ch.name for ch in self.model.channels.values()]
        items: list[TestItem] = []
        numeric: set[str] = set()
        for name in names:
            ch = self.model.channels.get(name)
            if ch is None or not ch.valid or ch.value is None:
                continue
            v = self.limits.judge(name, float(ch.value),
                                  None if ch.normal is None else bool(ch.normal))
            win = self.limits.window(name)
            lower, upper = win if win else (None, None)
            items.append(TestItem(name=name, value=float(ch.value),
                                  lower=lower, upper=upper, normal=v.ok))
            numeric.add(name)
        for it in collect_verdict(self.model, self.limits).items:
            if it.name in numeric:
                continue
            items.append(TestItem(name=it.name, value=1.0 if it.ok else 0.0,
                                  normal=it.ok))
        return items

    def _mes_out_dir(self) -> Path:
        """MES 相关落盘目录：与数据库同目录（exe 下即 exe 所在目录的 data/）。"""
        return Path(self.cfg.get("database", "data/dvtest.db")).parent

    def _dump_mes_payload(self, result: TestResult, process: str) -> None:
        """把本次上传内容写到 data/mes_last_upload.{json,txt}，便于断网时核对。

        04（可能多条拆条）+ 05（过站，OK/NG 都写）全部写入。判定结果与检测项在 json 里。
        写盘失败不阻断上传（现场优先保证报文发出）。
        """
        out_dir = self._mes_out_dir()
        commands = (list(build_test_results(result, process))
                    + build_test_results_05(result, process))
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "mes_last_upload.json").write_text(
                result.to_json() + "\n", encoding="utf-8")
            (out_dir / "mes_last_upload.txt").write_text(
                "\n".join(commands) + "\n", encoding="utf-8")
        except OSError:
            pass

    def eventFilter(self, obj, event) -> bool:
        """USB 扫码枪=键盘输入：焦点不在 SN 框时，按键自动转入 SN 框。

        扫码枪连续输入字符并以回车结束；现场可能刚点过「启动测试」或其他按钮，
        焦点不在 SN 框。这里在应用级拦截可打印字符与回车，转交给 SN 框，
        保证扫描后自动填入 SN 且回车触发扫码逻辑。弹窗/对话框打开时不拦截。
        """
        if (event.type() == QEvent.KeyPress
                and self.isActiveWindow()
                and QApplication.activeModalWidget() is None):
            focus = QApplication.focusWidget()
            if focus is not self.sn_edit and not isinstance(focus, QLineEdit):
                key = event.key()
                if key in (Qt.Key_Return, Qt.Key_Enter):
                    self.sn_edit.setFocus()
                    self._on_sn_scan()
                    return True
                text = event.text()
                if (text and text.isprintable()
                        and not event.modifiers()
                        & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
                    self.sn_edit.setFocus()
                    self.sn_edit.insert(text)
                    return True
        return super().eventFilter(obj, event)

    def _on_sn_scan(self) -> None:
        """扫码枪回车：校验 12 位数字 SN 并开始新的判定周期。

        SN 规则：12 位纯数字 = 6 位日期 YYMMDD + 6 位序列号，例如 260917000320。
        只去掉两侧空白/CR/LF；混入 #、$、字母等其它字符说明扫到了别的条码，
        直接报错，不能静默截取前 12 位数字。
        判定结果稳定后由 `_on_mes_auto_tick` 自动上传，不需要按钮。
        """
        raw = "".join(self.sn_edit.text().split())
        self.sn_edit.setText(raw)
        self.sn_edit.setFocus()
        self.sn_edit.selectAll()

        if not raw:
            self._clear_sn_error()
            self._show_mes_status("等待扫码后自动上传", TEXT_DIM)
            return
        error = self._sn_error(raw)
        if error:
            self._show_sn_error(error)
            return

        sn = raw
        self._clear_sn_error()
        self.verdict.reset()
        self._reset_mes_cycle(scanned=True)
        if not self._mes_config().get("enabled"):
            self._show_mes_status("MES 未启用（config/mes.json enabled=false）", YELLOW)
        else:
            self._show_mes_status(f"已扫码 {sn}，等待判定稳定后自动上传", TEXT_DIM)

    @staticmethod
    def _sn_error(sn: str) -> str | None:
        """返回 SN 校验错误说明；合法返回 None。空字符串由调用方单独处理。"""
        if not sn.isdigit():
            return "扫描内容不是纯数字 SN，可能扫到了其它条码，请重新扫码"
        if len(sn) != 12:
            return f"SN 需为 12 位数字（当前 {len(sn)} 位），请重新扫码"
        if not MainWindow._sn_date_valid(sn):
            return f"SN 前 6 位不是有效日期（YYMMDD）：{sn[:6]}"
        return None

    def _valid_sn(self) -> str | None:
        """读取 SN 框并校验；返回合法 SN，未扫码或非法返回 None。"""
        sn = "".join(self.sn_edit.text().split())
        if not sn or self._sn_error(sn):
            return None
        return sn

    def _show_sn_error(self, message: str) -> None:
        """SN 校验失败：状态栏红字 + 非阻塞提示框，不启动新判定周期。"""
        self._show_mes_status(message, RED)
        QApplication.beep()
        old = getattr(self, "_sn_error_box", None)
        if old is not None:
            old.close()
        box = QDialog(self)
        box.setWindowTitle("SN 无效")
        box.setModal(False)
        box.setAttribute(Qt.WA_ShowWithoutActivating, True)
        layout = QVBoxLayout(box)
        label = QLabel(message)
        label.setWordWrap(True)
        layout.addWidget(label)
        ok = QPushButton("确定")
        ok.clicked.connect(box.close)
        layout.addWidget(ok, alignment=Qt.AlignRight)
        box.show()
        self._sn_error_box = box

    def _clear_sn_error(self) -> None:
        box = getattr(self, "_sn_error_box", None)
        if box is not None:
            box.close()
            self._sn_error_box = None

    @staticmethod
    def _sn_date_valid(sn: str) -> bool:
        """前 6 位是否为有效 YYMMDD 日期。"""
        try:
            datetime.strptime(sn[:6], "%y%m%d")
        except ValueError:
            return False
        return True

    def _mes_process(self) -> str:
        """当前版本固定的 MES 工序名称（由 config/mes.json 的 process 指定）。"""
        process = str(self._mes_config().get("process") or "").strip()
        return process or PROCESS_MANUAL

    def _mes_process_short(self) -> str:
        return "DIP功能测" if self._mes_process() == PROCESS_DIP else "手动测试"

    def _reset_mes_cycle(self, *, scanned: bool) -> None:
        """开始新测试或扫到新 SN：清空稳定性计时与已上传标记。"""
        self._mes_last_sig = None
        self._mes_stable_since = None
        self._mes_scan_ts = time.time()
        self._mes_start_ts = self._mes_scan_ts
        self._mes_scan_frames = self.model.frame_count
        if scanned:
            self._mes_uploaded_sn = None

    def _start_mes_upload(self, sn: str, process: str) -> bool:
        """启动一次后台上传；成功启动返回 True。"""
        if self._mes_busy:
            return False
        mes_cfg = self._mes_config()
        if not mes_cfg.get("enabled"):
            self._show_mes_status("MES 未启用（config/mes.json enabled=false）", YELLOW)
            return False
        if not sn or self._sn_error(sn):
            self._show_mes_status("SN 无效，未上传 MES", YELLOW)
            return False
        items = self._collect_mes_items()
        if not items:
            self._show_mes_status("无有效检测项，等待数据…", YELLOW)
            return False
        result = TestResult(
            operator=mes_cfg.get("operator", ""),
            sn=sn,
            process=process,
            resource=mes_cfg.get("resource", ""),
            machine=mes_cfg.get("machine", ""),
            fixture=mes_cfg.get("fixture", ""),
            start_time=time.strftime(
                "%Y%m%d%H%M%S",
                time.localtime(self._mes_start_ts or self._t_start or time.time())),
            items=items,
        )
        self._dump_mes_payload(result, process)
        http_cfg = HttpConfig(url=mes_cfg["url"],
                              mode=mes_cfg.get("mode", "form"),
                              timeout_s=float(mes_cfg.get("timeout_s", 15)),
                              verify_tls=bool(mes_cfg.get("verify_tls", False)))
        self._mes_busy = True
        self._mes_pending_sn = sn
        self._mes_pending_http = http_cfg
        self._mes_pending_process = process
        self._show_mes_status(f"MES 上传中（{process}）…"
                              "（超时/重试在后台进行，界面可继续操作）", TEXT_DIM)
        threading.Thread(target=self._run_mes_upload,
                         args=(result, http_cfg, process), daemon=True).start()
        return True

    def _on_mes_auto_tick(self) -> None:
        """判定结果连续稳定 N 秒后自动上传；每个 SN 只自动上传一次。"""
        # 先处理上一件失败的重传，即使已换件或已停止测试也不丢
        self._retry_failed_mes()
        if not self._testing or self._mes_busy:
            return
        if not self._mes_config().get("enabled"):
            return
        sn = self._valid_sn()
        if sn is None:
            self._mes_last_sig = None
            self._mes_stable_since = None
            if self.sn_edit.text().strip():
                self._show_mes_status("SN 无效，请重新扫码后再上传", YELLOW)
            else:
                self._show_mes_status("等待扫码后自动上传", TEXT_DIM)
            return
        if self._mes_uploaded_sn == sn:
            return
        # 当前 SN 的上一轮结果还在失败队列里：等后台重传，避免重复上传
        if any(item[0].sn == sn for item in self._mes_failed):
            return
        report = self.verdict.report
        if report is None or report.timestamp <= self._mes_scan_ts:
            return
        if self.model.frame_count < self._mes_scan_frames + self.MES_MIN_FRAMES_AFTER_SCAN:
            return

        failed = tuple(sorted(f"{it.category}/{it.name}"
                              for it in report.items if not it.ok))
        sig = (sn, report.ok, failed)
        now = time.time()
        if sig != self._mes_last_sig:
            self._mes_last_sig = sig
            self._mes_stable_since = now
            self._show_mes_status(
                f"判定稳定中 0/{self.MES_STABLE_SECONDS:g} 秒…", TEXT_DIM)
            return
        stable_s = now - (self._mes_stable_since or now)
        if stable_s < self.MES_STABLE_SECONDS:
            self._show_mes_status(
                f"判定稳定中 {stable_s:.1f}/{self.MES_STABLE_SECONDS:g} 秒…",
                TEXT_DIM)
            return
        self._start_mes_upload(sn, self._mes_process())

    def _retry_failed_mes(self) -> None:
        """上一件上传失败后按冷却时间后台重传；换件不丢旧结果。"""
        if not self._mes_failed or self._mes_busy:
            return
        if not self._mes_config().get("enabled"):
            return
        now = time.time()
        for idx, (result, http_cfg, process, retry_at) in enumerate(self._mes_failed):
            if now < retry_at:
                continue
            self._mes_failed.pop(idx)
            self._mes_busy = True
            self._mes_pending_sn = result.sn
            self._mes_pending_http = http_cfg
            self._mes_pending_process = process
            self._show_mes_status(
                f"MES 重传 {result.sn} 中（{process}）…", TEXT_DIM)
            threading.Thread(target=self._run_mes_upload,
                             args=(result, http_cfg, process),
                             daemon=True).start()
            return

    def _finalize_mes_on_stop(self) -> None:
        """停止测试时若还没上传，用最后一帧判定结果补发一次。"""
        if self._mes_busy or not self._mes_config().get("enabled"):
            return
        sn = self._valid_sn()
        if sn is None:
            if self.sn_edit.text().strip():
                self._show_mes_status("SN 无效，未上传 MES", YELLOW)
            return
        if self._mes_uploaded_sn == sn:
            return
        report = self.verdict.report
        if report is None or report.timestamp <= self._mes_scan_ts:
            return
        if self.model.frame_count < self._mes_scan_frames + self.MES_MIN_FRAMES_AFTER_SCAN:
            self._show_mes_status("数据不足，未上传 MES", YELLOW)
            return
        self._start_mes_upload(sn, self._mes_process())

    def _run_mes_upload(self, result: TestResult, http_cfg: HttpConfig,
                        process: str) -> None:
        """后台线程：先发 04（测试结果，每 7 项一条），再发 05（过站，OK/NG 都发）。

        每次请求与响应都追加到 data/mes_send.log，供现场事后核对。
        """
        log_path = self._mes_out_dir() / "mes_send.log"
        mes_audit.log(log_path, "BEGIN",
                      f"SN={result.sn} process={process} verdict={result.verdict} "
                      f"url={http_cfg.url}")

        def send(cmd: str):
            mes_audit.log(log_path, "SEND", cmd)
            try:
                raw = mes_send(cmd, http_cfg)
            except Exception as exc:
                mes_audit.log(log_path, "FAIL", f"{type(exc).__name__}: {exc}")
                raise
            mes_audit.log(log_path, "RESP", " ".join(raw.split()))
            return parse_response(raw)

        try:
            # ① 04：上传测试结果（可能多条）
            outcome_04 = mes_upload(result, send, UploadPolicy(), process=process)
            # ② 05：过站，始终发送；NG 时携带 NG 检测项
            outcome_05 = mes_upload_transit(result, send, UploadPolicy(),
                                            process=process)
            # ③ 综合 04/05 结果
            kind = outcome_04.kind
            reason = outcome_04.reason
            sent = outcome_04.sent
            total = outcome_04.total
            if outcome_05 is not None:
                sent += outcome_05.sent
                total += outcome_05.total
                if outcome_05.kind not in ("ok", "empty"):
                    kind = outcome_05.kind
                    reason = outcome_05.reason
                elif kind == "empty":  # 04 无检测项，以 05 结果为准
                    kind = outcome_05.kind
                    reason = outcome_05.reason
            try:
                self.mes_upload_done.emit(
                    UploadResult(ok=(kind == "ok"), kind=kind, reason=reason,
                                 sent=sent, total=total), result)
            except RuntimeError:  # 窗口已销毁，丢弃结果即可
                pass
        except Exception as exc:  # 后台线程异常必须回传，否则按钮永久禁用
            try:
                self.mes_upload_done.emit(
                    UploadResult(ok=False, kind="failed",
                                 reason=f"{type(exc).__name__}: {exc}"), result)
            except RuntimeError:
                pass

    def _on_mes_upload_done(self, outcome, result: TestResult) -> None:
        self._mes_busy = False
        pending_sn = self._mes_pending_sn or result.sn
        pending_http = self._mes_pending_http
        pending_process = self._mes_pending_process
        self._mes_pending_sn = None
        self._mes_pending_http = None
        self._mes_pending_process = None
        if outcome.kind in ("ok", "ng", "empty"):
            # 只锁定当前 SN；旧件重传成功时不能覆盖新件的已上传标记
            if self._valid_sn() == pending_sn:
                self._mes_uploaded_sn = pending_sn
            self._mes_failed = [item for item in self._mes_failed
                                if item[0].sn != pending_sn]
        elif pending_http is not None and pending_process is not None:
            # 网络失败：保留完整结果，冷却后后台重传；换件后也不丢
            self._mes_failed.append(
                (result, pending_http, pending_process,
                 time.time() + self.MES_RETRY_COOLDOWN_S))
            if len(self._mes_failed) > 50:
                self._mes_failed.pop(0)
            self._mes_stable_since = time.time()
        self._show_mes_outcome(outcome, result)
        # 当前 SN 仍是本次上传的 SN 时，回到 SN 框并全选，下一次扫码直接覆盖上一件
        if self.sn_edit.text().strip() == result.sn:
            self.sn_edit.setFocus()
            self.sn_edit.selectAll()

    def _show_mes_status(self, text: str, color: str) -> None:
        self.mes_status.setText(text)
        self.mes_status.setStyleSheet(
            f"color: {color}; padding: 4px; font-weight: bold;")

    def _mes_local_hint(self) -> str:
        """URL 指向本机但无人监听时，提示先启动本地桩服务。"""
        host = (urlparse(self._mes_config().get("url", "")).hostname or "").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            return ""
        return "（本机 MES 桩未启动？先运行 python tools/mes_mock_server.py）"

    def _show_mes_outcome(self, outcome, result: TestResult) -> None:
        if outcome.kind == "ok":
            text = (f"MES 接收 {outcome.sent}/{outcome.total} 条 · "
                    f"产品 {result.verdict} · {result.sn}")
            color = GREEN
        elif outcome.kind == "ng":
            text = (f"MES 业务拒绝 · {outcome.reason} · "
                    f"已发 {outcome.sent}/{outcome.total}")
            color = RED
        elif outcome.kind == "empty":
            text = "无检测项，未发送"
            color = TEXT_DIM
        else:
            text = f"MES 上报失败 · {outcome.reason}{self._mes_local_hint()}"
            color = YELLOW
        self._show_mes_status(text, color)

    def _stop_all(self):
        self._stop_test_mode()
        self._testing = False
        if self.source is not None:
            self.source.stop_receiving()

    def closeEvent(self, event):
        self._stop_all()
        if self.source is not None:
            self.source.close()
        self.curves.flush()
        self.storage.close()
        event.accept()


# ---- 对话框样式 ----
_DIALOG_QSS = (
    "QDialog { background-color: #2b2b2b; }"
    "QLabel  { color: #cccccc; font-size: 13px; }"
    "QPushButton { background-color: #4a9eff; color: white; border: none;"
    " border-radius: 4px; padding: 6px 18px; font-size: 13px; font-weight: bold; }"
    "QPushButton:hover { background-color: #5aafff; }"
    "QPushButton[flat=\"true\"] { background-color: #555; }"
    "QComboBox { background-color: #3a3a3a; color: #cccccc; border: 1px solid #555;"
    " padding: 4px; font-size: 13px; }"
    "QComboBox QAbstractItemView { background-color: #3a3a3a; color: #cccccc;"
    " selection-background-color: #4a9eff; }"
)


class ExportDialog(QDialog):
    def __init__(self, t_start: float | None, frame_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导出 CSV")
        self.setMinimumWidth(340)
        self.setStyleSheet(_DIALOG_QSS)

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        info = "开始录制后已停止" if t_start is None else \
            f"已录制 {time.time() - t_start:.0f} 秒 / {frame_count} 帧"
        lay.addWidget(QLabel(info))

        lay.addWidget(QLabel("选择导出数据范围:"))

        self._combo = QComboBox()
        self._combo.addItem("全部数据", None)
        self._combo.addItem("最近 30 秒", 30)
        self._combo.addItem("最近 60 秒", 60)
        self._combo.addItem("最近 120 秒", 120)
        self._combo.addItem("最近 300 秒 (5 分钟)", 300)
        lay.addWidget(self._combo)

        lay.addWidget(QLabel("选择保存路径后即可导出。"))

        btns = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        btns.button(QDialogButtonBox.Ok).setText("确认导出")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.button(QDialogButtonBox.Ok).setStyleSheet(
            "QPushButton { background-color: #4caf50; color: white; border: none;"
            " border-radius: 4px; padding: 6px 18px; font-size: 13px; font-weight: bold; }"
            "QPushButton:hover { background-color: #5cbf60; }")
        btns.button(QDialogButtonBox.Cancel).setStyleSheet(
            "QPushButton { background-color: #555; color: #ccc; border: none;"
            " border-radius: 4px; padding: 6px 18px; font-size: 13px; }"
            "QPushButton:hover { background-color: #666; }")
        lay.addWidget(btns)

    def selected_seconds(self) -> int | None:
        return self._combo.currentData()
