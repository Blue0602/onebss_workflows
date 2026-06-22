from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from modules.checklist import (
    add_user_note,
    create_session,
    init_db,
    list_sessions,
    list_user_notes,
    render_interactive_checklist,
    update_session,
)
from modules.load_data import (
    WorkbookData,
    ensure_data_directories,
    excel_source_exists,
    load_config,
    load_workbook_data,
)
from modules.search import filter_processes, get_process_options, select_process
from modules.workflow_view import render_dashboard, render_header, render_process_detail


@st.cache_data(show_spinner="Đang đọc file quy trình OneBSS...")
def cached_load_by_path(path: str, mtime: float) -> WorkbookData:
    return load_workbook_data(path)


@st.cache_data(show_spinner="Đang đọc file Excel đã upload...")
def cached_load_by_bytes(file_bytes: bytes) -> WorkbookData:
    from io import BytesIO

    return load_workbook_data(BytesIO(file_bytes))


def get_data(config: dict) -> WorkbookData | None:
    excel_path = Path(config["paths"]["excel_file"])

    if excel_source_exists(excel_path):
        return cached_load_by_path(str(excel_path), excel_path.stat().st_mtime)

    st.warning(
        "Chưa tìm thấy file `data/onebss_workflows.xlsx`. "
        "Bạn có thể chép file vào thư mục `data/` hoặc upload tạm ở bên dưới."
    )
    uploaded = st.file_uploader("Upload onebss_workflows.xlsx", type=["xlsx"])
    if uploaded is not None:
        return cached_load_by_bytes(uploaded.getvalue())

    return None


def make_process_selector(processes: pd.DataFrame, label: str = "Chọn quy trình") -> str | None:
    options = get_process_options(processes)
    if not options:
        st.info("Chưa có quy trình để chọn.")
        return None

    labels = [label for _, label in options]
    label_to_id = {label: pid for pid, label in options}
    selected_label = st.selectbox(label, labels)
    return label_to_id.get(selected_label)


def page_dashboard(data: WorkbookData) -> None:
    render_header("Dashboard", "Tổng quan dữ liệu quy trình OneBSS")
    render_dashboard(data.processes, data.steps, data.required_inputs, data.notes, data.sheet_status)


def page_process_list(data: WorkbookData) -> None:
    render_header("Danh sách quy trình", "Tìm kiếm theo tên nghiệp vụ, tình huống thực tế hoặc đường dẫn OneBSS")

    col1, col2 = st.columns([2, 1])
    with col1:
        query = st.text_input("Tìm kiếm", placeholder="Ví dụ: gia hạn, tra cứu nợ, mở máy, khóa máy, đổi thông tin")
    with col2:
        group_values = ["Tất cả"] + sorted(
            [g for g in data.processes.get("group", pd.Series(dtype=str)).dropna().astype(str).unique().tolist() if g.strip()]
        )
        group = st.selectbox("Nhóm nghiệp vụ", group_values)

    col3, col4 = st.columns(2)
    with col3:
        priority_values = ["Tất cả"] + sorted(
            [p for p in data.processes.get("priority", pd.Series(dtype=str)).dropna().astype(str).unique().tolist() if p.strip()]
        )
        priority = st.selectbox("Mức độ", priority_values)
    with col4:
        status_values = ["Tất cả"] + sorted(
            [s for s in data.processes.get("status", pd.Series(dtype=str)).dropna().astype(str).unique().tolist() if s.strip()]
        )
        status = st.selectbox("Trạng thái", status_values)

    result = filter_processes(data.processes, data.aliases, query=query, group=group, priority=priority, status=status)
    st.caption(f"Tìm thấy {len(result)} quy trình")

    display_cols = [
        c
        for c in ["process_id", "business_name", "process_name", "group", "onebss_path", "step_count", "priority", "status"]
        if c in result.columns
    ]
    st.dataframe(result[display_cols], hide_index=True, use_container_width=True, height=500)

    st.markdown("### Xem nhanh quy trình")
    selected_id = make_process_selector(result, "Chọn một quy trình từ kết quả tìm kiếm")
    if selected_id:
        row = select_process(data.processes, selected_id)
        if row is not None:
            render_process_detail(
                row,
                data.steps,
                data.required_inputs,
                data.notes,
                data.aliases,
                data.raw_extract,
                show_raw=False,
            )


def page_process_detail(data: WorkbookData, show_raw: bool) -> None:
    render_header("Chi tiết quy trình", "Xem đường dẫn, dữ liệu cần chuẩn bị, checklist và ghi chú")

    selected_id = make_process_selector(data.processes)
    if not selected_id:
        return

    row = select_process(data.processes, selected_id)
    if row is None:
        st.error("Không tìm thấy quy trình đã chọn.")
        return

    render_process_detail(
        row,
        data.steps,
        data.required_inputs,
        data.notes,
        data.aliases,
        data.raw_extract,
        show_raw=show_raw,
    )


def page_checklist(data: WorkbookData, config: dict) -> None:
    render_header("Checklist làm việc", "Tạo phiên làm việc, tick từng bước và lưu ghi chú thực tế")
    db_path = config["paths"]["sqlite_db"]

    selected_id = make_process_selector(data.processes, "Chọn quy trình cần làm")
    if not selected_id:
        return

    row = select_process(data.processes, selected_id)
    if row is not None:
        st.markdown(f"**Quy trình:** {row.get('business_name') or row.get('process_name')}")
        st.caption(f"Đường dẫn OneBSS: {row.get('onebss_path', '')}")

    st.markdown("### Phiên làm việc")
    sessions = list_sessions(db_path, selected_id)

    col1, col2 = st.columns([2, 1])
    with col1:
        user_name = st.text_input("Người thực hiện", placeholder="Nhập tên nếu muốn lưu theo người làm")
    with col2:
        if st.button("Tạo phiên mới", type="primary", use_container_width=True):
            new_session_id = create_session(db_path, selected_id, user_name)
            st.session_state["active_session_id"] = new_session_id
            st.success("Đã tạo phiên làm việc mới.")
            st.rerun()

    if sessions.empty and "active_session_id" not in st.session_state:
        st.info("Chưa có phiên làm việc. Bấm **Tạo phiên mới** để bắt đầu tick checklist.")
        return

    session_options = []
    if not sessions.empty:
        for _, s in sessions.iterrows():
            label = f"{s['created_at']} | {s.get('user_name', '') or 'Không tên'} | {s.get('status', '')}"
            session_options.append((s["session_id"], label))

    active = st.session_state.get("active_session_id")
    if session_options:
        labels = [label for _, label in session_options]
        label_to_id = {label: sid for sid, label in session_options}
        default_index = 0
        if active:
            for i, (sid, _) in enumerate(session_options):
                if sid == active:
                    default_index = i
                    break
        selected_label = st.selectbox("Chọn phiên đã lưu", labels, index=default_index)
        session_id = label_to_id[selected_label]
        st.session_state["active_session_id"] = session_id
    else:
        session_id = active

    if not session_id:
        return

    status_options = config.get("checklist_statuses", ["Chưa làm", "Đang làm", "Đã hoàn thành", "Gặp lỗi"])
    status = st.selectbox("Trạng thái phiên", status_options, index=1 if "Đang làm" in status_options else 0)
    overall_note = st.text_area("Ghi chú chung cho phiên làm việc", height=80)
    if st.button("Lưu trạng thái phiên", use_container_width=True):
        update_session(db_path, session_id, status, overall_note)
        st.success("Đã lưu trạng thái phiên.")

    st.markdown("### Tick checklist")
    render_interactive_checklist(db_path, selected_id, data.steps, session_id)


def page_notes(data: WorkbookData, config: dict) -> None:
    render_header("Ghi chú thực tế", "Lưu kinh nghiệm ngoài tài liệu khi thao tác OneBSS")
    db_path = config["paths"]["sqlite_db"]

    selected_id = make_process_selector(data.processes, "Chọn quy trình để xem/thêm ghi chú")
    if not selected_id:
        return

    with st.form("add_user_note_form"):
        title = st.text_input("Tiêu đề ghi chú", placeholder="Ví dụ: Lỗi thường gặp khi chọn hiệu lực")
        note = st.text_area("Nội dung ghi chú", height=120)
        submitted = st.form_submit_button("Lưu ghi chú")
        if submitted:
            if note.strip():
                add_user_note(db_path, selected_id, title, note)
                st.success("Đã lưu ghi chú.")
            else:
                st.warning("Vui lòng nhập nội dung ghi chú.")

    st.markdown("### Ghi chú đã lưu")
    notes = list_user_notes(db_path, selected_id)
    if notes.empty:
        st.info("Chưa có ghi chú thực tế cho quy trình này.")
    else:
        st.dataframe(notes[["title", "note", "created_at"]], hide_index=True, use_container_width=True)


def page_admin(data: WorkbookData, config: dict) -> None:
    render_header("Quản trị dữ liệu", "Kiểm tra file nguồn, sheet và trạng thái database")
    excel_path = Path(config["paths"]["excel_file"])
    db_path = Path(config["paths"]["sqlite_db"])

    st.markdown("### Đường dẫn cấu hình")
    st.code(f"Excel: {excel_path}\nSQLite: {db_path}", language="text")

    col1, col2 = st.columns(2)
    col1.metric("File Excel", "Có" if excel_path.exists() else "Chưa có")
    col2.metric("Database", "Có" if db_path.exists() else "Chưa có")

    st.markdown("### Trạng thái sheet")
    st.dataframe(data.sheet_status, hide_index=True, use_container_width=True)

    if st.button("Xóa cache và đọc lại file Excel", use_container_width=True):
        st.cache_data.clear()
        st.success("Đã xóa cache. App sẽ đọc lại file khi tải trang.")
        st.rerun()

    st.markdown("### Hướng dẫn cập nhật quy trình")
    st.info(
        "Sửa nội dung trong `data/onebss_workflows.xlsx`, giữ nguyên tên sheet/cột càng nhiều càng tốt. "
        "Sau đó bấm **Xóa cache và đọc lại file Excel** để app nạp dữ liệu mới."
    )


def main() -> None:
    config = load_config()
    ensure_data_directories(config)
    init_db(config["paths"]["sqlite_db"])

    app_title = config.get("app", {}).get("title", "OneBSS Process App")
    page_icon = config.get("app", {}).get("page_icon", "📘")
    st.set_page_config(page_title=app_title, page_icon=page_icon, layout="wide")

    st.sidebar.title("📘 OneBSS")
    st.sidebar.caption(config.get("app", {}).get("subtitle", "Sổ tay quy trình"))

    page = st.sidebar.radio(
        "Chức năng",
        [
            "Dashboard",
            "Danh sách quy trình",
            "Chi tiết quy trình",
            "Checklist làm việc",
            "Ghi chú thực tế",
            "Quản trị dữ liệu",
        ],
    )

    data = get_data(config)
    if data is None:
        st.title("OneBSS Process App")
        st.info(
            "Để dùng app, hãy đặt file `onebss_workflows.xlsx` vào thư mục `data/` "
            "hoặc upload tạm bằng ô upload ở trên."
        )
        return

    show_raw = bool(config.get("ui", {}).get("show_raw_reference", True))

    if page == "Dashboard":
        page_dashboard(data)
    elif page == "Danh sách quy trình":
        page_process_list(data)
    elif page == "Chi tiết quy trình":
        page_process_detail(data, show_raw=show_raw)
    elif page == "Checklist làm việc":
        page_checklist(data, config)
    elif page == "Ghi chú thực tế":
        page_notes(data, config)
    elif page == "Quản trị dữ liệu":
        page_admin(data, config)


if __name__ == "__main__":
    main()
