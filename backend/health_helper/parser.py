from __future__ import annotations

import re
import uuid
import zipfile
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree

from .ocr import extract_image_text, extract_pdf_page_ocr_text

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover - optional runtime dependency
    PdfReader = None  # type: ignore[assignment]


DOCUMENT_TYPES = {
    "lab_result": "Лабораторный анализ",
    "ultrasound_report": "Заключение УЗИ",
    "mri_report": "Заключение МРТ",
    "imaging_study": "Пакет медицинских изображений",
    "ophthalmology_report": "Заключение офтальмолога",
    "doctor_conclusion": "Заключение врача",
    "discharge_summary": "Выписка",
    "prescription": "Назначения / рецепт",
    "patient_guidance": "Памятка / методичка",
    "unknown": "Неизвестный документ",
}

DOCUMENT_FOLDERS = {
    "lab_result": {"key": "lab_tests", "label": "Анализы"},
    "ultrasound_report": {"key": "ultrasound", "label": "УЗИ"},
    "mri_report": {"key": "mri", "label": "МРТ"},
    "imaging_study": {"key": "mri", "label": "МРТ"},
    "ophthalmology_report": {"key": "ophthalmology", "label": "Офтальмолог"},
    "doctor_conclusion": {"key": "doctor_conclusions", "label": "Заключения врачей"},
    "discharge_summary": {"key": "discharge_summaries", "label": "Выписки"},
    "prescription": {"key": "prescriptions", "label": "Назначения"},
    "patient_guidance": {"key": "patient_guidance", "label": "Памятки и методички"},
    "unknown": {"key": "other", "label": "Другое"},
}

RUSSIAN_MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


@dataclass
class Observation:
    id: str
    name: str
    value: str
    numeric_value: float | None
    unit: str | None
    reference_range: str | None
    abnormal_flag: str
    source_fragment: str
    confidence: float


def extract_text(file_path: Path, content_type: str | None = None) -> tuple[str, str, list[str]]:
    suffix = file_path.suffix.lower()
    warnings: list[str] = []

    if suffix == ".pdf" or content_type == "application/pdf":
        if PdfReader is None:
            return "", "pdf_unavailable", [
                "PDF загружен, но библиотека pypdf не установлена в текущем Python runtime."
            ]
        pages: list[str] = []
        reader = PdfReader(str(file_path))
        for page_index, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(page_text)
            else:
                ocr_result = extract_pdf_page_ocr_text(file_path, page_index)
                if ocr_result.text.strip():
                    pages.append(ocr_result.text)
                else:
                    warnings.extend(ocr_result.warnings or [f"Страница {page_index}: текст не извлечен, возможно нужен OCR."])
        return "\n\n".join(pages).strip(), "pdf_text", warnings

    if suffix in {".txt", ".md"} or (content_type or "").startswith("text/"):
        return file_path.read_text(encoding="utf-8", errors="replace"), "plain_text", warnings

    if suffix == ".docx":
        text = extract_docx_text(file_path)
        return text, "docx_text", warnings

    if suffix == ".zip" or content_type in {"application/zip", "application/x-zip-compressed"}:
        text, zip_warnings = extract_zip_medical_manifest(file_path)
        return text, "zip_manifest", zip_warnings

    if suffix in {".png", ".jpg", ".jpeg", ".heic"} or (content_type or "").startswith("image/"):
        ocr_result = extract_image_text(file_path)
        return ocr_result.text, ocr_result.method, ocr_result.warnings

    return "", "unsupported", ["Формат сохранен, но извлечение текста для него пока не поддерживается."]


def analyze_text(
    text: str,
    original_filename: str,
    extraction_method: str = "plain_text",
    warnings: Iterable[str] | None = None,
) -> dict[str, Any]:
    document_type, classification_confidence, reasons = classify_document(text, original_filename)
    folder = get_document_folder(document_type)
    document_date, document_date_precision = extract_document_date(text, original_filename)
    observations = extract_observations(text) if document_type == "lab_result" else []
    needs_review = (
        classification_confidence < 0.65
        or extraction_method in {"image_pending_ocr", "pdf_unavailable", "unsupported", "zip_manifest"}
        or not text.strip()
    )

    return {
        "document_type": document_type,
        "document_type_label": DOCUMENT_TYPES[document_type],
        "folder_key": folder["key"],
        "folder_label": folder["label"],
        "document_date": document_date,
        "document_date_precision": document_date_precision,
        "classification_confidence": classification_confidence,
        "classification_reasons": reasons,
        "extraction_method": extraction_method,
        "text_preview": make_text_preview(text),
        "raw_text": text,
        "observations": [asdict(item) for item in observations],
        "summary": build_summary(document_type, observations, text, warnings or []),
        "warnings": list(warnings or []),
        "needs_user_review": needs_review,
        "parser_version": "local-rule-parser-v0.1",
    }


def parse_document(file_path: Path, original_filename: str, content_type: str | None = None) -> dict[str, Any]:
    text, extraction_method, warnings = extract_text(file_path, content_type)
    return analyze_text(text, original_filename, extraction_method, warnings)


def classify_document(text: str, filename: str) -> tuple[str, float, list[str]]:
    combined = f"{filename}\n{text}".lower().replace("\\", "/")

    path_rules = [
        ("patient_guidance", ["памятки и методички/", "методич", "памятка", "гимнастика", "упражнения", "дневник"]),
        ("ophthalmology_report", ["офтальмолог"]),
        ("ultrasound_report", ["узи_", "уздг", "дуплекс", "артерии шеи", "бца"]),
        ("imaging_study", ["dicom", "dicomdir", ".zip"]),
        ("mri_report", ["/мрт/", "мрт_", "магнитно-резонанс"]),
        ("lab_result", ["анализы все/", "анализы_", "общий анализ крови", "биохимический анализ", "гормональные исследования", "днк", "mlpa"]),
        ("doctor_conclusion", ["заключения_неврологов", "невролог", "профессор"]),
    ]
    for document_type, patterns in path_rules:
        matched = [pattern for pattern in patterns if pattern in combined]
        if matched:
            return document_type, 0.9, [f"{document_type}: {pattern}" for pattern in matched[:4]]

    signals = {
        "lab_result": [
            "анализ",
            "лаборат",
            "гемоглобин",
            "лейкоцит",
            "тромбоцит",
            "эритроцит",
            "глюкоза",
            "холестерин",
            "креатинин",
            "алт",
            "аст",
            "tsh",
            "reference",
            "референс",
        ],
        "ultrasound_report": ["узи", "уздг", "дуплекс", "ультразвуков", "эхограф", "сонограф"],
        "mri_report": ["мрт", "магнитно-резонанс", "mri"],
        "imaging_study": ["dicom", "dicomdir", "medical images"],
        "ophthalmology_report": ["офтальмолог", "зрение", "глаз", "сетчатк", "орбит"],
        "doctor_conclusion": ["заключение", "жалобы", "анамнез", "диагноз", "рекомендации"],
        "discharge_summary": ["выписка", "выписной", "госпитализац", "стационар"],
        "prescription": ["назначено", "рецепт", "дозиров", "принимать", "курс"],
        "patient_guidance": ["памятка", "методич", "гимнастика", "упражнен", "дневник", "рекомендации для пациентов"],
    }
    scores: dict[str, int] = {}
    reasons: list[str] = []
    for document_type, keywords in signals.items():
        matched = [keyword for keyword in keywords if keyword in combined]
        if matched:
            scores[document_type] = len(matched)
            reasons.extend([f"{document_type}: {keyword}" for keyword in matched[:3]])

    if not scores:
        return "unknown", 0.35, []

    best_type = max(scores, key=scores.get)
    best_score = scores[best_type]
    confidence = min(0.95, 0.45 + best_score * 0.1)
    return best_type, round(confidence, 2), reasons[:8]


def extract_docx_text(file_path: Path) -> str:
    namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(file_path) as archive:
        xml_bytes = archive.read("word/document.xml")
    root = ElementTree.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for paragraph in root.findall(".//w:p", namespaces):
        chunks = [node.text or "" for node in paragraph.findall(".//w:t", namespaces)]
        text = "".join(chunks).strip()
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def extract_zip_medical_manifest(file_path: Path) -> tuple[str, list[str]]:
    warnings = [
        "Архив медицинских изображений сохранен как оригинал. Для просмотра снимков нужен DICOM-viewer или заключение врача-рентгенолога.",
    ]
    try:
        with zipfile.ZipFile(file_path) as archive:
            infos = [item for item in archive.infolist() if not item.is_dir()]
            names = [item.filename for item in infos]
            dicom_names = [name for name in names if is_probable_dicom_name(name)]
            dates = extract_dates_from_zip_entries(archive, infos)
    except zipfile.BadZipFile:
        return "", ["ZIP-файл сохранен, но архив не удалось прочитать. Проверьте файл вручную."]

    sample_names = "\n".join(f"- {name}" for name in names[:20])
    text = "\n".join(
        [
            "Пакет медицинских изображений",
            "Формат: ZIP/DICOM",
            f"Всего файлов: {len(names)}",
            f"Вероятных DICOM-файлов: {len(dicom_names)}",
            f"Найденные даты в DICOM/архиве: {', '.join(dates[:6]) if dates else 'не найдены'}",
            "Список файлов:",
            sample_names,
        ]
    ).strip()
    if len(names) > 20:
        text += f"\n- ... еще {len(names) - 20} файлов"
    if not dicom_names:
        warnings.append("В архиве не найдены явные DICOM-файлы по именам. Возможно, это другой тип ZIP-документа.")
    return text, warnings


def is_probable_dicom_name(name: str) -> bool:
    lowered = name.lower()
    filename = Path(lowered).name
    return (
        lowered.endswith(".dcm")
        or filename == "dicomdir"
        or "/dicom/" in lowered
        or "dicom" in lowered
        or bool(re.fullmatch(r"[0-9.]+", filename))
    )


def extract_dates_from_zip_entries(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo]) -> list[str]:
    found: list[str] = []
    for info in infos[:80]:
        found.extend(normalize_compact_dates(info.filename))
        if len(found) >= 8:
            break
        if info.file_size > 2_000_000:
            continue
        try:
            data = archive.read(info, pwd=None)[:250_000]
        except Exception:
            continue
        text = data.decode("latin-1", errors="ignore")
        found.extend(normalize_compact_dates(text))
        if len(found) >= 8:
            break
    return dedupe_strings(found)


def normalize_compact_dates(value: str) -> list[str]:
    dates: list[str] = []
    for match in re.finditer(r"(?<!\d)(20\d{2})([01]\d)([0-3]\d)(?!\d)", value):
        parsed = normalize_date_parts(match.group(1), match.group(2), match.group(3))
        if parsed:
            dates.append(parsed)
    return dates


def extract_document_date(text: str, filename: str) -> tuple[str | None, str]:
    sources = [(filename, 0), (text[:4000], 1)]
    candidates: list[tuple[str, str, int, int]] = []

    for source, source_priority in sources:
        for match in re.finditer(r"(?<!\d)(?P<day>[0-3]?\d)[.\-/](?P<month>[01]?\d)[.\-/](?P<year>20\d{2}|19\d{2})(?!\d)", source):
            parsed = normalize_date_parts(match.group("year"), match.group("month"), match.group("day"))
            if parsed and is_document_date_candidate(source, match.start(), parsed, source_priority):
                candidates.append((parsed, "day", source_priority, match.start()))

        for match in re.finditer(
            r"(?<!\d)(?P<day>[0-3]?\d)\s+"
            r"(?P<month>января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+"
            r"(?P<year>20\d{2}|19\d{2})",
            source,
            re.IGNORECASE,
        ):
            month = RUSSIAN_MONTHS[match.group("month").lower()]
            parsed = normalize_date_parts(match.group("year"), str(month), match.group("day"))
            if parsed and is_document_date_candidate(source, match.start(), parsed, source_priority):
                candidates.append((parsed, "day", source_priority, match.start()))

        for match in re.finditer(r"(?<!\d)(?P<year>20\d{2}|19\d{2})[.\-/](?P<month>[01]?\d)(?!\d)", source):
            parsed = normalize_date_parts(match.group("year"), match.group("month"), "1")
            if parsed and is_document_date_candidate(source, match.start(), parsed, source_priority):
                candidates.append((parsed, "month", source_priority, match.start()))

        for match in re.finditer(r"(?<!\d)(?P<year>20\d{2}|19\d{2})(?!\d)", source):
            parsed = normalize_date_parts(match.group("year"), "1", "1")
            if parsed and is_document_date_candidate(source, match.start(), parsed, source_priority):
                candidates.append((parsed, "year", source_priority, match.start()))

        for match in re.finditer(r"(?<!\d)(?P<year>20\d{2})(?P<month>[01]\d)(?P<day>[0-3]\d)(?!\d)", source):
            parsed = normalize_date_parts(match.group("year"), match.group("month"), match.group("day"))
            if parsed and is_document_date_candidate(source, match.start(), parsed, source_priority):
                candidates.append((parsed, "day", source_priority, match.start()))

    if not candidates:
        return None, "unknown"

    precision_order = {"day": 0, "month": 1, "year": 2}
    candidates.sort(key=lambda item: (item[2], precision_order[item[1]], item[3]))
    return candidates[0][0], candidates[0][1]


def is_document_date_candidate(source: str, start: int, parsed_date: str, source_priority: int) -> bool:
    context = source[max(0, start - 24) : start + 35].lower()
    if any(marker in context for marker in ["рожд", "д.р", "д/р", "birth", "возраст", "полных лет"]):
        return False
    if source_priority > 0 and int(parsed_date[:4]) < 2000:
        return False
    return True


def normalize_date_parts(year: str, month: str, day: str) -> str | None:
    try:
        parsed = date(int(year), int(month), int(day))
    except ValueError:
        return None
    return parsed.isoformat()


def get_document_folder(document_type: str) -> dict[str, str]:
    return DOCUMENT_FOLDERS.get(document_type, DOCUMENT_FOLDERS["unknown"])


OBSERVATION_PATTERN = re.compile(
    r"^(?P<name>[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9 /().,%+\-]{2,64}?)"
    r"\s*[:\-]?\s+"
    r"(?P<value>[<>]?\s*\d+(?:[,.]\d+)?)"
    r"\s*"
    r"(?P<unit>10\^?\d+/?[A-Za-zА-Яа-яЁё0-9^/*.-]*|10\*?\d+/?[A-Za-zА-Яа-яЁё0-9^/*.-]*|"
    r"ммоль/л|мкмоль/л|мг/дл|мг/л|г/л|ед/л|Ед/л|U/L|IU/L|%|пг|фл|нг/мл|мМЕ/л|мЕд/л|мм/ч)?"
    r"\s*"
    r"(?P<range>\(?\s*\d+(?:[,.]\d+)?\s*[-–]\s*\d+(?:[,.]\d+)?\s*\)?)?",
    re.IGNORECASE,
)


def extract_observations(text: str) -> list[Observation]:
    observations: list[Observation] = []
    seen: set[tuple[str, str, str | None]] = set()

    for raw_line in text.splitlines():
        line = normalize_line(raw_line)
        if not should_scan_line(line):
            continue
        match = OBSERVATION_PATTERN.match(line)
        if not match:
            continue

        name = cleanup_name(match.group("name"))
        value = (match.group("value") or "").replace(" ", "").replace(",", ".")
        unit = normalize_optional(match.group("unit"))
        reference_range = normalize_optional(match.group("range"))
        numeric_value = parse_numeric(value)
        if not name or numeric_value is None:
            continue

        key = (name.lower(), value, unit)
        if key in seen:
            continue
        seen.add(key)

        abnormal_flag = compute_flag(numeric_value, reference_range)
        confidence = 0.72 if unit or reference_range else 0.52
        observations.append(
            Observation(
                id=str(uuid.uuid4()),
                name=name,
                value=value,
                numeric_value=numeric_value,
                unit=unit,
                reference_range=reference_range,
                abnormal_flag=abnormal_flag,
                source_fragment=line[:240],
                confidence=confidence,
            )
        )
        if len(observations) >= 80:
            break

    return observations


def normalize_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.replace("\u00a0", " ")).strip()


def should_scan_line(line: str) -> bool:
    if len(line) < 5 or len(line) > 180:
        return False
    lowered = line.lower()
    blocked = ["дата", "пациент", "телефон", "email", "адрес", "паспорт", "страница"]
    if any(word in lowered for word in blocked):
        return False
    return bool(re.search(r"\d", line))


def cleanup_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" :-")
    name = re.sub(r"^(результат|показатель)\s+", "", name, flags=re.IGNORECASE)
    return name[:80]


def normalize_optional(value: str | None) -> str | None:
    if not value:
        return None
    normalized = re.sub(r"\s+", " ", value.strip(" ()"))
    return normalized or None


def parse_numeric(value: str) -> float | None:
    cleaned = value.replace("<", "").replace(">", "").replace(",", ".").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def compute_flag(value: float, reference_range: str | None) -> str:
    if not reference_range:
        return "unknown"
    numbers = re.findall(r"\d+(?:[,.]\d+)?", reference_range)
    if len(numbers) < 2:
        return "unknown"
    low = float(numbers[0].replace(",", "."))
    high = float(numbers[1].replace(",", "."))
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "normal"


def dedupe_strings(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def make_text_preview(text: str, limit: int = 1200) -> str:
    compact = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(compact) <= limit:
        return compact
    return compact[:limit].rstrip() + "..."


def build_summary(
    document_type: str,
    observations: list[Observation],
    text: str,
    warnings: Iterable[str],
) -> str:
    parts: list[str] = []
    if observations:
        abnormal = [item for item in observations if item.abnormal_flag in {"high", "low"}]
        parts.append(f"Найдено показателей: {len(observations)}.")
        if abnormal:
            names = ", ".join(item.name for item in abnormal[:5])
            parts.append(f"Есть значения вне указанного референса: {names}.")
        else:
            parts.append("По найденным строкам явных отклонений от указанных референсов не обнаружено.")
    elif document_type == "imaging_study" and text.strip():
        parts.append("Сохранен пакет медицинских изображений. Медицинский смысл обычно дает официальное заключение специалиста к этим снимкам.")
    elif document_type != "lab_result" and text.strip():
        parts.append("Документ прочитан. Для короткого медицинского резюме нажмите «Объяснить документ».")
    elif text.strip():
        parts.append("Документ прочитан, но отдельные показатели не выделены автоматически.")
    else:
        parts.append("Документ сохранен. Приложение попробует прочитать его автоматически.")

    if warnings:
        parts.append("Часть данных может быть прочитана неточно; проверьте ключевые даты и значения.")
    parts.append("Это не диагноз и не замена консультации врача.")
    return " ".join(parts)
