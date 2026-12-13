"""装甲管线：NMEA 校验 + 六比特还原 + 填充闸口（aisframe-01 乙路径）。"""
from __future__ import annotations

from dataclasses import dataclass

from aisframe.armoring.fill_policy import FillVerdict, assess_fill
from aisframe.armoring.nmea_crc import verify_sentence
from aisframe.armoring.six_bit import decode_payload


@dataclass
class ArmorOutcome:
    ok: bool
    message: str
    payload: bytes
    fill_report: dict | None
    fill_gap: bool = False
    fill_verdict: FillVerdict | None = None


def armor_pipeline(
    sentence: str,
    payload_armored: str,
    declared_fill_bits: int = 0,
    strict_crc: bool = True,
    check_fill: bool = True,
) -> ArmorOutcome:
    """还原一帧六比特装甲。

    口径锁定为乙路径：CRC 通过后，填充位与字节界不一致的缺口帧一律拒译，
    ``fill_gap=True`` 且 ``ok=False``，由摄入管线剥离进装甲草稿廊，绝不
    带着错位比特升入时隙航迹册。分片中间帧可置 ``check_fill=False``，仅
    做 CRC 与字符合法性检查，填充闸口在拼装完成后对整帧执行一次。
    """
    ok_crc, crc_msg = verify_sentence(sentence, strict=strict_crc)
    if not ok_crc:
        return ArmorOutcome(False, crc_msg, b"", None)
    try:
        raw = decode_payload(payload_armored)
    except ValueError as exc:
        return ArmorOutcome(False, f"装甲失败: {exc}", b"", None)
    verdict = assess_fill(payload_armored, declared_fill_bits)
    if check_fill and verdict.fill_gap:
        return ArmorOutcome(
            False,
            f"拒译入廊: {verdict.reject_reason}",
            b"",
            verdict.to_dict(),
            fill_gap=True,
            fill_verdict=verdict,
        )
    return ArmorOutcome(True, crc_msg, raw, verdict.to_dict(), fill_verdict=verdict)
