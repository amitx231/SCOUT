import io
import re
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

from app.services.candidates import MAX_IMPORT_ROWS, candidate_from_row

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_SPREADSHEET_BYTES = 512_000
ALIASES = {
    "name": ("name", "full name", "candidate name", "contestant name", "applicant name"),
    "first_name": ("first name", "given name"),
    "last_name": ("last name", "surname", "family name"),
    "email": ("email", "email address", "email id", "e mail"),
    "phone": ("phone", "phone number", "mobile", "mobile number", "contact number", "telephone", "mobile no", "phone no"),
    "role": ("role", "job title", "job role", "position", "applied role", "position applied for", "designation"),
    "experience": ("experience", "years of experience", "total experience", "experience years", "work experience"),
    "language": ("language", "preferred language", "interview language"),
    "contact_permission": ("contact permission", "permission to contact", "contact consent", "consent to contact"),
}
COLUMNS = {alias: key for key, aliases in ALIASES.items() for alias in aliases}


def excel_candidate_rows(sheet):
    sheet.reset_dimensions()
    columns = None
    results = []
    for number, cells in enumerate(sheet.iter_rows(max_col=64), 1):
        if number > 1000:
            raise ValueError("Use a sheet with candidate data within the first 1,000 rows")
        if columns is None:
            populated = [(i, cell.value) for i, cell in enumerate(cells) if cell.value is not None]
            if not populated:
                continue
            columns = {}
            for index, value in populated:
                header = re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()
                if field := COLUMNS.get(header):
                    if field in columns:
                        raise ValueError(f"Row {number}: keep one column for {field.replace('_', ' ')}")
                    columns[field] = index
            if "name" not in columns and "first_name" not in columns:
                raise ValueError(f"Row {number}: include a Full Name, Candidate Name or First Name column")
            continue
        mapped = {field: cells[index] for field, index in columns.items()}
        if not any(cell.value is not None and str(cell.value).strip() for cell in mapped.values()):
            continue
        if len(results) == MAX_IMPORT_ROWS:
            raise ValueError(f"Import at most {MAX_IMPORT_ROWS} candidates at once")
        if any(cell.data_type in {"f", "e"} for cell in mapped.values()):
            raise ValueError(f"Row {number}: replace formulas or cell errors with plain values")
        row = {field: "" if cell.value is None else str(cell.value).strip() for field, cell in mapped.items()}
        if not row.get("name"):
            row["name"] = " ".join(filter(None, (row.get("first_name"), row.get("last_name"))))
        if re.fullmatch(r"91[6-9][0-9]{9}", row.get("phone", "")):
            row["phone"] = "+" + row["phone"]
        results.append(candidate_from_row(row, number, require_permission=False))
    if not results:
        raise ValueError("The first worksheet has no candidate rows")
    return results


def parse_xlsx(content):
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 512 or sum(member.file_size for member in members) > 8 * 1024 * 1024:
                raise ValueError("The expanded Excel workbook is too large")
        workbook = load_workbook(io.BytesIO(content), read_only=True, keep_links=False)
        try:
            if not workbook.worksheets:
                raise ValueError("The workbook has no worksheets")
            return excel_candidate_rows(workbook.worksheets[0])
        finally:
            workbook.close()
    except (BadZipFile, DefusedXmlException, InvalidFileException, KeyError, OSError, SyntaxError) as exc:
        raise ValueError("Choose a valid, unencrypted .xlsx workbook") from exc


def excel_template():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Candidates"
    sheet.append(["Full Name", "Email Address", "Mobile Number", "Role", "Experience", "Preferred Language", "Contact Permission"])
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="6746DF")
        sheet.column_dimensions[cell.column_letter].width = 23
    for number in range(2, MAX_IMPORT_ROWS + 2):
        sheet.cell(number, 3).number_format = "@"
    data = io.BytesIO()
    workbook.save(data)
    return data.getvalue()
