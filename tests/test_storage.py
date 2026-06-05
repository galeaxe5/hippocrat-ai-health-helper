import tempfile
import unittest
import sqlite3
from pathlib import Path

from backend.health_helper.parser import analyze_text
from backend.health_helper.storage import DocumentStore


class StorageTests(unittest.TestCase):
    def test_store_persists_document_status_and_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Общий анализ крови\nГемоглобин 145 г/л 130-170\nЛейкоциты 7.0 10^9/л 4.0-9.0\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )

            self.assertEqual(record["status"], "parsed")
            self.assertEqual(record["analysis"]["folder_label"], "Анализы")

            reviewed = store.mark_reviewed(record["id"])

            self.assertIsNotNone(reviewed)
            self.assertEqual(reviewed["status"], "reviewed")
            self.assertFalse(reviewed["analysis"]["needs_user_review"])

    def test_store_updates_observation_and_recomputes_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )
            observation_id = record["analysis"]["observations"][0]["id"]

            updated = store.update_observation(record["id"], observation_id, {"value": "7.0", "reference_range": "4.0-9.0"})

            self.assertIsNotNone(updated)
            observation = updated["analysis"]["observations"][0]
            self.assertEqual(observation["abnormal_flag"], "normal")
            self.assertTrue(observation["reviewed_by_user"])
            self.assertEqual(updated["status"], "needs_review")
            self.assertTrue(updated["analysis"]["needs_user_review"])

    def test_store_updates_document_date_and_removes_date_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "scan.jpg"
            source.write_bytes(b"image placeholder")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("scan.jpg", source, "image/jpeg")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(
                        "",
                        "scan.jpg",
                        "image_pending_ocr",
                        [
                            "Изображение сохранено. Для OCR нужно установить Tesseract OCR.",
                            "Дата документа не определена автоматически. Для фото/сканов нужна OCR-проверка.",
                        ],
                    ),
                    "safety_note": "Decision-support only.",
                }
            )

            updated = store.update_document_date(record["id"], "2026-04-25", "day")

            self.assertIsNotNone(updated)
            self.assertEqual(updated["analysis"]["document_date"], "2026-04-25")
            self.assertEqual(updated["analysis"]["document_date_precision"], "day")
            self.assertFalse(any("Дата документа не определена" in item for item in updated["analysis"]["warnings"]))

    def test_store_rejects_invalid_document_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Гемоглобин 145 г/л 130-170\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )

            with self.assertRaises(ValueError):
                store.update_document_date(record["id"], "25.04.2026", "day")

    def test_store_updates_document_classification_and_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Гемоглобин 145 г/л 130-170\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )

            updated = store.update_document_classification(record["id"], "mri_report")

            self.assertIsNotNone(updated)
            self.assertEqual(updated["analysis"]["document_type"], "mri_report")
            self.assertEqual(updated["analysis"]["document_type_label"], "Заключение МРТ")
            self.assertEqual(updated["analysis"]["folder_key"], "mri")
            self.assertEqual(updated["analysis"]["folder_label"], "МРТ")
            self.assertEqual(updated["status"], "needs_review")
            self.assertTrue(updated["analysis"]["needs_user_review"])

    def test_store_rejects_invalid_document_classification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Гемоглобин 145 г/л 130-170\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )

            with self.assertRaises(ValueError):
                store.update_document_classification(record["id"], "wrong_type")

    def test_store_resolves_legacy_absolute_path_to_runtime_uploads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.pdf"
            source.write_bytes(b"%PDF-1.7\n%test\n")
            uploads_dir = root / "runtime-uploads"
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=uploads_dir)
            metadata = store.save_document_file("sample.pdf", source, "application/pdf")
            record = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text("", "sample.pdf", "pdf_text_layer"),
                    "safety_note": "Decision-support only.",
                }
            )
            stale_path = root / "old-workspace" / metadata["stored_filename"]

            with sqlite3.connect(root / "health.sqlite3") as conn:
                conn.execute("UPDATE documents SET stored_path = ? WHERE id = ?", (str(stale_path), record["id"]))

            restored = store.get_document(record["id"])

            self.assertIsNotNone(restored)
            self.assertEqual(restored["stored_path"], str(uploads_dir / metadata["stored_filename"]))

    def test_store_persists_treatment_plan_and_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")

            item = store.add_treatment_item(
                {
                    "name": "Витамин D",
                    "dose": "1000 МЕ",
                    "doctor_note": "Контролировать уровень 25(OH)D.",
                    "time": "09:30",
                    "stock": 5,
                }
            )
            note = store.update_treatment_note("После приема записать самочувствие.")
            plan = store.get_treatment_plan()

            self.assertEqual(item["name"], "Витамин D")
            self.assertEqual(item["doctor_note"], "Контролировать уровень 25(OH)D.")
            self.assertEqual(item["time"], "09:30")
            self.assertEqual(item["stock"], 5)
            self.assertEqual(note["note"], "После приема записать самочувствие.")
            self.assertEqual(len(plan["medications"]), 1)
            self.assertEqual(plan["note"], "После приема записать самочувствие.")

    def test_treatment_taken_decrements_stock_only_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            item = store.add_treatment_item({"name": "Препарат", "time": "21:00", "stock": 2})

            taken = store.update_treatment_item(item["id"], {"status": "taken"})
            skipped = store.update_treatment_item(item["id"], {"status": "skipped"})
            taken_again = store.update_treatment_item(item["id"], {"status": "taken"})

            self.assertIsNotNone(taken)
            self.assertIsNotNone(skipped)
            self.assertIsNotNone(taken_again)
            self.assertEqual(taken["stock"], 1)
            self.assertEqual(skipped["stock"], 1)
            self.assertEqual(taken_again["stock"], 1)
            self.assertTrue(taken_again["stock_decremented"])

    def test_store_rejects_invalid_treatment_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")

            with self.assertRaises(ValueError):
                store.add_treatment_item({"name": "Препарат", "time": "25:00"})


if __name__ == "__main__":
    unittest.main()
