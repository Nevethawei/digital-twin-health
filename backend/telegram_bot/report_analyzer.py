"""Extract lab measurements from local PDF and image files."""

import re
from typing import Optional

from . import config


DISCLAIMER = (
    "For informational support only. These observations are not a diagnosis "
    "and do not replace advice from a qualified healthcare professional."
)

FIELD_ALIASES = {
    "glucose": ("fasting blood glucose", "fasting glucose", "blood sugar", "glucose", "fbs"),
    "systolic_bp": ("systolic blood pressure", "systolic bp", "systolic", "bp sys"),
    "diastolic_bp": ("diastolic blood pressure", "diastolic bp", "diastolic", "bp dia"),
    "cholesterol": ("total cholesterol", "cholesterol"),
    "bmi": ("body mass index", "bmi"),
    "insulin": ("insulin",),
}

RECORD_FIELD_NAMES = {
    "systolic_bp": "blood_pressure_sys",
    "diastolic_bp": "blood_pressure_dia",
}


class ReportDependencyError(RuntimeError):
    """Raised when an optional local PDF/OCR dependency is unavailable."""


def extract_text_from_image(image_path: str) -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError as error:
        raise ReportDependencyError(
            "Image reading needs Pillow and pytesseract. Install the optional report dependencies."
        ) from error
    return pytesseract.image_to_string(Image.open(image_path))


def extract_text_from_pdf(pdf_path: str) -> str:
    try:
        import pdfplumber
    except ImportError as error:
        raise ReportDependencyError(
            "PDF reading needs pdfplumber. Install the optional report dependencies."
        ) from error

    text_parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _find_value(text: str, aliases: tuple[str, ...]) -> Optional[float]:
    for alias in aliases:
        pattern = rf"{re.escape(alias)}\s*(?:[:=]\s*|\s+)?(\d{{1,4}}(?:\.\d+)?)"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def parse_lab_values(text: str) -> dict:
    """Extract the supported numeric lab values from OCR/PDF text."""
    return {
        field: value
        for field, aliases in FIELD_ALIASES.items()
        if (value := _find_value(text, aliases)) is not None
    }


def to_health_record_values(values: dict) -> dict:
    """Translate report field names to the backend HealthRecord schema."""
    return {RECORD_FIELD_NAMES.get(name, name): value for name, value in values.items()}


def flag_values(values: dict) -> tuple[list[str], list[str]]:
    normal, flagged = [], []
    for field, value in values.items():
        if field not in config.NORMAL_RANGES:
            continue
        low, high, unit = config.NORMAL_RANGES[field]
        label = field.replace("_", " ").title()
        if low <= value <= high:
            normal.append(f"{label}: {value:g} {unit} (within the reference range)")
        else:
            direction = "above" if value > high else "below"
            flagged.append(
                f"{label}: {value:g} {unit} ({direction} the reference range of {low:g}–{high:g} {unit})"
            )
    return normal, flagged


def analyze_lab_text(text: str) -> dict:
    values = parse_lab_values(text)
    normal, flagged = flag_values(values)
    return {
        "type": "lab_report",
        "values": values,
        "normal_findings": normal,
        "flagged_findings": flagged,
        "disclaimer": DISCLAIMER,
    }


def analyze_image_file(image_path: str) -> dict:
    """Extract and analyze a photo locally; never send medical images to a cloud API."""
    text = extract_text_from_image(image_path)
    if text.strip():
        return analyze_lab_text(text)

    if config.ANTHROPIC_API_KEY:
        description = (
            "No readable lab text was found. For patient privacy, this bot does not "
            "upload medical images to external vision services. Please send a clearer "
            "lab-report photo or ask a qualified clinician to review the image."
        )
    else:
        description = (
            "No readable lab text was found in this image. Please send a clearer "
            "photo of the lab report or ask a qualified clinician to review it."
        )
    return {"type": "unreadable", "description": description, "disclaimer": DISCLAIMER}


def analyze_pdf_file(pdf_path: str) -> dict:
    text = extract_text_from_pdf(pdf_path)
    if not text.strip():
        return {
            "type": "unreadable",
            "description": (
                "No selectable text was found in this PDF. It may be a scanned document; "
                "please send a clear photo of the lab table or ask a clinician to review it."
            ),
            "disclaimer": DISCLAIMER,
        }
    return analyze_lab_text(text)


def format_report(analysis: dict) -> str:
    disclaimer = analysis.get("disclaimer", DISCLAIMER)
    if analysis["type"] == "unreadable":
        return f"{analysis['description']}\n\n{disclaimer}"

    values = analysis["values"]
    lines = ["Lab report summary"]
    if values:
        lines.append(f"Detected {len(values)} value(s):")
        lines.extend(f"• {field.replace('_', ' ').title()}: {value:g}" for field, value in values.items())
    else:
        lines.append("Text was available, but no supported lab values could be identified.")

    lines.append("")
    lines.append("Within reference range:")
    lines.extend(f"• {finding}" for finding in analysis["normal_findings"])
    if not analysis["normal_findings"]:
        lines.append("• None identified")

    lines.append("")
    lines.append("Outside reference range:")
    lines.extend(f"• {finding}" for finding in analysis["flagged_findings"])
    if not analysis["flagged_findings"]:
        lines.append("• None identified")

    if values:
        lines.append("")
        lines.append("Recognized values may be added to the patient record. Please verify them against the original report.")
    lines.extend(["", disclaimer])
    return "\n".join(lines)
