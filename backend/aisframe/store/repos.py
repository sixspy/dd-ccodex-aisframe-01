"""数据访问。"""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timezone

from aisframe.store.sqlite_store import SqliteStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class OperatorRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def ensure_seed(self, login: str, password: str, display_name: str) -> None:
        conn = self.store.connect()
        row = conn.execute("SELECT id FROM operators WHERE login=?", (login,)).fetchone()
        if row:
            return
        digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
        with self.store.write_tx() as wconn:
            wconn.execute(
                "INSERT INTO operators(login,password_hash,display_name) VALUES (?,?,?)",
                (login, digest, display_name),
            )

    def verify(self, login: str, password: str) -> dict | None:
        conn = self.store.connect()
        row = conn.execute(
            "SELECT id,login,display_name,password_hash FROM operators WHERE login=?",
            (login,),
        ).fetchone()
        if row is None:
            return None
        digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if digest != row["password_hash"]:
            return None
        return {"id": int(row["id"]), "login": row["login"], "display_name": row["display_name"]}


class SessionRepo:
    def __init__(self) -> None:
        self._tokens: dict[str, dict] = {}

    def issue(self, profile: dict) -> str:
        token = secrets.token_urlsafe(24)
        self._tokens[token] = profile
        return token

    def lookup(self, token: str | None) -> dict | None:
        if not token:
            return None
        return self._tokens.get(token)


class IngestRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def create_job(self, operator_id: int, source_name: str) -> str:
        key = uuid.uuid4().hex[:12]
        with self.store.write_tx() as conn:
            conn.execute(
                """INSERT INTO ingest_jobs(job_key,operator_id,source_name,line_count,ok_count,fail_count,created_at)
                   VALUES (?,?,?,0,0,0,?)""",
                (key, operator_id, source_name, _utc_now()),
            )
        return key

    def finish_job(
        self,
        job_key: str,
        line_count: int,
        ok_count: int,
        fail_count: int,
        quarantined_count: int = 0,
    ) -> None:
        with self.store.write_tx() as conn:
            conn.execute(
                """UPDATE ingest_jobs SET line_count=?, ok_count=?, fail_count=?, quarantined_count=?
                   WHERE job_key=?""",
                (line_count, ok_count, fail_count, quarantined_count, job_key),
            )

    def job_detail(self, job_key: str) -> dict | None:
        conn = self.store.connect()
        row = conn.execute("SELECT * FROM ingest_jobs WHERE job_key=?", (job_key,)).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_recent(self, limit: int = 20) -> list[dict]:
        conn = self.store.connect()
        rows = conn.execute(
            "SELECT * FROM ingest_jobs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


class MessageRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def insert_message(
        self,
        job_key: str | None,
        seq_key: str,
        channel: str,
        message_type: int | None,
        mmsi: int | None,
        payload: bytes,
        decoded: dict,
        status: str,
    ) -> None:
        conn = self.store.connect()
        job_id = None
        if job_key:
            row = conn.execute("SELECT id FROM ingest_jobs WHERE job_key=?", (job_key,)).fetchone()
            if row:
                job_id = int(row["id"])
        with self.store.write_tx() as wconn:
            wconn.execute(
                """INSERT INTO vdm_messages(job_id,seq_key,channel,message_type,mmsi,payload_hex,decode_json,status,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    job_id,
                    seq_key,
                    channel,
                    message_type,
                    mmsi,
                    payload.hex(),
                    json.dumps(decoded, ensure_ascii=False),
                    status,
                    _utc_now(),
                ),
            )

    def list_recent(self, limit: int = 30) -> list[dict]:
        conn = self.store.connect()
        rows = conn.execute(
            "SELECT id,seq_key,channel,message_type,mmsi,status,created_at FROM vdm_messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


class SlotRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def upsert(self, slot_key: str, mmsi: int, message_type: int, status: str) -> None:
        with self.store.write_tx() as conn:
            conn.execute(
                """INSERT INTO slot_rows(slot_key,mmsi,message_type,status,updated_at)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(slot_key) DO UPDATE SET mmsi=excluded.mmsi, message_type=excluded.message_type,
                   status=excluded.status, updated_at=excluded.updated_at""",
                (slot_key, mmsi, message_type, status, _utc_now()),
            )

    def list_all(self, limit: int = 80) -> list[dict]:
        conn = self.store.connect()
        rows = conn.execute(
            "SELECT slot_key,mmsi,message_type,status,updated_at FROM slot_rows ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


class TrackRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def insert_point(
        self,
        mmsi: int,
        layer: str,
        latitude: float | None,
        longitude: float | None,
        sog_knots: float | None,
        cog_deg: float | None,
        utc_label: str,
    ) -> None:
        with self.store.write_tx() as conn:
            conn.execute(
                """INSERT INTO track_points(mmsi,layer,latitude,longitude,sog_knots,cog_deg,utc_label,created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (mmsi, layer, latitude, longitude, sog_knots, cog_deg, utc_label, _utc_now()),
            )

    def count_by_layer(self, layer: str) -> int:
        conn = self.store.connect()
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM track_points WHERE layer=?",
            (layer,),
        ).fetchone()
        return int(row["n"])

    def list_by_layer(self, layer: str, limit: int = 100) -> list[dict]:
        conn = self.store.connect()
        rows = conn.execute(
            """SELECT mmsi,layer,latitude,longitude,sog_knots,cog_deg,utc_label,created_at
               FROM track_points WHERE layer=? ORDER BY id DESC LIMIT ?""",
            (layer, limit),
        ).fetchall()
        return [dict(r) for r in rows]

class ArmorDraftRepo:
    """装甲草稿廊（乙路径）：缺填充位畸形帧的唯一持久化去处。"""

    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    @staticmethod
    def fingerprint_of(armored: str, declared_fill_bits: int) -> str:
        digest = hashlib.sha256()
        digest.update(str(declared_fill_bits).encode("ascii"))
        digest.update(b"|")
        digest.update(armored.encode("ascii", errors="replace"))
        return digest.hexdigest()

    def quarantine(
        self,
        armored: str,
        declared_fill_bits: int,
        implicit_fill_bits: int,
        reject_reason: str,
        seq_key: str,
        channel: str,
        job_key: str | None = None,
    ) -> dict:
        """剥离一帧缺口装甲；同指纹并发投喂只累计次数，绝不重复升册。"""
        fingerprint = self.fingerprint_of(armored, declared_fill_bits)
        now = _utc_now()
        with self.store.write_tx() as conn:
            existing = conn.execute(
                "SELECT id FROM armor_drafts WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
            if existing is not None:
                conn.execute(
                    """UPDATE armor_drafts SET occurrence_count=occurrence_count+1,
                       job_key=COALESCE(?, job_key), updated_at=? WHERE id=?""",
                    (job_key, now, int(existing["id"])),
                )
                row = conn.execute(
                    "SELECT * FROM armor_drafts WHERE id=?",
                    (int(existing["id"]),),
                ).fetchone()
                return {**dict(row), "deduped": True}
            conn.execute(
                """INSERT INTO armor_drafts(fingerprint,job_key,seq_key,channel,armored_text,
                   declared_fill_bits,implicit_fill_bits,reject_reason,occurrence_count,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,1,?,?)""",
                (
                    fingerprint,
                    job_key,
                    seq_key,
                    channel,
                    armored,
                    int(declared_fill_bits),
                    int(implicit_fill_bits),
                    reject_reason,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM armor_drafts WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
            return {**dict(row), "deduped": False}

    def list_all(self, limit: int = 100) -> list[dict]:
        conn = self.store.connect()
        rows = conn.execute(
            """SELECT id,job_key,seq_key,channel,armored_text,declared_fill_bits,implicit_fill_bits,
                      reject_reason,occurrence_count,created_at,updated_at
               FROM armor_drafts ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def count(self) -> int:
        conn = self.store.connect()
        row = conn.execute("SELECT COUNT(*) AS n FROM armor_drafts").fetchone()
        return int(row["n"])

    def total_occurrences(self) -> int:
        conn = self.store.connect()
        row = conn.execute(
            "SELECT COALESCE(SUM(occurrence_count),0) AS n FROM armor_drafts"
        ).fetchone()
        return int(row["n"])
