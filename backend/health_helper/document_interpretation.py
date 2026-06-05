from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocumentExplanation:
    type_text: str
    focus_points: tuple[str, ...]
    doctor_questions: tuple[str, ...]


DOCUMENT_EXPLANATIONS = {
    "mri_report": DocumentExplanation(
        type_text=(
            "МРТ-заключение простым языком описывает, что врач-рентгенолог увидел на снимках. "
            "Это важная часть картины, но не самостоятельный диагноз: смысл находок зависит от жалоб, осмотра и прошлых обследований."
        ),
        focus_points=(
            "Обратите внимание на область исследования, раздел «Заключение», размеры и локализацию находок, слова про динамику и рекомендации по контролю.",
            "Если в тексте есть формулировки вроде «требует консультации», «контроль», «очаг», «образование», «компрессия» или «стеноз», их нужно отдельно обсудить с профильным врачом.",
        ),
        doctor_questions=(
            "Связаны ли описанные изменения с моими симптомами и осмотром?",
            "Нужен ли контроль МРТ, очная консультация или дополнительные обследования?",
        ),
    ),
    "imaging_study": DocumentExplanation(
        type_text=(
            "Пакет медицинских изображений содержит снимки или архив исследования. "
            "Для медицинского смысла обычно нужен текст заключения врача-рентгенолога и сравнение с симптомами."
        ),
        focus_points=(
            "Проверьте, есть ли рядом официальное заключение с датой исследования, областью обследования и выводами врача.",
            "Сам архив снимков лучше хранить как оригинал, а медицинские выводы читать по официальному заключению специалиста.",
        ),
        doctor_questions=(
            "Есть ли официальное заключение к этим снимкам?",
            "Нужно ли сравнить снимки с предыдущим исследованием?",
        ),
    ),
    "ultrasound_report": DocumentExplanation(
        type_text=(
            "УЗИ-заключение описывает картину, которую врач увидел во время ультразвукового исследования. "
            "Оно помогает врачу принять решение, но само по себе не заменяет диагноз по симптомам, осмотру и анализам."
        ),
        focus_points=(
            "Смотрите орган или сосуды, размеры, структуру, кровоток, заключение и рекомендации.",
            "Особенно важны фразы про динамическое наблюдение, консультацию специалиста, дополнительные анализы или контрольное УЗИ.",
        ),
        doctor_questions=(
            "Что из описанного требует наблюдения, лечения или повторного контроля?",
            "Нужно ли сравнить это УЗИ с предыдущими исследованиями?",
        ),
    ),
    "doctor_conclusion": DocumentExplanation(
        type_text=(
            "Заключение врача простым языком фиксирует итог приема: жалобы, осмотр, врачебные гипотезы, выводы и рекомендации. "
            "Важно отделять подтвержденные факты от предположений и плана дальнейшей проверки."
        ),
        focus_points=(
            "Смотрите разделы про диагноз или предварительный диагноз, рекомендации, назначения, ограничения и план контроля.",
            "Если формулировки непонятны, лучше вынести их в список вопросов врачу, а не трактовать самостоятельно.",
        ),
        doctor_questions=(
            "Что в заключении является подтвержденным фактом, а что предварительной гипотезой?",
            "Какие следующие шаги, сроки контроля и признаки ухудшения нужно отслеживать?",
        ),
    ),
    "discharge_summary": DocumentExplanation(
        type_text=(
            "Выписка простым языком подводит итог лечения или обследования: с чем обратились, что нашли, что сделали и что рекомендовали дальше."
        ),
        focus_points=(
            "Ключевые места: диагнозы, проведенные процедуры, лекарства при выписке, сроки контроля, ограничения и поводы для срочного обращения.",
            "Назначения из выписки нельзя менять самостоятельно, даже если самочувствие улучшилось или ухудшилось.",
        ),
        doctor_questions=(
            "Какие назначения обязательны, на какой срок и как контролировать эффект?",
            "При каких симптомах нужно обращаться срочно, а не ждать планового приема?",
        ),
    ),
    "prescription": DocumentExplanation(
        type_text=(
            "Назначение или рецепт простым языком является планом врача: что принимать или делать, в какой дозировке и в какие сроки. "
            "Я не должен назначать, отменять или менять препараты."
        ),
        focus_points=(
            "Проверьте название препарата или процедуры, дозу, кратность, длительность, цель назначения и условия приема.",
            "Важно отдельно уточнить побочные эффекты, совместимость с текущими лекарствами, БАДами, аллергиями и заболеваниями.",
        ),
        doctor_questions=(
            "Для какой цели назначен каждый препарат или процедура?",
            "Какие побочные эффекты, взаимодействия и контрольные анализы важны именно для меня?",
        ),
    ),
    "ophthalmology_report": DocumentExplanation(
        type_text=(
            "Офтальмологическое заключение описывает состояние зрения и структур глаза. "
            "Его нужно читать вместе с жалобами, осмотром и предыдущими измерениями."
        ),
        focus_points=(
            "Смотрите OD/OS, остроту зрения, внутриглазное давление, состояние сетчатки, зрительного нерва и рекомендации.",
            "Если есть резкое ухудшение зрения, боль в глазу, вспышки, «занавес» или травма, это повод для срочной медицинской помощи.",
        ),
        doctor_questions=(
            "Какие показатели нужно контролировать в динамике?",
            "Есть ли признаки, при которых нужно обратиться срочно?",
        ),
    ),
    "patient_guidance": DocumentExplanation(
        type_text=(
            "Памятка или методичка является справочным материалом. Она может быть полезной, но не доказывает, что именно эти рекомендации подходят конкретному человеку."
        ),
        focus_points=(
            "Смотрите, для какого состояния и какой группы пациентов предназначена памятка.",
            "Перед применением упражнений, диеты, режима или ограничений важно сверить их с вашим диагнозом, симптомами и назначениями врача.",
        ),
        doctor_questions=(
            "Подходит ли эта памятка конкретно для моего состояния?",
            "Есть ли ограничения, при которых эти рекомендации лучше не выполнять?",
        ),
    ),
    "lab_result": DocumentExplanation(
        type_text=(
            "Лабораторный анализ показывает измеренные показатели крови, мочи или другого материала. "
            "Значения нужно читать по референсам конкретной лаборатории и в динамике."
        ),
        focus_points=(
            "Один анализ редко дает полный ответ. Важны подготовка к сдаче, лекарства, симптомы и сравнение с предыдущими результатами.",
            "Показатель вне референса не равен диагнозу, а показатель в референсе не всегда исключает проблему.",
        ),
        doctor_questions=(
            "Какие отклонения действительно клинически важны?",
            "Когда и какие показатели нужно проверить повторно?",
        ),
    ),
    "unknown": DocumentExplanation(
        type_text=(
            "Приложение пока не уверено, к какому виду относится документ. Файл сохранен, но для точного объяснения нужно уточнить его тип и дату в карточке."
        ),
        focus_points=(
            "Сначала нужно подтвердить тип документа, дату, автора или клинику и ключевые выводы.",
            "После уточнения типа документ можно корректнее разложить по разделам и обсудить с ассистентом.",
        ),
        doctor_questions=(
            "К какому обследованию или приему относится этот документ?",
            "Какие выводы из оригинала нужно перенести в историю здоровья?",
        ),
    ),
}


def explain_document_plainly(analysis: dict[str, Any], warnings: list[str] | None = None, limit: int = 7) -> list[str]:
    """Return conservative plain-language explanations for a medical document.

    The first priority is the extracted document content. If OCR/text is missing,
    the function falls back to document-type guidance and says what blocks the
    explanation.
    """

    document_type = str(analysis.get("document_type") or "unknown")
    explanation = DOCUMENT_EXPLANATIONS.get(document_type, DOCUMENT_EXPLANATIONS["unknown"])
    raw_text = normalize_text(analysis.get("raw_text") or analysis.get("text_preview") or "")
    messages: list[str] = []

    if warnings and not raw_text:
        messages.append(
            "Приложение пока не смогло надежно прочитать текст документа. Я сохраню документ и попробую разобрать его автоматически; пока медицинское объяснение будет ограничено."
        )
    elif warnings:
        messages.append("Текст документа прочитан не полностью уверенно, поэтому выводы ниже нужно воспринимать как предварительные и сверить с оригиналом.")

    content_messages = explain_extracted_content(document_type, raw_text)
    if content_messages:
        messages.extend(content_messages)
    else:
        messages.append(explanation.type_text)
        messages.extend(explanation.focus_points)

    summary = clean_text(analysis.get("summary"))
    if summary and not content_messages and is_patient_safe_text(summary):
        messages.append(f"Текущая выжимка системы: {summary}")

    if analysis.get("document_date") is None:
        messages.append("Дата документа пока не определена. Для истории здоровья ее нужно уточнить по оригиналу.")

    if explanation.doctor_questions:
        messages.append("Вопросы врачу: " + " ".join(explanation.doctor_questions))

    messages.append("Ограничение: это не диагноз, не назначение лечения и не замена консультации врача.")
    return dedupe(messages)[:limit]


def explain_extracted_content(document_type: str, raw_text: str) -> list[str]:
    if not raw_text:
        return []

    messages: list[str] = []
    study_name = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Наименование исследования", "Исследование", "Обследование")))
    complaints = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Жалобы", "Повод обращения")))
    conclusion = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Заключение", "Вывод", "Заключительный диагноз")))
    description = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Описание", "Результаты", "Осмотр", "Объективно", "Status Localis")))
    additional_tests = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Дополнительные методы исследования", "Дополнительные исследования")))
    recommendations = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Рекомендации", "Назначения", "План", "Лечение")))
    diagnosis = keep_meaningful_fragment(extract_labeled_section(raw_text, ("Диагноз", "Предварительный диагноз", "Клинический диагноз")))

    if study_name:
        messages.append(f"Что это за исследование: {study_name}")
    if complaints:
        messages.append(f"Повод обращения или жалобы: {complaints}")
    if conclusion:
        messages.append(f"Главное из заключения: {conclusion}")
    elif diagnosis:
        messages.append(f"Что указано как диагноз/гипотеза врача: {diagnosis}")
    elif description:
        messages.append(f"Что описано в документе: {description}")
    if additional_tests:
        messages.append(f"Какие дополнительные исследования указаны: {additional_tests}")

    domain_findings = summarize_domain_findings(document_type, raw_text)
    if domain_findings:
        messages.extend(domain_findings)

    key_findings = extract_key_findings(raw_text, document_type)
    if key_findings and not domain_findings:
        messages.append("Ключевые фразы из текста: " + "; ".join(key_findings[:4]) + ".")

    if recommendations:
        messages.append(f"Что рекомендовано в документе: {recommendations}")

    if document_type == "mri_report":
        messages.append(
            "Простым языком: это описание того, что врач увидел на снимках МРТ. Это не самостоятельный диагноз: важнее всего читать раздел «Заключение» и сравнивать его с жалобами, осмотром невролога и прошлыми исследованиями."
        )
    elif document_type == "ultrasound_report":
        messages.append(
            "Простым языком: это описание УЗИ. Важны размеры, кровоток/структура, итоговое заключение и рекомендация по контролю или консультации специалиста."
        )
    elif document_type == "doctor_conclusion":
        messages.append(
            "Простым языком: это итог приема у врача. Нужно отделить факты осмотра от предварительных гипотез и понять, какой следующий шаг врач предлагает."
        )
    elif document_type == "ophthalmology_report":
        messages.append(
            "Простым языком: это заключение по зрению и структурам глаза. Важны OD/OS, острота зрения, давление, сетчатка/зрительный нерв и рекомендации по контролю."
        )
    elif document_type == "prescription":
        messages.append(
            "Простым языком: это план назначений. Я не должен назначать, отменять или менять препараты; могу только помочь разобрать, что где написано."
        )
    elif document_type == "patient_guidance":
        messages.append(
            "Простым языком: это памятка или методичка. Ее нужно применять только если врач подтвердил, что она подходит именно к вашему состоянию."
        )

    return dedupe(messages)


def summarize_domain_findings(document_type: str, raw_text: str) -> list[str]:
    lowered = raw_text.lower()
    messages: list[str] = []
    if document_type == "ophthalmology_report":
        if "периметр" in lowered:
            messages.append("По тексту видно, что документ связан с проверкой полей зрения: указана пороговая периметрия.")
        vision_values = re.findall(r"VIS\s*=\s*([0-9]+[.,]?[0-9]*)", raw_text, flags=re.IGNORECASE)
        if vision_values:
            values = ", ".join(value.replace(",", ".") for value in vision_values[:2])
            messages.append(f"Острота зрения в распознанном тексте указана примерно как: {values}. Эти значения лучше сверить с оригиналом и динамикой.")
        if "положение правиль" in lowered or "конъюнктива" in lowered or "роговица" in lowered:
            messages.append("В наружном осмотре глаза распознан текст без явного описания грубой внешней патологии; точные формулировки нужно сверять с оригиналом.")
        if "фотореакция живая" in lowered:
            messages.append("В тексте указана живая фотореакция зрачка, что обычно относится к базовому невроофтальмологическому осмотру.")
    return dedupe(messages)


def extract_labeled_section(text: str, labels: tuple[str, ...], limit: int = 360) -> str | None:
    escaped_labels = [re.escape(label) for label in labels]
    label_pattern = "|".join(escaped_labels)
    stop_pattern = (
        r"Жалобы|Анамнез|Осмотр|Объективно|Описание|Заключение|Вывод|Рекомендации|Назначения|"
        r"Диагноз|План|Лечение|Комментарий|Дата|Пациент|Врач|Подпись|Зрение|Status Localis|"
        r"Глазное яблоко|Дополнительные методы исследования|Дополнительные исследования"
    )
    match = re.search(
        rf"(?<![A-Za-zА-Яа-яЁё])(?:{label_pattern})(?![A-Za-zА-Яа-яЁё])\s*[:.\-]?\s*(.+?)(?=\n\s*(?:{stop_pattern})(?:\s*[:.\-]|\s+)|\Z)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    return clean_text(match.group(1), limit)


def extract_key_findings(text: str, document_type: str) -> list[str]:
    terms_by_type = {
        "mri_report": ("не выявлено", "расшир", "очаг", "контраст", "рекоменд", "атроф", "стеноз", "киста", "образован"),
        "ultrasound_report": ("стеноз", "бляш", "кровоток", "диаметр", "скорость", "заключ", "рекоменд"),
        "doctor_conclusion": ("диагноз", "предвар", "рекоменд", "контроль", "назнач", "жалоб", "осмотр"),
        "ophthalmology_report": (
            "жалоб",
            "vis",
            "периметр",
            "давлен",
            "сетчат",
            "нерв",
            "глауком",
            "рекоменд",
            "контроль",
            "od",
            "os",
        ),
        "prescription": ("назнач", "принимать", "доз", "курс", "контроль", "отмен"),
    }
    terms = terms_by_type.get(document_type, ("заключ", "рекоменд", "диагноз", "контроль", "назнач"))
    findings: list[str] = []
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
    )
    for sentence in split_sentences(text):
        lowered = sentence.lower()
        if any(term in lowered for term in administrative_terms):
            continue
        if any(term in lowered for term in terms):
            cleaned = clean_text(sentence, 220)
            if cleaned:
                findings.append(cleaned)
        if len(findings) >= 5:
            break
    return dedupe(findings)


def split_sentences(text: str) -> list[str]:
    prepared = re.sub(r"\s+", " ", text).strip()
    if not prepared:
        return []
    return [item.strip(" -•") for item in re.split(r"(?<=[.!?])\s+|;\s+", prepared) if item.strip(" -•")]


def normalize_text(value: Any) -> str:
    if not value:
        return ""
    return re.sub(r"\n{3,}", "\n\n", str(value)).strip()


def clean_text(value: Any, limit: int = 280) -> str | None:
    if not value:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def keep_meaningful_fragment(value: str | None) -> str | None:
    if not value:
        return None
    letters = re.sub(r"[^A-Za-zА-Яа-яЁё]", "", value)
    if len(letters) < 12:
        return None
    return value


def is_patient_safe_text(value: str) -> bool:
    lowered = value.lower()
    hidden_terms = (
        "ocr",
        "tesseract",
        "poppler",
        "ручная проверка",
        "ручной проверки",
        "технические ограничения",
        "текст документа пока не извлечен",
        "проверьте документ вручную",
    )
    return not any(term in lowered for term in hidden_terms)


def dedupe(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
