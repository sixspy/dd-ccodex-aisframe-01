"""六比特装甲填充判定 · 全岸台唯一判定源（aisframe-01）。

主链路：六比特装甲缺填充禁升航迹册。
锁定口径：**乙路径** —— 缺填充位的畸形装甲精准剥离进装甲草稿廊单独持久化
计数；同批填充完备的合规 AIVDM 电文照常落入正式航迹册。甲路径（整批连坐
作废）已否决，不得改口、不得并列实现。

三张面（装甲完整面 / 时隙航迹册 / VDM 预览栏）的填充结论必须全部取自本模块
的 :func:`assess_fill`，保证同源一致，任一处不得自行判定假绿。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

# 决策锁定标记：乙路径（草稿廊剥离），唯一允许的口径。
ARMOR_GAP_POLICY = "乙"
ARMOR_GAP_POLICY_LOCKED = True
POLICY_REASON = "缺填充位六比特装甲剥离至装甲草稿廊，禁止升入时隙航迹册"

# 合法填充位取值区间（ITU-R M.1371：尾片 0..5 个补零，6 比特对齐时为 0）。
MAX_FILL_BITS = 6


@dataclass(frozen=True)
class FillVerdict:
    """填充判定结论，三张面共用的数据结构。"""

    total_sixbit_chars: int
    payload_bits: int
    implicit_fill_bits: int
    declared_fill_bits: int
    aligned: bool
    fill_gap: bool
    reject_reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def assess_fill(armored: str, declared_fill_bits: int) -> FillVerdict:
    """比对声明填充位与装甲串隐含填充位。

    装甲串每字符承载 6 比特，字节界要求总比特数为 8 的倍数，尾部必须补
    ``implicit_fill_bits`` 个零，且 VDM 行尾声明的填充位数必须与之精确相等。
    声明缺失（该补不补）或虚报（不该补却补）都判定为填充缺口，一律禁升。
    """
    chars = [ch for ch in armored if ch != ","]
    payload_bits = len(chars) * 6
    implicit = (8 - payload_bits % 8) % 8
    try:
        declared = int(declared_fill_bits)
    except (TypeError, ValueError):
        declared = -1
    aligned = declared == implicit and 0 <= declared <= MAX_FILL_BITS
    if aligned:
        reason = ""
    elif declared < 0 or declared > MAX_FILL_BITS:
        reason = f"声明填充位越界: {declared_fill_bits!r}，合法区间 0..{MAX_FILL_BITS}"
    elif declared < implicit:
        reason = (
            f"六比特装甲缺填充: 载荷 {payload_bits} 比特需补 {implicit} 位，"
            f"实际仅声明 {declared} 位"
        )
    else:
        reason = (
            f"六比特装甲填充虚报: 载荷 {payload_bits} 比特仅需 {implicit} 位，"
            f"却声明 {declared} 位"
        )
    return FillVerdict(
        total_sixbit_chars=len(chars),
        payload_bits=payload_bits,
        implicit_fill_bits=implicit,
        declared_fill_bits=max(declared, 0),
        aligned=aligned,
        fill_gap=not aligned,
        reject_reason=reason,
    )


def is_fill_gap(armored: str, declared_fill_bits: int) -> bool:
    """便捷谓词：该装甲串是否为缺填充位畸形帧。"""
    return assess_fill(armored, declared_fill_bits).fill_gap
