"""IO 状态面板：HSD ADC/LSD/通信状态/CAN 高边低边驱动状态与计数。"""
from __future__ import annotations

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QScrollArea, QVBoxLayout, QWidget)

from data.model import BusModel
from ui.widgets import BORDER, CARD_BG, CounterCard, StatusGroup, ValueCard

LSD_PINS = ["LSD_Status_P322", "LSD_Status_P323", "LSD_Status_P324", "LSD_Status_P325"]

ETH0_SIGS = [f"eth0_{i}" for i in range(1, 10)]
ETH_SIGS = ETH0_SIGS + ["eth1_1"]
# 以太网链路显示备注：端口 / 连接位置
ETH_LABELS = {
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


class IOPanel(QWidget):
    def __init__(self, model: BusModel, parent=None):
        super().__init__(parent)
        self.model = model
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background-color: #1e1e1e; border: none; }"
            "QScrollArea > QWidget > QWidget { background-color: #1e1e1e; }"
            "QScrollBar:vertical { background: #1e1e1e; width: 10px; }"
            "QScrollBar::handle:vertical { background: #3d3d3d; border-radius: 5px;"
            " min-height: 20px; }")
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(8, 8, 8, 8)
        body_lay.setSpacing(0)
        grid = QGridLayout()
        grid.setSpacing(10)
        body_lay.addLayout(grid)
        body_lay.addStretch(1)

        # ── Row 0 Col 0: HSD ADC 值 + 测试状态 ───────────────
        hsd_wrap = QWidget()
        hsd_lay = QVBoxLayout(hsd_wrap)
        hsd_lay.setContentsMargins(0, 0, 0, 0)
        hsd_lay.setSpacing(6)

        hsd_title = QLabel("高边驱动 HSD")
        hsd_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        hsd_title.setStyleSheet("color: #dddddd;")
        self.hsd_title = hsd_title
        hsd_lay.addWidget(hsd_title)

        self.hsd_adc: dict[str, ValueCard] = {}
        adc_grid = QGridLayout()
        adc_grid.setSpacing(6)
        for i in range(7):
            card = ValueCard(f"P23.{i} ADC", "ADC")
            self.hsd_adc[f"HSD{i + 1}"] = card
            adc_grid.addWidget(card, i // 4, i % 4)
        hsd_lay.addLayout(adc_grid)

        # U1000/U1001 测试状态
        test_row = QHBoxLayout()
        test_row.addWidget(QLabel("U1000:"))
        self.test_u1000 = QLabel("--")
        test_row.addWidget(self.test_u1000)
        test_row.addSpacing(16)
        test_row.addWidget(QLabel("U1001:"))
        self.test_u1001 = QLabel("--")
        test_row.addWidget(self.test_u1001)
        test_row.addStretch()
        hsd_lay.addLayout(test_row)
        hsd_lay.addStretch()
        grid.addWidget(hsd_wrap, 0, 0)

        # ── Row 0 Col 1: LSD 状态 + GPI ─────────────────────
        lsd_wrap = QWidget()
        lsd_lay = QVBoxLayout(lsd_wrap)
        lsd_lay.setContentsMargins(0, 0, 0, 0)
        lsd_lay.setSpacing(6)

        self.lsd_grp = StatusGroup("低边驱动 LSD")
        for pin in LSD_PINS:
            self.lsd_grp.add_cell(pin, pin.replace("LSD_Status_", "LSD "))
        lsd_lay.addWidget(self.lsd_grp)

        gpi_row = QHBoxLayout()
        gpi_row.addWidget(QLabel("GPI:"))
        self.gpi_cards: dict[str, CounterCard] = {}
        for sig, label in [("MCU_GPI1_DI", "GPI1"), ("MCU_GPI2_DI", "GPI2")]:
            c = CounterCard(label)
            self.gpi_cards[sig] = c
            gpi_row.addWidget(c)
        gpi_row.addStretch()
        lsd_lay.addLayout(gpi_row)
        lsd_lay.addStretch()
        grid.addWidget(lsd_wrap, 0, 1)

        # ── Row 1 Col 0: RS232 + RS485 ──────────────────────
        uart_wrap = QWidget()
        uart_lay = QVBoxLayout(uart_wrap)
        uart_lay.setContentsMargins(0, 0, 0, 0)
        uart_lay.setSpacing(6)

        self.rs232_grp = StatusGroup("RS232")
        self.rs232_grp.add_cell("RS232_Status", "MCU RS232", "MCU端RS232监控状态")
        self.rs232_grp.add_cell("Rs2320", "SOC RS232.0")
        self.rs232_grp.add_cell("Rs2321", "SOC RS232.1")
        uart_lay.addWidget(self.rs232_grp)

        self.rs485_grp = StatusGroup("RS485")
        self.rs485_grp.add_cell("RS485_Status", "MCU RS485/串口", "MCU端Uart监控状态")
        self.rs485_grp.add_cell("RS485R", "SOC RS485")
        uart_lay.addWidget(self.rs485_grp)

        self.rs485_ec: dict[str, CounterCard] = {}
        ec_row = QHBoxLayout()
        for sig in ["Rs485_Rev_Ec", "Rs485_Trans_Ec"]:
            c = CounterCard(sig.replace("_Ec", ""))
            self.rs485_ec[sig] = c
            ec_row.addWidget(c)
        ec_row.addStretch()
        uart_lay.addLayout(ec_row)
        uart_lay.addStretch()
        grid.addWidget(uart_wrap, 1, 0)

        # ── Row 1 Col 1: SPI + SSD/供电 ─────────────────────
        spi_wrap = QWidget()
        spi_lay = QVBoxLayout(spi_wrap)
        spi_lay.setContentsMargins(0, 0, 0, 0)
        spi_lay.setSpacing(6)

        self.spi_grp = StatusGroup("SPI")
        self.spi_grp.add_cell("SPI_Status", "MCU SPI", "MCU端SPI监控状态")
        self.spi_grp.add_cell("SpiR", "SOC SPI")
        spi_lay.addWidget(self.spi_grp)

        self.spi_ec: dict[str, CounterCard] = {}
        ec_row = QHBoxLayout()
        for sig in ["SPI_SetEB_Ec", "SPI_Trans_Ec", "SPI_Rev_Ec"]:
            c = CounterCard(sig.replace("_Ec", ""))
            self.spi_ec[sig] = c
            ec_row.addWidget(c)
        ec_row.addStretch()
        spi_lay.addLayout(ec_row)

        self.ssd_grp = StatusGroup("SSD")
        self.ssd_grp.add_cell("SsdRw", "SSD读写")
        spi_lay.addWidget(self.ssd_grp)
        spi_lay.addStretch()
        grid.addWidget(spi_wrap, 1, 1)

        # ── Row 2 Col 0: CAN 状态 ───────────────────────────
        can_wrap = QWidget()
        can_lay = QVBoxLayout(can_wrap)
        can_lay.setContentsMargins(0, 0, 0, 0)
        can_lay.setSpacing(6)

        self.can_grp = StatusGroup("CAN 通道状态")
        for i in range(1, 5):
            self.can_grp.add_cell(f"CAN{i}_Status", f"CAN{i}")
        can_lay.addWidget(self.can_grp)

        self.can_ec: dict[str, CounterCard] = {}
        ec_row = QHBoxLayout()
        for i in range(1, 5):
            c = CounterCard(f"CAN{i} EC")
            self.can_ec[f"CAN{i}_EC"] = c
            ec_row.addWidget(c)
        can_lay.addLayout(ec_row)
        can_lay.addStretch()
        grid.addWidget(can_wrap, 2, 0)

        # ── Row 3 (跨两列): 以太网链路状态 ──────────────────
        eth_wrap = QWidget()
        eth_lay = QVBoxLayout(eth_wrap)
        eth_lay.setContentsMargins(0, 0, 0, 0)
        eth_lay.setSpacing(6)

        eth_grp = StatusGroup("以太网链路状态", cols=5)
        for sig in ETH_SIGS:
            eth_grp.add_cell(sig, ETH_LABELS[sig])
        self.eth_grp = eth_grp
        eth_lay.addWidget(eth_grp)
        eth_lay.addStretch()
        grid.addWidget(eth_wrap, 3, 0, 1, 2)

        # ── Row 2 Col 1: SOC 状态 ──────────────────────────
        soc_wrap = QWidget()
        soc_lay = QVBoxLayout(soc_wrap)
        soc_lay.setContentsMargins(0, 0, 0, 0)
        soc_lay.setSpacing(6)

        self.soc_grp = StatusGroup("SOC 状态", cols=4)
        for sig, label in (("Pps", "PPS"), ("SwiQE", "SwiQE"), ("Hdmi", "HDMI"),
                           ("USB", "USB")):
            self.soc_grp.add_cell(sig, label)
        soc_lay.addWidget(self.soc_grp)
        soc_lay.addStretch()
        grid.addWidget(soc_wrap, 2, 1)

        # ── Row 4（跨两列）: SN 单独一行 ────────────────────
        sn_wrap = QFrame()
        sn_wrap.setObjectName("grp")
        sn_wrap.setStyleSheet(
            f"#grp {{ background-color: {CARD_BG}; border: 1px solid {BORDER};"
            f" border-radius: 6px; }}")
        sn_lay = QHBoxLayout(sn_wrap)
        sn_lay.setContentsMargins(10, 8, 10, 8)
        sn_lay.setSpacing(8)
        sn_title = QLabel("SN:")
        sn_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        sn_title.setStyleSheet("color: #dddddd;")
        sn_lay.addWidget(sn_title)
        self.sn_label = QLabel("--")
        self.sn_label.setFont(QFont("Consolas", 10, QFont.Bold))
        self.sn_label.setStyleSheet("color: #cccccc;")
        sn_lay.addWidget(self.sn_label)
        sn_lay.addStretch()
        self.sn_wrap = sn_wrap
        grid.addWidget(sn_wrap, 4, 0, 1, 2)

        # 两列等宽、内容靠上排，避免出现横向滚动条
        for col in range(2):
            grid.setColumnStretch(col, 1)

        scroll.setWidget(body)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)

    def refresh(self):
        # 状态 LED 刷新
        for group, keys in [
            (self.lsd_grp, LSD_PINS),
            (self.rs232_grp, ["RS232_Status", "Rs2320", "Rs2321"]),
            (self.rs485_grp, ["RS485_Status", "RS485R"]),
            (self.spi_grp, ["SPI_Status", "SpiR"]),
            (self.ssd_grp, ["SsdRw"]),
            (self.can_grp, [f"CAN{i}_Status" for i in range(1, 5)]),
            (self.eth_grp, ETH_SIGS),
            (self.soc_grp, ["Pps", "SwiQE", "Hdmi", "USB"]),
        ]:
            for sig in keys:
                raw = self.model.raw_of(sig)
                group.update_led(sig, None if raw is None
                                 else self.model.decoder.is_status_normal(sig, raw))
        # HSD ADC 值
        for i in range(7):
            st = self.model.channels[f"HSD{i + 1}"]
            card = self.hsd_adc[f"HSD{i + 1}"]
            card.set_value(st.value if st.valid else None)
        # 错误计数
        for sig, card in self.gpi_cards.items():
            card.set_value(self._cnt(sig))
        for sig, card in self.rs485_ec.items():
            card.set_value(self._cnt(sig))
        for sig, card in self.spi_ec.items():
            card.set_value(self._cnt(sig))
        for sig, card in self.can_ec.items():
            card.set_value(self._cnt(sig))
        # 测试状态
        for sig, label in (("U1000_Test_Status", self.test_u1000),
                           ("U1001_Test_Status", self.test_u1001)):
            raw = self.model.raw_of(sig)
            label.setText(self.model.decoder._status_text(sig, raw)
                          if raw is not None else "--")
        # SOC SN（64 位）
        raw_sn = self.model.raw_of("SN")
        self.sn_label.setText(str(raw_sn) if raw_sn is not None else "--")

    def _cnt(self, sig: str):
        raw = self.model.raw_of(sig)
        return raw if raw is not None else "--"
