"""offscreen 验证 MES 自动上传链路：扫码 -> 判定稳定 -> 04/05 自动发送 -> 状态显示。

用本地 HTTP 服务模拟 MES（回 OK / NG），不依赖真实 MES 即可验证 UI 接线。
用法: python tests/mes_ui_check.py
"""
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mes.protocol import parse_response

RECEIVED: list[str] = []


class _MesStub(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8")
        RECEIVED.append(parse_qs(raw).get("commandString", [""])[0])
        data = "<ATECommandCodeResult>OK;</ATECommandCodeResult>".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def _pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def _wait_until(app, predicate, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition not met within timeout")


def _wait_mes(win, app, timeout_s: float = 30.0) -> None:
    """MES 上传在后台线程跑，这里泵事件循环等它结束。"""
    _wait_until(app, lambda: not win._mes_busy, timeout_s)
    app.processEvents()
    assert not win._mes_busy, "MES upload did not finish within timeout"


def main():
    server = HTTPServer(("127.0.0.1", 0), _MesStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication

    from main import load_config
    from data.decoder import Decoder
    from data.model import BusModel
    from ui import main_window as mw

    cfg = load_config()
    assert "mes" in cfg, "config/mes.json not loaded by load_config()"
    # 隔离落盘：测试不要覆盖现场 data/mes_last_upload.*
    cfg["database"] = str(Path(tempfile.mkdtemp(prefix="mes_ui_check_")) / "dvtest.db")
    cfg["mes"].update(enabled=True, mode="form", operator="EMP001",
                      resource="Res001",
                      machine="MachineNo", fixture="Fixture001",
                      url=f"http://127.0.0.1:{server.server_port}/mesateapi.asmx")
    assert cfg["mes"].get("process"), "config/mes.json must define the MES process"

    decoder = Decoder.load(cfg["dbc"], cfg["signals"])
    model = BusModel(decoder)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = mw.MainWindow(decoder, model, cfg)
    # 测试缩短稳定窗口，避免等满 3 秒
    win.MES_STABLE_SECONDS = 0.5
    win.MES_RETRY_COOLDOWN_S = 0.5
    win.show()
    win.activateWindow()
    win.raise_()
    assert not hasattr(win, "mes_btn"), "manual MES upload button should be removed"
    assert not hasattr(win, "mes_dip_btn"), "DIP MES upload button should be removed"
    assert "自动上传" in win.mes_mode_label.text(), win.mes_mode_label.text()
    variant = cfg.get("variant")
    assert variant, "config/app.json must define variant"
    assert variant in win.windowTitle(), win.windowTitle()
    assert variant in win.mes_mode_label.text(), win.mes_mode_label.text()

    state = {"checked": False}

    def connect_scan_start():
        win.source_cb.setCurrentIndex(1)
        win.on_connect()
        # 焦点在按钮上时扫描，按键也应自动转入 SN 框
        win.start_btn.setFocus()
        app.processEvents()
        QTest.keyClicks(win.start_btn, "2")  # 首字符把焦点抢到 SN 框
        QTest.keyClicks(win.sn_edit, "60917000320")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert win.sn_edit.text() == "260917000320", repr(win.sn_edit.text())
        print("scan with focus on button -> SN box: OK")
        win.sn_edit.clear()
        # 扫码枪回车只落到 SN 框，不应触发上传
        before = len(RECEIVED)
        win.sn_edit.setText("  260917000320 \r\n")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert len(RECEIVED) == before, "扫码不应立即触发 MES 上传"
        assert win.sn_edit.text() == "260917000320", repr(win.sn_edit.text())
        print("scan -> SN box only, no immediate upload: OK")
        # 非 12 位 / 日期非法：提示错误，不启动新周期
        win.sn_edit.setText("26091700032\r\n")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert "12 位数字" in win.mes_status.text(), win.mes_status.text()
        win.sn_edit.setText("261317000320\r\n")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert "有效日期" in win.mes_status.text(), win.mes_status.text()
        # 扫到其它条码（含 #/$/字母）：必须报错，不能截取数字后接受
        other = ("10#1000180026￥11#AICM-NTKT$2#1000180026￥13#B1$14#V2.0.0$"
                 "15#10101-01274$16#263250004$17#1421126051312$")
        win.sn_edit.setText(other + "\r\n")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert "纯数字" in win.mes_status.text(), win.mes_status.text()
        assert win._sn_error_box is not None, "invalid scan should show error box"
        print("non-SN barcode rejected: OK")
        # 还原有效 SN
        win.sn_edit.setText("260917000320\r\n")
        QTest.keyClick(win.sn_edit, Qt.Key_Return)
        app.processEvents()
        assert win.sn_edit.text() == "260917000320", win.sn_edit.text()
        print("SN format checks: OK")
        win.on_start()

    def poll():
        if state["checked"]:
            return
        if win._mes_uploaded_sn == "260917000320" and not win._mes_busy:
            state["checked"] = True
            poll_timer.stop()
            try:
                _check(win, mw, app)
                print("MES UI CHECK PASS")
            except Exception:
                import traceback
                traceback.print_exc()
                app.exit(1)
            else:
                app.quit()

    QTimer.singleShot(300, connect_scan_start)
    poll_timer = QTimer()
    poll_timer.timeout.connect(poll)
    poll_timer.start(200)
    QTimer.singleShot(30000, lambda: (not state["checked"]) and app.exit(2))
    rc = app.exec_()
    server.shutdown()
    sys.exit(rc)


def _check(win, mw, app):
    items = win._collect_mes_items()
    assert items, "no items collected from simulator"
    print(f"channels={len(win.model.channels)} items={len(items)}")

    process = win._mes_process()
    print("process:", process)
    assert process in (mw.PROCESS_MANUAL, mw.PROCESS_DIP), process
    print("status:", win.mes_status.text())
    print("commands:", len(RECEIVED))
    for cmd in RECEIVED:
        print("  ->", cmd[:120] + ("..." if len(cmd) > 120 else ""))
    assert RECEIVED, "MES stub received no command"
    assert win.mes_status.text().startswith("MES 接收"), win.mes_status.text()
    status = win.mes_status.text()
    verdict_ok = "产品 OK" in status
    # 04 每 7 项一条；05 始终发送（OK/NG 都发）
    n04 = (len(items) + 6) // 7
    expected = n04 + 1
    assert all(c.startswith("04;") for c in RECEIVED[:n04]), RECEIVED[:n04]
    assert RECEIVED[n04].startswith("05;"), RECEIVED[n04]
    assert len(RECEIVED) == expected, f"expected {expected} commands, got {len(RECEIVED)}"
    for c in RECEIVED[:n04]:
        assert len(c.split(";")[8].split(",")) <= 7, c
    assert all(c.split(";")[3] == process for c in RECEIVED), RECEIVED[:2]
    assert RECEIVED[n04].split(";")[8] == ("OK" if verdict_ok else "NG"), RECEIVED[n04]
    first_time = RECEIVED[0].split(";")[7]
    assert len(first_time) == 14, first_time

    # 同一 SN 只自动上传一次
    n_before = len(RECEIVED)
    _pump(app, 2.0)
    assert len(RECEIVED) == n_before, "same SN must not be uploaded twice"

    dump_dir = Path(win.cfg["database"]).parent
    dump_json = dump_dir / "mes_last_upload.json"
    dump_txt = dump_dir / "mes_last_upload.txt"
    assert dump_json.exists() and dump_txt.exists(), "MES payload dump missing"
    dumped = dump_txt.read_text(encoding="utf-8").strip().splitlines()
    assert len(dumped) == expected, f"dump expects {expected} lines, got {len(dumped)}"

    send_log = dump_dir / "mes_send.log"
    assert send_log.exists(), "mes_send.log missing"
    log_lines = send_log.read_text(encoding="utf-8").splitlines()
    assert sum(1 for line in log_lines if "SEND" in line) == expected, log_lines
    assert any("RESP" in line and "OK;" in line for line in log_lines), log_lines
    assert any(line.startswith("") and "BEGIN" in line for line in log_lines), log_lines

    # MES 业务拒绝：自动上传后状态栏显示原因，且不重复重试
    RECEIVED.clear()

    def _ng_send(cmd, cfg):
        return "<ATECommandCodeResult>NG;工单不存在;</ATECommandCodeResult>"

    real_send = mw.mes_send
    mw.mes_send = _ng_send
    win._mes_uploaded_sn = None
    win._mes_last_sig = None
    win._mes_stable_since = None
    try:
        _wait_until(app, lambda: not win._mes_busy
                    and "工单不存在" in win.mes_status.text())
    finally:
        mw.mes_send = real_send
    print("NG status:", win.mes_status.text())
    assert "已发 0/" in win.mes_status.text(), win.mes_status.text()

    # 慢速 MES：上传必须立即返回（界面不卡），结果随后经信号回填
    def _slow_send(cmd, cfg):
        time.sleep(0.05)
        return "<ATECommandCodeResult>OK;</ATECommandCodeResult>"

    mw.mes_send = _slow_send
    win._mes_uploaded_sn = None
    win._mes_last_sig = None
    win._mes_stable_since = None
    try:
        t0 = time.time()
        started = win._start_mes_upload(win.sn_edit.text().strip(),
                                        win._mes_process())
        blocked_s = time.time() - t0
        assert started, "upload should start"
        assert blocked_s < 0.3, f"_start_mes_upload blocked GUI for {blocked_s:.2f}s"
        assert win._mes_busy, "upload should still be running in background"
        _wait_mes(win, app)
    finally:
        mw.mes_send = real_send
    print(f"non-blocking: returned in {blocked_s:.3f}s, status:", win.mes_status.text())
    assert win.mes_status.text().startswith("MES 接收"), win.mes_status.text()

    # 新 SN：重新扫码后允许再次自动上传，且命令中的 SN 必须切换
    # 每件的段 8 测试开始时间取该件扫码时间：等 1 秒再扫下一件，时间必须前进
    _pump(app, 1.1)
    RECEIVED.clear()
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    win.sn_edit.setText("260917000321\r\n")
    QTest.keyClick(win.sn_edit, Qt.Key_Return)
    _wait_until(app, lambda: win._mes_uploaded_sn == "260917000321"
                and not win._mes_busy)
    assert RECEIVED, "new SN should trigger a new auto upload"
    assert all(c.split(";")[2] == "260917000321" for c in RECEIVED), RECEIVED[:2]
    new_times = {c.split(";")[7] for c in RECEIVED}
    assert len(new_times) == 1, new_times
    assert new_times.pop() > first_time, (first_time, new_times)
    print("new SN auto upload: OK")
    print("per-unit start time: OK")

    win.cfg["mes"]["channels"] = ["VBATT_P", "IGN", "DC17V"]
    only = win._collect_mes_items()
    print("whitelist:", [i.name for i in only])
    assert [i.name for i in only[:3]] == ["VBATT_P", "IGN", "DC17V"], only
    extra = only[3:]
    assert extra, "verdict items not appended to MES upload"
    for item in only[:3]:
        assert item.lower is not None and item.upper is not None, item
        assert item.lower < item.value < item.upper, item
    assert all(i.lower is None and i.upper is None for i in extra), extra
    assert all(i.value in (0.0, 1.0) and i.normal == (i.value == 1.0)
               for i in extra), extra

    # 上传失败后直接换件：旧件结果保留，冷却后在后台重传
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    RECEIVED.clear()
    win.mes_auto_timer.stop()
    win.sn_edit.setText("260917000322\r\n")
    QTest.keyClick(win.sn_edit, Qt.Key_Return)
    app.processEvents()
    win._mes_uploaded_sn = None

    def _fail_send(cmd, cfg):
        raise OSError("simulated network down")

    real_send = mw.mes_send
    mw.mes_send = _fail_send
    try:
        assert win._start_mes_upload("260917000322", process)
        _wait_until(app, lambda: bool(win._mes_failed) and not win._mes_busy)
        assert win._mes_failed[0][0].sn == "260917000322"
    finally:
        mw.mes_send = real_send

    # 直接换件扫新 SN：失败队列不能被新扫码清掉
    win.sn_edit.setText("260917000323\r\n")
    QTest.keyClick(win.sn_edit, Qt.Key_Return)
    app.processEvents()
    assert any(item[0].sn == "260917000322" for item in win._mes_failed)
    print("failed upload kept after rescan: OK")

    # 冷却到期后自动重传旧件；不得把旧件标成当前新件的已上传
    old = win._mes_failed[0]
    win._mes_failed[0] = (old[0], old[1], old[2], time.time())
    win._retry_failed_mes()
    _wait_until(app, lambda: not win._mes_busy and any(
        c.split(";")[2] == "260917000322" for c in RECEIVED))
    assert not win._mes_failed
    assert win._mes_uploaded_sn != "260917000322"
    print("failed upload retried after rescan: OK")
    win.mes_auto_timer.start(500)

    # SN 非法时不得上传：自动上传、停止补发、直接调用 upload 都必须先过 SN 校验
    RECEIVED.clear()
    win._mes_uploaded_sn = None
    win.sn_edit.setText("10#1000180026￥11#AICM-NTKT$2#1000180026￥13#B1$"
                        "14#V2.0.0$15#10101-01274$16#263250004$17#1421126051312$")
    win._on_mes_auto_tick()
    app.processEvents()
    assert not RECEIVED, "invalid SN must not auto upload"
    assert "SN 无效" in win.mes_status.text(), win.mes_status.text()
    win._finalize_mes_on_stop()
    assert not RECEIVED, "invalid SN must not upload on stop"
    assert not win._start_mes_upload(win.sn_edit.text().strip(),
                                     win._mes_process())
    assert not RECEIVED, "invalid SN must not upload via _start_mes_upload"
    print("invalid SN blocks upload: OK")


if __name__ == "__main__":
    main()
