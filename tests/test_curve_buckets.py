"""曲线分钟桶单测：聚合 min/max/avg、跨分钟落库、96h 清理、重启加载。

运行：python tests/test_curve_buckets.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from data.curve_buckets import (BUCKET_SECONDS, CURVE_RETENTION_S,
                                BucketAccumulator, bucket_start)
from data.storage import DataStorage


def check(cond, label):
    assert cond, label


def test_bucket_start():
    check(bucket_start(0) == 0, "bucket_start(0)")
    check(bucket_start(59.9) == 0, "bucket_start(59.9)")
    check(bucket_start(60) == 60, "bucket_start(60)")
    check(bucket_start(119.9) == 60, "bucket_start(119.9)")


def test_accumulator():
    flushed = []
    acc = BucketAccumulator(flushed.append)
    base = bucket_start(1_700_000_000)

    acc.add("A", 10.0, "℃", now=base + 1)
    acc.add("A", 20.0, "℃", now=base + 30)
    acc.add("A", 5.0, "℃", now=base + 59)
    pending = acc.pending_for("A")
    check(pending is not None, "pending A missing")
    check(pending.bucket_ts == base, "pending bucket_ts")
    check(pending.min_v == 5.0, "aggregate min")
    check(pending.max_v == 20.0, "aggregate max")
    check(abs(pending.avg - 35.0 / 3) < 1e-9, "aggregate avg")
    check(pending.n == 3, "aggregate n")

    # 跨分钟：上一桶封口，回调只触发一次，新桶从当前值重新累计
    acc.add("A", 30.0, "℃", now=base + BUCKET_SECONDS + 1)
    check(len(flushed) == 1, "minute rollover flush count")
    row = flushed[0].as_row()
    check(row[0] == base and row[1] == "A", "rollover bucket identity")
    check(row[2] == 5.0 and row[3] == 20.0, "rollover min/max")
    check(abs(row[4] - 35.0 / 3) < 1e-9, "rollover avg")
    check(row[5] == 3 and row[6] == "℃", "rollover n/unit")
    pending = acc.pending_for("A")
    check(pending.bucket_ts == base + BUCKET_SECONDS, "new bucket ts")
    check(pending.min_v == 30.0 and pending.n == 1, "new bucket reset")

    # 通道本分钟没有新值也要落库
    acc.add("B", 1.0, "%", now=base + BUCKET_SECONDS + 2)
    acc.roll(base + 2 * BUCKET_SECONDS + 1)
    check(len(flushed) == 3, "roll() flushes stale channels")
    check(acc.pending_for("A") is None, "roll() dropped stale pending A")
    check(acc.pending_for("B") is None, "roll() dropped stale pending B")

    # reset 丢弃未完成桶，不落库
    acc.add("C", 9.0, "%", now=base + 3 * BUCKET_SECONDS + 1)
    before = len(flushed)
    acc.reset()
    check(acc.pending_for("C") is None, "reset pending")
    check(len(flushed) == before, "reset must not flush")


def test_storage_upsert_and_restart():
    with tempfile.TemporaryDirectory(prefix="curve_bucket_") as tmp:
        db = Path(tmp) / "dvtest.db"
        storage = DataStorage(db)
        ts = 1_700_000_040
        storage.add_curve_bucket(ts, "SOC_TEMP", 1.0, 2.0, 1.5, 2, "℃")
        storage.add_curve_bucket(ts, "SOC_TEMP", 0.0, 4.0, 3.0, 2, "℃")
        rows = storage.load_curve_buckets(0)
        check(len(rows) == 1, "upsert should keep one row")
        _ts, channel, lo, hi, avg, n, unit = rows[0]
        check(channel == "SOC_TEMP", "upsert channel")
        check(lo == 0.0 and hi == 4.0, "upsert min/max merge")
        check(abs(avg - 2.25) < 1e-9, f"upsert weighted avg: {avg}")
        check(n == 4 and unit == "℃", "upsert n/unit")

        storage.close()
        # 重启：新连接加载历史
        reopened = DataStorage(db)
        loaded = reopened.load_curve_buckets(0)
        check(loaded == rows, "restart reload mismatch")
        reopened.clear_curve_buckets()
        check(reopened.load_curve_buckets(0) == [], "clear_curve_buckets")
        reopened.close()


def test_retention_and_clear_all():
    with tempfile.TemporaryDirectory(prefix="curve_retention_") as tmp:
        db = Path(tmp) / "dvtest.db"
        storage = DataStorage(db)
        now = 1_700_000_000
        old = now - CURVE_RETENTION_S - 120
        recent = now - 60
        storage.add_curve_bucket(old, "TempCpu", 30.0, 40.0, 35.0, 4, "℃")
        storage.add_curve_bucket(recent, "TempCpu", 31.0, 41.0, 36.0, 4, "℃")
        storage.trim_curve_buckets(now - CURVE_RETENTION_S)
        rows = storage.load_curve_buckets(0)
        check([r[0] for r in rows] == [recent], "96h trim keeps recent bucket")

        # load 的 since 过滤与启动加载一致
        check(storage.load_curve_buckets(now - CURVE_RETENTION_S) == rows,
              "load since filter")

        storage.add_frame(now, 0x650, "MCUVoltage", b"\x00" * 8)
        storage.add_sample(now, "VBATT_P", 24.3, "V")
        storage.clear_all()
        check(storage.load_curve_buckets(0) == [], "clear_all curve_buckets")
        check(storage.conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0] == 0,
              "clear_all frames")
        check(storage.conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0,
              "clear_all samples")
        storage.close()


def main():
    test_bucket_start()
    test_accumulator()
    test_storage_upsert_and_restart()
    test_retention_and_clear_all()
    print("TEST PASS")


if __name__ == "__main__":
    main()
