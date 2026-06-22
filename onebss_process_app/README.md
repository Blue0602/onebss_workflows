# OneBSS Process App

App Streamlit dùng để hiển thị danh sách quy trình OneBSS, tìm kiếm theo tình huống thực tế, xem đường dẫn thao tác, dữ liệu cần chuẩn bị, checklist từng bước và lưu tiến độ xử lý.

## Cách dùng nhanh

1. Cài Python 3.10+.
2. Mở terminal tại thư mục `onebss_process_app`.
3. Cài thư viện:

```bash
pip install -r requirements.txt
```

4. Chép file `onebss_workflows.xlsx` vào thư mục:

```text
data/onebss_workflows.xlsx
```

5. Chạy app:

```bash
streamlit run app.py
```

## Cấu trúc chính

```text
onebss_process_app/
├── app.py
├── data/
│   ├── onebss_workflows.xlsx      # Bạn tự chép file này vào
│   └── onebss_app.db              # App dùng để lưu checklist/ghi chú
├── modules/
│   ├── load_data.py
│   ├── search.py
│   ├── workflow_view.py
│   └── checklist.py
├── assets/
│   └── screenshots/
└── config/
    └── app_config.yaml
```

## Sheet Excel app đang đọc

- `processes`
- `steps_checklist`
- `required_inputs`
- `notes_rules`
- `search_aliases`
- `raw_extract` nếu có

App được viết để chịu lỗi tốt: nếu thiếu một sheet hoặc thiếu một vài cột, app vẫn chạy và báo phần dữ liệu còn thiếu.
