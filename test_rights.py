import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from rights import missing, save_record, CHECKS


class Records(unittest.TestCase):
    def test_checklist(self):
        self.assertEqual(len(missing({})), 5)
        item = {"Nguồn / tác giả":"Mỹ", "Căn cứ / bằng chứng":"Tự quay", **dict.fromkeys(CHECKS,True)}
        self.assertFalse(missing(item))
        item[CHECKS[1]] = False
        with TemporaryDirectory() as tmp:
            video = Path(tmp)/"clip.mp4"
            report = save_record(video,item)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["Tự khai"],item)
            self.assertEqual(data["Cần kiểm tra"],[CHECKS[1]])
            with self.assertRaises(FileExistsError):
                save_record(video,item)
