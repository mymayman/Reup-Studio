import json
from datetime import datetime

CHECKS = ("Hình ảnh và quyền biên tập", "Âm thanh sử dụng", "Khai thác thương mại trên các kênh dự kiến")


def missing(record):
    return [k for k in ("Nguồn / tác giả", "Căn cứ / bằng chứng", *CHECKS) if not record.get(k)]


def save_record(video, record):
    path = video.with_suffix(".json")
    report = {"Video": video.name, "Thời điểm": datetime.now().astimezone().isoformat(),
              "Tự khai": record, "Cần kiểm tra": missing(record)}
    with path.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return path
