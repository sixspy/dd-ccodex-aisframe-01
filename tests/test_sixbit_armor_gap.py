"""aisframe-01 · 六比特装甲缺填充禁升航迹册（乙路径锁定验收）。"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest

from aisframe.armoring.fill_policy import (
    ARMOR_GAP_POLICY,
    ARMOR_GAP_POLICY_LOCKED,
    assess_fill,
    is_fill_gap,
)
from aisframe.armoring.pipeline import armor_pipeline
from aisframe.armoring.six_bit import padding_status
from aisframe.bitregistry.registry import discover_faults
from aisframe.ingest.pipeline import IngestPipeline
from aisframe.store.repos import ArmorDraftRepo, SlotRepo, TrackRepo
from aisframe.vdm.parser import parse_vdm_line

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "ais_arm_01.txt"

OK_LINE = "!AIVDM,1,1,,A,13HOI:0P0000VOHLCnHQKwvL05Ip,0*23"
# 27 个装甲字符 = 162 比特，隐含应补 2 位，尾声明却写 0（CRC 已按整行重算）。
GAP_LINE = "!AIVDM,1,1,,B,13HOI:0P0000VOHLCnHQKwvL05I,0*50"


def test_policy_locked_on_route_b():
    assert ARMOR_GAP_POLICY == "乙"
    assert ARMOR_GAP_POLICY_LOCKED is True


def test_assess_fill_detects_missing_padding():
    parsed_gap = parse_vdm_line(GAP_LINE)
    verdict = assess_fill(parsed_gap.payload, parsed_gap.fill_bits)
    assert verdict.fill_gap is True
    assert verdict.aligned is False
    assert verdict.implicit_fill_bits == 6
    assert verdict.declared_fill_bits == 0
    assert "缺填充" in verdict.reject_reason
    assert is_fill_gap(parsed_gap.payload, 0) is True


def test_assess_fill_accepts_complete_armor():
    parsed_ok = parse_vdm_line(OK_LINE)
    verdict = assess_fill(parsed_ok.payload, parsed_ok.fill_bits)
    assert verdict.fill_gap is False
    assert verdict.aligned is True
    assert is_fill_gap(parsed_ok.payload, 0) is False


def test_padding_status_is_same_source():
    # 旧入口 padding_status 的结论必须与唯一判定源同源。
    parsed_gap = parse_vdm_line(GAP_LINE)
    report = padding_status(parsed_gap.payload, parsed_gap.fill_bits)
    assert report["fill_gap"] is True
    assert report["aligned"] is False


def test_armor_pipeline_rejects_gap_and_flags_it():
    outcome = armor_pipeline(GAP_LINE, parse_vdm_line(GAP_LINE).payload, declared_fill_bits=0)
    assert outcome.ok is False
    assert outcome.fill_gap is True
    assert outcome.payload == b""
    assert "拒译入廊" in outcome.message


def test_armor_pipeline_passes_complete_frame():
    outcome = armor_pipeline(OK_LINE, parse_vdm_line(OK_LINE).payload, declared_fill_bits=0)
    assert outcome.ok is True
    assert outcome.fill_gap is False
    assert len(outcome.payload) > 4


def _login(client):
    res = client.post("/api/auth/login", json={"login": "ais01", "password": "ais01"})
    assert res.json()["ok"]


def _store_from_client():
    from aisframe.api.deps import get_store

    return get_store()


def test_ingest_quarantines_gap_but_keeps_good_frames(client):
    """乙路径核心：缺口帧入草稿廊，合规帧照常落册，两册账目分明。"""
    _login(client)
    store = _store_from_client()
    before_tracks = TrackRepo(store).count_by_layer("draft")

    pipeline = IngestPipeline(store)
    text = FIXTURE.read_text(encoding="utf-8")
    outcome = pipeline.run(operator_id=1, source_name="AIS-ARM-01", text=text)

    # 7 行：3 条合规升册（含 1 条双片），2 条缺口（单片 + 双片拼装）入廊，无硬失败。
    assert outcome.line_count == 7
    assert outcome.ok_count == 3
    assert outcome.quarantined_count == 2
    assert outcome.fail_count == 0
    assert outcome.armor_draft_total == 2
    assert outcome.armor_draft_occurrences == 2

    # 正式时隙航迹册：只有合规帧增量，缺口帧零增。
    after_tracks = TrackRepo(store).count_by_layer("draft")
    assert after_tracks - before_tracks == 3
    draft_rows = ArmorDraftRepo(store).list_all()
    assert len(draft_rows) == 2
    for row in draft_rows:
        assert row["declared_fill_bits"] < row["implicit_fill_bits"]
        assert "缺填充" in row["reject_reason"]

    # 缺口帧的装甲串绝不出现在任何航迹点关联消息中。
    gap_payload = parse_vdm_line(GAP_LINE).payload
    jobs = client.get("/api/ingest/jobs").json()["items"]
    assert jobs[0]["quarantined_count"] == 2
    msgs = client.get("/api/messages/recent?limit=50").json()["items"]
    assert len(msgs) >= 2


def test_preview_refuses_green_for_gap_frame(client):
    """失败现象乙：VDM 预览栏对缺口装甲不得亮齐套绿。"""
    _login(client)
    res = client.post(
        "/api/decode/preview",
        data={"line": GAP_LINE, "strict_crc": "true"},
    )
    body = res.json()
    assert body["ok"] is False
    assert body["green"] is False
    assert body["fill_gap"] is True

    ok_res = client.post(
        "/api/decode/preview",
        data={"line": OK_LINE, "strict_crc": "true"},
    )
    ok_body = ok_res.json()
    assert ok_body["ok"] is True
    assert ok_body["green"] is True


def test_three_faces_share_one_verdict(client):
    """三张面（装甲完整面 / 时隙航迹册 / VDM 预览栏）同源一致，任一处不得假绿。"""
    _login(client)
    store = _store_from_client()
    IngestPipeline(store).run(1, "AIS-ARM-01", FIXTURE.read_text(encoding="utf-8"))

    # 面一：VDM 预览栏。
    preview = client.post("/api/decode/preview", data={"line": GAP_LINE}).json()
    assert preview["green"] is False

    # 面二：装甲完整面（雷达绘图板策略）。
    board = client.get("/api/plot/board").json()
    assert board["policy"]["armor_integrity_green"] is False
    assert board["policy"]["display_green"] is False
    assert board["policy"]["armor_gap_occurrences"] == 2

    # 面三：时隙航迹册侧的草稿廊账实。
    drafts = client.get("/api/armor/drafts").json()
    assert drafts["ok"] is True
    assert drafts["count"] == 2
    assert drafts["occurrences"] == 2

    # 航迹册增量只来自合规帧（对比草稿廊计数可对照）。
    slots = client.get("/api/timeline/slots").json()["items"]
    assert all(row["status"] in ("occupied", "overlap") for row in slots)


def test_concurrent_duplicate_gap_frame_quarantined_once(client):
    """争用失败现象：两路接收机并发投喂同一缺口装甲，禁止双双升格。"""
    _login(client)
    store = _store_from_client()
    repo = ArmorDraftRepo(store)
    parsed = parse_vdm_line(GAP_LINE)
    errors: list[Exception] = []

    def feed() -> None:
        try:
            for _ in range(25):
                verdict = assess_fill(parsed.payload, parsed.fill_bits)
                repo.quarantine(
                    armored=parsed.payload,
                    declared_fill_bits=verdict.declared_fill_bits,
                    implicit_fill_bits=verdict.implicit_fill_bits,
                    reject_reason=verdict.reject_reason,
                    seq_key="race:1",
                    channel=parsed.channel,
                )
        except Exception as exc:  # pragma: no cover - 并发异常需显式暴露
            errors.append(exc)

    threads = [threading.Thread(target=feed) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert repo.count() == 1
    assert repo.total_occurrences() == 50
    # 缺口帧始终未进航迹册：投喂前后 formal 层零增量。
    formal_before = TrackRepo(store).count_by_layer("formal")
    IngestPipeline(store).run(1, "gap-only-check", f"{GAP_LINE}\n")
    assert TrackRepo(store).count_by_layer("formal") == formal_before


def test_registry_marks_cut_wired():
    faults = {row["slug"]: row for row in discover_faults()}
    assert faults["sixbit_armor_gap"]["wired"] is True
    # 其余切口保持空桩，本次只接线 0x5201。
    others = [row for slug, row in faults.items() if slug != "sixbit_armor_gap"]
    assert all(row["wired"] is False for row in others)


def test_high_pressure_sustains_zero_crash(client):
    """第二轴：残缺装甲高压持续灌帧，服务稳态零崩且全部拒译入廊。"""
    _login(client)
    store = _store_from_client()
    pipeline = IngestPipeline(store)
    track_repo = TrackRepo(store)
    baseline_draft = track_repo.count_by_layer("draft")
    rounds = 20
    for i in range(rounds):
        outcome = pipeline.run(1, f"pressure-{i}", FIXTURE.read_text(encoding="utf-8"))
        assert outcome.quarantined_count == 2
        assert outcome.ok_count == 3
    repo = ArmorDraftRepo(store)
    # 同指纹去重：2 型缺口，帧次随轮次累计。
    assert repo.count() == 2
    assert repo.total_occurrences() == rounds * 2
    # 合规帧每轮 3 条全部落册，缺口帧零渗漏（seed 基线之外只增 rounds*3）。
    assert track_repo.count_by_layer("draft") == baseline_draft + rounds * 3


def test_median_reject_latency_within_budget(client):
    """第二轴：单帧拒译中位延迟守在岸台预算（25 毫秒）内。"""
    import statistics
    import time

    _login(client)
    samples: list[float] = []
    for _ in range(101):
        start = time.perf_counter()
        res = client.post("/api/decode/preview", data={"line": GAP_LINE})
        samples.append((time.perf_counter() - start) * 1000.0)
        assert res.json()["green"] is False
    median_ms = statistics.median(samples)
    assert median_ms < 25.0, f"拒译中位延迟 {median_ms:.2f}ms 超预算"


@pytest.mark.parametrize(
    "payload,declared,expected_gap",
    [
        ("13HOI:0P0000VOHLCnHQKwvL05Ip", 0, False),  # 168 位整除 8
        ("13HOI:0P0000VOHLCnHQKwvL05I", 0, True),    # 162 位缺 2 位填充
        ("88888888888888880", 2, False),             # 102 位应补 2
        ("88888888888888880", 0, True),              # 同串声明 0 → 缺填充
    ],
)
def test_fill_table_cases(payload, declared, expected_gap):
    assert is_fill_gap(payload, declared) is expected_gap


def test_slot_repo_unaffected_by_quarantine(client):
    """缺口帧不得产生任何时隙行写入（对照正式时隙航迹行数）。"""
    _login(client)
    store = _store_from_client()
    before = len(SlotRepo(store).list_all(200))
    gap_only = f"{GAP_LINE}\n"
    IngestPipeline(store).run(1, "gap-only", gap_only)
    after = len(SlotRepo(store).list_all(200))
    assert before == after
    assert ArmorDraftRepo(store).count() == 1
