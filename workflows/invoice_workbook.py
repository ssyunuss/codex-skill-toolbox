"""Write the printed invoice values, arithmetic checks and review notes to XLSX."""
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill


def literal(sheet, row, column, value):
    cell = sheet.cell(row, column, str(value))
    cell.data_type = "s"
    return cell


def write_workbook(report, path):
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Invoice rows"
    sheet.freeze_panes = "D9"
    sheet["B2"] = "Invoice rows"
    literal(sheet, 3, 2, report["source"])
    literal(sheet, 4, 2, report["assessment"])
    literal(sheet, 5, 2, ", ".join(report["currencyCodesObserved"]))
    headers = ("Page", "Description", "Quantity", "Unit price", "Printed amount",
               "Quantity × price", "Difference", "Review")
    for col, name in enumerate(headers, 2):
        cell = sheet.cell(8, col, name)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="23445B")
    review_fill = PatternFill("solid", fgColor="FFDF9C")
    for i, row in enumerate(report["rows"], 9):
        sheet.cell(i, 2, row["page"])
        for j, key in enumerate(("description", "quantity", "unitPrice", "amount"), 3):
            value = row[key]
            cell = sheet.cell(i, j)
            if value is not None:
                if key == "description":
                    literal(sheet, i, j, value)
                else:
                    cell.value = Decimal(str(value))
                    cell.number_format = "#,##0.00####"
            if value is None or "ocr_disagreement_" + key in row["issues"]:
                cell.fill = review_fill
                cell.comment = Comment("Check this field against the printed invoice.", "Toolbox")
        sheet.cell(i, 7, f'=IF(COUNT(D{i}:E{i})=2,ROUND(D{i}*E{i},2),"")')
        sheet.cell(i, 8, f'=IF(COUNT(F{i}:G{i})=2,ROUND(F{i}-G{i},2),"")')
        literal(sheet, i, 9, " / ".join(row["issues"]))
    for col, width in zip("BCDEFGHI", (12, 48, 14, 16, 18, 20, 16, 64)):
        sheet.column_dimensions[col].width = width
    controls = wb.create_sheet("Printed controls")
    controls.append(["Field", "Observed value"])
    for i, (key, value) in enumerate(report["controls"].items(), 2):
        literal(controls, i, 1, key)
        if value is not None:
            literal(controls, i, 2, value)
    for reason in report["issues"]:
        literal(controls, controls.max_row + 1, 1, reason)
    wb.save(path)
