"""总览面板：电源电压/温度卡片 + 报文健康（超时检测）。"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QScrollArea,
                             QVBoxLayout, QWidget)

from data.limits import LED_RED, Limits
from data.model import BusModel
from ui.widgets import CounterCard, Led, StatusGroup, ValueCard

# 总览页电源电压分排：主供电 / MCU 域 / SOC 域（4 列）/ AD 单独一行
VOLTAGE_ROWS = [
    ["VBATT_P", "VBATT_SOC_P", "IGN", "TBOX_WP"],
    ["VCC_12V", "VCC_3V3", "VDD_1V25", "CAN0_INH"],
    ["DC17V", "DC17VHV", "DV12VGMSL", "DC5V"],
    ["DC5V0S", "DC5VMV", "DC3V3", "DC3V3S"],
    ["DC1V8S", "SYS_VIN_SV"],
    ["AD1", "AD2"],
]
VOLTAGE_ORDER = [name for row in VOLTAGE_ROWS for name in row]


class OverviewPanel(QWidget):
    def __init__(self, model: BusModel, limits: Limits | None = None, parent=None):
        super().__init__(parent)
        self.model = model
        self.limits = limits or Limits()
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # 报文健康条
        health_row = QHBoxLayout()
        health_row.setSpacing(10)
        title = QLabel("报文健康")
        title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        title.setStyleSheet("color: #dddddd;")
        health_row.addWidget(title)
        self.msg_leds: dict[str, Led] = {}
        for fid, mst in model.messages.items():
            led = Led(title=mst.name, radius=5)
            health_row.addWidget(led)
            self.msg_leds[mst.name] = led
        health_row.addStretch()
        self.alarm_count = CounterCard("异常通道")
        health_row.addWidget(self.alarm_count)
        root.addLayout(health_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background-color: #1e1e1e; border: none; }"
            "QScrollArea > QWidget > QWidget { background-color: #1e1e1e; }"
            "QScrollBar:vertical { background: #1e1e1e; width: 10px; }"
            "QScrollBar::handle:vertical { background: #3d3d3d; border-radius: 5px;"
            " min-height: 20px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(10)

        # 电源电压卡片 (20)
        v_title = QLabel("电源电压")
        v_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        v_title.setStyleSheet("color: #dddddd;")
        body_lay.addWidget(v_title)
        v_grid = QGridLayout()
        v_grid.setSpacing(8)
        self.voltage_grid = v_grid
        self.voltage_cards: dict[str, ValueCard] = {}
        rows = [[n for n in row if n in model.channels] for row in VOLTAGE_ROWS]
        extra = [n for n in model.channels
                 if n not in VOLTAGE_ORDER and model.channels[n].unit == "V"]
        rows.extend(extra[i:i + 4] for i in range(0, len(extra), 4))
        for r, row in enumerate(rows):
            for c, name in enumerate(row):
                card = ValueCard(name, "V")
                v_grid.addWidget(card, r, c)
                self.voltage_cards[name] = card
        for c in range(4):
            v_grid.setColumnStretch(c, 1)
        body_lay.addLayout(v_grid)

        # 电压状态 (0x655 MCUTempData)
        self.voltage_status_grp = StatusGroup("电压状态", cols=2)
        self.voltage_status_grp.add_cell("VBATT_P_Status", "MCU 电压状态", with_value=True)
        self.voltage_status_grp.add_cell("VBATT_SOC_P_Status", "SOC 电压状态", with_value=True)
        body_lay.addWidget(self.voltage_status_grp)

        # 温度卡片
        t_title = QLabel("板温")
        t_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        t_title.setStyleSheet("color: #dddddd;")
        body_lay.addWidget(t_title)
        t_row = QHBoxLayout()
        self.temp_cards: dict[str, ValueCard] = {}
        for name in ("SOC_TEMP", "TEMP5152", "TempTj", "TempGpu", "TempCpu", "TempSoc012", "TempSoc345", "TempSsd01", "TempSsd02"):
            if name in model.channels:
                ch = model.channels[name]
                card = ValueCard(ch.desc, "℃")
                t_row.addWidget(card)
                self.temp_cards[name] = card
        t_row.addStretch()
        body_lay.addLayout(t_row)

        # CPU 负载 (0x65E McuCpuLoad)
        c_title = QLabel("CPU 负载")
        c_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        c_title.setStyleSheet("color: #dddddd;")
        body_lay.addWidget(c_title)
        cpu_row = QHBoxLayout()
        self.cpu_cards: dict[str, CounterCard] = {}
        for i in range(6):
            name = f"CPU{i}_Load"
            card = CounterCard(f"CPU{i}")
            cpu_row.addWidget(card)
            self.cpu_cards[name] = card
        cpu_row.addStretch()
        body_lay.addLayout(cpu_row)
        body_lay.addStretch()

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def refresh(self):
        model = self.model
        for name, card in self.voltage_cards.items():
            st = model.channels[name]
            if not st.valid:
                card.set_value(None, led="gray")
                continue
            v = self.limits.judge(name, st.value, st.normal)
            card.set_value(st.value, ok=bool(v.ok), led=v.led)
            card.setToolTip(f"{name}: {v.note}")
        for name, card in self.temp_cards.items():
            st = model.channels[name]
            if not st.valid:
                card.set_value(None, led="gray")
                continue
            v = self.limits.judge(name, st.value, st.normal)
            card.set_value(st.value, ok=bool(v.ok), led=v.led)
            card.setToolTip(f"{name}: {v.note}")
        for name, card in self.cpu_cards.items():
            raw = model.raw_of(name)
            if raw is not None:
                card.set_value(raw)
            else:
                card.set_value("--")
        for sig in ("VBATT_P_Status", "VBATT_SOC_P_Status"):
            raw = model.raw_of(sig)
            self.voltage_status_grp.update_led(
                sig,
                None if raw is None else model.decoder.is_status_normal(sig, raw),
                "--" if raw is None else model.decoder._status_text(sig, raw))
        for mname, led in self.msg_leds.items():
            mst = next((m for m in model.messages.values() if m.name == mname), None)
            if mst is None:
                led.set_state(None)
                continue
            led.set_state(not mst.timeout if mst.seen else None)
        n_alarm = sum(1 for name, st in model.channels.items()
                      if st.valid
                      and self.limits.judge(name, st.value, st.normal).led == LED_RED)
        self.alarm_count.set_value(n_alarm)
