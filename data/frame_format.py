"""报文展示格式：报文页与 CSV 导出共用同一套 hex/bin/解析值口径。"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from data.decoder import Decoder


def data_hex(data: bytes) -> str:
    return data.hex().upper()


def data_bin(data: bytes) -> str:
    return " ".join(f"{b:08b}" for b in data)


def summarize_frame(decoder: "Decoder", frame_id: int, data: bytes) -> str:
    """按报文页口径生成解析值文本（逐信号解码，无 conversion 报文同样展示）。"""
    msg = decoder.db.get_message(frame_id)
    if msg is None:
        return ""
    decoded = decoder.decode(frame_id, data)
    if decoded is None:
        return ""
    signals = decoded["signals"]
    channels = decoder.channels
    msg_channels = [ch for ch in channels.values() if ch.msg == msg.name]
    if msg.name.startswith("SocTXStatus") or not msg_channels:
        parts = []
        for name, sig in signals.items():
            if name == "SN":
                parts.append(f"SN={sig.raw}")
            elif name in decoder.statuses:
                text = decoder.status_text(name, sig.raw)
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
    for ch in msg_channels:
        int_raw = signals[ch.int_sig].raw
        frac_raw = signals[ch.frac_sig].raw
        if ch.int_sig == ch.frac_sig:
            value = round(int_raw, 2)
        else:
            value = round(int_raw + frac_raw / ch.frac_div, 2)
        parts.append(f"{ch.name}={value:.2f}{ch.unit}")
    return "  ".join(parts)
