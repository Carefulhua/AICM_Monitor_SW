import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import csv, sys, json, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PyQt5.QtWidgets import QApplication
from data.decoder import Decoder
from data.model import BusModel
from data.storage import DataStorage
from can_driver.zlg_can import CANFrame
from ui.panel_log import LogPanel
from ui.main_window import default_export_name

def main():
    cfg = json.load(open(ROOT/"config/app.json"))
    decoder = Decoder.load(cfg["dbc"], cfg["signals"])
    model = BusModel(decoder)
    app = QApplication([])
    panel = LogPanel(model)
    panel.show()
    # 模拟 main_window.on_frame -> _log_queue -> add_frames 的真实数据类型
    ids = list(decoder.db.messages.keys())[:4]
    frames = [CANFrame(can_id=i, data=bytes(range(8)), timestamp=i*0.1+0.123) for i in ids]
    # 追加 SocTXStatus2 / SocTXStatus4，验证解析值列
    frames.append(CANFrame(can_id=0x658, data=bytes.fromhex("ff7b1105fe3906e2"),
                           timestamp=0.523))
    frames.append(CANFrame(can_id=0x660, data=bytes.fromhex("333dace74a010000"),
                           timestamp=0.623))
    frames.append(CANFrame(can_id=1629, data=bytes(8), timestamp=0.723))
    model.record(frames[0].can_id, frames[0].data, frames[0].timestamp)
    panel.add_frames(frames)
    rows = panel.table.rowCount()
    assert rows == len(frames), f"rows={rows} != {len(frames)}"

    def row_for(name):
        for r in range(rows):
            if panel.table.item(r, 2).text() == name:
                return r
        raise AssertionError(f"{name} row not found")

    def summary_for(name):
        return panel.table.item(row_for(name), 5).text()

    status2 = summary_for("SocTXStatus2")
    assert "Pps=异常" in status2, status2
    assert "SwiQE=正常" in status2, status2
    assert "Hdmi=3(正常)" in status2, status2
    assert "USB=异常" in status2, status2
    status4 = summary_for("SocTXStatus4")
    assert "SN=1421226032435" in status4, status4
    mcu_can = summary_for("McuCanStatus")
    assert "CAN1_Status=正常" in mcu_can, mcu_can
    panel.table.selectRow(row_for("SocTXStatus2"))
    app.processEvents()
    detail = panel.detail.toPlainText()
    assert "SocTXStatus2" in detail and status2 in detail, detail
    print(f"[OK] SocTXStatus2 解析值: {status2}")
    print(f"[OK] SocTXStatus4 解析值: {status4}")
    print(f"[OK] McuCanStatus 解析值: {mcu_can}")
    print("[OK] 选中行完整解析值面板")

    # 导出报文 CSV：列与报文页一致（hex/bin/解析值），解析值同口径
    with tempfile.TemporaryDirectory() as td:
        storage = DataStorage(Path(td) / "test.db")
        for f in frames:
            msg = decoder.db.get_message(f.can_id)
            storage.add_frame(f.timestamp, f.can_id, msg.name if msg else "", f.data)
        base = Path(td) / "export"
        assert storage.export_csv(base, frame_summarizer=panel.summarize_frame)
        storage.close()
        raw = Path(f"{base}_frames.csv").read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf"), "frames csv must be UTF-8 with BOM for Excel"
        assert Path(f"{base}_signals.csv").read_bytes().startswith(b"\xef\xbb\xbf")
        with open(f"{base}_frames.csv", encoding="utf-8-sig", newline="") as fh:
            rows_csv = list(csv.DictReader(fh))
        assert rows_csv, "frames csv should not be empty"
        assert set(rows_csv[0]) == {
            "timestamp", "frame_id", "msg_name", "data_hex", "data_bin", "parsed"}
        csv_by_msg = {r["msg_name"]: r for r in rows_csv}
        assert csv_by_msg["SocTXStatus2"]["parsed"] == status2
        assert csv_by_msg["SocTXStatus4"]["parsed"] == status4
        assert csv_by_msg["McuCanStatus"]["parsed"] == mcu_can
        for name in ("SocTXStatus2", "SocTXStatus4", "McuCanStatus"):
            r = row_for(name)
            assert csv_by_msg[name]["data_hex"] == panel.table.item(r, 3).text()
            assert csv_by_msg[name]["data_bin"] == panel.table.item(r, 4).text()
            assert csv_by_msg[name]["parsed"] == panel.table.item(r, 5).text()
        print("[OK] 导出报文CSV列/数据/解析值与报文页一致")

    stamp = time.mktime((2026, 12, 17, 11, 45, 30, 0, 0, -1))
    name = default_export_name(stamp)
    assert name == "dvtest_20261217_114530", name
    print(f"[OK] 导出默认文件名带日期时间: {name}_signals.csv / {name}_frames.csv")

    print(f"[OK] 渲染 {rows} 行, 首行 时间={panel.table.item(0,0).text()} ID={panel.table.item(0,1).text()}")
    print("LOG PANEL RENDER PASS")

if __name__ == "__main__":
    main()
