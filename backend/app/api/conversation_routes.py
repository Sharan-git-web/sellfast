"""Persistent conversation & message REST API for Sell Smart AI.

Guarantees chat messages, structured market recommendation cards, and shared
farmer context survive navigation, component unmounts, and browser refreshes.
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import Optional, Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..db import db

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationCreateIn(BaseModel):
    title: Optional[str] = Field(default="New Conversation", max_length=160)
    id: Optional[str] = None


class MessageAppendIn(BaseModel):
    id: Optional[str] = None
    role: Literal["user", "ai", "system"]
    content_en: Optional[str] = None
    content_te: Optional[str] = None
    message_type: str = "text"
    metadata: Optional[dict] = None


class ContextPatchIn(BaseModel):
    original_context: Optional[dict] = None
    active_context: Optional[dict] = None
    latest_recommendation: Optional[dict] = None
    title: Optional[str] = None


def ensure_conversation(cid: str, title: str = "Market Inquiry") -> dict:
    ts = _now()
    with db() as c:
        row = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        if not row:
            c.execute(
                """INSERT INTO conversations(id, title, original_context_json, active_context_json, latest_recommendation_json, created_at, updated_at, last_message_at)
                   VALUES (?, ?, NULL, NULL, NULL, ?, ?, ?)""",
                (cid, title[:160], ts, ts, ts),
            )
            row = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    return dict(row)


def append_message_db(
    conversation_id: str,
    role: str,
    content_en: str | None = None,
    content_te: str | None = None,
    message_type: str = "text",
    metadata: dict | None = None,
    msg_id: str | None = None,
) -> dict:
    ensure_conversation(conversation_id)
    mid = msg_id or uuid.uuid4().hex
    ts = _now()
    with db() as c:
        existing = c.execute("SELECT * FROM conversation_messages WHERE id=?", (mid,)).fetchone()
        if existing:
            return _format_msg(dict(existing))
        c.execute(
            """INSERT INTO conversation_messages
               (id, conversation_id, role, content_en, content_te, message_type, metadata_json, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (mid, conversation_id, role, content_en, content_te, message_type, json.dumps(metadata) if metadata else None, ts),
        )
        c.execute("UPDATE conversations SET updated_at=?, last_message_at=? WHERE id=?", (ts, ts, conversation_id))
        row = c.execute("SELECT * FROM conversation_messages WHERE id=?", (mid,)).fetchone()
    return _format_msg(dict(row))


def _format_msg(r: dict) -> dict:
    meta = None
    if r.get("metadata_json"):
        try:
            meta = json.loads(r["metadata_json"])
        except Exception:
            meta = None
    return {
        "id": r["id"],
        "conversation_id": r["conversation_id"],
        "role": r["role"],
        "content_en": r["content_en"],
        "content_te": r["content_te"],
        "message_type": r["message_type"],
        "metadata": meta,
        "created_at": r["created_at"],
    }


def _format_conv(r: dict, messages: list[dict] | None = None) -> dict:
    def _jl(s):
        try:
            return json.loads(s) if s else None
        except Exception:
            return None
    out = {
        "id": r["id"],
        "title": r["title"],
        "original_context": _jl(r.get("original_context_json")),
        "active_context": _jl(r.get("active_context_json")),
        "latest_recommendation": _jl(r.get("latest_recommendation_json")),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
        "last_message_at": r["last_message_at"],
    }
    if messages is not None:
        out["messages"] = messages
    return out


@router.post("")
def create_conversation(body: ConversationCreateIn):
    cid = body.id or uuid.uuid4().hex
    row = ensure_conversation(cid, body.title or "New Conversation")
    return _format_conv(row, [])


@router.get("")
def list_conversations(limit: int = Query(20, ge=1, le=100)):
    # PRIVACY: listing every farmer's conversations is disabled. A conversation is reachable only by its random id.
    raise HTTPException(403, "Listing conversations is disabled; open a conversation by its id.")
    with db() as c:
        rows = c.execute(
            "SELECT * FROM conversations ORDER BY IFNULL(last_message_at, updated_at) DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"count": len(rows), "items": [_format_conv(dict(r)) for r in rows]}


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str):
    with db() as c:
        row = c.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Conversation not found")
        msgs = c.execute(
            "SELECT * FROM conversation_messages WHERE conversation_id=? ORDER BY created_at ASC, rowid ASC",
            (conversation_id,),
        ).fetchall()
    return _format_conv(dict(row), [_format_msg(dict(m)) for m in msgs])


@router.post("/{conversation_id}/messages")
def add_message(conversation_id: str, body: MessageAppendIn):
    return append_message_db(
        conversation_id=conversation_id,
        role=body.role,
        content_en=body.content_en,
        content_te=body.content_te,
        message_type=body.message_type,
        metadata=body.metadata,
        msg_id=body.id,
    )


@router.patch("/{conversation_id}/context")
def update_context(conversation_id: str, body: ContextPatchIn):
    ensure_conversation(conversation_id)
    ts = _now()
    with db() as c:
        if body.original_context is not None:
            c.execute("UPDATE conversations SET original_context_json=?, updated_at=? WHERE id=?", (json.dumps(body.original_context), ts, conversation_id))
        if body.active_context is not None:
            c.execute("UPDATE conversations SET active_context_json=?, updated_at=? WHERE id=?", (json.dumps(body.active_context), ts, conversation_id))
        if body.latest_recommendation is not None:
            c.execute("UPDATE conversations SET latest_recommendation_json=?, updated_at=? WHERE id=?", (json.dumps(body.latest_recommendation), ts, conversation_id))
        if body.title is not None:
            c.execute("UPDATE conversations SET title=?, updated_at=? WHERE id=?", (body.title[:160], ts, conversation_id))
        row = c.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
    return _format_conv(dict(row))
