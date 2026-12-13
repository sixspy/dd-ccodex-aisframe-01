"""ITU-R M.1371 六比特装甲与还原。"""
from __future__ import annotations

from aisframe.armoring.fill_policy import assess_fill

_ARMOR_OFFSETS = (48, 56, 64, 96)


def armor_char(value: int) -> str:
    """0..63 -> 单字符装甲。"""
    v = int(value) & 0x3F
    if v < 40:
        return chr(v + 48)
    return chr(v + 56)


def unarmor_char(ch: str) -> int:
    code = ord(ch)
    if code < 48:
        raise ValueError(f"非法装甲字符: {ch!r}")
    v = code - 48
    if v > 40:
        v -= 8
    if v < 0 or v > 63:
        raise ValueError(f"非法装甲字符: {ch!r}")
    return v


def decode_payload(armored: str) -> bytes:
    """将装甲串还原为比特对齐的字节序列。"""
    bits: list[int] = []
    for ch in armored:
        if ch == ",":
            continue
        bits.extend(_value_to_bits(unarmor_char(ch), 6))
    out = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte = 0
        for b in bits[i : i + 8]:
            byte = (byte << 1) | (1 if b else 0)
        out.append(byte)
    return bytes(out)


def encode_payload(raw: bytes) -> str:
    bits: list[int] = []
    for byte in raw:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    chars: list[str] = []
    for i in range(0, len(bits), 6):
        chunk = bits[i : i + 6]
        while len(chunk) < 6:
            chunk.append(0)
        val = 0
        for b in chunk:
            val = (val << 1) | b
        chars.append(armor_char(val))
    return "".join(chars)


def _value_to_bits(value: int, width: int) -> list[int]:
    rows: list[int] = []
    for shift in range(width - 1, -1, -1):
        rows.append((value >> shift) & 1)
    return rows


def padding_status(armored: str, expected_fill_bits: int = 0) -> dict:
    """尾部填充检查，结论统一取自 ``fill_policy.assess_fill``。

    ``expected_fill_bits`` 即 VDM 行尾声明的填充位数（兼容旧参数名）。
    """
    verdict = assess_fill(armored, expected_fill_bits)
    return verdict.to_dict()