from __future__ import annotations

import re
import unicodedata
from typing import Iterable

import pandas as pd


def normalize_text(text: object) -> str:
    """Lowercase, remove Vietnamese accents, normalize whitespace."""
    if text is None:
        return ""
    text = str(text).strip().lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d")
    text = re.sub(r"[^a-z0-9\s_/\-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_tokens(query: str) -> list[str]:
    query = normalize_text(query)
    return [token for token in query.split(" ") if token]


def build_alias_map(aliases: pd.DataFrame) -> dict[str, list[str]]:
    if aliases.empty or "process_id" not in aliases.columns or "alias" not in aliases.columns:
        return {}
    out: dict[str, list[str]] = {}
    for _, row in aliases.iterrows():
        pid = str(row.get("process_id", "")).strip()
        alias = str(row.get("alias", "")).strip()
        if not pid or not alias:
            continue
        out.setdefault(pid, []).append(alias)
    return out


def _combined_process_text(row: pd.Series, alias_map: dict[str, list[str]]) -> str:
    pid = str(row.get("process_id", ""))
    pieces = [
        row.get("process_id", ""),
        row.get("process_name", ""),
        row.get("business_name", ""),
        row.get("group", ""),
        row.get("onebss_path", ""),
        row.get("priority", ""),
        row.get("status", ""),
        row.get("description", ""),
        " ".join(alias_map.get(pid, [])),
    ]
    return normalize_text(" ".join(str(p) for p in pieces if p is not None))


def score_process(row: pd.Series, query: str, alias_map: dict[str, list[str]]) -> int:
    query_norm = normalize_text(query)
    if not query_norm:
        return 1

    text = _combined_process_text(row, alias_map)
    tokens = split_tokens(query_norm)
    score = 0

    if query_norm in text:
        score += 100

    for token in tokens:
        if token in text:
            score += 10

    # Prioritize name and business name fields.
    name_text = normalize_text(f"{row.get('process_name', '')} {row.get('business_name', '')}")
    if query_norm in name_text:
        score += 80
    for token in tokens:
        if token in name_text:
            score += 20

    # Prioritize alias exact hits.
    pid = str(row.get("process_id", ""))
    alias_text = normalize_text(" ".join(alias_map.get(pid, [])))
    if query_norm and query_norm in alias_text:
        score += 120

    return score


def filter_processes(
    processes: pd.DataFrame,
    aliases: pd.DataFrame,
    query: str = "",
    group: str = "Tất cả",
    priority: str = "Tất cả",
    status: str = "Tất cả",
) -> pd.DataFrame:
    if processes.empty:
        return processes

    df = processes.copy()

    if group and group != "Tất cả" and "group" in df.columns:
        df = df[df["group"].fillna("").astype(str).str.contains(group, case=False, na=False)]

    if priority and priority != "Tất cả" and "priority" in df.columns:
        df = df[df["priority"].fillna("").astype(str).str.contains(priority, case=False, na=False)]

    if status and status != "Tất cả" and "status" in df.columns:
        df = df[df["status"].fillna("").astype(str).str.contains(status, case=False, na=False)]

    alias_map = build_alias_map(aliases)
    if query.strip():
        df["_score"] = df.apply(lambda row: score_process(row, query, alias_map), axis=1)
        df = df[df["_score"] > 0].sort_values(["_score", "process_name"], ascending=[False, True])
    else:
        df["_score"] = 1
        if "process_name" in df.columns:
            df = df.sort_values("process_name")

    return df


def get_process_options(processes: pd.DataFrame) -> list[tuple[str, str]]:
    if processes.empty:
        return []

    options: list[tuple[str, str]] = []
    for _, row in processes.iterrows():
        pid = str(row.get("process_id", "")).strip()
        name = str(row.get("business_name") or row.get("process_name") or pid).strip()
        system_name = str(row.get("process_name", "")).strip()
        label = name
        if system_name and system_name != name:
            label = f"{name} — {system_name}"
        options.append((pid, label))
    return options


def select_process(processes: pd.DataFrame, process_id: str) -> pd.Series | None:
    if processes.empty or not process_id:
        return None
    rows = processes[processes["process_id"].astype(str) == str(process_id)]
    if rows.empty:
        return None
    return rows.iloc[0]
