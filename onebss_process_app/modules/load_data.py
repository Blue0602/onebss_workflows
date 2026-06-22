from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

import pandas as pd


EXPECTED_SHEETS = {
    "processes": "Danh sách quy trình/công việc chính",
    "steps_checklist": "Checklist thao tác từng bước",
    "required_inputs": "Dữ liệu cần chuẩn bị",
    "notes_rules": "Ghi chú, điều kiện, cảnh báo",
    "search_aliases": "Từ khóa tìm kiếm theo cách nói thực tế",
    "raw_extract": "Dữ liệu bóc tách thô để đối chiếu",
}


PROCESS_COLS = {
    "process_id": ["process_id", "id", "workflow_id", "ma_quy_trinh", "mã quy trình"],
    "process_name": ["process_name", "process_name_doc", "workflow_name", "name", "ten_quy_trinh", "tên quy trình", "cong_viec", "công việc"],
    "business_name": ["business_name", "business_name_app", "ten_doi_thuong", "ten_thuc_te", "tinh_huong", "tên đời thường", "tình huống"],
    "group": ["group", "workflow_group", "nhom", "nhóm", "nhom_nghiep_vu", "nhóm nghiệp vụ"],
    "onebss_path": ["onebss_path", "path", "duong_dan", "đường dẫn", "menu", "đường dẫn onebss"],
    "page_start": ["page_start", "source_page_start", "trang_bat_dau", "trang bắt đầu", "page"],
    "page_end": ["page_end", "source_page_end", "trang_ket_thuc", "trang kết thúc"],
    "priority": ["priority", "muc_do", "mức độ", "do_uu_tien", "độ ưu tiên"],
    "status": ["status", "trang_thai", "trạng thái"],
    "step_count": ["step_count", "step_count_generated", "so_buoc", "số bước", "count_steps"],
    "has_sub_process": ["has_sub_process", "co_quy_trinh_con", "có quy trình con"],
    "description": ["description", "toc_note", "subprocess_list", "mo_ta", "mô tả", "purpose", "muc_dich", "mục đích"],
}


STEP_COLS = {
    "process_id": ["process_id", "workflow_id", "id", "ma_quy_trinh", "mã quy trình"],
    "step_no": ["step_no", "step", "buoc", "bước", "stt", "order"],
    "step_title": ["step_title", "title", "ten_buoc", "tên bước", "noi_dung_buoc", "nội dung bước"],
    "onebss_action": ["onebss_action", "field_or_object", "action", "thao_tac", "thao tác", "hanh_dong", "hành động"],
    "detail": ["detail", "action_detail", "details", "noi_dung", "nội dung", "mo_ta", "mô tả", "description"],
    "required": ["required", "bat_buoc", "bắt buộc", "is_required"],
    "note": ["note", "ghi_chu", "ghi chú", "notes"],
    "page": ["page", "source_page_estimate", "trang", "page_no", "số trang"],
}


INPUT_COLS = {
    "process_id": ["process_id", "workflow_id", "ma_quy_trinh", "mã quy trình"],
    "field_name": ["field_name", "field", "truong", "trường", "ten_truong", "tên trường"],
    "required": ["required", "required_level", "bat_buoc", "bắt buộc", "is_required"],
    "description": ["description", "instruction_from_doc", "mo_ta", "mô tả", "noi_dung", "nội dung"],
    "example": ["example", "option_values", "vi_du", "ví dụ", "sample"],
    "page": ["page", "source_page_estimate", "trang", "page_no", "số trang"],
}


NOTE_COLS = {
    "process_id": ["process_id", "workflow_id", "ma_quy_trinh", "mã quy trình"],
    "note_type": ["note_type", "type", "loai", "loại", "nhom_ghi_chu", "nhóm ghi chú"],
    "content": ["content", "noi_dung", "nội dung", "note", "ghi_chu", "ghi chú"],
    "solution": ["solution", "cach_xu_ly", "cách xử lý", "xu_ly", "xử lý"],
    "page": ["page", "source_page_estimate", "trang", "page_no", "số trang"],
}


ALIAS_COLS = {
    "process_id": ["process_id", "workflow_id", "ma_quy_trinh", "mã quy trình"],
    "alias": ["alias", "search_aliases", "keyword", "tu_khoa", "từ khóa", "search_text", "tu_khoa_tim_kiem"],
    "alias_type": ["alias_type", "type", "loai", "loại", "keyword_type"],
}


@dataclass
class WorkbookData:
    processes: pd.DataFrame
    steps: pd.DataFrame
    required_inputs: pd.DataFrame
    notes: pd.DataFrame
    aliases: pd.DataFrame
    raw_extract: pd.DataFrame
    sheet_status: pd.DataFrame


def safe_text(value: Any) -> str:
    if value is None:
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_header(text: str) -> str:
    text = safe_text(text).lower()
    text = re.sub(r"\s+", "_", text)
    text = text.replace("đ", "d")
    text = re.sub(r"[^a-z0-9_]+", "", text)
    return text


def _read_sheet(excel: str | Path | BinaryIO | bytes, sheet_name: str) -> pd.DataFrame:
    try:
        df = pd.read_excel(excel, sheet_name=sheet_name, dtype=str, engine="openpyxl")
    except ValueError:
        return pd.DataFrame()
    except Exception:
        return pd.DataFrame()

    df = df.dropna(how="all")
    df.columns = [safe_text(c) for c in df.columns]
    return df


def _standardize_columns(df: pd.DataFrame, mapping: dict[str, list[str]]) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=list(mapping.keys()))

    normalized_to_original = {normalize_header(col): col for col in df.columns}
    rename_map: dict[str, str] = {}

    for target_col, candidates in mapping.items():
        for candidate in candidates:
            key = normalize_header(candidate)
            if key in normalized_to_original:
                rename_map[normalized_to_original[key]] = target_col
                break

    out = df.rename(columns=rename_map).copy()

    for target_col in mapping.keys():
        if target_col not in out.columns:
            out[target_col] = ""

    # Keep target columns first, then any extra columns for audit.
    ordered = list(mapping.keys()) + [c for c in out.columns if c not in mapping.keys()]
    out = out[ordered]
    out = out.fillna("")

    for col in out.columns:
        out[col] = out[col].map(safe_text)

    return out



def normalize_process_id(value: Any, fallback: str = "") -> str:
    text = safe_text(value)
    text = text.lower().replace("đ", "d")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or fallback


def _normalize_process_id_column(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "process_id" not in df.columns:
        return df
    df = df.copy()
    df["process_id"] = [normalize_process_id(v, f"process_{i + 1}") for i, v in enumerate(df["process_id"].tolist())]
    return df

def _ensure_process_ids(processes: pd.DataFrame) -> pd.DataFrame:
    if processes.empty:
        return processes

    seen: set[str] = set()
    ids: list[str] = []
    for idx, row in processes.iterrows():
        base = safe_text(row.get("process_id"))
        if not base:
            base = normalize_process_id(row.get("process_name"), f"process_{idx + 1}")
        base = normalize_process_id(base, f"process_{idx + 1}")
        candidate = base
        n = 2
        while candidate in seen:
            candidate = f"{base}_{n}"
            n += 1
        seen.add(candidate)
        ids.append(candidate)
    processes["process_id"] = ids
    return processes


def _attach_missing_step_counts(processes: pd.DataFrame, steps: pd.DataFrame) -> pd.DataFrame:
    if processes.empty:
        return processes
    if steps.empty or "process_id" not in steps.columns:
        return processes

    counts = steps.groupby("process_id")["step_no"].count().to_dict()
    processes["computed_step_count"] = processes["process_id"].map(lambda x: counts.get(x, 0))
    if "step_count" not in processes.columns:
        processes["step_count"] = processes["computed_step_count"].astype(str)
    else:
        processes["step_count"] = processes.apply(
            lambda r: r["step_count"] if safe_text(r.get("step_count")) else str(r.get("computed_step_count", "")),
            axis=1,
        )
    return processes


def load_workbook_data(excel_source: str | Path | BinaryIO | bytes) -> WorkbookData:
    """Load and normalize OneBSS workbook data.

    The function tolerates missing sheets/columns. It returns empty dataframes
    with standard columns so the Streamlit app can still run.
    """
    sheet_names = list(EXPECTED_SHEETS.keys())
    frames = {sheet: _read_sheet(excel_source, sheet) for sheet in sheet_names}

    processes = _standardize_columns(frames["processes"], PROCESS_COLS)
    processes = _ensure_process_ids(processes)

    steps = _normalize_process_id_column(_standardize_columns(frames["steps_checklist"], STEP_COLS))
    required_inputs = _normalize_process_id_column(_standardize_columns(frames["required_inputs"], INPUT_COLS))
    notes = _normalize_process_id_column(_standardize_columns(frames["notes_rules"], NOTE_COLS))
    aliases = _normalize_process_id_column(_standardize_columns(frames["search_aliases"], ALIAS_COLS))
    raw_extract = frames["raw_extract"].fillna("") if not frames["raw_extract"].empty else pd.DataFrame()

    processes = _attach_missing_step_counts(processes, steps)

    status_rows = []
    for sheet, desc in EXPECTED_SHEETS.items():
        df = frames[sheet]
        status_rows.append(
            {
                "sheet": sheet,
                "description": desc,
                "status": "Có dữ liệu" if not df.empty else "Thiếu hoặc rỗng",
                "rows": len(df),
                "columns": len(df.columns) if not df.empty else 0,
            }
        )
    sheet_status = pd.DataFrame(status_rows)

    return WorkbookData(
        processes=processes,
        steps=steps,
        required_inputs=required_inputs,
        notes=notes,
        aliases=aliases,
        raw_extract=raw_extract,
        sheet_status=sheet_status,
    )


def load_config(config_path: str | Path = "config/app_config.yaml") -> dict[str, Any]:
    default_config: dict[str, Any] = {
        "app": {
            "title": "OneBSS Process App",
            "subtitle": "Sổ tay quy trình thao tác OneBSS",
            "version": "1.0.0",
            "page_icon": "📘",
        },
        "paths": {
            "excel_file": "data/onebss_workflows.xlsx",
            "sqlite_db": "data/onebss_app.db",
            "screenshots_dir": "assets/screenshots",
        },
        "ui": {"rows_per_table": 200, "show_raw_reference": True},
    }

    try:
        import yaml
    except Exception:
        return default_config

    path = Path(config_path)
    if not path.exists():
        return default_config

    try:
        with path.open("r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
    except Exception:
        return default_config

    def deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
        for key, value in extra.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                deep_merge(base[key], value)
            else:
                base[key] = value
        return base

    return deep_merge(default_config, loaded)


def ensure_data_directories(config: dict[str, Any]) -> None:
    excel_path = Path(config.get("paths", {}).get("excel_file", "data/onebss_workflows.xlsx"))
    db_path = Path(config.get("paths", {}).get("sqlite_db", "data/onebss_app.db"))
    screenshots = Path(config.get("paths", {}).get("screenshots_dir", "assets/screenshots"))

    excel_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    screenshots.mkdir(parents=True, exist_ok=True)


def excel_source_exists(path: str | Path) -> bool:
    return Path(path).exists() and Path(path).is_file()
