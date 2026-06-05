import tempfile
import unittest
from pathlib import Path

from backend.health_helper.background import BackgroundWorker
from backend.health_helper.storage import DocumentStore


class BackgroundWorkerTests(unittest.TestCase):
    def test_parse_document_job_updates_uploaded_document(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text(
                "Общий анализ крови\nГемоглобин 145 г/л 130-170\nЛейкоциты 7.0 10^9/л 4.0-9.0\n",
                encoding="utf-8",
            )
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            document = store.add_uploaded_document(metadata)
            store.enqueue_job("parse_document", document["id"])

            worker = BackgroundWorker(store)
            did_work = worker.run_once()
            updated = store.get_document(document["id"])
            jobs = store.list_jobs()

            self.assertTrue(did_work)
            self.assertIsNotNone(updated)
            self.assertEqual(updated["status"], "parsed")
            self.assertEqual(updated["analysis"]["folder_label"], "Анализы")
            self.assertGreaterEqual(len(updated["analysis"]["observations"]), 2)
            self.assertEqual(jobs[0]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
