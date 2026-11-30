import csv
import io
import re
from datetime import UTC, datetime

from pydantic import ValidationError

from app.schemas.inputs import Candidate

E164 = re.compile(r"\+[1-9][0-9]{7,14}\Z")
INDIAN_MOBILE = re.compile(r"\+91[6-9][0-9]{9}\Z")
MAX_IMPORT_ROWS = 200
IMPORT_SOURCES = {"CSV declaration", "Excel declaration"}


def normalize_phone(value):
    if not value:
        return None
    number = re.sub(r"[ ().-]", "", value)
    if number.startswith("00"):
        number = "+" + number[2:]
    if re.fullmatch(r"[6-9][0-9]{9}", number):
        number = "+91" + number
    if not E164.fullmatch(number) or (number.startswith("+91") and not INDIAN_MOBILE.fullmatch(number)):
        raise ValueError("Use a valid international mobile number or a ten-digit Indian mobile number")
    return number


def candidate_from_row(row, line, *, require_permission=True):
    permission = (row.get("contact_permission") or "").strip().casefold()
    if not permission and not require_permission:
        permission = "no"
    if permission not in {"yes", "no", "true", "false", "1", "0"}:
        raise ValueError(f"Row {line}: use Yes or No for contact permission")
    try:
        phone = normalize_phone(row.get("phone") or row.get("phone_number"))
    except ValueError as exc:
        raise ValueError(f"Row {line}: {exc}") from exc
    try:
        candidate = Candidate(name=row.get("name") or "", email=row.get("email"), phone=phone,
                              role=row.get("role") or "", experience=row.get("experience") or "",
                              language=(row.get("language") or row.get("preferred_language") or "English").strip().title())
    except ValidationError as exc:
        field = str(exc.errors()[0]["loc"][0]).replace("_", " ")
        raise ValueError(f"Row {line}: check the value for {field}") from exc
    return candidate, permission in {"yes", "true", "1"}


def parse_csv(content):
    headers = {"name", "email", "phone", "phone_number", "role", "experience",
               "language", "preferred_language", "contact_permission"}
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    keys = reader.fieldnames
    if not keys or not {"name", "contact_permission"}.issubset(keys) or set(keys) - headers or len(keys) != len(set(keys)):
        raise ValueError("CSV requires name and contact_permission and accepts email, phone, role, experience and language")
    rows = []
    for line, row in enumerate(reader, 2):
        if len(rows) == MAX_IMPORT_ROWS:
            raise ValueError(f"Import at most {MAX_IMPORT_ROWS} candidates at once")
        if None in row:
            raise ValueError(f"Row {line}: there are more cells than column headers")
        rows.append(candidate_from_row(row, line))
    if not rows:
        raise ValueError("CSV has no candidates")
    return rows


async def latest_consent(db, org, candidate):
    return await db.fetchrow(
        """select * from consent_records where org_id=$1 and candidate_id=$2
           order by created_at desc,id desc limit 1""", org, candidate,
    )


def consent_valid(consent, phone, real=False):
    if not consent or not consent["contact_allowed"] or consent["phone"] != phone:
        return False
    if not real:
        return True
    return (
        consent["source"] not in IMPORT_SOURCES
        and consent["adult_tester"] and consent["transcription_allowed"]
        and (datetime.now(UTC) - consent["created_at"]).days < 30
    )
