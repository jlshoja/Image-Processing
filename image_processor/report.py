"""Excel color report writer."""
from __future__ import annotations

import logging

from openpyxl import Workbook

from .config import Config

logger = logging.getLogger(__name__)


def write_color_report(
    records: list[dict],
    missing: list[tuple[str, str, str]],
    config: Config,
) -> bool:
    wb = Workbook()
    ws = wb.active
    ws.title = "detected"
    ws.append(
        [
            "source",
            "product code",
            "output file",
            "color (used)",
            "detected",
            "hex",
            "featured",
            "from product list",
            "allowed colors",
        ]
    )
    for rec in records:
        ws.append(
            [
                rec.get("source", ""),
                rec.get("code", ""),
                rec.get("output", ""),
                rec.get("color", ""),
                rec.get("detected", ""),
                rec.get("hex", ""),
                "yes" if rec.get("featured") else "no",
                "yes" if rec.get("matched") else "no",
                rec.get("allowed", ""),
            ]
        )
    ws2 = wb.create_sheet("missing")
    ws2.append(["product code", "color", "problem"])
    for code, raw, problem in missing:
        ws2.append([code, raw, problem])
    for sheet in (ws, ws2):
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column) + 2
            sheet.column_dimensions[column[0].column_letter].width = min(width, 60)
    report_path = config.color_report_path
    report_path.parent.mkdir(parents=True, exist_ok=True)
    # Write beside the report and replace it atomically, so a failure
    # never leaves a half-written report that could hide a held product.
    tmp_path = report_path.with_name(report_path.stem + ".tmp.xlsx")
    try:
        wb.save(tmp_path)
        tmp_path.replace(report_path)
    except PermissionError:
        logger.warning(
            "خطا: گزارش نوشته نشد؛ فایل گزارش را در اکسل ببندید و "
            f"دوباره اجرا کنید. (could not write {report_path.name})"
        )
        try:
            if tmp_path.is_file():
                tmp_path.unlink()
        except OSError:
            pass
        return False
    finally:
        wb.close()
    return True
