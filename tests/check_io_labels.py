"""离屏检查：I2C 链路状态已从 IO 状态页移到相机页，且 LED 正常刷新。"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication, QScrollArea  # noqa: E402
from main import load_config  # noqa: E402
from data.decoder import Decoder  # noqa: E402
from data.model import BusModel  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

I2C_KEYS = ([f"I2cDes{i}" for i in range(4)]
            + [f"I2cSer{i}" for i in range(11)])


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    cfg = load_config()
    decoder = Decoder.load(cfg["dbc"], cfg["signals"])
    model = BusModel(decoder)
    win = MainWindow(decoder, model, cfg)
    win.resize(1500, 900)
    win.show()

    io = win.io
    camera = win.camera
    assert not hasattr(io, "i2c_grp"), "I2C group should no longer be on IO page"
    assert hasattr(camera, "i2c_grp"), "I2C group should be on Camera page"
    assert set(camera.i2c_grp._cells) == set(I2C_KEYS), (
        set(I2C_KEYS) - set(camera.i2c_grp._cells))
    expected_cam_headers = {
        "Cam0": "V1", "Cam1": "V2", "Cam2": "V3", "Cam3": "V5",
        "Cam4": "V6", "Cam5": "V7", "Cam6": "V9", "Cam7": "V10",
        "Cam8": "V11", "Cam9": "V13", "Cam10": "V14",
    }
    for cam, ver in expected_cam_headers.items():
        assert camera.cam_headers[cam].text() == f"{cam} ({ver})", (
            cam, camera.cam_headers[cam].text())
    for i in range(4):
        des_label = camera.i2c_grp._cells[f"I2cDes{i}"].label.text()
        assert des_label == f"I2C{i} Des", (i, des_label)
    for i, ver in enumerate(expected_cam_headers.values()):
        ser_label = camera.i2c_grp._cells[f"I2cSer{i}"].label.text()
        assert ser_label == f"I2C{i} Ser ({ver})", (i, ser_label)

    # IO 页当前仍保留的状态组，标签应非空
    win.tabs.setCurrentIndex(3)  # IO 状态
    app.processEvents()
    io_groups = [
        ("LSD", io.lsd_grp), ("RS232", io.rs232_grp), ("RS485", io.rs485_grp),
        ("SPI", io.spi_grp), ("SSD", io.ssd_grp), ("CAN", io.can_grp),
        ("以太网", io.eth_grp), ("SOC", io.soc_grp),
    ]
    found = 0
    for grp_name, grp in io_groups:
        for key, cell in grp._cells.items():
            found += 1
            assert cell.label.text(), f"{grp_name} key={key} label is empty"

    expected_eth_labels = {
        "eth0_1": "ETH0.1\nP1 / T1-1--1&2",
        "eth0_2": "ETH0.2\nP2 / T1-1--5&6",
        "eth0_3": "ETH0.3\nP3 / T1-2--1&2",
        "eth0_4": "ETH0.4\nP4 / T1-2--7&8",
        "eth0_5": "ETH0.5\nP5 / T1-1--3&4",
        "eth0_6": "ETH0.6\nP6 / T1-1--7&8",
        "eth0_7": "ETH0.7\nP7 / MCU",
        "eth0_8": "ETH0.8\nP8 / SOC",
        "eth0_9": "ETH0.9\nP9 / T1-2--5&6",
        "eth1_1": "ETH1.1\n10G",
    }
    for key, want in expected_eth_labels.items():
        got = io.eth_grp._cells[key].label.text()
        assert got == want, (key, got)

    scroll = io.findChild(QScrollArea)
    assert scroll.horizontalScrollBar().maximum() == 0, (
        scroll.horizontalScrollBar().maximum())
    soc_pos = io.soc_grp.mapTo(io, io.soc_grp.rect().topLeft())
    can_pos = io.can_grp.mapTo(io, io.can_grp.rect().topLeft())
    assert abs(soc_pos.y() - can_pos.y()) <= 10, (soc_pos, can_pos)
    eth_pos = io.eth_grp.mapTo(io, io.eth_grp.rect().topLeft())
    assert eth_pos.y() > can_pos.y(), (eth_pos, can_pos)
    sn_pos = io.sn_wrap.mapTo(io, io.sn_wrap.rect().topLeft())
    sn_w = io.sn_wrap.width()
    eth_bottom = io.eth_grp.mapTo(io, io.eth_grp.rect().bottomLeft()).y()
    assert sn_pos.y() > eth_bottom, (sn_pos, eth_bottom)
    assert sn_w > io.eth_grp.width() * 0.9, (sn_w, io.eth_grp.width())
    hsd_font = io.hsd_title.font()
    assert io.hsd_title.text() == "高边驱动 HSD"
    assert hsd_font.pointSize() == 10 and hsd_font.bold(), (
        hsd_font.pointSize(), hsd_font.bold())

    # 相机页 I2C 组：喂一帧 SocTXStatus2（含 0/1 混合），刷新后逐灯校验
    win.tabs.setCurrentIndex(2)  # 相机
    app.processEvents()
    model.record(0x658, bytes.fromhex("ff7b1105fe3906e2"), time.time())
    model.refresh()
    camera.refresh()
    for key in I2C_KEYS:
        raw = model.raw_of(key)
        assert raw is not None, f"{key} not decoded"
        cell = camera.i2c_grp._cells[key]
        want = decoder.is_status_normal(key, raw)
        want_color = "green" if want else "red"
        assert cell.led._color == want_color, (
            f"{key} raw={raw} color={cell.led._color}")
        assert cell.label.text(), f"I2C key={key} label is empty"

    print(f"IO 标签检查 {found} 个通过；I2C {len(I2C_KEYS)} 路已迁到相机页且 LED 刷新正常")
    win.close()
    app.quit()


if __name__ == "__main__":
    main()
