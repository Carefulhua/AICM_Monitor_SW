"""曲线分钟桶聚合：纯数据层，不依赖 Qt，便于单测。

每个曲线通道每分钟一个桶，桶内保存 min/max/avg/n。当前分钟在内存中
累积，跨分钟时通过回调交给 DataStorage 落库。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

BUCKET_SECONDS = 60
# 曲线历史保留 96 小时；80 小时监控留出一天余量
CURVE_RETENTION_S = 96 * 3600


def bucket_start(timestamp: float) -> int:
    """返回时间戳所在分钟起点的 epoch 秒。"""
    return int(timestamp // BUCKET_SECONDS * BUCKET_SECONDS)


@dataclass
class PendingBucket:
    channel: str
    bucket_ts: int
    unit: str
    min_v: float
    max_v: float
    sum_v: float
    n: int = 1

    def add(self, value: float) -> None:
        self.min_v = min(self.min_v, value)
        self.max_v = max(self.max_v, value)
        self.sum_v += value
        self.n += 1

    @property
    def avg(self) -> float:
        return self.sum_v / self.n if self.n else 0.0

    def as_row(self) -> tuple[int, str, float, float, float, int, str]:
        return (self.bucket_ts, self.channel, self.min_v, self.max_v,
                self.avg, self.n, self.unit)


class BucketAccumulator:
    """按通道累积当前分钟桶；跨分钟时回调已完成的桶。

    `on_rollover` 收到的是已经封口的 PendingBucket（不会再被修改）。
    """

    def __init__(self, on_rollover: Callable[[PendingBucket], None] | None = None):
        self._on_rollover = on_rollover
        self._pending: dict[str, PendingBucket] = {}

    def add(self, channel: str, value: float, unit: str,
            now: float | None = None) -> PendingBucket:
        now = time.time() if now is None else now
        ts = bucket_start(now)
        cur = self._pending.get(channel)
        if cur is None:
            cur = PendingBucket(channel, ts, unit, value, value, value)
            self._pending[channel] = cur
            return cur
        if cur.bucket_ts != ts:
            self._emit(cur)
            cur = PendingBucket(channel, ts, unit, value, value, value)
            self._pending[channel] = cur
            return cur
        cur.unit = unit
        cur.add(value)
        return cur

    def roll(self, now: float | None = None) -> None:
        """把已经跨分钟的桶全部落库，即使该通道本分钟没有新值。"""
        now = time.time() if now is None else now
        ts = bucket_start(now)
        for channel, bucket in list(self._pending.items()):
            if bucket.bucket_ts != ts:
                self._emit(bucket)
                self._pending.pop(channel, None)

    def flush_all(self) -> None:
        for bucket in list(self._pending.values()):
            self._emit(bucket)
        self._pending.clear()

    def reset(self) -> None:
        """丢弃未完成的桶，不落库（用于「清空」）。"""
        self._pending.clear()

    def pending_for(self, channel: str) -> PendingBucket | None:
        return self._pending.get(channel)

    def _emit(self, bucket: PendingBucket) -> None:
        if self._on_rollover is not None:
            self._on_rollover(bucket)
