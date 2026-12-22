"""总览页电源电压卡片排序/分排检查（离屏）。"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication

from data.decoder import Decoder
from data.limits import Limits
from data.model import BusModel
from main import load_config
from ui.panel_overview import OverviewPanel


def main() -> None:
    cfg = load_config()
    decoder = Decoder.load(cfg["dbc"], cfg["signals"])
    model = BusModel(decoder)
    app = QApplication.instance() or QApplication(sys.argv)
    panel = OverviewPanel(model, Limits.load(cfg["limits"]))

    expected = [
        ["VBATT_P", "VBATT_SOC_P", "IGN", "TBOX_WP"],
        ["VCC_12V", "VCC_3V3", "VDD_1V25", "CAN0_INH"],
        ["DC17V", "DC17VHV", "DV12VGMSL", "DC5V"],
        ["DC5V0S", "DC5VMV", "DC3V3", "DC3V3S"],
        ["DC1V8S", "SYS_VIN_SV"],
        ["AD1", "AD2"],
    ]
    for r, row in enumerate(expected):
        for c, name in enumerate(row):
            card = panel.voltage_cards[name]
            pos = panel.voltage_grid.getItemPosition(
                panel.voltage_grid.indexOf(card))
            assert (pos[0], pos[1]) == (r, c), (name, r, c, pos)
    assert len(panel.voltage_cards) == 20, len(panel.voltage_cards)
    print("OVERVIEW LAYOUT CHECK PASS: 电源电压 4 列分排 + AD 单独一行")


if __name__ == "__main__":
    main()
