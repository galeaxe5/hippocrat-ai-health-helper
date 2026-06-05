import tempfile
import unittest
from pathlib import Path

from backend.health_helper.assistant import (
    generate_document_assistant_report,
    generate_general_health_assistant_report,
    generate_global_assistant_report,
    generate_selected_documents_assistant_report,
)
from backend.health_helper.lab_interpretation import explain_lab_observations
from backend.health_helper.parser import analyze_text
from backend.health_helper.storage import DocumentStore


class AssistantReportTests(unittest.TestCase):
    def test_report_keeps_medical_safety_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "blood.txt"
            source.write_text("Общий анализ крови\nЛейкоциты 11.2 10^9/л 4.0-9.0\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("blood.txt", source, "text/plain")
            document = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "blood.txt"),
                    "safety_note": "Decision-support only.",
                }
            )

            report = generate_document_assistant_report(document)

            self.assertTrue(report["safety_boundaries"]["no_diagnosis"])
            self.assertTrue(report["safety_boundaries"]["no_prescribing"])
            self.assertIn("не диагноз", " ".join(report["limitations"]).lower())
            self.assertIn("Что может объяснять", report["sections"]["doctor_questions"][0])

    def test_store_persists_assistant_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Гемоглобин 145 г/л 130-170\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            document = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )
            report = generate_document_assistant_report(document, "Что важно спросить у врача?")

            saved = store.save_assistant_report(document["id"], report)
            reports = store.list_assistant_reports(document["id"])

            self.assertIsNotNone(saved)
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["report"]["question"], "Что важно спросить у врача?")

    def test_store_persists_thread_and_messages_with_observation_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            source = root / "sample.txt"
            source.write_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", encoding="utf-8")
            store = DocumentStore(db_path=root / "health.sqlite3", uploads_dir=root / "uploads")
            metadata = store.save_document_file("sample.txt", source, "text/plain")
            document = store.add_record(
                {
                    **metadata,
                    "analysis": analyze_text(source.read_text(encoding="utf-8"), "sample.txt"),
                    "safety_note": "Decision-support only.",
                }
            )
            observation_id = document["analysis"]["observations"][0]["id"]

            thread = store.create_assistant_thread(document["id"], observation_id)
            user_message = store.add_assistant_message(thread["id"], "user", "Что спросить про лейкоциты?")
            report = generate_document_assistant_report(document, "Что спросить про лейкоциты?")
            saved_report = store.save_assistant_report(document["id"], report)
            assistant_message = store.add_assistant_message(
                thread["id"],
                "assistant",
                report["sections"]["short"],
                report_id=saved_report["id"],
            )
            threads = store.list_assistant_threads(document["id"])

            self.assertIsNotNone(thread)
            self.assertIsNotNone(user_message)
            self.assertIsNotNone(assistant_message)
            self.assertEqual(threads[0]["observation_id"], observation_id)
            self.assertEqual([item["role"] for item in threads[0]["messages"]], ["user", "assistant"])

    def test_follow_up_question_creates_safe_question_response(self) -> None:
        document = {
            "id": "doc_test",
            "original_filename": "blood.txt",
            "status": "parsed",
            "analysis": analyze_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", "blood.txt"),
        }

        report = generate_document_assistant_report(document, "Что спросить у врача про лейкоциты и когда повторить анализ?")

        self.assertEqual(report["mode"], "document_discussion")
        self.assertEqual(report["question"], "Что спросить у врача про лейкоциты и когда повторить анализ?")
        question_response = " ".join(report["sections"]["question_response"])
        self.assertIn("Лейкоциты", question_response)
        self.assertIn("без постановки диагноза", question_response)
        self.assertIn("сроке контроля", question_response)

    def test_lab_interpretation_explains_common_markers_plainly(self) -> None:
        observations = [
            {
                "name": "Средний объём эритроцита (MCV)",
                "value": "79.8",
                "unit": "фл",
                "reference_range": "80.0 - 100.0",
                "abnormal_flag": "low",
            },
            {
                "name": "Лейкоциты",
                "value": "11.2",
                "unit": "10^9/л",
                "reference_range": "4.0-9.0",
                "abnormal_flag": "high",
            },
        ]

        explanations = explain_lab_observations(observations)

        joined = " ".join(explanations)
        self.assertIn("эритроциты", joined)
        self.assertIn("иммунных клеток", joined)
        self.assertIn("не диагноз", joined.lower())

    def test_assistant_report_includes_plain_language_section(self) -> None:
        document = {
            "id": "doc_test",
            "original_filename": "blood.txt",
            "status": "parsed",
            "analysis": analyze_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", "blood.txt"),
        }

        report = generate_document_assistant_report(document)

        self.assertIn("plain_language", report["sections"])
        self.assertIn("иммунных клеток", " ".join(report["sections"]["plain_language"]))

    def test_mri_report_gets_plain_language_document_explanation(self) -> None:
        document = {
            "id": "doc_mri",
            "original_filename": "МРТ_головного_мозга.txt",
            "status": "parsed",
            "analysis": analyze_text(
                "МРТ головного мозга. Заключение: очаговых изменений не выявлено. Рекомендована консультация невролога.",
                "МРТ_головного_мозга.txt",
            ),
        }

        report = generate_document_assistant_report(document)

        plain = " ".join(report["sections"]["plain_language"])
        self.assertIn("снимках", plain)
        self.assertIn("не самостоятельный диагноз", plain)
        self.assertIn("консультац", plain.lower())
        self.assertIn("очаговых изменений не выявлено", plain)

    def test_prescription_explanation_does_not_change_medications(self) -> None:
        document = {
            "id": "doc_prescription",
            "original_filename": "назначения.txt",
            "status": "parsed",
            "analysis": analyze_text(
                "Назначено принимать препарат утром. Дозировка и курс указаны врачом.",
                "назначения.txt",
            ),
        }

        report = generate_document_assistant_report(document)

        plain = " ".join(report["sections"]["plain_language"]).lower()
        self.assertIn("не должен назначать, отменять или менять препараты", plain)
        self.assertIn("побочные эффекты", plain)
        self.assertTrue(report["safety_boundaries"]["no_medication_changes"])

    def test_doctor_conclusion_explains_facts_hypotheses_and_questions(self) -> None:
        document = {
            "id": "doc_doctor",
            "original_filename": "заключение_невролога.txt",
            "status": "parsed",
            "analysis": analyze_text(
                "Заключение врача. Жалобы, анамнез, осмотр. Диагноз предварительный. Рекомендации и контроль.",
                "заключение_невролога.txt",
            ),
        }

        report = generate_document_assistant_report(document)

        plain = " ".join(report["sections"]["plain_language"]).lower()
        self.assertIn("итог приема", plain)
        self.assertIn("подтвержденным фактом", plain)
        self.assertIn("предварительной гипотезой", plain)

    def test_document_explanation_survives_ocr_warnings(self) -> None:
        analysis = analyze_text(
            "",
            "УЗИ_артерий_шеи.jpeg",
            extraction_method="image_pending_ocr",
            warnings=["Изображение сохранено. Для OCR нужно установить Tesseract OCR."],
        )
        document = {
            "id": "doc_ultrasound",
            "original_filename": "УЗИ_артерий_шеи.jpeg",
            "status": "needs_review",
            "analysis": analysis,
        }

        report = generate_document_assistant_report(document)

        plain = " ".join(report["sections"]["plain_language"])
        self.assertIn("не смогло надежно прочитать", plain)
        self.assertIn("УЗИ-заключение", plain)
        self.assertIn("не диагноз", plain.lower())
        self.assertNotIn("OCR", plain)

    def test_unread_document_explanation_asks_for_ocr_before_content_claims(self) -> None:
        analysis = analyze_text(
            "",
            "МРТ_головного_мозга.JPG",
            extraction_method="image_pending_ocr",
            warnings=["Текст не извлечен."],
        )
        document = {
            "id": "doc_unread_mri",
            "original_filename": "МРТ_головного_мозга.JPG",
            "status": "needs_review",
            "analysis": analysis,
        }

        report = generate_document_assistant_report(document)

        plain = " ".join(report["sections"]["plain_language"]).lower()
        self.assertIn("приложение пока не смогло", plain)
        self.assertIn("медицинское объяснение будет ограничено", report["sections"]["short"].lower())
        patient_text = " ".join(
            [
                report["sections"]["short"],
                *report["sections"]["plain_language"],
            ]
        ).lower()
        self.assertNotIn("ocr", patient_text)
        self.assertNotIn("jpg", patient_text)

    def test_initial_report_has_no_user_question(self) -> None:
        document = {
            "id": "doc_test",
            "original_filename": "blood.txt",
            "status": "parsed",
            "analysis": analyze_text("Гемоглобин 145 г/л 130-170\n", "blood.txt"),
        }

        report = generate_document_assistant_report(document)

        self.assertEqual(report["mode"], "document_decision_support")
        self.assertIsNone(report["question"])
        self.assertNotIn("question_response", report["sections"])

    def test_global_report_answers_about_mri_documents(self) -> None:
        documents = [
            {
                "id": "doc_mri",
                "original_filename": "МРТ_головного_мозга.pdf",
                "status": "parsed",
                "analysis": analyze_text("МРТ головного мозга. Дата исследования: 30.12.2024", "МРТ_головного_мозга.pdf"),
            },
            {
                "id": "doc_lab",
                "original_filename": "blood.txt",
                "status": "parsed",
                "analysis": analyze_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", "blood.txt"),
            },
        ]

        report = generate_global_assistant_report(documents, "Какие документы по МРТ у меня есть?")

        self.assertEqual(report["mode"], "global_health_discussion")
        answer = " ".join(report["sections"]["question_response"])
        self.assertIn("Заключение МРТ", answer)
        self.assertNotIn("МРТ_головного_мозга.pdf", answer)
        self.assertIn("без постановки диагноза", answer)
        self.assertTrue(report["safety_boundaries"]["no_diagnosis"])

    def test_global_report_summarizes_changes_without_diagnosis(self) -> None:
        documents = [
            {
                "id": "doc_old",
                "original_filename": "old.txt",
                "status": "parsed",
                "analysis": analyze_text("Дата анализа: 01.01.2026\nЛейкоциты 7.0 10^9/л 4.0-9.0\n", "old.txt"),
            },
            {
                "id": "doc_new",
                "original_filename": "new.txt",
                "status": "parsed",
                "analysis": analyze_text("Дата анализа: 01.05.2026\nЛейкоциты 11.2 10^9/л 4.0-9.0\n", "new.txt"),
            },
        ]

        report = generate_global_assistant_report(documents, "Что изменилось за последний год?")

        answer = " ".join(report["sections"]["question_response"])
        self.assertIn("За последние 12 месяцев", answer)
        self.assertIn("Лейкоциты", answer)
        self.assertIn("не диагноз", " ".join(report["limitations"]).lower())

    def test_global_report_answers_about_iron_markers_with_sources(self) -> None:
        documents = [
            {
                "id": "doc_iron",
                "original_filename": "iron_panel.pdf",
                "status": "parsed",
                "analysis": {
                    "document_type": "lab_result",
                    "document_type_label": "Лабораторный анализ",
                    "document_date": "2025-01-01",
                    "observations": [
                        {
                            "id": "obs_ferritin",
                            "name": "Ферритин (Ferritin)",
                            "value": "27.70",
                            "unit": "нг/мл",
                            "reference_range": "20-250",
                            "abnormal_flag": "normal",
                        },
                        {
                            "id": "obs_mcv",
                            "name": "Средний объём эритроцита (MCV)",
                            "value": "79.80",
                            "unit": "фл",
                            "reference_range": "80-100",
                            "abnormal_flag": "low",
                        },
                    ],
                },
            }
        ]

        report = generate_global_assistant_report(documents, "Что у меня с железом в крови?")

        answer = " ".join(report["sections"]["question_response"])
        self.assertIn("Ферритин", answer)
        self.assertIn("27.70", answer)
        self.assertIn("Лабораторный анализ", answer)
        self.assertNotIn("iron_panel.pdf", answer)
        self.assertIn("MCV", answer)
        self.assertIn("без постановки диагноза", answer)

    def test_selected_documents_report_uses_subset_scope(self) -> None:
        documents = [
            {
                "id": "doc_lab_1",
                "original_filename": "blood_old.txt",
                "status": "parsed",
                "analysis": analyze_text("Дата анализа: 01.01.2026\nЛейкоциты 7.0 10^9/л 4.0-9.0\n", "blood_old.txt"),
            },
            {
                "id": "doc_lab_2",
                "original_filename": "blood_new.txt",
                "status": "parsed",
                "analysis": analyze_text("Дата анализа: 01.05.2026\nЛейкоциты 11.2 10^9/л 4.0-9.0\n", "blood_new.txt"),
            },
        ]

        report = generate_selected_documents_assistant_report(documents, "Сравни эти документы")

        self.assertEqual(report["mode"], "selected_documents_discussion")
        self.assertEqual(report["source_trace"]["scope"], "selected_documents")
        self.assertEqual(report["source_trace"]["document_ids"], ["doc_lab_1", "doc_lab_2"])
        self.assertIn("выбранные документы", " ".join(report["sections"]["plain_language"]))
        self.assertIn("patient_summary", report["sections"])
        patient_summary = " ".join(report["sections"]["patient_summary"])
        self.assertIn("Лабораторный анализ", patient_summary)
        self.assertNotIn("blood_new.txt", patient_summary)
        self.assertTrue(report["safety_boundaries"]["no_diagnosis"])

    def test_selected_document_patient_sections_hide_technical_file_terms(self) -> None:
        document = {
            "id": "doc_eye",
            "original_filename": "Скан 21 июля 2025 г., 11.47 страница 1.JPG",
            "status": "parsed",
            "analysis": analyze_text(
                "Заключение офтальмолога\nДата: 21.07.2025\nOD/OS без острой патологии. "
                "Рекомендации: контроль офтальмолога в динамике.",
                "Скан 21 июля 2025 г., 11.47 страница 1.JPG",
                extraction_method="image_ocr_remote",
                warnings=[],
            ),
        }

        report = generate_selected_documents_assistant_report([document], "Объясни простым языком")
        patient_text = " ".join(
            [
                report["sections"]["short"],
                *report["sections"]["patient_summary"],
                *report["sections"]["plain_language"],
                *report["sections"]["question_response"],
            ]
        )

        self.assertIn("офтальмолог", patient_text.lower())
        self.assertIn("21.07.2025", patient_text)
        self.assertIn("контроль офтальмолога", patient_text.lower())
        self.assertNotIn(".JPG", patient_text)
        self.assertNotIn("OCR", patient_text)
        self.assertNotIn("ручная проверка", patient_text.lower())

    def test_selected_document_has_patient_conclusion_not_parser_log(self) -> None:
        document = {
            "id": "doc_eye",
            "original_filename": "офтальмолог.pdf",
            "status": "parsed",
            "analysis": analyze_text(
                "Заключение офтальмолога\nДата: 01.01.2024\nЖалобы: снижение зрения вблизи. "
                "VIS = 1.0 0.8. Рекомендации: контроль офтальмолога в динамике.",
                "офтальмолог.pdf",
                extraction_method="pdf_text",
                warnings=[],
            ),
        }

        report = generate_selected_documents_assistant_report([document], "Объясни документ")
        patient_text = " ".join(
            [
                *report["sections"]["patient_conclusion"],
                *report["sections"]["patient_summary"],
                report["sections"]["short"],
            ]
        )

        self.assertIn("снижение зрения вблизи", patient_text.lower())
        self.assertIn("контроль офтальмолога", patient_text.lower())
        self.assertIn("не диагноз", patient_text.lower())
        self.assertNotIn("Документ прочитан:", patient_text)
        self.assertNotIn("Главный смысл ниже", patient_text)

    def test_mri_disclaimer_is_not_used_as_medical_conclusion(self) -> None:
        document = {
            "id": "doc_mri_orbits",
            "original_filename": "орбиты.pdf",
            "status": "parsed",
            "analysis": analyze_text(
                "Данное заключение не является диагнозом и должно быть интерпретировано лечащим врачом.\n"
                "Описание: форма орбитальных конусов не изменена.\n"
                "ЗАКЛЮЧЕНИЕ: МРТ-признаков структурных изменений орбит не выявлено.\n"
                "Рекомендовано консультация невролога.",
                "орбиты.pdf",
                extraction_method="pdf_text",
                warnings=[],
            ),
        }

        report = generate_selected_documents_assistant_report([document], "Объясни простым языком")
        patient_text = " ".join(report["sections"]["patient_conclusion"])

        self.assertIn("структурных изменений орбит не выявлено", patient_text)
        self.assertIn("консультация невролога", patient_text)
        self.assertNotIn("Главный медицинский смысл документа: не является", patient_text)
        self.assertNotIn("Врач Гуламов", patient_text)

    def test_mri_without_conclusion_summarizes_findings_without_long_protocol_dump(self) -> None:
        document = {
            "id": "doc_mri_brain",
            "original_filename": "МРТ головного мозга.pdf",
            "status": "parsed",
            "analysis": analyze_text(
                "Описание: Исследование в FSE и SE, FLAIR, DWI, SWI. "
                "Срединные структуры не смещены. Желудочковая система симметрична, "
                "боковые и третий желудочки умеренно диффузно расширены, контуры их ровные. "
                "Ширина третьего желудочка 8 мм. Мамилло-понтинное расстояние не снижено.",
                "МРТ головного мозга.pdf",
                extraction_method="pdf_text",
                warnings=[],
            ),
        }

        report = generate_selected_documents_assistant_report([document], "Объясни МРТ")
        patient_text = " ".join(report["sections"]["patient_conclusion"])

        self.assertIn("срединные структуры мозга не смещены", patient_text.lower())
        self.assertIn("желудоч", patient_text.lower())
        self.assertNotIn("Исследование в FSE и SE", patient_text)

    def test_general_health_report_is_not_document_bound_by_default(self) -> None:
        report = generate_general_health_assistant_report("Как улучшить сон?")

        self.assertEqual(report["mode"], "general_health_discussion")
        self.assertEqual(report["source_trace"]["scope"], "general_health_question")
        self.assertFalse(report["source_trace"]["include_documents"])
        self.assertFalse(report["safety_boundaries"]["uses_uploaded_document_facts_only"])
        self.assertTrue(report["safety_boundaries"]["no_prescribing"])
        self.assertIn("не ставлю диагноз", " ".join(report["sections"]["question_response"]))

    def test_general_health_report_can_include_storage_context(self) -> None:
        documents = [
            {
                "id": "doc_lab",
                "original_filename": "blood.txt",
                "status": "parsed",
                "analysis": analyze_text("Лейкоциты 11.2 10^9/л 4.0-9.0\n", "blood.txt"),
            }
        ]

        report = generate_general_health_assistant_report("Что важно по анализам?", documents, include_documents=True)

        self.assertTrue(report["source_trace"]["include_documents"])
        self.assertEqual(report["source_trace"]["documents_count"], 1)
        self.assertIn("С учетом данных хранилища", " ".join(report["sections"]["question_response"]))


if __name__ == "__main__":
    unittest.main()
