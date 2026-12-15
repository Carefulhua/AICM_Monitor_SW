"""报文日志面板：实时报文列表（ID/名称/数据/解析值）+ 超时高亮。"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QKeySequence, QCursor
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout,
                             QHeaderView, QLabel, QMenu, QPlainTextEdit,
                             QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from typing import TYPE_CHECKING

from data.model import BusModel
from ui.widgets import BLUE, RED, TEXT_DIM, YELLOW

if TYPE_CHECKING:
    from can_driver.zlg_can import CANFrame

MAX_ROWS = 500


class _LogTable(QTableWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._cursor_col = 0
        self.setMouseTracking(True)

    def mouseMoveEvent(self, event):
        idx = self.indexAt(event.pos())
        if idx.isValid():
            self._cursor_col = idx.column()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        idx = self.indexAt(event.pos())
        if idx.isValid():
            self._cursor_col = idx.column()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            self.copy_cell()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_sel = menu.addAction("复制")
        act_all = menu.addAction("复制全部")
        chosen = menu.exec_(event.globalPos())
        if chosen is act_sel:
            self.copy_cell()
        elif chosen is act_all:
            self.copy_all()

    def _selected_rows(self):
        sel = self.selectionModel()
        if sel is None:
            return []
        return sorted({idx.row() for idx in sel.selectedIndexes()})

    def copy_cell(self):
        """复制鼠标所在列的选中行；无选中时复制光标所在单元格。"""
        rows = self._selected_rows()
        if not rows:
            pos = self.mapFromGlobal(QCursor.pos())
            idx = self.indexAt(pos)
            if idx.isValid():
                rows = [idx.row()]
        lines = []
        for r in rows:
            item = self.item(r, self._cursor_col)
            lines.append(item.text() if item else "")
        QApplication.clipboard().setText("\n".join(lines))

    def copy_all(self):
        """复制全部行、全部列。"""
        lines = []
        for r in range(self.rowCount()):
            cells = []
            for c in range(self.columnCount()):
                item = self.item(r, c)
                cells.append(item.text() if item else "")
            lines.append("\t".join(cells))
        QApplication.clipboard().setText("\n".join(lines))


class LogPanel(QWidget):
    def __init__(self, model: BusModel, parent=None):
        super().__init__(parent)
        self.model = model
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        top = QHBoxLayout()
        top.addWidget(QLabel(f"报文实时日志（显示最近 {MAX_ROWS} 帧）"))
        hint = QLabel("悬停单元格后 Ctrl+C 复制；选中一行查看完整解析值")
        hint.setStyleSheet(f"color: {TEXT_DIM};")
        top.addWidget(hint)
        top.addStretch()
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.setCheckable(True)
        top.addWidget(self.pause_btn)
        self.copy_btn = QPushButton("复制全部")
        top.addWidget(self.copy_btn)
        self.clear_btn = QPushButton("清空")
        top.addWidget(self.clear_btn)
        lay.addLayout(top)

        self.table = _LogTable(0, 6)
        self.table.setHorizontalHeaderLabels(["时间", "ID", "报文", "数据(hex)", "数据(bin)", "解析值"])
        self.table.setStyleSheet(
            "QTableWidget { background-color: #1e1e1e; color: #cccccc;"
            " alternate-background-color: #232323; gridline-color: #3a3a3a;"
            " selection-background-color: #3d3d3d; selection-color: #ffffff; }"
            "QHeaderView::section { background-color: #2b2b2b; color: #bbbbbb;"
            " border: none; border-bottom: 1px solid #3a3a3a; padding: 4px; }"
            "QScrollBar:vertical { background: #1e1e1e; width: 10px; }"
            "QScrollBar::handle:vertical { background: #3d3d3d; border-radius: 5px;"
            " min-height: 20px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")
        hdr = self.table.horizontalHeader()
        hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hdr.setSectionsClickable(False)
        # 固定列宽而非 ResizeToContents: 后者每次 setItem 整表重算列宽, 500行下 ~2.2s/tick
        fixed_widths = (80, 70, 140, 180, 200)
        for col, w in enumerate(fixed_widths):
            hdr.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, w)
        hdr.setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(20)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        font = QFont("Consolas", 9)
        self.table.setFont(font)
        lay.addWidget(self.table)

        lay.addWidget(QLabel("选中行完整解析值"))
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("选中上方一行查看完整报文与解析值")
        self.detail.setMaximumHeight(150)
        self.detail.setMinimumHeight(64)
        self.detail.setFont(font)
        self.detail.setStyleSheet(
            "QPlainTextEdit { background-color: #1e1e1e; color: #cccccc;"
            " border: 1px solid #3a3a3a; padding: 4px; }")
        lay.addWidget(self.detail)
        self.table.itemSelectionChanged.connect(self._update_detail)

        self.copy_btn.clicked.connect(self.table.copy_all)
        self.clear_btn.clicked.connect(self.clear_rows)
        self._rows = 0
        self._ch_by_msg: dict[str, list] = {}
        for ch in self.model.decoder.channels.values():
            self._ch_by_msg.setdefault(ch.msg, []).append(ch)

    def add_frames(self, frames: list["CANFrame"]):
        """批量渲染一 tick 的报文：一次 setRowCount 裁剪/扩容 + 逐行 setItem +
        一次 scrollToBottom。逐帧 insertRow/removeRow 在高帧率下是 O(n²) 卡顿源。"""
        if self.pause_btn.isChecked() or not frames:
            return
        existing = self.table.rowCount()
        n = min(len(frames), MAX_ROWS)
        start = existing
        if existing + n > MAX_ROWS:
            start = existing - (existing + n - MAX_ROWS)
        if start + n != existing:
            self.table.setRowCount(start + n)
        row = start
        for f in frames[:n]:
            frame_id = f.can_id
            data = f.data
            ts = f.timestamp
            msg = self.model.decoder.db.get_message(frame_id)
            name = msg.name if msg else "?"
            summary = self._summarize(frame_id, msg, data)
            items = [
                f"{ts - int(ts):.3f}",
                f"0x{frame_id:X}",
                name,
                data.hex().upper(),
                " ".join(f"{b:08b}" for b in data),
                summary,
            ]
            timed_out = bool(self.model.messages.get(frame_id)
                             and self.model.messages[frame_id].timeout)
            for col, text in enumerate(items):
                item = QTableWidgetItem(text)
                if col == 5:
                    item.setForeground(QColor(BLUE))
                if timed_out:
                    item.setForeground(QColor(RED))
                if col >= 3:
                    item.setToolTip(text)
                self.table.setItem(row, col, item)
            row += 1
            self._rows += 1
        self.table.scrollToBottom()

    def _summarize(self, frame_id: int, msg, data: bytes):
        if msg is None:
            return ""
        # SocTXStatus 系列与无 conversion 数值通道的报文：逐信号展示 DBC 解码值
        if (msg.name.startswith("SocTXStatus")
                or not self._ch_by_msg.get(msg.name)):
            decoded = self.model.decoder.decode(frame_id, data)
            if decoded:
                parts = []
                for name, sig in decoded["signals"].items():
                    if name == "SN":
                        parts.append(f"SN={sig.raw}")
                    elif name in self.model.decoder.statuses:
                        text = self.model.decoder.status_text(name, sig.raw)
                        if sig.raw in (0, 1):
                            parts.append(f"{name}={text}")
                        else:
                            parts.append(f"{name}={sig.raw}({text})")
                    else:
                        value = round(sig.phys, 2)
                        if value == int(value):
                            value = int(value)
                        parts.append(f"{name}={value}{msg.signals[name].unit}")
                return "  ".join(parts)
        parts = []
        raw_map = self.model.msg_raw.get(frame_id, {})
        for ch in self._ch_by_msg.get(msg.name, ()):
            int_raw = raw_map.get(ch.int_sig)
            frac_raw = raw_map.get(ch.frac_sig)
            if int_raw is not None and frac_raw is not None:
                if ch.int_sig == ch.frac_sig:
                    value = round(int_raw, 2)
                else:
                    value = round(int_raw + frac_raw / ch.frac_div, 2)
                parts.append(f"{ch.name}={value:.2f}{ch.unit}")
        return "  ".join(parts)

    def _update_detail(self):
        """选中行时在下方显示完整报文名、十六进制数据与解析值。"""
        rows = self.table._selected_rows()
        if not rows:
            self.detail.clear()
            return
        r = rows[0]
        cells = []
        for c in range(self.table.columnCount()):
            item = self.table.item(r, c)
            cells.append(item.text() if item else "")
        self.detail.setPlainText(
            f"时间: {cells[0]}    ID: {cells[1]}    报文: {cells[2]}\n"
            f"数据(hex): {cells[3]}\n"
            f"解析值: {cells[5]}"
        )

    def clear_rows(self):
        self.table.setRowCount(0)
        self._rows = 0
        self.detail.clear()