"""offscreen 曲线面板验证：分钟聚合、超限标记、重启加载与清空。

用法: python tests/test_curves_ui.py
"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication

from data.curve_buckets import CURVE_RETENTION_S
from data.decoder import Decoder
from data.limits import Limits
from data.model import BusModel
from data.storage import DataStorage
from main import load_config
from ui.panel_curves import CurvesPanel


def rows_of(storage, ts):
    return [r for r in storage.load_curve_buckets(0) if r[0] == ts]


def main():
    cfg = load_config()
    decoder = Decoder.load(cfg["dbc"], cfg["signals"])
    model = BusModel(decoder)
    limits = Limits.load(cfg["limits"])
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")

    base = int(time.time()) // 60 * 60
    state = model.channels["SOC_TEMP"]

    with tempfile.TemporaryDirectory(prefix="curves_ui_") as tmp:
        db = Path(tmp) / "dvtest.db"
        storage = DataStorage(db)
        panel = CurvesPanel(model, storage, limits)

        # 当前分钟只在内存累计，跨分钟才落库
        state.value = 60.0
        panel.push(now=base + 10)
        panel.push(now=base + 20)
        assert storage.load_curve_buckets(0) == [], "current bucket persisted too early"
        state.value = 90.0              # 超 SOC_TEMP 上限 85℃
        panel.push(now=base + 70)
        first = rows_of(storage, base)
        assert first == [(base, "SOC_TEMP", 60.0, 60.0, 60.0, 2, "℃")], first

        state.value = 80.0
        panel.push(now=base + 130)
        assert rows_of(storage, base + 60) == [
            (base + 60, "SOC_TEMP", 90.0, 90.0, 90.0, 1, "℃")]
        panel.flush()                   # 退出前落当前分钟
        assert rows_of(storage, base + 120) == [
            (base + 120, "SOC_TEMP", 80.0, 80.0, 80.0, 1, "℃")]

        xs, lows, highs, _avgs = panel.temp_plot._series("SOC_TEMP")
        assert xs == [base, base + 60, base + 120], xs
        ox, _oy = panel.temp_plot._violation_points("SOC_TEMP", xs, lows, highs)
        assert len(ox) == 1, f"expected one over-limit bucket, got {len(ox)}"
        panel._render(base + 130)
        stats = panel.temp_plot.stats_label.text()
        assert "SOC_TEMP" in stats and "超1" in stats, stats
        print(f"[OK] minute buckets + over-limit stats: {stats}")

        # 重启：新连接/新面板加载历史，并清掉超过 96h 的旧桶
        storage.close()
        reopened = DataStorage(db)
        old = base - CURVE_RETENTION_S - 3600
        reopened.add_curve_bucket(old, "SOC_TEMP", 99.0, 99.0, 99.0, 1, "℃")
        panel2 = CurvesPanel(model, reopened, limits)
        h = panel2.history["SOC_TEMP"]
        assert h["ts"] == [base, base + 60, base + 120], h["ts"]
        assert all(ts > old for ts, *_ in reopened.load_curve_buckets(0)), \
            "96h startup trim failed"
        print(f"[OK] restart reload: {len(h['ts'])} buckets")

        # 重启时当前分钟已有历史桶 -> 新数据按 n 加权合并，存储不重复计数
        state.value = 90.0
        panel2.push(now=base + 130)
        panel2.flush()
        merged = rows_of(reopened, base + 120)
        assert len(merged) == 1, merged
        _ts, _ch, lo, hi, avg, n, _unit = merged[0]
        assert (lo, hi, n) == (80.0, 90.0, 2), merged
        assert abs(avg - 85.0) < 1e-6, merged
        assert abs(panel2.history["SOC_TEMP"]["avg"][-1] - 85.0) < 1e-6
        print(f"[OK] restart same-minute merge: {merged[0]}")

        panel2.clear_all()
        assert reopened.load_curve_buckets(0) == [], "clear_all DB"
        assert panel2.history["SOC_TEMP"]["ts"] == [], "clear_all memory"
        reopened.close()

    print("CURVES UI CHECK PASS")


if __name__ == "__main__":
    main()
