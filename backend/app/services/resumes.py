import io
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from docx import Document
from pypdf import PdfReader

MAX_UPLOAD = 8 * 1024 * 1024
MAX_PAGES = 20
SKILLS = ("Python", "FastAPI", "Django", "PostgreSQL", "SQL", "Redis", "React",
          "TypeScript", "Docker", "Kubernetes", "AWS", "Node.js", "Java", "Go", "Git", "Figma")
MIMES = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def validate_document(filename, content):
    extension = Path(filename).suffix.lower()
    if not content or len(content) > MAX_UPLOAD or extension not in MIMES:
        raise ValueError("Upload a PDF or DOCX of up to 8 MB")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("The file is not a PDF")
    if extension == ".docx":
        try:
            with ZipFile(io.BytesIO(content)) as archive:
                if  "word/document.xml" not in archive.namelist() or len(archive.infolist()) > 1000:
                    raise ValueError("The file is not a supported DOCX")
                if sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024:
                    raise ValueError("Expanded DOCX exceeds the extraction limit")
        except BadZipFile as exc:
            raise ValueError("The file is not a DOCX") from exc
    return MIMES[extension]


def ocr_page(content, number):
    with tempfile.TemporaryDirectory() as directory:
        pdf = Path(directory, "resume.pdf")
        image = Path(directory, "page")
        pdf.write_bytes(content)
        subprocess.run(["pdftoppm", "-f", str(number), "-l", str(number), "-r", "130", "-png",
                        "-singlefile", str(pdf), str(image)], check=True, timeout=12,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.run(["tesseract", str(image.with_suffix(".png")), "stdout", "-l", "eng"],
                              check=True, timeout=12, capture_output=True, text=True).stdout


def extract_text(filename, content):
    mime = validate_document(filename, content)
    if mime == MIMES[".docx"]:
        document = Document(io.BytesIO(content))
        cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        return "\n".join([p.text for p in document.paragraphs] + cells)[:24000]
    pdf = PdfReader(io.BytesIO(content), strict=False)
    if pdf.is_encrypted or len(pdf.pages) > MAX_PAGES:
        raise ValueError("Use an unencrypted PDF of up to 20 pages")
    blocks = []
    for number, page in enumerate(pdf.pages, 1):
        text = (page.extract_text() or "").strip()
        if not text:
            text = ocr_page(content, number).strip()
        blocks.append(text)
    return "\n".join(blocks)[:24000]


def extract_claims(text):
    lines = [line.strip()[:500] for line in text.splitlines() if line.strip()]
    categories = {
        "education": r"degree|university|bachelor|master|b\.tech|m\.tech|college",
        "employment": r"engineer|developer|designer|worked|20\d{2}\s*[-–]",
        "experience": r"\byears?\b|experience",
        "projects": r"project|built|implemented|developed",
        "certifications": r"certif",
        "responsibilities": r"managed|owned|responsib|maintain|led",
        "accomplishments": r"achieved|reduced|improved|\d+%",
    }
    claims = {key: [line for line in lines if re.search(pattern, line, re.I)][:10]
              for key, pattern in categories.items()}
    skills = [skill for skill in SKILLS if re.search(rf"(?<!\w){re.escape(skill)}(?!\w)", text, re.I)]
    return {**claims, "skills": skills, "source": "self-reported resume", "text": text}


def compare_claims(claims, required):
    claimed = {skill.casefold() for skill in claims.get("skills", [])}
    text = claims.get("text", "")
    claimed.update(skill.casefold() for skill in required
                   if re.search(rf"(?<!\w){re.escape(skill)}(?!\w)", text, re.IGNORECASE))
    return {"matching_skills": [s for s in required if s.casefold() in claimed],
            "unconfirmed_skills": [s for s in required if s.casefold() not in claimed]}
