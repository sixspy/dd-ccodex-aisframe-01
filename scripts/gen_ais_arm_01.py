"""生成 aisframe-01 复现样本 AIS-ARM-01（脚本与样本数据分离存放）。

样本构成：
  * OK-1 单片合规帧：28 字符装甲（168 比特、应补 0 位），声明与隐含一致。
  * GAP-1 单片缺口帧：截短为 27 字符（162 比特、隐含应补 6 位），尾声明却写 0。
  * GAP-2 双片缺口帧：两片拼装完成后整帧填充声明缺失。
  * OK-2 双片合规帧：71 字符（426 比特、应补 6 位），末片诚实声明 6。
  * OK-3 单片合规帧。
CRC 按各行实际内容重算，保证缺口落在填充字段而非校验和上。
输出：fixtures/ais_arm_01.txt
"""
from __future__ import annotations

from pathlib import Path

from aisframe.armoring.six_bit import encode_payload

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "fixtures" / "ais_arm_01.txt"


def nmea_crc(body: str) -> str:
    acc = 0
    for ch in body:
        acc ^= ord(ch)
    return f"{acc:02X}"


def make_line(talker: str, frag_total: int, frag_num: int, seq: str, channel: str, payload: str, fill: int) -> str:
    body = f"{talker},{frag_total},{frag_num},{seq},{channel},{payload},{fill}"
    return f"!{body}*{nmea_crc(body)}"


def main() -> None:
    # 取自 fixtures/vdm_samples.txt 的合规单片帧（28 字符 = 168 比特，隐含补 0）。
    ok_payload_1 = "13HOI:0P0000VOHLCnHQKwvL05Ip"
    ok_line_1 = make_line("AIVDM", 1, 1, "", "A", ok_payload_1, 0)

    # GAP-1：截掉一个装甲字符 → 27 字符 = 162 比特，隐含应补 2 位，尾声明却写 0。
    gap_payload_1 = ok_payload_1[:-1]
    gap_line_1 = make_line("AIVDM", 1, 1, "", "B", gap_payload_1, 0)

    # GAP-2：双片流，合并 79 字符 = 474 比特，隐含应补 6 位，末片声明却写 0。
    gap2_part1 = "55?MbV02;H;s<HtKR20EHE:8DP@T4@Dn2222222216L961O5Gf0NSQEp6ClRp0"  # 62 字符
    gap2_part2 = "88888888888888880"  # 17 字符
    gap_line_2a = make_line("AIVDM", 2, 1, "9", "A", gap2_part1, 0)
    gap_line_2b = make_line("AIVDM", 2, 2, "9", "A", gap2_part2, 0)

    # OK-2：诚实的双片合规帧，71 字符 = 426 比特，末片按隐含值声明 6 位填充。
    aligned = encode_payload(bytes(range(53)) + b"\x00" * 3)[:71]
    aligned_fill = (8 - (len(aligned) * 6) % 8) % 8
    ok2_p1, ok2_p2 = aligned[:60], aligned[60:]
    ok_line_2a = make_line("AIVDM", 2, 1, "4", "B", ok2_p1, 0)
    ok_line_2b = make_line("AIVDM", 2, 2, "4", "B", ok2_p2, aligned_fill)

    ok_payload_2 = "133m@ogP00PD;88MD5MTDww@2D7k"
    ok_line_2 = make_line("AIVDM", 1, 1, "", "B", ok_payload_2, 0)

    lines = [
        ok_line_1,
        gap_line_1,
        gap_line_2a,
        gap_line_2b,
        ok_line_2a,
        ok_line_2b,
        ok_line_2,
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines) - 1} frames)")
    for ln in lines[1:]:
        print(ln)


if __name__ == "__main__":
    main()
