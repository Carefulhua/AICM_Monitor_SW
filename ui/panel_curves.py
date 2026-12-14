"""曲线面板：板温/SOC温度/CPU负载 长时间（≥80h）分钟桶曲线。

每个通道每分钟聚合 min/max/avg/n：当前分钟在内存实时刷新，跨分钟写入
SQLite（curve_buckets）。启动时加载最近 96h 历史，横轴用绝对时间，
因此重启后仍能对上真实时刻并回看整体趋势。
"""
from __future__ import annotations

import bisect
import time

from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout,
                             QLabel, QPushButton, QVBoxLayout, QWidget)
import pyqtgraph as pg

# pyqtgraph 默认 foreground 是深色 (d≈0.3)，深色背景下轴文字/刻度不可见
pg.setConfigOption("foreground", "#cccccc")
from data.curve_buckets import (BUCKET_SECONDS, CURVE_RETENTION_S,
                                BucketAccumulator, PendingBucket)
from data.limits import Limits
from data.model import BusModel
from data.storage import DataStorage
from ui.widgets import DARK

_RED = "#e53935"
_RENDER_INTERVAL_S = 0.5


class _AbsoluteTimeAxis(pg.AxisItem):
    """横轴刻度按本地绝对时间显示，支撑跨天/80h 范围。"""

    def tickStrings(self, values, scale, spacing):
        texts = []
        for v in values:
            try:
                local = time.localtime(v)
            except (OverflowError, OSError, ValueError):
                texts.append("")
                continue
            if spacing >= 6 * 3600:
                fmt = "%m-%d"
            elif spacing >= 1800:
                fmt = "%m-%d %H:%M"
            elif spacing >= 30:
                fmt = "%H:%M"
            else:
                fmt = "%H:%M:%S"
            texts.append(time.strftime(fmt, local))
        return texts


def _fmt(value: float) -> str:
    return f"{value:.1f}" if abs(value) < 1000 else f"{value:.0f}"


class CurvePlot(QWidget):
    """单张曲线图：avg 主线 + min/max 包络，超限桶标红并统计。"""

    def __init__(self, title: str, unit: str, channel_names: list[str],
                 history: dict[str, dict[str, list[float]]],
                 accumulator: BucketAccumulator, limits: Limits, parent=None):
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.channel_names = channel_names
        self.history = history
        self.accumulator = accumulator
        self.limits = limits
        self.range_hours: float | None = None
        self.follow = True
        self._series_cache: dict[
            str, tuple[list[float], list[float], list[float], list[float]]] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.plot = pg.PlotWidget(
            axisItems={"bottom": _AbsoluteTimeAxis(orientation="bottom")})
        self.plot.setBackground(DARK)
        self.plot.setMinimumHeight(120)
        pi = self.plot.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=0.3)
        pi.setLabel("bottom", "本地时间")
        pi.setLabel("left", title, units=unit)
        pi.sigRangeChangedManually.connect(self._on_manual_range)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)

        title_row = QHBoxLayout()
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("color: #dddddd; font-weight: bold;")
        title_row.addWidget(title_lbl)
        self.stats_label = QLabel()
        self.stats_label.setWordWrap(True)
        self.stats_label.setStyleSheet("color: #bbbbbb; font-size: 11px;")
        title_row.addWidget(self.stats_label, 1)
        lay.addLayout(title_row)
        lay.addWidget(self.plot)

        self.hover_label = QLabel(" ")
        self.hover_label.setWordWrap(True)
        self.hover_label.setStyleSheet("color: #9ecbff; font-size: 11px;")
        lay.addWidget(self.hover_label)

        colors = ["#4ecdc4", "#ff6b6b", "#4a9eff", "#ffe66d", "#a78bfa",
                  "#f97316", "#22c55e", "#e879f9", "#94a3b8", "#facc15",
                  "#38bdf8", "#fb7185", "#84cc16"]
        self.channel_colors = {name: colors[i % len(colors)]
                               for i, name in enumerate(channel_names)}

        # 勾选通道每行最多 3 个，避免某张图因通道多而挤占并排图的宽度
        cfg_grid = QGridLayout()
        self.checks: dict[str, QCheckBox] = {}
        for i, name in enumerate(channel_names):
            cb = QCheckBox(name)
            if title == "板温":
                cb.setChecked(name in ("SOC_TEMP", "TEMP5152"))
            elif title == "SOC温度":
                cb.setChecked(name in ("TempCpu", "TempGpu"))
            elif title == "CPU负载":
                cb.setChecked(name in ("CPU0_Load", "CPU1_Load"))
            else:
                cb.setChecked(False)
            cb.toggled.connect(self._rebuild)
            self.checks[name] = cb
            cfg_grid.addWidget(cb, i // 3, i % 3)
        lay.addLayout(cfg_grid)

        self.curves: dict[str, pg.PlotDataItem] = {}
        self.min_curves: dict[str, pg.PlotDataItem] = {}
        self.max_curves: dict[str, pg.PlotDataItem] = {}
        self.fills: dict[str, pg.FillBetweenItem] = {}
        self.over_marks: dict[str, pg.ScatterPlotItem] = {}
        self._rebuild()

    def _on_manual_range(self, *_args):
        # 用户拖动/滚轮缩放后停止自动跟随，回看历史时不会被拽回最新
        self.follow = False

    def _rebuild(self):
        selected = [n for n, cb in self.checks.items() if cb.isChecked()]
        for n in list(self.curves):
            if n not in selected:
                for items in (self.fills, self.over_marks, self.max_curves,
                              self.min_curves, self.curves):
                    item = items.pop(n, None)
                    if item is not None:
                        self.plot.removeItem(item)
        for n in selected:
            if n in self.curves:
                continue
            color = self.channel_colors[n]
            avg_curve = self.plot.plot(pen=pg.mkPen(color, width=1.8))
            avg_curve.setZValue(10)
            envelope = QColor(color)
            envelope.setAlpha(95)
            min_curve = self.plot.plot(pen=pg.mkPen(envelope, width=1))
            max_curve = self.plot.plot(pen=pg.mkPen(envelope, width=1))
            min_curve.setZValue(-5)
            max_curve.setZValue(-5)
            fill_color = QColor(color)
            fill_color.setAlpha(28)
            fill = pg.FillBetweenItem(min_curve, max_curve,
                                      brush=pg.mkBrush(fill_color))
            fill.setZValue(-10)
            self.plot.addItem(fill)
            marks = pg.ScatterPlotItem(
                size=6, pen=pg.mkPen(_RED), brush=pg.mkBrush(_RED))
            marks.setZValue(20)
            self.plot.addItem(marks)
            self.curves[n] = avg_curve
            self.min_curves[n] = min_curve
            self.max_curves[n] = max_curve
            self.fills[n] = fill
            self.over_marks[n] = marks
        self.refresh(time.time())

    def set_checked(self, names: list[str], checked: bool):
        for n in names:
            if n in self.checks:
                self.checks[n].setChecked(checked)

    def set_time_range(self, hours: float | None, now: float | None = None):
        self.range_hours = hours
        self.follow = True
        self._apply_range(time.time() if now is None else now)

    def _apply_range(self, now: float):
        if self.range_hours is None:
            first = min((h["ts"][0] for h in self.history.values() if h["ts"]),
                        default=None)
            if first is None:
                first = now - BUCKET_SECONDS
            self.plot.setXRange(first, max(now, first + BUCKET_SECONDS), padding=0.02)
        else:
            self.plot.setXRange(now - self.range_hours * 3600, now, padding=0)

    def _series(self, name: str):
        h = self.history.get(name)
        if h is None:
            return [], [], [], []
        xs = list(h["ts"])
        lows = list(h["min"])
        highs = list(h["max"])
        avgs = list(h["avg"])
        pending = self.accumulator.pending_for(name)
        if pending is not None:
            if xs and pending.bucket_ts == xs[-1]:
                # 重启后当前分钟已有历史桶：显示时按 n 加权合并，别丢掉重启前的数据
                old_n = h["n"][-1]
                total = old_n + pending.n
                lows[-1] = min(lows[-1], pending.min_v)
                highs[-1] = max(highs[-1], pending.max_v)
                avgs[-1] = (avgs[-1] * old_n + pending.avg * pending.n) / total
            elif not xs or pending.bucket_ts > xs[-1]:
                xs.append(pending.bucket_ts)
                lows.append(pending.min_v)
                highs.append(pending.max_v)
                avgs.append(pending.avg)
        return xs, lows, highs, avgs

    def _violation_points(self, name: str, xs, lows, highs):
        win = self.limits.window(name)
        if win is None:
            return [], []
        lower, upper = win
        ox, oy = [], []
        for ts, lo, hi in zip(xs, lows, highs):
            center = ts + BUCKET_SECONDS / 2
            if hi > upper:
                ox.append(center)
                oy.append(hi)
            if lo < lower:
                ox.append(center)
                oy.append(lo)
        return ox, oy

    def _stats_text(self, name: str) -> str | None:
        xs, lows, highs, _avgs = self._series(name)
        if not xs:
            return None
        win = self.limits.window(name)
        if win is None:
            violations = "-"
        else:
            lower, upper = win
            violations = str(sum(1 for lo, hi in zip(lows, highs)
                                 if hi > upper or lo < lower))
        color = self.channel_colors[name]
        return (f'<span style="color:{color}; font-weight:bold">{name}</span>'
                f' 高{_fmt(max(highs))} 低{_fmt(min(lows))} 超{violations}')

    def _on_mouse_moved(self, pos) -> None:
        """悬停显示最近分钟桶的时间与该分钟各勾选通道的高/低/均。"""
        if not self._series_cache:
            return
        if not self.plot.sceneBoundingRect().contains(pos):
            return
        vb = self.plot.getPlotItem().getViewBox()
        x = vb.mapSceneToView(pos).x()
        parts: list[str] = []
        ts: float | None = None
        for name, (xs, lows, highs, avgs) in self._series_cache.items():
            if not xs:
                continue
            i = bisect.bisect_left(xs, x)
            if i >= len(xs):
                i = len(xs) - 1
            elif i > 0 and abs(xs[i - 1] - x) <= abs(xs[i] - x):
                i -= 1
            ts = xs[i]
            parts.append(f"{name} 高{_fmt(highs[i])} 低{_fmt(lows[i])} "
                         f"均{_fmt(avgs[i])}")
        if ts is None:
            return
        self.hover_label.setText(
            time.strftime("%m-%d %H:%M", time.localtime(ts))
            + " | " + "  ".join(parts))

    def refresh(self, now: float):
        self._series_cache = {}
        for name in self.curves:
            xs, lows, highs, avgs = self._series(name)
            self._series_cache[name] = (xs, lows, highs, avgs)
            self.curves[name].setData(xs, avgs)
            self.min_curves[name].setData(xs, lows)
            self.max_curves[name].setData(xs, highs)
            ox, oy = self._violation_points(name, xs, lows, highs)
            self.over_marks[name].setData(ox, oy)
        stats = [text for text in (self._stats_text(n) for n in self.curves)
                 if text]
        self.stats_label.setText("&nbsp;&nbsp;".join(stats))
        if self.follow:
            self._apply_range(now)

    def clear_data(self):
        self._series_cache.clear()
        self.hover_label.clear()
        for name in self.curves:
            self.curves[name].setData([], [])
            self.min_curves[name].setData([], [])
            self.max_curves[name].setData([], [])
            self.over_marks[name].setData([], [])
        self.stats_label.clear()
        self.follow = True
        self._apply_range(time.time())


class CurvesPanel(QWidget):
    """曲线面板：2 行布局 — 板温/SOC温度(并列) + CPU负载(满宽)。"""

    def __init__(self, model: BusModel, storage: DataStorage, limits: Limits,
                 parent=None):
        super().__init__(parent)
        self.model = model
        self.storage = storage
        self.limits = limits
        self._last_render = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        dch = model.decoder.channels
        tnames = [n for n in model.channels if model.channels[n].unit == "℃"
                  and dch[n].msg == "MCUTempData"]
        soc_tnames = [n for n in model.channels if model.channels[n].unit == "℃"
                      and dch[n].msg == "SocTXStatus3"]
        cpu_names = [n for n in model.channels if model.channels[n].unit == "%"]

        self.channel_names = list(dict.fromkeys(tnames + soc_tnames + cpu_names))
        self.units = {n: model.channels[n].unit for n in self.channel_names}
        self.history: dict[str, dict[str, list[float]]] = {
            n: {"ts": [], "min": [], "max": [], "avg": [], "n": []}
            for n in self.channel_names}
        self.accumulator = BucketAccumulator(self._on_bucket)
        self._load_history()

        range_row = QHBoxLayout()
        range_row.addWidget(QLabel("时间范围"))
        self.range_group = QButtonGroup(self)
        for label, hours in (("全部", None), ("24h", 24.0),
                             ("6h", 6.0), ("1h", 1.0)):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setStyleSheet(
                "QPushButton { background:#2b2b2b; color:#bbbbbb;"
                " border:1px solid #444; border-radius:4px; padding:4px 12px; }"
                "QPushButton:checked { background:#4a9eff; color:white;"
                " border:none; }")
            btn.clicked.connect(
                lambda _checked=False, h=hours: self._set_range(h))
            self.range_group.addButton(btn)
            range_row.addWidget(btn)
            if hours is None:
                btn.setChecked(True)
        range_row.addStretch()
        layout.addLayout(range_row)

        # ── 第一行: 板温 + SOC温度 (并列) ─────────────────────
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.temp_plot = CurvePlot("板温", "℃", tnames, self.history,
                                   self.accumulator, self.limits)
        row1.addWidget(self.temp_plot, 1)

        self.soc_temp_plot = CurvePlot("SOC温度", "℃", soc_tnames, self.history,
                                       self.accumulator, self.limits)
        row1.addWidget(self.soc_temp_plot, 1)

        row1_widget = QWidget()
        row1_widget.setLayout(row1)
        layout.addWidget(row1_widget, 2)  # stretch=2

        # ── 第二行: CPU 负载 (满宽) ──────────────────────────
        self.cpu_plot = CurvePlot("CPU负载", "%", cpu_names, self.history,
                                  self.accumulator, self.limits)
        layout.addWidget(self.cpu_plot, 1)  # stretch=1

        self._render(time.time())

    def _load_history(self):
        since = int(time.time()) - CURVE_RETENTION_S
        for ts, channel, lo, hi, avg, n, _unit in self.storage.load_curve_buckets(since):
            h = self.history.get(channel)
            if h is None:
                continue
            h["ts"].append(float(ts))
            h["min"].append(lo)
            h["max"].append(hi)
            h["avg"].append(avg)
            h["n"].append(n)
        self.storage.trim_curve_buckets(since)

    def _on_bucket(self, bucket: PendingBucket):
        self.storage.add_curve_bucket(*bucket.as_row())
        h = self.history.get(bucket.channel)
        if h is not None:
            if h["ts"] and h["ts"][-1] == bucket.bucket_ts:
                old_n = h["n"][-1]
                total = old_n + bucket.n
                h["min"][-1] = min(h["min"][-1], bucket.min_v)
                h["max"][-1] = max(h["max"][-1], bucket.max_v)
                h["avg"][-1] = (h["avg"][-1] * old_n
                                + bucket.avg * bucket.n) / total
                h["n"][-1] = total
            elif not h["ts"] or bucket.bucket_ts > h["ts"][-1]:
                h["ts"].append(float(bucket.bucket_ts))
                h["min"].append(bucket.min_v)
                h["max"].append(bucket.max_v)
                h["avg"].append(bucket.avg)
                h["n"].append(bucket.n)
        self._trim_history(time.time())
        self.storage.trim_curve_buckets(int(time.time()) - CURVE_RETENTION_S)

    def _trim_history(self, now: float):
        cutoff = now - CURVE_RETENTION_S
        for h in self.history.values():
            if not h["ts"] or h["ts"][0] >= cutoff:
                continue
            drop = 0
            while drop < len(h["ts"]) and h["ts"][drop] < cutoff:
                drop += 1
            if drop:
                for key in ("ts", "min", "max", "avg", "n"):
                    del h[key][:drop]

    def _set_range(self, hours: float | None):
        now = time.time()
        for plot in (self.temp_plot, self.soc_temp_plot, self.cpu_plot):
            plot.set_time_range(hours, now)
        self._render(now)

    def _render(self, now: float):
        for plot in (self.temp_plot, self.soc_temp_plot, self.cpu_plot):
            plot.refresh(now)
        self._last_render = now

    def push(self, rel_time: float | None = None, now: float | None = None):
        """每 100ms 调用一次；rel_time 保留兼容，横轴改用绝对时间。"""
        now = time.time() if now is None else now
        self.accumulator.roll(now)
        for name in self.channel_names:
            state = self.model.channels.get(name)
            if state is None or state.value is None:
                continue
            self.accumulator.add(name, state.value,
                                 state.unit or self.units.get(name, ""), now)
        if now - self._last_render >= _RENDER_INTERVAL_S:
            self._render(now)

    def flush(self):
        """退出前把当前分钟桶落库，避免丢最后不足一分钟的数据。"""
        self.accumulator.flush_all()

    def clear_all(self):
        self.accumulator.reset()
        for h in self.history.values():
            for key in ("ts", "min", "max", "avg", "n"):
                h[key].clear()
        self.storage.clear_curve_buckets()
        for plot in (self.temp_plot, self.soc_temp_plot, self.cpu_plot):
            plot.clear_data()
        self._last_render = 0.0
