"""数据存储: SQLite 实时落库 + CSV 导出。

frames: 原始报文 (timestamp, id, name, data_hex)
samples: 解码后的合并通道值 (timestamp, channel, value, unit)
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Callable

from data.frame_format import data_bin, data_hex

# 带 BOM 的 UTF-8：Windows Excel 直接双击打开不会把中文解析值显示成乱码
CSV_ENCODING = "utf-8-sig"


class DataStorage:
    def __init__(self, db_path: str | Path = "data/dvtest.db"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS frames ("
            "timestamp REAL, frame_id INTEGER, msg_name TEXT, data_hex TEXT)")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS samples ("
            "timestamp REAL, channel TEXT, value REAL, unit TEXT)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_samples_ts ON samples(timestamp)")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS curve_buckets ("
            "bucket_ts INTEGER, channel TEXT, min REAL, max REAL, avg REAL,"
            "n INTEGER, unit TEXT, PRIMARY KEY (bucket_ts, channel))")
        self.conn.commit()
        self._batch_frames: list[tuple] = []
        self._batch_samples: list[tuple] = []

    def add_frame(self, timestamp: float, frame_id: int, msg_name: str, data: bytes) -> None:
        self._batch_frames.append((timestamp, frame_id, msg_name, data.hex()))
        if len(self._batch_frames) >= 100:
            self.flush()

    def add_sample(self, timestamp: float, channel: str, value: float, unit: str) -> None:
        self._batch_samples.append((timestamp, channel, round(value, 4), unit))
        if len(self._batch_samples) >= 500:
            self.flush()

    def flush(self) -> None:
        if self._batch_frames:
            self.conn.executemany(
                "INSERT INTO frames (timestamp, frame_id, msg_name, data_hex) VALUES (?,?,?,?)",
                self._batch_frames)
            self._batch_frames.clear()
        if self._batch_samples:
            self.conn.executemany(
                "INSERT INTO samples (timestamp, channel, value, unit) VALUES (?,?,?,?)",
                self._batch_samples)
            self._batch_samples.clear()
        self.conn.commit()

    def export_csv(self, base_path: str | Path,
                   frame_summarizer: Callable[[int, bytes], str] | None = None) -> bool:
        self.flush()
        base = str(base_path)
        if base.lower().endswith(".csv"):
            base = base[:-4]
        ok = self._export("samples", f"{base}_signals.csv",
                          ["timestamp", "channel", "value", "unit"])
        ok &= self._export_frames(f"{base}_frames.csv", frame_summarizer)
        return ok

    def _export_frames(self, path: str,
                       frame_summarizer: Callable[[int, bytes], str] | None) -> bool:
        """导出报文：列与报文页一致（hex/bin/解析值），解析值由调用方统一口径生成。"""
        try:
            rows = self.conn.execute(
                "SELECT timestamp, frame_id, msg_name, data_hex FROM frames").fetchall()
            with open(path, "w", newline="", encoding=CSV_ENCODING) as f:
                w = csv.writer(f)
                w.writerow(["timestamp", "frame_id", "msg_name",
                            "data_hex", "data_bin", "parsed"])
                for ts, frame_id, msg_name, raw_hex in rows:
                    try:
                        data = bytes.fromhex(raw_hex or "")
                    except ValueError:
                        data = b""
                    parsed = frame_summarizer(frame_id, data) if frame_summarizer else ""
                    w.writerow([ts, frame_id, msg_name,
                                data_hex(data), data_bin(data), parsed])
            return True
        except OSError:
            return False

    def _export(self, table: str, path: str, cols: list[str]) -> bool:
        try:
            rows = self.conn.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            with open(path, "w", newline="", encoding=CSV_ENCODING) as f:
                w = csv.writer(f)
                w.writerow(cols)
                w.writerows(rows)
            return True
        except OSError:
            return False

    def add_curve_bucket(self, bucket_ts: int, channel: str, min_value: float,
                         max_value: float, avg: float, n: int, unit: str) -> None:
        """写入分钟桶；同一分钟重复写入时合并（崩溃重启后继续累计）。"""
        self.conn.execute(
            "INSERT INTO curve_buckets (bucket_ts, channel, min, max, avg, n, unit)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(bucket_ts, channel) DO UPDATE SET"
            " min = MIN(curve_buckets.min, excluded.min),"
            " max = MAX(curve_buckets.max, excluded.max),"
            " avg = (curve_buckets.avg * curve_buckets.n + excluded.avg * excluded.n)"
            "       / (curve_buckets.n + excluded.n),"
            " n = curve_buckets.n + excluded.n,"
            " unit = excluded.unit",
            (int(bucket_ts), channel, round(min_value, 4), round(max_value, 4),
             round(avg, 4), int(n), unit))
        self.conn.commit()

    def load_curve_buckets(self, since_ts: float = 0.0
                           ) -> list[tuple[int, str, float, float, float, int, str]]:
        rows = self.conn.execute(
            "SELECT bucket_ts, channel, min, max, avg, n, unit FROM curve_buckets"
            " WHERE bucket_ts >= ? ORDER BY bucket_ts, channel",
            (int(since_ts),)).fetchall()
        return [(int(ts), ch, lo, hi, avg, int(n), unit)
                for ts, ch, lo, hi, avg, n, unit in rows]

    def trim_curve_buckets(self, before_ts: float) -> None:
        self.conn.execute("DELETE FROM curve_buckets WHERE bucket_ts < ?",
                          (int(before_ts),))
        self.conn.commit()

    def clear_curve_buckets(self) -> None:
        self.conn.execute("DELETE FROM curve_buckets")
        self.conn.commit()

    def trim_before(self, cutoff: float) -> None:
        self.flush()
        self.conn.execute("DELETE FROM frames WHERE timestamp < ?", (cutoff,))
        self.conn.execute("DELETE FROM samples WHERE timestamp < ?", (cutoff,))
        self.conn.commit()

    def clear_all(self) -> None:
        self.flush()
        self.conn.execute("DELETE FROM frames")
        self.conn.execute("DELETE FROM samples")
        self.conn.execute("DELETE FROM curve_buckets")
        self.conn.commit()

    def close(self) -> None:
        self.flush()
        self.conn.close()
