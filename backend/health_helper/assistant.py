from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from .document_interpretation import explain_document_plainly
from .lab_interpretation import explain_lab_observations


SAFETY_BOUNDARIES = {
    "role": "medical_decision_support",
    "no_diagnosis": True,
    "no_prescribing": True,
    "no_medication_changes": True,
    "uses_uploaded_document_facts_only": True,
    "external_data_sharing": "disabled",
}

GENERAL_SAFETY_BOUNDARIES = {
    **SAFETY_BOUNDARIES,
    "uses_uploaded_document_facts_only": False,
    "general_medical_guidance": True,
}

URGENT_HELP_TRIGGERS = [
    "сильная боль или давление в груди, выраженная одышка, обморок",
    "внезапная слабость лица/руки, нарушение речи, резкая потеря зрения",
    "кровотечение, черный стул, рвота кровью или быстрое ухудшение состояния",
    "суицидальные мысли, риск самоповреждения или передозировки",
]

IRON_STATUS_TERMS = {
    "желез",
    "феррит",
    "ferritin",
    "iron",
    "трансферрин",
    "transferrin",
    "ожсс",
    "tibc",
    "насыщение трансферрина",
}

IRON_RELATED_TERMS = {
    "гемоглобин",
    "hemoglobin",
    "эритроцит",
    "rbc",
    "mcv",
    "mch",
    "rdw",
    "цветовой показатель",
}


def generate_document_assistant_report(document: dict[str, Any], question: str | None = None) -> dict[str, Any]:
    """Create a conservative document-level decision-support report.

    This is intentionally deterministic and local. LLM/Hermes can be added behind
    the same response contract after explicit consent and privacy controls.
    """

    analysis = document.get("analysis") or {}
    observations = list(analysis.get("observations") or [])
    warnings = list(analysis.get("warnings") or [])
    abnormal = [item for item in observations if item.get("abnormal_flag") in {"high", "low"}]
    unknown = [item for item in observations if item.get("abnormal_flag") == "unknown"]
    user_question = clean_question(question)
    sections = {
        "patient_conclusion": build_patient_conclusion_section(document, analysis, observations, abnormal, warnings),
        "short": build_short_section(document, analysis, observations, abnormal, warnings),
        "plain_language": build_plain_language_section(analysis, observations, warnings),
        "facts": build_facts_section(document, analysis, observations, warnings),
        "interpretation": build_interpretation_section(analysis, observations, abnormal, unknown, warnings),
        "what_to_rule_out": build_rule_out_section(analysis, abnormal, warnings),
        "safe_now": build_safe_actions_section(document, analysis, warnings),
        "doctor_questions": build_doctor_questions_section(analysis, observations, abnormal, warnings),
        "urgent_help": URGENT_HELP_TRIGGERS,
    }
    if user_question:
        sections["question_response"] = build_question_response_section(user_question, analysis, observations, abnormal, warnings)

    report = {
        "document_id": document.get("id"),
        "mode": "document_discussion" if user_question else "document_decision_support",
        "question": user_question,
        "safety_boundaries": SAFETY_BOUNDARIES,
        "sections": sections,
        "source_trace": {
            "file": document.get("original_filename"),
            "document_date": analysis.get("document_date"),
            "document_date_precision": analysis.get("document_date_precision"),
            "document_type": analysis.get("document_type_label"),
            "review_status": "reviewed" if document.get("status") == "reviewed" else "needs_human_review",
            "classification_confidence": analysis.get("classification_confidence"),
        },
        "limitations": [
            "Это не диагноз и не назначение лечения.",
            "Ответ основан только на данных, которые уже извлечены из документа.",
            "Если текст, дата или показатели документа не подтверждены, медицинские выводы нужно считать предварительными.",
            "Назначения врача нельзя менять без консультации с врачом.",
        ],
    }
    return report


def generate_global_assistant_report(documents: list[dict[str, Any]], question: str | None = None) -> dict[str, Any]:
    """Create a conservative local report across the user's whole document store."""

    user_question = clean_question(question)
    observations = collect_observations_with_sources(documents)
    abnormal = [item for item in observations if item.get("abnormal_flag") in {"high", "low"}]
    needs_review = [document for document in documents if needs_human_review(document)]
    dated_documents = [document for document in documents if document.get("analysis", {}).get("document_date")]
    sections = {
        "short": build_global_short_section(documents, observations, abnormal, needs_review),
        "plain_language": build_global_plain_language_section(documents, observations, abnormal, needs_review),
        "facts": build_global_facts_section(documents, observations, needs_review),
        "interpretation": build_global_interpretation_section(documents, observations, abnormal),
        "what_to_rule_out": build_global_rule_out_section(documents, needs_review),
        "safe_now": build_global_safe_actions_section(documents, needs_review),
        "doctor_questions": build_global_doctor_questions_section(documents, abnormal, needs_review),
        "urgent_help": URGENT_HELP_TRIGGERS,
    }
    if user_question:
        sections["question_response"] = build_global_question_response_section(
            user_question,
            documents,
            observations,
            abnormal,
            needs_review,
        )

    return {
        "document_id": None,
        "mode": "global_health_discussion" if user_question else "global_health_overview",
        "question": user_question,
        "safety_boundaries": SAFETY_BOUNDARIES,
        "sections": sections,
        "source_trace": {
            "scope": "all_uploaded_documents",
            "documents_count": len(documents),
            "dated_documents_count": len(dated_documents),
            "observations_count": len(observations),
            "needs_review_count": len(needs_review),
            "external_data_sharing": "disabled",
        },
        "limitations": [
            "Это не диагноз и не назначение лечения.",
            "Ответ основан только на загруженных и извлеченных данных в хранилище.",
            "Документы без прочитанного текста, даты или подтвержденных данных могут искажать общую картину.",
            "Для медицинских решений нужны врач, симптомы, осмотр, лекарства и полный анамнез.",
        ],
    }


def generate_selected_documents_assistant_report(
    documents: list[dict[str, Any]],
    question: str | None = None,
) -> dict[str, Any]:
    """Create a conservative local report across a selected subset of documents."""

    document_reports = [generate_document_assistant_report(document) for document in documents]
    report = generate_global_assistant_report(documents, question)
    report["mode"] = "selected_documents_discussion" if report.get("question") else "selected_documents_overview"
    report["source_trace"] = {
        **(report.get("source_trace") or {}),
        "scope": "selected_documents",
        "document_ids": [document.get("id") for document in documents],
        "document_files": [document.get("original_filename") for document in documents],
    }
    if documents:
        report["sections"]["short"] = build_selected_short_section(documents, document_reports)
        report["sections"]["patient_conclusion"] = build_selected_patient_conclusion(documents, document_reports)
        report["sections"]["patient_summary"] = build_selected_patient_summary(documents, document_reports)
        report["sections"]["plain_language"] = build_selected_plain_language_section(documents, document_reports)
        report["sections"]["doctor_questions"] = build_selected_doctor_questions_section(document_reports)
        if report.get("question"):
            report["sections"]["question_response"] = build_selected_question_response_section(
                report["question"],
                documents,
                document_reports,
                report["sections"].get("question_response") or [],
            )
    else:
        report["sections"]["short"] = "Документы для обсуждения не выбраны."
        report["sections"]["plain_language"] = ["Выберите один или несколько документов в хранилище справа."]
    return report


def generate_general_health_assistant_report(
    question: str | None = None,
    documents: list[dict[str, Any]] | None = None,
    include_documents: bool = False,
) -> dict[str, Any]:
    """Create a conservative general health-assistant report.

    This is a local deterministic MVP. External LLM/Hermes can replace the
    generic answer text later, after consent and PHI controls are implemented.
    """

    user_question = clean_question(question)
    scoped_documents = documents or []
    document_report = generate_global_assistant_report(scoped_documents, user_question) if include_documents else None
    sections = {
        "short": build_general_short_section(user_question, include_documents, scoped_documents),
        "plain_language": build_general_plain_language_section(user_question, include_documents),
        "facts": build_general_facts_section(scoped_documents, include_documents),
        "interpretation": build_general_interpretation_section(user_question, document_report),
        "what_to_rule_out": build_general_rule_out_section(user_question),
        "safe_now": build_general_safe_actions_section(user_question),
        "doctor_questions": build_general_doctor_questions_section(user_question),
        "urgent_help": URGENT_HELP_TRIGGERS,
    }
    if user_question:
        sections["question_response"] = build_general_question_response_section(
            user_question,
            document_report,
            include_documents,
        )

    return {
        "document_id": None,
        "mode": "general_health_discussion" if user_question else "general_health_assistant",
        "question": user_question,
        "safety_boundaries": GENERAL_SAFETY_BOUNDARIES,
        "sections": sections,
        "source_trace": {
            "scope": "general_health_question",
            "include_documents": include_documents,
            "documents_count": len(scoped_documents) if include_documents else 0,
            "external_data_sharing": "disabled",
        },
        "limitations": [
            "Это не диагноз и не назначение лечения.",
            "Ответ является общей информационной поддержкой и подготовкой к разговору с врачом.",
            "Для медицинских решений нужны симптомы, осмотр, лекарства, анамнез и врач.",
            "При тревожных симптомах нужна срочная медицинская помощь.",
        ],
    }


def assistant_report_to_message(report: dict[str, Any]) -> str:
    sections = report.get("sections") or {}
    parts = []
    if report.get("question"):
        parts.append(f"Вопрос: {report['question']}")
    if sections.get("question_response"):
        parts.append("Ответ на вопрос:\n" + "\n".join(f"- {item}" for item in sections["question_response"]))
    if sections.get("patient_conclusion"):
        parts.append("Короткое заключение:\n" + "\n".join(f"- {item}" for item in sections["patient_conclusion"][:5]))
    if sections.get("short"):
        parts.append(f"Коротко: {sections['short']}")
    if sections.get("plain_language"):
        parts.append("Простым языком:\n" + "\n".join(f"- {item}" for item in sections["plain_language"][:5]))
    if sections.get("doctor_questions"):
        parts.append("Что обсудить с врачом:\n" + "\n".join(f"- {item}" for item in sections["doctor_questions"][:5]))
    parts.append("Ограничение: это не диагноз и не назначение лечения.")
    return "\n\n".join(parts)


def build_general_short_section(
    question: str | None,
    include_documents: bool,
    documents: list[dict[str, Any]],
) -> str:
    if question:
        scope = "с учетом локального хранилища" if include_documents else "без анализа ваших документов"
        return f"Это общий ответ ассистента по здоровью {scope}. Это не диагноз и не назначение лечения."
    return "Можно задать общий вопрос о здоровье, симптомах, образе жизни или подготовке к врачу."


def build_general_plain_language_section(question: str | None, include_documents: bool) -> list[str]:
    messages = [
        "В этом режиме ассистент отвечает на общий вопрос по здоровью: простым языком, с ограничениями и без назначений лечения.",
        "Он может помочь сформулировать, что проверить, какие вопросы задать врачу и какие безопасные шаги не требуют изменения лечения.",
    ]
    if include_documents:
        messages.append("Включена опция учета хранилища: ответ может ссылаться на загруженные документы, даты и показатели.")
    else:
        messages.append("Хранилище сейчас не используется: ответ не опирается на ваши личные документы.")
    if not question:
        messages.append("Введите вопрос, например: как подготовиться к приему врача, что обсудить по симптомам или как улучшить сон.")
    return messages


def build_general_facts_section(documents: list[dict[str, Any]], include_documents: bool) -> list[str]:
    if not include_documents:
        return ["Личные документы не учитывались в этом ответе."]
    observations_count = sum(len(document.get("analysis", {}).get("observations", []) or []) for document in documents)
    return [
        f"Учтено документов из хранилища: {len(documents)}.",
        f"Структурированных показателей в этих данных: {observations_count}.",
        "Ответ все равно остается предварительным: качество зависит от прочитанного текста, дат и подтверждения данных.",
    ]


def build_general_interpretation_section(
    question: str | None,
    document_report: dict[str, Any] | None,
) -> list[str]:
    messages = [
        "Я могу объяснить медицинские термины, помочь подготовиться к врачу и отделить срочные признаки от плановых вопросов.",
        "Я не могу подтверждать диагноз, назначать лечение, менять дозировки или отменять препараты.",
    ]
    if document_report:
        short = document_report.get("sections", {}).get("short")
        if short:
            messages.append(f"По данным хранилища: {short}")
    if question and has_any_term(question, {"сон", "бессон", "устал"}):
        messages.append("По вопросам сна важно учитывать режим, стресс, кофеин, лекарства, боль, апноэ сна и тревожные симптомы.")
    if question and has_any_term(question, {"пит", "рацион", "еда", "продукт"}):
        messages.append("По питанию безопаснее обсуждать общий рацион и переносимость, а лечебные диеты согласовывать с врачом при заболеваниях.")
    if question and has_any_term(question, {"спорт", "нагруз", "трен"}):
        messages.append("По физической нагрузке важны ограничения врача, сердечно-сосудистые симптомы, травмы и постепенность.")
    return messages


def build_general_rule_out_section(question: str | None) -> list[str]:
    items = [
        "Сначала исключить срочные симптомы из списка ниже.",
        "Не принимать решение только по одному сообщению без осмотра, анамнеза и списка лекарств.",
    ]
    if question and has_any_term(question, {"боль", "температур", "одыш", "давлен", "обмор"}):
        items.append("При выраженной боли, одышке, обмороке, неврологических симптомах или быстром ухудшении нужна срочная помощь.")
    return items


def build_general_safe_actions_section(question: str | None) -> list[str]:
    actions = [
        "Записать симптомы: когда начались, что усиливает/уменьшает, температура, давление, лекарства.",
        "Подготовить список вопросов врачу и приложить релевантные документы из хранилища.",
        "Не менять лекарства, дозировки и назначения без врача.",
    ]
    if question and has_any_term(question, {"сон", "бессон"}):
        actions.append("Для сна безопасно начать с режима, света, кофеина и времени экранов; лекарства для сна обсуждать с врачом.")
    if question and has_any_term(question, {"пит", "рацион", "еда"}):
        actions.append("Для питания безопасно вести дневник продуктов и симптомов, не вводя жесткие ограничения без медицинской причины.")
    return dedupe(actions)


def build_general_doctor_questions_section(question: str | None) -> list[str]:
    questions = [
        "Какие симптомы или показатели в моем случае требуют срочного обращения?",
        "Какие анализы или обследования действительно нужны, а какие можно не делать?",
        "Какие лекарства, БАДы или хронические состояния могут влиять на ситуацию?",
    ]
    if question:
        questions.insert(0, f"Как правильно интерпретировать мой вопрос в контексте симптомов: «{question}»?")
    return questions


def build_general_question_response_section(
    question: str,
    document_report: dict[str, Any] | None,
    include_documents: bool,
) -> list[str]:
    messages = [
        "Могу помочь сориентироваться и подготовиться к врачу, но не ставлю диагноз и не назначаю лечение.",
        "Если есть тревожные симптомы из списка срочной помощи, не ждите ответа ассистента и обращайтесь за медицинской помощью.",
    ]
    if include_documents and document_report:
        document_answer = document_report.get("sections", {}).get("question_response") or []
        if document_answer:
            messages.append("С учетом данных хранилища:")
            messages.extend(document_answer[:6])
    else:
        messages.append("В этом ответе я не использую ваши документы. Для персонального разбора выберите документы во втором блоке или включите учет хранилища.")
    messages.append("Практический следующий шаг: сформулировать симптомы, сроки, лекарства и цель визита к врачу.")
    return dedupe(messages)


def build_selected_short_section(documents: list[dict[str, Any]], document_reports: list[dict[str, Any]]) -> str:
    observations_count = sum(len((document.get("analysis") or {}).get("observations") or []) for document in documents)
    abnormal_count = sum(
        1
        for document in documents
        for item in ((document.get("analysis") or {}).get("observations") or [])
        if item.get("abnormal_flag") in {"high", "low"}
    )
    unread_count = sum(1 for document in documents if not has_extracted_document_text(document.get("analysis") or {}))
    if unread_count == len(documents):
        return "Приложение пока не смогло прочитать текст выбранных документов. Я сохраню их и попробую разобрать автоматически; медицинское объяснение пока ограничено."
    if abnormal_count:
        return (
            f"В выбранных документах найдено {observations_count} показателей, из них {abnormal_count} вне референса. "
            "Это не диагноз, но эти места стоит разобрать с врачом и сравнить с симптомами."
        )
    if observations_count:
        return (
            f"В выбранных документах найдено {observations_count} показателей. "
            "Явные выходы за референсы не выделены, но результат нужно читать вместе с симптомами и подготовкой к анализу."
        )
    summaries = [str((report.get("sections") or {}).get("short") or "") for report in document_reports]
    meaningful = [item for item in summaries if item]
    if meaningful:
        return meaningful[0]
    return f"Выбрано документов: {len(documents)}. Я объясняю их содержимое простым языком без диагноза и назначений."


def build_selected_patient_summary(documents: list[dict[str, Any]], document_reports: list[dict[str, Any]]) -> list[str]:
    messages: list[str] = []
    for document, report in zip(documents, document_reports):
        sections = report.get("sections") or {}
        title = patient_document_title(document)
        conclusion = sections.get("patient_conclusion") or []
        plain = conclusion if conclusion else sections.get("plain_language") or []
        for item in plain[:4]:
            messages.append(f"{title}: {item}")
    if not messages:
        messages.append("По выбранным документам пока нет достаточно прочитанного текста или показателей. Приложение сохранит документы и попробует разобрать их автоматически.")
    return dedupe(messages)[:12]


def build_selected_patient_conclusion(documents: list[dict[str, Any]], document_reports: list[dict[str, Any]]) -> list[str]:
    messages: list[str] = []
    for document, report in zip(documents, document_reports):
        title = patient_document_title(document)
        conclusions = (report.get("sections") or {}).get("patient_conclusion") or []
        for item in conclusions[:3]:
            messages.append(f"{title}: {item}")
    if not messages:
        messages.append("По выбранным документам пока недостаточно медицинского содержания для уверенного резюме.")
    if not any("не диагноз" in item.lower() for item in messages):
        messages.append("Это не диагноз и не назначение лечения; я помогаю понять документы и подготовить вопросы врачу.")
    return dedupe(messages)[:8]


def build_selected_plain_language_section(documents: list[dict[str, Any]], document_reports: list[dict[str, Any]]) -> list[str]:
    messages = [
        "Я объясняю только выбранные документы, а не все хранилище.",
        "Главная цель: понять медицинский смысл документа, какие показатели или выводы требуют внимания и что спросить у врача.",
    ]
    document_types = Counter((document.get("analysis") or {}).get("document_type_label") or "медицинский документ" for document in documents)
    if document_types:
        types_text = ", ".join(f"{label}: {count}" for label, count in document_types.most_common(4))
        messages.append(f"В выбранном наборе: {types_text}.")

    unread = [document for document in documents if not has_extracted_document_text(document.get("analysis") or {})]
    if unread:
        messages.append(f"{len(unread)} документов пока прочитаны не полностью; по ним объяснение будет ограничено, пока приложение не разберет текст надежнее.")

    abnormal = [
        item
        for document in documents
        for item in ((document.get("analysis") or {}).get("observations") or [])
        if item.get("abnormal_flag") in {"high", "low"}
    ]
    if abnormal:
        names = ", ".join(str(item.get("name")) for item in abnormal[:5] if item.get("name"))
        messages.append(f"Показатели вне референса: {names}. Их нужно оценивать в динамике и с симптомами.")

    return dedupe(messages)


def build_selected_doctor_questions_section(document_reports: list[dict[str, Any]]) -> list[str]:
    questions: list[str] = []
    for report in document_reports:
        questions.extend((report.get("sections") or {}).get("doctor_questions") or [])
    if not questions:
        questions.extend(
            [
                "Какие ключевые выводы из этих документов важны именно для моего состояния?",
                "Что нужно проверить повторно и в какой срок?",
            ]
        )
    return dedupe(questions)[:8]


def build_selected_question_response_section(
    question: str,
    documents: list[dict[str, Any]],
    document_reports: list[dict[str, Any]],
    global_question_response: list[str],
) -> list[str]:
    messages = [
        "Отвечаю по выбранным документам, без постановки диагноза и без назначения лечения.",
    ]
    lowered = question.lower()
    if has_any_term(lowered, {"объясн", "прост", "что значит", "расшифр", "разбер"}):
        messages.append("Ниже главное по содержанию выбранных документов простым языком.")
        messages.extend(build_selected_patient_summary(documents, document_reports)[:8])
    elif global_question_response:
        messages.extend(global_question_response)
    else:
        messages.extend(build_selected_patient_summary(documents, document_reports)[:8])

    if has_any_term(lowered, {"лекар", "препарат", "доз", "назнач"}):
        messages.append("Я не меняю назначения и дозировки. По лекарствам нужно сверяться с лечащим врачом.")
    return dedupe(messages)[:12]


def build_global_short_section(
    documents: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    needs_review: list[dict[str, Any]],
) -> str:
    if not documents:
        return "В хранилище пока нет медицинских документов. Сначала загрузите анализ, заключение или обследование."
    parts = [f"В хранилище {len(documents)} документов и {len(observations)} измеренных показателей."]
    if needs_review:
        parts.append(f"{len(needs_review)} документов требуют подтверждения данных перед надежными выводами.")
    if abnormal:
        parts.append(f"{len(abnormal)} показателя отмечены вне референса.")
    parts.append("Это обзор данных, а не диагноз.")
    return " ".join(parts)


def has_extracted_document_text(analysis: dict[str, Any]) -> bool:
    return bool(str(analysis.get("raw_text") or analysis.get("text_preview") or "").strip())


def patient_document_title(document: dict[str, Any]) -> str:
    analysis = document.get("analysis") or {}
    label = str(analysis.get("document_type_label") or "").strip() or "Медицинский документ"
    document_date = str(analysis.get("document_date") or "").strip()
    if document_date:
        return f"{label} от {format_human_date(document_date)}"
    return label


def format_human_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return value
    return parsed.strftime("%d.%m.%Y")


def build_global_plain_language_section(
    documents: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    needs_review: list[dict[str, Any]],
) -> list[str]:
    messages = [
        "В режиме «Все мои данные» я смотрю не один документ, а всю историю: типы документов, даты, показатели и статусы проверки.",
    ]
    if needs_review:
        messages.append("Главное ограничение сейчас: часть документов еще требует подтверждения текста, даты или показателей, поэтому общий вывод предварительный.")
    if abnormal:
        names = ", ".join(str(item.get("name")) for item in abnormal[:5] if item.get("name"))
        messages.append(f"Показатели вне референса стоит разбирать в динамике и с врачом: {names}.")
    elif observations:
        messages.append("По измеренным показателям грубых отклонений в текущем обзоре не выделено, но это не исключает проблему при симптомах.")
    else:
        messages.append("Измеренных лабораторных показателей пока мало или нет; основной смысл хранится в текстах заключений.")
    messages.append("Я не назначаю лечение и не отменяю препараты; моя задача - помочь понять данные и подготовить вопросы врачу.")
    return messages


def build_global_facts_section(
    documents: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    needs_review: list[dict[str, Any]],
) -> list[str]:
    type_counts = Counter(
        document.get("analysis", {}).get("document_type_label") or "Неизвестный документ"
        for document in documents
    )
    facts = [
        f"Всего документов: {len(documents)}.",
        f"Документов с определенной датой: {sum(1 for item in documents if item.get('analysis', {}).get('document_date'))}.",
        f"Документов на проверке: {len(needs_review)}.",
        f"Извлеченных показателей: {len(observations)}.",
    ]
    if type_counts:
        facts.append("Разделы хранилища:")
        facts.extend(f"- {label}: {count}" for label, count in type_counts.most_common())
    return facts


def build_global_interpretation_section(
    documents: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
) -> list[str]:
    messages = []
    trends = build_observation_trends(documents)
    if trends:
        messages.append("Найдены показатели, которые встречаются минимум в двух документах и могут использоваться для динамики:")
        messages.extend(trends[:6])
    elif observations:
        messages.append("Показатели извлечены, но пока мало повторяющихся значений для надежной динамики.")
    else:
        messages.append("Пока нет достаточного числа повторяющихся показателей для анализа динамики.")
    if abnormal:
        messages.append("Отклонения от референсов нужно сопоставлять с симптомами, подготовкой к анализу, лекарствами и предыдущими результатами.")
    return messages


def build_global_rule_out_section(documents: list[dict[str, Any]], needs_review: list[dict[str, Any]]) -> list[str]:
    items = []
    if needs_review:
        items.append("Сначала исключить ошибки в прочитанном тексте, дате, типе документа или пропущенных показателях.")
    if any((document.get("analysis", {}).get("document_type") in {"mri_report", "imaging_study"}) for document in documents):
        items.append("По МРТ и другим снимкам важно отделять официальное заключение врача от самих изображений: медицинский смысл обычно дает заключение специалиста.")
    items.append("По общей истории нельзя делать вывод без симптомов, осмотра, лекарств и врачебного контекста.")
    return items


def build_global_safe_actions_section(documents: list[dict[str, Any]], needs_review: list[dict[str, Any]]) -> list[str]:
    actions = []
    if needs_review:
        actions.append("Проверить документы с пометкой «нужна проверка»: дата, тип, прочитанный текст и показатели.")
    actions.append("Использовать режим ассистента по выбранному документу для точного разбора конкретного анализа или заключения.")
    actions.append("Собрать список вопросов врачу по документам с отклонениями или непонятными рекомендациями.")
    actions.append("Не менять лекарства, дозировки и назначения без врача.")
    return actions


def build_global_doctor_questions_section(
    documents: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    needs_review: list[dict[str, Any]],
) -> list[str]:
    questions = []
    if abnormal:
        names = ", ".join(str(item.get("name")) for item in abnormal[:4] if item.get("name"))
        questions.append(f"Какие из отклонений действительно важны клинически: {names}?")
    if needs_review:
        questions.append("Какие документы нужно подтвердить перед медицинскими выводами?")
    if has_document_type(documents, {"mri_report", "imaging_study"}):
        questions.append("Какие МРТ/изображения нужно сравнить в динамике и есть ли официальные заключения ко всем снимкам?")
    questions.append("Какие контрольные анализы или обследования нужны по срокам, а какие не требуют срочности?")
    return dedupe(questions)


def build_global_question_response_section(
    question: str,
    documents: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    needs_review: list[dict[str, Any]],
) -> list[str]:
    lowered = question.lower()
    messages = ["Отвечаю по всем загруженным данным локального хранилища, без постановки диагноза."]

    if any(term in lowered for term in {"мрт", "mri", "сним", "dicom"}):
        mri_docs = [
            document
            for document in documents
            if document.get("analysis", {}).get("document_type") in {"mri_report", "imaging_study"}
        ]
        if mri_docs:
            messages.append("Документы по МРТ/медицинским изображениям:")
            messages.extend(format_document_line(document) for document in sort_documents_by_date(mri_docs)[:10])
        else:
            messages.append("В хранилище пока не найдено документов, классифицированных как МРТ или пакет медицинских изображений.")

    if any(term in lowered for term in {"измен", "динамик", "год", "последн"}):
        recent = documents_in_last_days(documents, 365)
        if recent:
            messages.append(f"За последние 12 месяцев в timeline найдено документов: {len(recent)}.")
            messages.extend(format_document_line(document) for document in sort_documents_by_date(recent)[:8])
        else:
            messages.append("За последние 12 месяцев не найдено документов с надежно определенной датой.")
        trends = build_observation_trends(documents)
        if trends:
            messages.append("Повторяющиеся показатели для оценки динамики:")
            messages.extend(trends[:5])

    if any(term in lowered for term in IRON_STATUS_TERMS):
        iron_markers = find_observations_by_terms(observations, IRON_STATUS_TERMS)
        related_markers = find_observations_by_terms(observations, IRON_RELATED_TERMS)
        if iron_markers:
            messages.append("По обмену железа в извлеченных показателях найдены:")
            messages.extend(format_observation_with_source(item) for item in iron_markers[:8])
            messages.append(
                "Ферритин обычно используют как ориентир запасов железа, но его значение нужно оценивать вместе с воспалением, симптомами, гемоглобином, MCV/MCH и назначениями врача."
            )
        else:
            messages.append(
                "В прочитанных данных пока не найдено прямых показателей обмена железа: сывороточное железо, ферритин, трансферрин, ОЖСС/TIBC или насыщение трансферрина."
            )
        if related_markers:
            messages.append("Связанные показатели крови, которые могут помогать врачу оценивать картину железа:")
            messages.extend(format_observation_with_source(item) for item in related_markers[:6])
        messages.append(
            "Если хотите точнее оценить железо, врачу обычно полезны: ферритин, сывороточное железо, трансферрин/ОЖСС, насыщение трансферрина, общий анализ крови и маркеры воспаления."
        )

    if any(term in lowered for term in {"анализ", "показател", "кров", "феррит", "желез"}):
        if observations:
            messages.append(f"В хранилище извлечено {len(observations)} лабораторных показателей.")
        if abnormal:
            messages.append("Показатели вне референса:")
            messages.extend(format_observation(item) for item in abnormal[:8])

    if needs_review:
        messages.append(f"Важно: {len(needs_review)} документов требуют подтверждения данных, поэтому общий ответ предварительный.")
    if len(messages) == 1:
        messages.append("Могу ответить по документам, датам, МРТ, анализам, отклонениям, динамике и вопросам врачу. Для точного ответа сформулируйте, что именно хотите сравнить.")
    return dedupe(messages)


def build_patient_conclusion_section(
    document: dict[str, Any],
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    """Build the first patient-facing medical conclusion.

    This should read like a concise clinical summary, not like a parser log.
    It intentionally stays within decision-support boundaries.
    """

    document_type = str(analysis.get("document_type") or "unknown")
    document_label = str(analysis.get("document_type_label") or "медицинский документ")
    raw_text = normalize_report_text(analysis.get("raw_text") or analysis.get("text_preview") or "")
    messages: list[str] = []

    if observations:
        messages.extend(build_observation_conclusion(observations, abnormal))

    if raw_text:
        messages.extend(build_text_document_conclusion(document_type, document_label, raw_text))

    if not messages and warnings:
        messages.append("В документе пока недостаточно надежно прочитанного медицинского текста, поэтому содержательное резюме ограничено.")

    if not messages:
        messages.append(f"Документ сохранен как {document_label.lower()}. Чтобы дать медицинское резюме, приложению нужно увидеть текст заключения или показатели.")

    if has_urgent_terms(raw_text):
        messages.append("В тексте есть формулировки, которые могут требовать очного обсуждения без затягивания. Лучше показать документ профильному врачу.")
    elif raw_text or observations:
        messages.append("По прочитанным данным я не вижу явной причины для срочного вывода только по этому фрагменту, но итог зависит от симптомов и очного осмотра.")

    messages.append("Это не диагноз и не назначение лечения; я помогаю понять документ и подготовить вопросы врачу.")
    return dedupe(messages)[:6]


def build_observation_conclusion(observations: list[dict[str, Any]], abnormal: list[dict[str, Any]]) -> list[str]:
    if abnormal:
        highlighted = ", ".join(format_observation_plain(item) for item in abnormal[:4])
        return [
            f"В анализе есть значения вне референса: {highlighted}. Это не означает диагноз само по себе, но такие показатели стоит обсудить с врачом и сравнить с предыдущими анализами.",
            "Причина отклонений может зависеть от подготовки к анализу, лекарств, воспаления, нагрузки, возраста и текущих симптомов.",
        ]
    if observations:
        return [
            f"В документе распознано {len(observations)} лабораторных показателей. По найденным референсам явных выходов за пределы нормы не выделено.",
            "Даже нормальные цифры нужно читать вместе с жалобами, лекарствами и динамикой прошлых результатов.",
        ]
    return []


def build_text_document_conclusion(document_type: str, document_label: str, raw_text: str) -> list[str]:
    messages: list[str] = []
    conclusion = extract_medical_line(raw_text, ("Заключение", "Вывод", "Заключительный диагноз"))
    diagnosis = extract_medical_line(raw_text, ("Диагноз", "Предварительный диагноз", "Клинический диагноз"))
    complaints = extract_medical_line(raw_text, ("Жалобы", "Повод обращения"))
    recommendations = extract_medical_line(raw_text, ("Рекомендации", "Рекомендовано", "Назначения", "План"))
    description = extract_medical_line(raw_text, ("Описание", "Результаты", "Осмотр", "Объективно"))

    if document_type == "ophthalmology_report":
        messages.extend(build_ophthalmology_patient_conclusion(raw_text, complaints, conclusion, recommendations))
    elif document_type == "mri_report":
        if conclusion:
            messages.append(f"Главный медицинский смысл документа: {conclusion}")
        elif diagnosis:
            messages.append(f"В документе указана врачебная формулировка или гипотеза: {diagnosis}")
        else:
            messages.extend(build_mri_patient_conclusion(raw_text, description))
        if recommendations:
            messages.append(f"Врачебный план или рекомендации: {recommendations}")
    elif document_type in {"ultrasound_report", "doctor_conclusion", "discharge_summary"}:
        if conclusion:
            messages.append(f"Главный медицинский смысл документа: {conclusion}")
        elif diagnosis:
            messages.append(f"В документе указана врачебная формулировка или гипотеза: {diagnosis}")
        elif description:
            messages.append(f"В документе описано: {description}")
        if recommendations:
            messages.append(f"Врачебный план или рекомендации: {recommendations}")
    elif document_type == "prescription":
        if recommendations or description:
            messages.append(f"Документ похож на назначения: {recommendations or description}")
        messages.append("Назначения нельзя менять самостоятельно; безопасная задача приложения - напомнить, что принимать, и подготовить вопросы врачу.")
    elif document_type == "patient_guidance":
        messages.append("Это справочный материал или памятка. Ее можно использовать только если врач подтвердил, что она подходит именно вашему состоянию.")
    else:
        if conclusion or diagnosis or description:
            messages.append(f"Главное, что удалось прочитать в документе: {conclusion or diagnosis or description}")

    key_findings = [] if conclusion else extract_clinical_findings(raw_text, document_type)
    for finding in key_findings:
        if finding not in " ".join(messages):
            messages.append(f"Важная фраза из документа: {finding}")
        if len(messages) >= 4:
            break

    if not messages and raw_text:
        messages.append(f"Документ относится к типу «{document_label}», но в прочитанном тексте нет достаточно четкого заключения или числовых показателей для медицинского вывода.")
    return dedupe(messages)


def build_mri_patient_conclusion(raw_text: str, description: str | None) -> list[str]:
    messages: list[str] = []
    lowered = raw_text.lower()
    if "срединные структуры не смещены" in lowered:
        messages.append("По описанию МРТ срединные структуры мозга не смещены.")

    notable_sentences: list[str] = []
    search_text = description or raw_text
    for sentence in split_patient_sentences(search_text):
        sentence_lower = sentence.lower()
        if is_administrative_sentence(sentence_lower):
            continue
        if any(term in sentence_lower for term in ("желудоч", "расшир", "очаг", "кист", "атроф", "стеноз", "компресс")):
            cleaned = clean_patient_fragment(sentence, 260)
            if cleaned and cleaned not in notable_sentences:
                notable_sentences.append(cleaned)
        if len(notable_sentences) >= 2:
            break

    for sentence in notable_sentences:
        messages.append(f"Отмечено в описании: {sentence}")

    if messages:
        messages.append("Итоговый вывод в прочитанном тексте не выделен отдельно, поэтому главный смысл лучше сверить с оригиналом и врачом.")
    return messages


def build_ophthalmology_patient_conclusion(
    raw_text: str,
    complaints: str | None,
    conclusion: str | None,
    recommendations: str | None,
) -> list[str]:
    messages: list[str] = []
    if complaints:
        messages.append(f"Документ связан с офтальмологическим осмотром; повод обращения: {complaints}")
    if conclusion:
        messages.append(f"Главное из заключения офтальмолога: {conclusion}")
    if "периметр" in raw_text.lower():
        messages.append("Указана проверка полей зрения, поэтому важно обсудить с врачом динамику зрения и связь результата с неврологическими жалобами, если они есть.")
    vision_line = re.search(r"VIS\s*=\s*([0-9.,\s/]+)", raw_text, flags=re.IGNORECASE)
    vision_values = re.findall(r"[0-9]+[.,]?[0-9]*", vision_line.group(1)) if vision_line else []
    if vision_values:
        values = ", ".join(value.replace(",", ".") for value in vision_values[:2])
        messages.append(f"Острота зрения в тексте распознана примерно как {values}; эти цифры лучше сверить с оригиналом и предыдущими измерениями.")
    if recommendations:
        messages.append(f"Рекомендации в документе: {recommendations}")
    return messages


def extract_medical_line(text: str, labels: tuple[str, ...], limit: int = 340) -> str | None:
    if not text:
        return None
    label_pattern = "|".join(re.escape(label) for label in labels)
    stop_pattern = (
        r"Жалобы|Анамнез|Осмотр|Объективно|Описание|Результаты|Заключение|Вывод|Рекомендации|Рекомендовано|Назначения|"
        r"Диагноз|План|Лечение|Комментарий|Дата|Пациент|Врач|Подпись|Status Localis|"
        r"Дополнительные методы исследования|Дополнительные исследования"
    )
    match = re.search(
        rf"(?:^|\n)\s*(?:{label_pattern})(?![A-Za-zА-Яа-яЁё])\s*[:.\-]?\s*(.+?)(?=\n\s*(?:{stop_pattern})(?:\s*[:.\-]|\s+)|\Z)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    fragment = re.split(
        r"\s+(?:VIS\s*=|Рекомендации|Рекомендовано|Назначения|Диагноз|Заключение|Вывод|Дата|Врач)\s*[:=]?",
        match.group(1),
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return clean_patient_fragment(fragment, limit)


def extract_clinical_findings(text: str, document_type: str) -> list[str]:
    terms_by_type = {
        "mri_report": ("не выявлено", "очаг", "киста", "стеноз", "компресс", "атроф", "образован", "рекоменд"),
        "ultrasound_report": ("стеноз", "бляш", "кровоток", "диаметр", "скорость", "рекоменд"),
        "doctor_conclusion": ("диагноз", "предвар", "рекоменд", "контроль", "назнач", "осмотр"),
        "ophthalmology_report": ("vis", "периметр", "давлен", "сетчат", "нерв", "глауком", "контроль", "od", "os"),
        "discharge_summary": ("диагноз", "выпис", "рекоменд", "контроль", "лечение"),
    }
    terms = terms_by_type.get(document_type, ("заключ", "рекоменд", "диагноз", "контроль", "назнач"))
    findings: list[str] = []
    for sentence in split_patient_sentences(text):
        lowered = sentence.lower()
        if is_administrative_sentence(lowered):
            continue
        if any(term in lowered for term in terms):
            cleaned = clean_patient_fragment(sentence, 260)
            if cleaned:
                findings.append(cleaned)
        if len(findings) >= 4:
            break
    return dedupe(findings)


def has_urgent_terms(text: str) -> bool:
    lowered = text.lower()
    urgent_terms = {
        "срочно",
        "экстренно",
        "неотлож",
        "кровоизлия",
        "инсульт",
        "тромб",
        "эмбол",
        "опухол",
        "злокаче",
        "компрессия",
        "отслойка",
        "резкое снижение зрения",
    }
    return any(term in lowered for term in urgent_terms)


def clean_patient_fragment(value: Any, limit: int = 300) -> str | None:
    if not value:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    if is_administrative_sentence(text.lower()):
        return None
    if text.lower() in {"врача", "офтальмолога", "невролога", "терапевта", "кардиолога", "эндокринолога"}:
        return None
    if len(text.split()) == 1 and len(text) < 18:
        return None
    if len(text) <= limit:
        return text
    return text[:limit].rstrip(" ,.;:-") + "..."


def split_patient_sentences(text: str) -> list[str]:
    prepared = re.sub(r"\s+", " ", text).strip()
    if not prepared:
        return []
    return [item.strip(" -•") for item in re.split(r"(?<=[.!?])\s+|;\s+", prepared) if item.strip(" -•")]


def normalize_report_text(value: Any) -> str:
    if not value:
        return ""
    return re.sub(r"\n{3,}", "\n\n", str(value)).strip()


def is_administrative_sentence(lowered: str) -> bool:
    administrative_terms = (
        "государственное",
        "университет",
        "министерств",
        "пациент",
        "дата рождения",
        "ист. болезни",
        "болезни:",
        "тел.",
        "адрес",
        "паспорт",
        "снилс",
        "полис",
    )
    return any(term in lowered for term in administrative_terms)


def format_observation_plain(item: dict[str, Any]) -> str:
    name = str(item.get("name") or "показатель")
    value = str(item.get("value") or "нет значения")
    unit = f" {item.get('unit')}" if item.get("unit") else ""
    direction = "выше" if item.get("abnormal_flag") == "high" else "ниже"
    reference = item.get("reference_range") or "референс не указан"
    return f"{name} {value}{unit}, {direction} референса {reference}"


def build_plain_language_section(
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    document_type = analysis.get("document_type")
    lab_explanations = explain_lab_observations(observations) if observations else []

    if document_type == "lab_result" and lab_explanations and not warnings:
        return lab_explanations

    document_explanations = explain_document_plainly(analysis, warnings)
    if lab_explanations:
        return dedupe(lab_explanations + document_explanations)[:8]
    return document_explanations


def build_question_response_section(
    question: str,
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    question_lower = question.lower()
    messages = [
        "Отвечаю только по данным выбранного документа и без постановки диагноза.",
    ]
    if warnings:
        messages.append("Перед ответом важно сверить документ: часть текста или чисел могла быть прочитана не полностью точно.")

    matched = [
        item
        for item in observations
        if item.get("name") and str(item["name"]).lower() in question_lower
    ]
    if matched:
        messages.append("По вопросу нашлись связанные показатели:")
        messages.extend(format_observation(item) for item in matched[:5])
        messages.append("Смысл этих значений зависит от симптомов, подготовки к анализу, лекарств, возраста и динамики прошлых результатов.")
    elif abnormal:
        names = ", ".join(str(item.get("name")) for item in abnormal[:4] if item.get("name"))
        messages.append(f"В документе уже выделены показатели вне референса: {names}. Их лучше обсуждать с врачом вместе с жалобами и предыдущими анализами.")
    elif observations:
        messages.append("В извлеченных показателях явного выхода за референсы не выделено, но это не исключает проблему при наличии симптомов.")
    else:
        messages.append("В документе нет числовых показателей, поэтому ответ должен опираться на текст заключения и рекомендации врача.")

    medication_terms = {"лекар", "препарат", "доз", "таблет", "антибиот", "бад", "назнач"}
    if any(term in question_lower for term in medication_terms):
        messages.append("Я не могу назначать препараты, менять дозировки или отменять лечение. Это нужно обсуждать с врачом, который видит полную историю.")

    repeat_terms = {"повтор", "когда", "срок", "контрол", "динамик"}
    if any(term in question_lower for term in repeat_terms):
        messages.append("Для решения о сроке повторного анализа нужна динамика, симптомы и причина назначения анализа. Безопасный следующий шаг - подготовить вопрос врачу о сроке контроля.")

    doctor_terms = {"врач", "спрос", "прием", "консультац"}
    if any(term in question_lower for term in doctor_terms):
        messages.append("На прием стоит взять оригинал документа, список лекарств/БАДов, симптомы, дату анализа и предыдущие результаты для сравнения.")

    if analysis.get("document_date") is None:
        messages.append("Дата документа не определена автоматически, поэтому перед медицинской timeline ее нужно уточнить по оригиналу.")

    return dedupe(messages)


def build_short_section(
    document: dict[str, Any],
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    warnings: list[str],
) -> str:
    doc_type = analysis.get("document_type_label") or "медицинский документ"
    has_text = bool(str(analysis.get("raw_text") or analysis.get("text_preview") or "").strip())
    if warnings and not has_text:
        return (
            f"{doc_type} пока не удалось прочитать достаточно надежно. "
            "Я сохраню документ и попробую разобрать его автоматически; до этого медицинское объяснение будет ограничено."
        )
    if warnings:
        return (
            f"Это {doc_type.lower()}; часть данных требует подтверждения. "
            "Перед медицинскими выводами важно сверить дату, тип документа и ключевые показатели."
        )
    if abnormal:
        return (
            f"В документе найдено {len(abnormal)} показателя вне референса. "
            "Это не диагноз, но эти значения стоит обсудить с врачом в контексте симптомов и прошлых данных."
        )
    if observations:
        return (
            f"Документ разобран: найдено {len(observations)} показателя. "
            "Явные выходы за референсы не выделены, но итог зависит от симптомов, подготовки к анализу и динамики."
        )
    if has_text:
        conclusion = build_patient_conclusion_section(document, analysis, observations, abnormal, warnings)
        for item in conclusion:
            if "не диагноз" not in item.lower() and "срочного вывода" not in item.lower():
                return item
        return f"Документ относится к типу «{doc_type}». Я выделю медицинский смысл, важные фразы и вопросы врачу без постановки диагноза."
    return (
        f"{doc_type} сохранен. Приложение пока не видит достаточно данных для медицинского объяснения, поэтому документ нужно перечитать автоматически или уточнить данные в карточке."
    )


def build_facts_section(
    document: dict[str, Any],
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    facts = [
        f"Файл: {document.get('original_filename') or 'не указан'}.",
        f"Тип: {analysis.get('document_type_label') or 'не определен'}.",
        f"Дата документа: {analysis.get('document_date') or 'не определена'}.",
        f"Статус проверки: {'проверен пользователем' if document.get('status') == 'reviewed' else 'нужна ручная проверка'}.",
    ]
    if observations:
        facts.append("Извлеченные показатели:")
        facts.extend(format_observation(item) for item in observations[:10])
        if len(observations) > 10:
            facts.append(f"Еще {len(observations) - 10} показателей скрыты в кратком ответе.")
    else:
        facts.append("Структурированные показатели пока не найдены.")
    if warnings:
        facts.append("Предупреждения обработки:")
        facts.extend(f"- {warning}" for warning in warnings)
    return facts


def build_interpretation_section(
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    unknown: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    if warnings:
        return [
            "Интерпретация ограничена качеством распознавания. Нельзя надежно трактовать документ, пока не проверены оригинал, дата и показатели.",
            "Если значение выглядит опасным или неожиданным, сначала исключите ошибку прочтения текста или числа.",
        ]

    messages: list[str] = []
    if abnormal:
        for item in abnormal[:5]:
            direction = "выше" if item.get("abnormal_flag") == "high" else "ниже"
            messages.append(
                f"{item.get('name')} {direction} указанного референса. Возможное значение зависит от симптомов, возраста, лекарств, подготовки к анализу и сопутствующих заболеваний."
            )
        messages.append("По одному документу нельзя делать окончательный вывод. Нужна динамика и клинический контекст.")
    elif observations:
        messages.append("По извлеченным показателям явного выхода за референсы не найдено.")
        messages.append("Нормальные значения не исключают заболевание, если есть симптомы или врачебные находки.")
    else:
        messages.append("Документ больше похож на заключение без числовых лабораторных значений.")
        messages.append("Основной смысл нужно проверять по тексту заключения и рекомендациям врача.")

    if unknown:
        messages.append("Часть показателей нельзя оценить без единиц измерения или референсов.")
    if analysis.get("needs_user_review"):
        messages.append("Так как документ требует проверки, выводы нужно считать черновыми.")
    return messages


def build_rule_out_section(analysis: dict[str, Any], abnormal: list[dict[str, Any]], warnings: list[str]) -> list[str]:
    items = []
    if warnings:
        items.append("Ошибку распознавания текста, даты или чисел.")
    if abnormal:
        items.append("Временные причины отклонений: инфекция, стресс, физическая нагрузка, лекарства, подготовка к анализу.")
        items.append("Нужно сопоставить отклонения с жалобами, осмотром и предыдущими результатами.")
    if analysis.get("document_type") in {"mri_report", "ultrasound_report", "imaging_study"}:
        items.append("Нужно понять, требует ли находка очной консультации специалиста или контрольного обследования.")
    if not items:
        items.append("По текущим данным отдельного опасного сценария не выделено, но это не заменяет врачебную оценку.")
    return items


def build_safe_actions_section(document: dict[str, Any], analysis: dict[str, Any], warnings: list[str]) -> list[str]:
    actions = [
        "Сверить карточку с оригиналом документа.",
        "Не менять лекарства, дозировки или назначения без врача.",
    ]
    if document.get("status") != "reviewed" or analysis.get("needs_user_review"):
        actions.append("Подтвердить данные после проверки оригинала.")
    if warnings:
        actions.append("Повторно прочитать документ или уточнить ключевые значения и дату в карточке.")
    actions.append("Сохранить этот документ в timeline, чтобы сравнивать его с будущими результатами.")
    return actions


def build_doctor_questions_section(
    analysis: dict[str, Any],
    observations: list[dict[str, Any]],
    abnormal: list[dict[str, Any]],
    warnings: list[str],
) -> list[str]:
    questions = []
    for item in abnormal[:4]:
        direction = "выше" if item.get("abnormal_flag") == "high" else "ниже"
        questions.append(f"Что может объяснять, что {item.get('name')} {direction} референса?")
    if warnings:
        questions.append("Какие данные из оригинала документа нужно проверить в первую очередь?")
    if not analysis.get("document_date"):
        questions.append("Какая дата документа должна быть использована для медицинской timeline?")
    if observations:
        questions.append("Нужно ли сравнить эти показатели с предыдущими анализами и в какой срок повторить контроль?")
    else:
        questions.append("Какие ключевые выводы из этого заключения стоит добавить в историю здоровья?")
    questions.append("Есть ли симптомы или факторы риска, при которых нужно обратиться раньше планового визита?")
    return dedupe(questions)[:6]


def needs_human_review(document: dict[str, Any]) -> bool:
    if document.get("status") == "reviewed":
        return False
    analysis = document.get("analysis") or {}
    return bool(analysis.get("needs_user_review") or analysis.get("warnings"))


def has_document_type(documents: list[dict[str, Any]], document_types: set[str]) -> bool:
    return any((document.get("analysis") or {}).get("document_type") in document_types for document in documents)


def has_any_term(value: str, terms: set[str]) -> bool:
    lowered = value.lower()
    return any(term in lowered for term in terms)


def sort_documents_by_date(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        documents,
        key=lambda item: (item.get("analysis") or {}).get("document_date") or item.get("created_at") or "",
        reverse=True,
    )


def documents_in_last_days(documents: list[dict[str, Any]], days: int) -> list[dict[str, Any]]:
    cutoff = date.today() - timedelta(days=days)
    result = []
    for document in documents:
        raw_date = (document.get("analysis") or {}).get("document_date")
        if not raw_date:
            continue
        try:
            parsed = date.fromisoformat(raw_date)
        except ValueError:
            continue
        if parsed >= cutoff:
            result.append(document)
    return result


def collect_observations_with_sources(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    observations = []
    for document in documents:
        analysis = document.get("analysis") or {}
        for observation in analysis.get("observations") or []:
            enriched = dict(observation)
            enriched["_source_file"] = document.get("original_filename")
            enriched["_source_label"] = patient_document_title(document)
            enriched["_source_document_id"] = document.get("id")
            enriched["_source_date"] = analysis.get("document_date")
            enriched["_source_review_status"] = "проверен" if document.get("status") == "reviewed" else "нужна проверка"
            observations.append(enriched)
    return observations


def find_observations_by_terms(observations: list[dict[str, Any]], terms: set[str]) -> list[dict[str, Any]]:
    matched = []
    for observation in observations:
        name = normalize_observation_name(str(observation.get("name") or ""))
        if any(term in name for term in terms):
            matched.append(observation)
    return matched


def build_observation_trends(documents: list[dict[str, Any]]) -> list[str]:
    grouped: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for document in documents:
        document_date = (document.get("analysis") or {}).get("document_date")
        if not document_date:
            continue
        for observation in (document.get("analysis") or {}).get("observations") or []:
            name = normalize_observation_name(str(observation.get("name") or ""))
            if name:
                grouped[name].append((document_date, observation))

    trends = []
    for _, items in grouped.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda item: item[0])
        first_date, first = items[0]
        last_date, last = items[-1]
        first_value = format_observation_value(first)
        last_value = format_observation_value(last)
        trends.append(
            f"{last.get('name')}: было {first_value} ({first_date}), стало {last_value} ({last_date})."
        )
    return trends


def normalize_observation_name(value: str) -> str:
    return " ".join(value.lower().replace("ё", "е").split())


def format_observation_value(item: dict[str, Any]) -> str:
    value = str(item.get("value") or "нет значения")
    unit = f" {item.get('unit')}" if item.get("unit") else ""
    return f"{value}{unit}"


def format_document_line(document: dict[str, Any]) -> str:
    analysis = document.get("analysis") or {}
    date_label = analysis.get("document_date") or "дата не определена"
    type_label = analysis.get("document_type_label") or "документ"
    review = "проверен" if document.get("status") == "reviewed" else "нужна проверка"
    return f"{format_human_date(str(date_label))}: {type_label}, {review}."


def format_observation(item: dict[str, Any]) -> str:
    value = str(item.get("value") or "нет значения")
    unit = f" {item.get('unit')}" if item.get("unit") else ""
    reference = item.get("reference_range") or "референс не указан"
    flag = {
        "normal": "в референсе",
        "high": "выше референса",
        "low": "ниже референса",
        "unknown": "требует проверки",
    }.get(str(item.get("abnormal_flag")), "требует проверки")
    return f"- {item.get('name')}: {value}{unit}; референс: {reference}; статус: {flag}."


def format_observation_with_source(item: dict[str, Any]) -> str:
    source_date = item.get("_source_date") or "дата не определена"
    source_label = item.get("_source_label") or "источник не указан"
    review_status = item.get("_source_review_status") or "статус проверки не указан"
    if source_date:
        return f"{format_observation(item)} Источник: {source_label}, {review_status}."
    return f"{format_observation(item)} Источник: {source_label}, {review_status}."


def clean_question(question: str | None) -> str | None:
    if not question:
        return None
    cleaned = " ".join(str(question).split())
    return cleaned[:500] or None


def dedupe(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
