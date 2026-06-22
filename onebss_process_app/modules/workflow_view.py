from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st


def _clean(value: Any) -> str:
    if value is None:
        return ""
    value = str(value).strip()
    if value.lower() in {"nan", "none", "nat"}:
        return ""
    return value


def _field(row: pd.Series, name: str, default: str = "") -> str:
    try:
        return _clean(row.get(name, default))
    except Exception:
        return default


def render_header(title: str, subtitle: str = "") -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def render_process_card(row: pd.Series) -> None:
    name = _field(row, "business_name") or _field(row, "process_name") or _field(row, "process_id")
    system_name = _field(row, "process_name")
    group = _field(row, "group") or "Chưa phân nhóm"
    path = _field(row, "onebss_path") or "Chưa có đường dẫn"
    step_count = _field(row, "step_count") or _field(row, "computed_step_count") or "0"
    priority = _field(row, "priority") or "Chưa gắn mức độ"
    status = _field(row, "status") or "Chưa rõ"

    with st.container(border=True):
        st.subheader(name)
        if system_name and system_name != name:
            st.caption(f"Tên trong tài liệu: {system_name}")
        cols = st.columns(4)
        cols[0].metric("Nhóm", group)
        cols[1].metric("Số bước", step_count)
        cols[2].metric("Ưu tiên", priority)
        cols[3].metric("Trạng thái", status)
        st.markdown(f"**Đường dẫn OneBSS:** `{path}`")
        desc = _field(row, "description")
        if desc:
            st.info(desc)


def render_required_inputs(required_inputs: pd.DataFrame, process_id: str) -> None:
    st.markdown("### Dữ liệu cần chuẩn bị")
    if required_inputs.empty:
        st.warning("Chưa có dữ liệu cần chuẩn bị trong sheet `required_inputs`.")
        return

    df = required_inputs[required_inputs["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        st.info("Quy trình này chưa được gắn danh sách dữ liệu cần chuẩn bị.")
        return

    display_cols = [c for c in ["field_name", "required", "description", "example"] if c in df.columns]
    df = df[display_cols].rename(
        columns={
            "field_name": "Trường dữ liệu",
            "required": "Bắt buộc",
            "description": "Mô tả",
            "example": "Ví dụ",
        }
    )
    st.dataframe(df, hide_index=True, use_container_width=True)


def render_steps(steps: pd.DataFrame, process_id: str) -> pd.DataFrame:
    st.markdown("### Checklist thao tác")
    if steps.empty:
        st.warning("Chưa có checklist trong sheet `steps_checklist`.")
        return pd.DataFrame()

    df = steps[steps["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        st.info("Quy trình này chưa có bước thao tác chi tiết.")
        return pd.DataFrame()

    def sort_key(value: str) -> tuple[int, str]:
        value = _clean(value)
        try:
            return (0, f"{int(float(value)):06d}")
        except Exception:
            return (1, value)

    df["_sort"] = df["step_no"].map(sort_key)
    df = df.sort_values("_sort").drop(columns=["_sort"])

    for _, row in df.iterrows():
        step_no = _field(row, "step_no") or "-"
        title = _field(row, "step_title") or _field(row, "onebss_action") or _field(row, "detail") or "Thao tác"
        action = _field(row, "onebss_action")
        detail = _field(row, "detail")
        note = _field(row, "note")
        page = _field(row, "page")

        with st.expander(f"Bước {step_no}: {title}", expanded=False):
            if action:
                st.markdown(f"**Thao tác trên OneBSS:** {action}")
            if detail:
                st.markdown(detail)
            if note:
                st.warning(note)
            if page:
                st.caption(f"Trang tài liệu tham chiếu: {page}")

    return df


def render_notes(notes: pd.DataFrame, process_id: str) -> None:
    st.markdown("### Ghi chú / điều kiện / lỗi thường gặp")
    if notes.empty:
        st.info("Chưa có ghi chú trong sheet `notes_rules`.")
        return

    df = notes[notes["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        st.info("Quy trình này chưa có ghi chú riêng.")
        return

    for _, row in df.iterrows():
        note_type = _field(row, "note_type") or "Ghi chú"
        content = _field(row, "content")
        solution = _field(row, "solution")
        page = _field(row, "page")
        with st.container(border=True):
            st.markdown(f"**{note_type}**")
            if content:
                st.write(content)
            if solution:
                st.success(solution)
            if page:
                st.caption(f"Trang tài liệu tham chiếu: {page}")


def render_aliases(aliases: pd.DataFrame, process_id: str) -> None:
    if aliases.empty:
        return
    df = aliases[aliases["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        return
    alias_values = [str(v).strip() for v in df.get("alias", pd.Series(dtype=str)).tolist() if str(v).strip()]
    if alias_values:
        st.markdown("### Từ khóa tìm kiếm")
        st.caption(", ".join(alias_values[:50]))


def render_raw_reference(raw_extract: pd.DataFrame, process_id: str, max_rows: int = 50) -> None:
    if raw_extract.empty:
        return
    if "process_id" not in raw_extract.columns:
        return
    df = raw_extract[raw_extract["process_id"].astype(str) == str(process_id)].copy()
    if df.empty:
        return
    st.markdown("### Dữ liệu thô đối chiếu")
    st.caption("Dùng phần này để kiểm tra lại nội dung bóc tách từ tài liệu gốc.")
    st.dataframe(df.head(max_rows), hide_index=True, use_container_width=True)


def render_process_detail(
    process_row: pd.Series,
    steps: pd.DataFrame,
    required_inputs: pd.DataFrame,
    notes: pd.DataFrame,
    aliases: pd.DataFrame,
    raw_extract: pd.DataFrame | None = None,
    show_raw: bool = False,
) -> None:
    process_id = _field(process_row, "process_id")
    render_process_card(process_row)
    render_required_inputs(required_inputs, process_id)
    render_steps(steps, process_id)
    render_notes(notes, process_id)
    render_aliases(aliases, process_id)
    if show_raw and raw_extract is not None:
        render_raw_reference(raw_extract, process_id)


def render_dashboard(processes: pd.DataFrame, steps: pd.DataFrame, required_inputs: pd.DataFrame, notes: pd.DataFrame, sheet_status: pd.DataFrame) -> None:
    st.subheader("Tổng quan dữ liệu quy trình")
    cols = st.columns(4)
    cols[0].metric("Quy trình", len(processes))
    cols[1].metric("Dòng checklist", len(steps))
    cols[2].metric("Dữ liệu cần chuẩn bị", len(required_inputs))
    cols[3].metric("Ghi chú / luật", len(notes))

    st.markdown("### Tình trạng sheet Excel")
    st.dataframe(sheet_status, hide_index=True, use_container_width=True)

    if not processes.empty and "group" in processes.columns:
        st.markdown("### Nhóm nghiệp vụ")
        group_count = processes["group"].replace("", "Chưa phân nhóm").value_counts().reset_index()
        group_count.columns = ["Nhóm", "Số quy trình"]
        st.dataframe(group_count, hide_index=True, use_container_width=True)

    if not processes.empty:
        st.markdown("### Danh sách quy trình")
        display_cols = [
            c
            for c in ["process_id", "process_name", "business_name", "group", "onebss_path", "step_count", "priority", "status"]
            if c in processes.columns
        ]
        st.dataframe(processes[display_cols], hide_index=True, use_container_width=True)
