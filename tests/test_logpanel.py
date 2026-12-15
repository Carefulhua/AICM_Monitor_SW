import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PyQt5.QtWidgets import QApplication
from data.decoder import Decoder
from data.model import BusModel
from can_driver.zlg_can import CANFrame
from ui.panel_log import LogPanel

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
    print(f"[OK] 渲染 {rows} 行, 首行 时间={panel.table.item(0,0).text()} ID={panel.table.item(0,1).text()}")
    print("LOG PANEL RENDER PASS")

if __name__ == "__main__":
    main()
