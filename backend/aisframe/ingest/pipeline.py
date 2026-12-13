"""VDM 文本摄入管线（aisframe-01 乙路径）。

口径锁定：缺填充位的六比特装甲帧被精准剥离进装甲草稿廊（``armor_drafts``）
单独持久化计数；同批填充完备的合规 AIVDM 帧照常解码并落入时隙航迹册。
缺口帧绝不解包、绝不生成 vdm_messages / slot_rows / track_points，两册账目分明。
"""
from __future__ import annotations

from dataclasses import dataclass

from aisframe.armoring.pipeline import armor_pipeline
from aisframe.fields.decoder import decode_common, validate_ranges
from aisframe.store.repos import (
    ArmorDraftRepo,
    IngestRepo,
    MessageRepo,
    SlotRepo,
    TrackRepo,
)
from aisframe.store.sqlite_store import SqliteStore
from aisframe.timeline.slots import SlotLedger
from aisframe.timeline.tracks import TrackBook, TrackPoint
from aisframe.vdm.parser import parse_vdm_line
from aisframe.vdm.reassembler import VdmReassembler


@dataclass
class IngestOutcome:
    job_key: str
    line_count: int
    ok_count: int
    fail_count: int
    quarantined_count: int
    notes: list[str]
    armor_draft_total: int = 0
    armor_draft_occurrences: int = 0


class IngestPipeline:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store
        self.reassembler = VdmReassembler()
        self.slot_ledger = SlotLedger()
        self.track_book = TrackBook()

    def run(self, operator_id: int, source_name: str, text: str, strict_crc: bool = True) -> IngestOutcome:
        ingest_repo = IngestRepo(self.store)
        msg_repo = MessageRepo(self.store)
        slot_repo = SlotRepo(self.store)
        track_repo = TrackRepo(self.store)
        draft_repo = ArmorDraftRepo(self.store)
        job_key = ingest_repo.create_job(operator_id, source_name)
        lines = [ln for ln in text.splitlines() if ln.strip()]
        ok_count = 0
        fail_count = 0
        quarantined_count = 0
        notes: list[str] = []
        for raw_line in lines:
            parsed = parse_vdm_line(raw_line)
            if parsed is None:
                fail_count += 1
                notes.append(f"无法解析行: {raw_line[:40]}")
                continue
            # 中间分片只验 CRC 与字符合法性；填充闸口对拼装完成的整帧执行。
            frag_crc = armor_pipeline(
                raw_line,
                parsed.payload,
                declared_fill_bits=parsed.fill_bits,
                strict_crc=strict_crc,
                check_fill=False,
            )
            if not frag_crc.ok:
                fail_count += 1
                notes.append(frag_crc.message)
                continue
            report = self.reassembler.ingest(parsed)
            if not report.ok:
                if report.message.startswith("等待分片"):
                    notes.append(report.message)
                    continue
                fail_count += 1
                notes.append(report.message)
                continue
            # 整帧装甲还原 + 填充硬闸口（三张面同源判定）。
            armor = armor_pipeline(
                raw_line,
                report.armored,
                declared_fill_bits=report.fill_bits,
                strict_crc=False,
            )
            if not armor.ok:
                if armor.fill_gap:
                    # 乙路径：剥离进装甲草稿廊持久化计数，不污染正式航迹册。
                    verdict = armor.fill_verdict
                    draft_repo.quarantine(
                        armored=report.armored,
                        declared_fill_bits=verdict.declared_fill_bits,
                        implicit_fill_bits=verdict.implicit_fill_bits,
                        reject_reason=verdict.reject_reason,
                        seq_key=report.seq_key,
                        channel=parsed.channel,
                        job_key=job_key,
                    )
                    quarantined_count += 1
                    notes.append(f"装甲草稿廊挂起: {verdict.reject_reason}")
                    continue
                fail_count += 1
                notes.append(armor.message)
                continue
            decoded = decode_common(armor.payload)
            issues = validate_ranges(decoded, strict=strict_crc)
            status = "ok" if not issues else "warn"
            if issues:
                notes.extend(issues)
            msg_repo.insert_message(
                job_key,
                report.seq_key,
                parsed.channel,
                decoded.get("message_type"),
                decoded.get("mmsi"),
                armor.payload,
                decoded,
                status,
            )
            epoch_second = hash(report.seq_key) % 86400
            mmsi = int(decoded.get("mmsi") or 0)
            mt = int(decoded.get("message_type") or 0)
            claimed, slot_msg = self.slot_ledger.claim(epoch_second, parsed.channel, mmsi, mt)
            slot_repo.upsert(
                f"{epoch_second}:{parsed.channel}",
                mmsi,
                mt,
                "occupied" if claimed else "overlap",
            )
            if not claimed:
                notes.append(slot_msg)
            point = TrackPoint(
                mmsi=mmsi,
                latitude=decoded.get("latitude"),
                longitude=decoded.get("longitude"),
                sog_knots=decoded.get("sog_knots"),
                cog_deg=decoded.get("cog_deg"),
                layer="draft",
                utc_label=f"slot-{epoch_second}",
            )
            self.track_book.append_draft(point)
            track_repo.insert_point(
                mmsi,
                "draft",
                point.latitude,
                point.longitude,
                point.sog_knots,
                point.cog_deg,
                point.utc_label,
            )
            ok_count += 1
        ingest_repo.finish_job(
            job_key,
            len(lines),
            ok_count,
            fail_count,
            quarantined_count=quarantined_count,
        )
        return IngestOutcome(
            job_key=job_key,
            line_count=len(lines),
            ok_count=ok_count,
            fail_count=fail_count,
            quarantined_count=quarantined_count,
            notes=notes[:20],
            armor_draft_total=draft_repo.count(),
            armor_draft_occurrences=draft_repo.total_occurrences(),
        )
