import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.health_helper.parser import (
    analyze_text,
    classify_document,
    extract_document_date,
    extract_observations,
    extract_text,
)


class ParserTests(unittest.TestCase):
    def test_classifies_lab_result_from_common_keywords(self) -> None:
        document_type, confidence, reasons = classify_document(
            "Общий анализ крови\nГемоглобин 145 г/л 130-170\nЛейкоциты 11.2 10^9/л 4.0-9.0",
            "analysis.txt",
        )

        self.assertEqual(document_type, "lab_result")
        self.assertGreaterEqual(confidence, 0.65)
        self.assertTrue(reasons)

    def test_adds_folder_metadata_to_analysis(self) -> None:
        result = analyze_text("МРТ головного мозга\nЗаключение: без очаговых изменений.", "mri.txt")

        self.assertEqual(result["document_type"], "mri_report")
        self.assertEqual(result["folder_key"], "mri")
        self.assertEqual(result["folder_label"], "МРТ")

    def test_extracts_document_date_from_filename_and_russian_month(self) -> None:
        file_date, precision = extract_document_date("", "25.04.2026_Общий анализ крови.pdf")
        text_date, text_precision = extract_document_date("Скан 21 июля 2025 г., страница 1", "scan.jpg")

        self.assertEqual(file_date, "2026-04-25")
        self.assertEqual(precision, "day")
        self.assertEqual(text_date, "2025-07-21")
        self.assertEqual(text_precision, "day")

    def test_ignores_patient_birth_date_when_extracting_document_date(self) -> None:
        document_date, precision = extract_document_date(
            "Дата рождения: 11.10.1975\nДата взятия материала: 25.04.2026",
            "analysis.pdf",
        )

        self.assertEqual(document_date, "2026-04-25")
        self.assertEqual(precision, "day")

    def test_classifies_archive_specific_folders(self) -> None:
        document_type, confidence, _ = classify_document("", "БП/офтальмолог/заключение.pdf")
        guidance_type, _, _ = classify_document("", "БП/Памятки и методички/Гимнастика.docx")

        self.assertEqual(document_type, "ophthalmology_report")
        self.assertGreaterEqual(confidence, 0.8)
        self.assertEqual(guidance_type, "patient_guidance")

    def test_does_not_extract_lab_observations_from_non_lab_documents(self) -> None:
        result = analyze_text("МРТ головного мозга\nГипофиз высота 4 мм.", "БП/МРТ/report.pdf")

        self.assertEqual(result["document_type"], "mri_report")
        self.assertEqual(result["observations"], [])

    def test_extracts_observations_and_flags_reference_ranges(self) -> None:
        observations = extract_observations(
            "Гемоглобин 145 г/л 130-170\n"
            "Лейкоциты 11.2 10^9/л 4.0-9.0\n"
            "Глюкоза 4.8 ммоль/л 3.9-5.5\n"
        )

        by_name = {item.name: item for item in observations}

        self.assertEqual(by_name["Гемоглобин"].abnormal_flag, "normal")
        self.assertEqual(by_name["Лейкоциты"].abnormal_flag, "high")
        self.assertEqual(by_name["Глюкоза"].unit, "ммоль/л")

    def test_analysis_marks_image_pending_ocr_as_needs_review(self) -> None:
        result = analyze_text(
            "",
            "photo.jpg",
            "image_pending_ocr",
            ["OCR для фото будет подключен следующим этапом."],
        )

        self.assertIs(result["needs_user_review"], True)
        self.assertEqual(result["document_type"], "unknown")
        self.assertTrue(result["warnings"])

    def test_image_without_local_ocr_engine_is_saved_for_review(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            image_path = Path(tmp_dir) / "scan.jpg"
            image_path.write_bytes(b"not a real image")

            text, method, warnings = extract_text(image_path, "image/jpeg")

        self.assertEqual(text, "")
        self.assertIn(method, {"image_pending_ocr", "image_ocr"})
        if method == "image_pending_ocr":
            self.assertTrue(warnings)

    def test_zip_dicom_manifest_is_classified_as_imaging_study(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            archive_path = Path(tmp_dir) / "SIMAKOV A.V. 30.12.2024.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("DICOMDIR", "StudyDate\x0020241230\x00Modality\x00MR")
                archive.writestr("IMAGES/1.2.840.1", "StudyDate\x0020241230\x00")

            text, method, warnings = extract_text(archive_path, "application/zip")
            result = analyze_text(text, archive_path.name, method, warnings)

        self.assertEqual(method, "zip_manifest")
        self.assertEqual(result["document_type"], "imaging_study")
        self.assertEqual(result["folder_label"], "МРТ")
        self.assertEqual(result["document_date"], "2024-12-30")
        self.assertIn("DICOM", text)
        self.assertTrue(result["needs_user_review"])


if __name__ == "__main__":
    unittest.main()
