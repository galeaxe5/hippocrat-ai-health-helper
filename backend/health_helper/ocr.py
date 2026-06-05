from __future__ import annotations

import shutil
import shlex
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import settings


@dataclass
class OcrResult:
    text: str
    method: str
    warnings: list[str]


def find_executable(name: str) -> str | None:
    """Find CLI tools in normal PATH and common Homebrew/server locations."""

    found = shutil.which(name)
    if found:
        return found

    for directory in ("/usr/local/bin", "/opt/homebrew/bin", "/usr/bin", "/bin"):
        candidate = Path(directory) / name
        if candidate.exists() and candidate.is_file():
            return str(candidate)
    return None


def get_ocr_runtime_status() -> dict[str, object]:
    tesseract_path = find_executable("tesseract")
    pdftoppm_path = find_executable("pdftoppm")
    return {
        "tesseract": bool(tesseract_path),
        "tesseract_path": tesseract_path,
        "pdftoppm": bool(pdftoppm_path),
        "pdftoppm_path": pdftoppm_path,
        "languages": settings.OCR_LANGUAGES,
        "remote_ocr_enabled": remote_ocr_configured(),
        "remote_ocr_host": settings.REMOTE_OCR_SSH_HOST if remote_ocr_configured() else "",
    }


def extract_image_text(file_path: Path) -> OcrResult:
    converted_path: Path | None = None
    if file_path.suffix.lower() == ".heic":
        converted = convert_heic_to_png(file_path)
        if converted is None:
            return OcrResult(
                text="",
                method="image_pending_ocr",
                warnings=["HEIC сохранен, но конвертер HEIC в PNG не установлен. Нужна серверная обработка или повторная загрузка в JPG/PDF."],
            )
        converted_path = converted
        file_path = converted_path

    try:
        return run_tesseract(file_path, "image_ocr")
    finally:
        if converted_path:
            converted_path.unlink(missing_ok=True)


def extract_pdf_page_ocr_text(file_path: Path, page_number: int) -> OcrResult:
    pdftoppm_path = find_executable("pdftoppm")
    if not pdftoppm_path:
        remote_result = run_remote_pdf_page_ocr(file_path, page_number)
        if remote_result:
            return remote_result
        return OcrResult(
            text="",
            method="pdf_page_pending_ocr",
            warnings=["Страница PDF не содержит текстовый слой. Для OCR PDF нужно установить poppler-utils локально или включить remote OCR."],
        )

    with tempfile.TemporaryDirectory() as tmp_dir:
        prefix = Path(tmp_dir) / "page"
        command = [
            pdftoppm_path,
            "-f",
            str(page_number),
            "-l",
            str(page_number),
            "-r",
            "220",
            "-png",
            str(file_path),
            str(prefix),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=settings.OCR_TIMEOUT_SECONDS, check=False)
        if completed.returncode != 0:
            error = (completed.stderr or "").strip()
            return OcrResult(
                text="",
                method="pdf_page_pending_ocr",
                warnings=[f"Страница {page_number}: OCR PDF не выполнен.", error[:300] if error else "pdftoppm завершился с ошибкой."],
            )
        images = sorted(Path(tmp_dir).glob("page-*.png"))
        if not images:
            return OcrResult(
                text="",
                method="pdf_page_pending_ocr",
                warnings=[f"Страница {page_number}: OCR PDF не создал изображение страницы."],
            )
        return run_tesseract(images[0], "pdf_page_ocr")


def run_tesseract(file_path: Path, success_method: str) -> OcrResult:
    tesseract_path = find_executable("tesseract")
    if not tesseract_path:
        remote_result = run_remote_tesseract(file_path, success_method)
        if remote_result:
            return remote_result
        return OcrResult(
            text="",
            method="image_pending_ocr",
            warnings=[
                "Файл сохранен. Для OCR нужно установить Tesseract OCR локально или включить remote OCR.",
            ],
        )

    command = [
        tesseract_path,
        str(file_path),
        "stdout",
        "-l",
        settings.OCR_LANGUAGES,
        "--psm",
        "6",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return OcrResult(
            text="",
            method="image_pending_ocr",
            warnings=["OCR изображения превысил лимит времени. Документ сохранен для повторной обработки."],
        )

    if completed.returncode != 0:
        error = (completed.stderr or "").strip()
        return OcrResult(
            text="",
            method="image_pending_ocr",
            warnings=[
                "OCR изображения не выполнен.",
                error[:300] if error else "Tesseract завершился с ошибкой без подробностей.",
            ],
        )

    text = completed.stdout.strip()
    if not text:
        return OcrResult(
            text="",
            method="image_pending_ocr",
            warnings=["OCR изображения выполнен, но текст не найден. Нужна ручная проверка качества фото."],
        )

    return OcrResult(text=text, method=success_method, warnings=[])


def remote_ocr_configured() -> bool:
    return bool(settings.REMOTE_OCR_ENABLED and settings.REMOTE_OCR_SSH_HOST)


def remote_ssh_base() -> list[str]:
    command = ["ssh"]
    if settings.REMOTE_OCR_SSH_CONFIG:
        command.extend(["-F", settings.REMOTE_OCR_SSH_CONFIG])
    command.append(settings.REMOTE_OCR_SSH_HOST)
    return command


def remote_scp_base() -> list[str]:
    command = ["scp"]
    if settings.REMOTE_OCR_SSH_CONFIG:
        command.extend(["-F", settings.REMOTE_OCR_SSH_CONFIG])
    return command


def run_remote_tesseract(file_path: Path, success_method: str) -> OcrResult | None:
    if not remote_ocr_configured():
        return None

    remote_dir = f"{settings.REMOTE_OCR_TMP_DIR.rstrip('/')}/aihh-ocr-{uuid.uuid4().hex}"
    remote_input = f"{remote_dir}/input{file_path.suffix.lower() or '.bin'}"
    setup = subprocess.run(
        [*remote_ssh_base(), "mkdir", "-p", remote_dir],
        capture_output=True,
        text=True,
        timeout=settings.OCR_TIMEOUT_SECONDS,
        check=False,
    )
    if setup.returncode != 0:
        return remote_failure_result("image_pending_ocr", "Remote OCR недоступен.", setup.stderr)

    try:
        copied = subprocess.run(
            [*remote_scp_base(), str(file_path), f"{settings.REMOTE_OCR_SSH_HOST}:{remote_input}"],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if copied.returncode != 0:
            return remote_failure_result("image_pending_ocr", "Файл не удалось отправить на remote OCR.", copied.stderr)

        script = " ".join(
            [
                "tesseract",
                shlex.quote(remote_input),
                "stdout",
                "-l",
                shlex.quote(settings.OCR_LANGUAGES),
                "--psm",
                "6",
            ]
        )
        completed = subprocess.run(
            [*remote_ssh_base(), script],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode != 0:
            return remote_failure_result("image_pending_ocr", "Remote OCR изображения не выполнен.", completed.stderr)
        text = completed.stdout.strip()
        if not text:
            return OcrResult(
                text="",
                method="image_pending_ocr",
                warnings=["Remote OCR выполнен, но текст не найден. Нужна ручная проверка качества файла."],
            )
        return OcrResult(text=text, method=f"{success_method}_remote", warnings=[])
    except subprocess.TimeoutExpired:
        return OcrResult(text="", method="image_pending_ocr", warnings=["Remote OCR превысил лимит времени."])
    finally:
        cleanup_remote_dir(remote_dir)


def run_remote_pdf_page_ocr(file_path: Path, page_number: int) -> OcrResult | None:
    if not remote_ocr_configured():
        return None

    remote_dir = f"{settings.REMOTE_OCR_TMP_DIR.rstrip('/')}/aihh-ocr-{uuid.uuid4().hex}"
    remote_input = f"{remote_dir}/input.pdf"
    setup = subprocess.run(
        [*remote_ssh_base(), "mkdir", "-p", remote_dir],
        capture_output=True,
        text=True,
        timeout=settings.OCR_TIMEOUT_SECONDS,
        check=False,
    )
    if setup.returncode != 0:
        return remote_failure_result("pdf_page_pending_ocr", "Remote OCR недоступен.", setup.stderr)

    try:
        copied = subprocess.run(
            [*remote_scp_base(), str(file_path), f"{settings.REMOTE_OCR_SSH_HOST}:{remote_input}"],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if copied.returncode != 0:
            return remote_failure_result("pdf_page_pending_ocr", "PDF не удалось отправить на remote OCR.", copied.stderr)

        script = " ".join(
            [
                "set -e;",
                "pdftoppm",
                "-f",
                str(page_number),
                "-l",
                str(page_number),
                "-r",
                "220",
                "-png",
                shlex.quote(remote_input),
                shlex.quote(f"{remote_dir}/page"),
                ">/dev/null;",
                "image=$(find",
                shlex.quote(remote_dir),
                "-maxdepth 1 -name 'page-*.png' | head -n 1);",
                "test -n \"$image\";",
                "tesseract \"$image\" stdout -l",
                shlex.quote(settings.OCR_LANGUAGES),
                "--psm 6",
            ]
        )
        completed = subprocess.run(
            [*remote_ssh_base(), script],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode != 0:
            return remote_failure_result("pdf_page_pending_ocr", f"Remote OCR PDF страницы {page_number} не выполнен.", completed.stderr)
        text = completed.stdout.strip()
        if not text:
            return OcrResult(
                text="",
                method="pdf_page_pending_ocr",
                warnings=[f"Remote OCR PDF страницы {page_number} выполнен, но текст не найден."],
            )
        return OcrResult(text=text, method="pdf_page_ocr_remote", warnings=[])
    except subprocess.TimeoutExpired:
        return OcrResult(text="", method="pdf_page_pending_ocr", warnings=[f"Remote OCR PDF страницы {page_number} превысил лимит времени."])
    finally:
        cleanup_remote_dir(remote_dir)


def remote_failure_result(method: str, message: str, stderr: str | None) -> OcrResult:
    details = (stderr or "").strip()
    warnings = [message]
    if details:
        warnings.append(details[:300])
    return OcrResult(text="", method=method, warnings=warnings)


def cleanup_remote_dir(remote_dir: str) -> None:
    if not remote_ocr_configured():
        return
    subprocess.run(
        [*remote_ssh_base(), "rm", "-rf", remote_dir],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def convert_heic_to_png(file_path: Path) -> Path | None:
    heif_convert = find_executable("heif-convert")
    if heif_convert:
        target = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
        completed = subprocess.run(
            [heif_convert, str(file_path), str(target)],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode == 0 and target.exists() and target.stat().st_size > 0:
            return target
        target.unlink(missing_ok=True)

    sips = find_executable("sips")
    if sips:
        target = Path(tempfile.NamedTemporaryFile(suffix=".png", delete=False).name)
        completed = subprocess.run(
            [sips, "-s", "format", "png", str(file_path), "--out", str(target)],
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode == 0 and target.exists() and target.stat().st_size > 0:
            return target
        target.unlink(missing_ok=True)

    return None
