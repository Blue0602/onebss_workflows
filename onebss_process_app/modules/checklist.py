from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect_db(db_path: str | Path) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> None:
    conn = connect_db(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS checklist_sessions (
            session_id TEXT PRIMARY KEY,
            process_id TEXT NOT NULL,
            user_name TEXT,
            status TEXT NOT NULL DEFAULT 'Đang làm',
            overall_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS step_status (
            session_id TEXT NOT NULL,
            process_id TEXT NOT NULL,
            step_no TEXT NOT NULL,
            checked INTEGER NOT NULL DEFAULT 0,
            note TEXT,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, step_no),
            FOREIGN KEY (session_id) REFERENCES checklist_sessions(session_id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS user_notes (
            note_id TEXT PRIMARY KEY,
            process_id TEXT NOT NULL,
            title TEXT,
            note TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def create_session(db_path: str | Path, process_id: str, user_name: str = "") -> str:
    session_id = str(uuid.uuid4())
    conn = connect_db(db_path)
    conn.execute(
        """
        INSERT INTO checklist_sessions(session_id, process_id, user_name, status, overall_note, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (session_id, process_id, user_name, "Đang làm", "", now_iso(), now_iso()),
    )
    conn.commit()
    conn.close()
    return session_id


def list_sessions(db_path: str | Path, process_id: str | None = None, limit: int = 100) -> pd.DataFrame:
    conn = connect_db(db_path)
    if process_id:
        df = pd.read_sql_query(
            """
            SELECT session_id, process_id, user_name, status, overall_note, created_at, updated_at
            FROM checklist_sessions
            WHERE process_id = ?
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            conn,
            params=(process_id, limit),
        )
    else:
        df = pd.read_sql_query(
            """
            SELECT session_id, process_id, user_name, status, overall_note, created_at, updated_at
            FROM checklist_sessions
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            conn,
            params=(limit,),
        )
    conn.close()
    return df


def get_step_states(db_path: str | Path, session_id: str) -> dict[str, dict[str, Any]]:
    if not session_id:
        return {}
    conn = connect_db(db_path)
    rows = conn.execute(
        """
        SELECT step_no, checked, note, updated_at
        FROM step_status
        WHERE session_id = ?
        """,
        (session_id,),
    ).fetchall()
    conn.close()
    return {
        str(row["step_no"]): {
            "checked": bool(row["checked"]),
            "note": row["note"] or "",
            "updated_at": row["updated_at"],
        }
        for row in rows
    }


def save_step_state(
    db_path: str | Path,
    session_id: str,
    process_id: str,
    step_no: str,
    checked: bool,
    note: str = "",
) -> None:
    conn = connect_db(db_path)
    timestamp = now_iso()
    conn.execute(
        """
        INSERT INTO step_status(session_id, process_id, step_no, checked, note, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id, step_no)
        DO UPDATE SET checked = excluded.checked, note = excluded.note, updated_at = excluded.updated_at
        """,
        (session_id, process_id, str(step_no), int(bool(checked)), note, timestamp),
    )
    conn.execute(
        "UPDATE checklist_sessions SET updated_at = ? WHERE session_id = ?",
        (timestamp, session_id),
    )
    conn.commit()
    conn.close()


def update_session(db_path: str | Path, session_id: str, status: str, overall_note: str = "") -> None:
    conn = connect_db(db_path)
    conn.execute(
        """
        UPDATE checklist_sessions
        SET status = ?, overall_note = ?, updated_at = ?
        WHERE session_id = ?
        """,
        (status, overall_note, now_iso(), session_id),
    )
    conn.commit()
    conn.close()


def add_user_note(db_path: str | Path, process_id: str, title: str, note: str) -> str:
    note_id = str(uuid.uuid4())
    conn = connect_db(db_path)
    conn.execute(
        """
        INSERT INTO user_notes(note_id, process_id, title, note, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (note_id, process_id, title, note, now_iso()),
    )
    conn.commit()
    conn.close()
    return note_id


def list_user_notes(db_path: str | Path, process_id: str | None = None) -> pd.DataFrame:
    conn = connect_db(db_path)
    if process_id:
        df = pd.read_sql_query(
            """
            SELECT note_id, process_id, title, note, created_at
            FROM user_notes
            WHERE process_id = ?
            ORDER BY created_at DESC
            """,
            conn,
            params=(process_id,),
        )
    else:
        df = pd.read_sql_query(
            """
            SELECT note_id, process_id, title, note, created_at
            FROM user_notes
            ORDER BY created_at DESC
            """,
            conn,
        )
    conn.close()
    return df


def render_interactive_checklist(
    db_path: str | Path,
    process_id: str,
    steps: pd.DataFrame,
    session_id: str,
) -> None:
    import streamlit as st

    if steps.empty:
        st.info("Quy trình này chưa có bước thao tác.")
        return

    df = steps[steps["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        st.info("Quy trình này chưa có checklist chi tiết.")
        return

    def sort_key(value: str) -> tuple[int, str]:
        try:
            return (0, f"{int(float(value)):06d}")
        except Exception:
            return (1, str(value))

    df["_sort"] = df["step_no"].astype(str).map(sort_key)
    df = df.sort_values("_sort").drop(columns=["_sort"])
    states = get_step_states(db_path, session_id)

    total = len(df)
    done = sum(1 for _, row in df.iterrows() if states.get(str(row.get("step_no", "")), {}).get("checked"))
    st.progress(done / total if total else 0, text=f"Đã hoàn thành {done}/{total} bước")

    for _, row in df.iterrows():
        step_no = str(row.get("step_no", "")).strip() or "-"
        title = str(row.get("step_title") or row.get("onebss_action") or row.get("detail") or "Thao tác").strip()
        action = str(row.get("onebss_action", "")).strip()
        detail = str(row.get("detail", "")).strip()
        note = str(row.get("note", "")).strip()

        state = states.get(step_no, {"checked": False, "note": ""})
        with st.container(border=True):
            checked = st.checkbox(
                f"Bước {step_no}: {title}",
                value=bool(state.get("checked", False)),
                key=f"checked_{session_id}_{step_no}",
            )
            if action:
                st.markdown(f"**Thao tác:** {action}")
            if detail:
                st.write(detail)
            if note:
                st.caption(f"Ghi chú từ tài liệu: {note}")
            user_note = st.text_area(
                "Ghi chú khi làm bước này",
                value=str(state.get("note", "")),
                key=f"note_{session_id}_{step_no}",
                height=80,
            )
            save_step_state(db_path, session_id, process_id, step_no, checked, user_note)
