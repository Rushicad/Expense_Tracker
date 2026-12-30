"""OpenPyXL Excel, ReportLab PDF, and Pandas CSV financial report exporters."""
from __future__ import annotations

import io
import os
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.utils import format_currency, get_currency_symbol


def _auto_fit_columns(ws, min_width: int = 12, max_width: int = 44) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def generate_excel_bytes(report: dict[str, Any], user) -> bytes:
    """Build a multi-worksheet formatted Excel workbook via OpenPyXL."""
    wb = openpyxl.Workbook()
    currency_code = getattr(user, "currency", "USD")
    sym = get_currency_symbol(currency_code)
    curr_fmt = f'"{sym}"#,##0.00'

    header_fill = PatternFill("solid", fgColor="1E293B")
    accent_fill = PatternFill("solid", fgColor="4F46E5")
    sub_fill = PatternFill("solid", fgColor="F1F5F9")
    green_fill = PatternFill("solid", fgColor="DCFCE7")
    amber_fill = PatternFill("solid", fgColor="FEF3C7")
    red_fill = PatternFill("solid", fgColor="FEE2E2")

    title_font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    head_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    bold_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    # 1. Summary Sheet
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    ws_sum.merge_cells("A1:D1")
    ws_sum["A1"] = "ExpenseIQ – Financial Summary Report"
    ws_sum["A1"].font = title_font
    ws_sum["A1"].fill = header_fill
    ws_sum["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_sum.row_dimensions[1].height = 34

    meta_rows = [
        ("Account Holder", f"{user.full_name} (@{user.username})"),
        ("Email", user.email),
        ("Currency", currency_code),
        ("Generated At", report["generated_at"]),
    ]
    row_idx = 3
    for label, val in meta_rows:
        ws_sum.cell(row=row_idx, column=1, value=label).font = bold_font
        ws_sum.cell(row=row_idx, column=2, value=val).font = body_font
        row_idx += 1

    row_idx += 1
    ws_sum.cell(row=row_idx, column=1, value="Key Metric").font = head_font
    ws_sum.cell(row=row_idx, column=1).fill = accent_fill
    ws_sum.cell(row=row_idx, column=2, value="Value").font = head_font
    ws_sum.cell(row=row_idx, column=2).fill = accent_fill
    row_idx += 1

    s = report["summary"]
    kpis = [
        ("Total Income", s["total_income"], curr_fmt),
        ("Total Expenses", s["total_expense"], curr_fmt),
        ("Net Savings / Cashflow", s["net_savings"], curr_fmt),
        ("Savings Rate", s["savings_rate_pct"] / 100.0, "0.0%"),
        ("Total Transactions", s["transaction_count"], "#,##0"),
        ("Average Expense", s["avg_expense"], curr_fmt),
        ("Highest Spending Category", s["highest_category"], "@"),
        ("Highest Category Spend", s["highest_category_amount"], curr_fmt),
    ]
    for label, val, num_fmt in kpis:
        c1 = ws_sum.cell(row=row_idx, column=1, value=label)
        c2 = ws_sum.cell(row=row_idx, column=2, value=val)
        c1.font = bold_font
        c2.font = body_font
        c2.number_format = num_fmt
        c1.border = thin_border
        c2.border = thin_border
        if row_idx % 2 == 0:
            c1.fill = sub_fill
            c2.fill = sub_fill
        row_idx += 1
    _auto_fit_columns(ws_sum, min_width=22)

    # 2. Category Analysis Sheet
    ws_cat = wb.create_sheet("Category Analysis")
    cat_headers = ["Type", "Category", "Count", "Total", "Average", "Max Single", "Share %"]
    for col_i, h in enumerate(cat_headers, 1):
        cell = ws_cat.cell(row=1, column=col_i, value=h)
        cell.font = head_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center" if col_i >= 3 else "left")
    for r_i, item in enumerate(report["category_rows"], 2):
        vals = [
            item["type"].capitalize(),
            item["category"],
            item["count"],
            item["total"],
            item["average"],
            item["maximum"],
            item["share_pct"] / 100.0,
        ]
        for c_i, v in enumerate(vals, 1):
            cell = ws_cat.cell(row=r_i, column=c_i, value=v)
            cell.font = body_font
            cell.border = thin_border
            if c_i in (4, 5, 6):
                cell.number_format = curr_fmt
            elif c_i == 7:
                cell.number_format = "0.0%"
    _auto_fit_columns(ws_cat)

    # 3. Monthly Trend Sheet
    ws_mon = wb.create_sheet("Monthly Trend")
    mon_headers = ["Month", "Income", "Expense", "Net Savings", "Savings Rate"]
    for col_i, h in enumerate(mon_headers, 1):
        cell = ws_mon.cell(row=1, column=col_i, value=h)
        cell.font = head_font
        cell.fill = header_fill
    for r_i, item in enumerate(report["monthly_rows"], 2):
        vals = [
            item["month"],
            item["income"],
            item["expense"],
            item["net_savings"],
            item["savings_rate_pct"] / 100.0,
        ]
        for c_i, v in enumerate(vals, 1):
            cell = ws_mon.cell(row=r_i, column=c_i, value=v)
            cell.font = body_font
            cell.border = thin_border
            if c_i in (2, 3, 4):
                cell.number_format = curr_fmt
            elif c_i == 5:
                cell.number_format = "0.0%"
    _auto_fit_columns(ws_mon)

    # 4. Budget Status Sheet
    ws_bud = wb.create_sheet("Budget vs Actual")
    bud_headers = ["Month", "Category", "Budget Limit", "Actual Spent", "Remaining", "Used %", "Status"]
    for col_i, h in enumerate(bud_headers, 1):
        cell = ws_bud.cell(row=1, column=col_i, value=h)
        cell.font = head_font
        cell.fill = header_fill
    b_rows = []
    if report["budget_data"]["overall_budget"]:
        b_rows.append(report["budget_data"]["overall_budget"])
    b_rows.extend(report["budget_data"]["category_budgets"])
    for r_i, item in enumerate(b_rows, 2):
        vals = [
            item["month"],
            item["category_name"],
            item["amount"],
            item["spent"],
            item["remaining"],
            item["percent_used"] / 100.0,
            item["status"].upper(),
        ]
        status_fill = (
            red_fill
            if item["status"] == "exceeded"
            else (amber_fill if item["status"] == "warning" else green_fill)
        )
        for c_i, v in enumerate(vals, 1):
            cell = ws_bud.cell(row=r_i, column=c_i, value=v)
            cell.font = body_font
            cell.border = thin_border
            if c_i in (3, 4, 5):
                cell.number_format = curr_fmt
            elif c_i == 6:
                cell.number_format = "0.0%"
            elif c_i == 7:
                cell.fill = status_fill
                cell.font = bold_font
    _auto_fit_columns(ws_bud)

    # 5. Transactions Ledger Sheet
    ws_tx = wb.create_sheet("Transactions")
    tx_headers = ["Date", "Type", "Category", "Title", "Payment Method", "Amount", "Tags", "Notes"]
    for col_i, h in enumerate(tx_headers, 1):
        cell = ws_tx.cell(row=1, column=col_i, value=h)
        cell.font = head_font
        cell.fill = header_fill
    for r_i, tx in enumerate(report["transactions"], 2):
        vals = [
            tx["date"],
            tx["type"].capitalize(),
            tx["category"],
            tx["title"],
            tx["payment_method"],
            tx["amount"],
            tx["tags"],
            tx["description"],
        ]
        for c_i, v in enumerate(vals, 1):
            cell = ws_tx.cell(row=r_i, column=c_i, value=v)
            cell.font = body_font
            cell.border = thin_border
            if c_i == 6:
                cell.number_format = curr_fmt
    _auto_fit_columns(ws_tx)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _register_unicode_font() -> tuple[str, str, bool]:
    """Register a TTF font supporting Unicode currency symbols (such as ₹) if present on OS."""
    candidates = [
        ("EQSans", r"C:\Windows\Fonts\segoeui.ttf", "EQSans-Bold", r"C:\Windows\Fonts\segoeuib.ttf"),
        ("EQSans", r"C:\Windows\Fonts\arial.ttf", "EQSans-Bold", r"C:\Windows\Fonts\arialbd.ttf"),
        ("EQSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "EQSans-Bold", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg_name, reg_path, bold_name, bold_path in candidates:
        if os.path.exists(reg_path):
            try:
                if reg_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(reg_name, reg_path))
                if os.path.exists(bold_path) and bold_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                else:
                    bold_name = reg_name
                return reg_name, bold_name, True
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold", False


def _pdf_money(value: float, currency_code: str, has_unicode_font: bool) -> str:
    if currency_code == "INR" and not has_unicode_font:
        val = float(value or 0.0)
        return f"-INR {abs(val):,.2f}" if val < 0 else f"INR {val:,.2f}"
    return format_currency(value, currency_code)


def generate_pdf_bytes(report: dict[str, Any], user) -> bytes:
    """Build a polished multi-section PDF financial report using ReportLab."""
    buf = io.BytesIO()
    font_reg, font_bold, has_unicode = _register_unicode_font()
    currency_code = getattr(user, "currency", "USD")

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="ExpenseIQ Financial Report",
        author="ExpenseIQ",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EQTitle",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "EQSub",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    h2_style = ParagraphStyle(
        "EQH2",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=12,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "EQCell",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=8.5,
        textColor=colors.HexColor("#1E293B"),
    )

    story = [
        Paragraph("ExpenseIQ – Personal Financial Report", title_style),
        Paragraph(
            f"Prepared for <b>{user.full_name}</b> (@{user.username}) &bull; "
            f"Currency: <b>{currency_code}</b> &bull; Generated: {report['generated_at']}",
            subtitle_style,
        ),
    ]

    # Executive Summary Table
    s = report["summary"]
    story.append(Paragraph("Executive Summary", h2_style))
    kpi_data = [
        ["Metric", "Amount / Value", "Metric", "Amount / Value"],
        [
            "Total Income",
            _pdf_money(s["total_income"], currency_code, has_unicode),
            "Total Expenses",
            _pdf_money(s["total_expense"], currency_code, has_unicode),
        ],
        [
            "Net Savings",
            _pdf_money(s["net_savings"], currency_code, has_unicode),
            "Savings Rate",
            f"{s['savings_rate_pct']}%",
        ],
        [
            "Transactions Count",
            str(s["transaction_count"]),
            "Average Expense",
            _pdf_money(s["avg_expense"], currency_code, has_unicode),
        ],
        [
            "Highest Spend Category",
            s["highest_category"],
            "Top Category Spend",
            _pdf_money(s["highest_category_amount"], currency_code, has_unicode),
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[45 * mm, 44 * mm, 45 * mm, 44 * mm])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_reg),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#F8FAFC")),
                ("BACKGROUND", (2, 1), (2, -1), colors.HexColor("#F8FAFC")),
                ("FONTNAME", (0, 1), (0, -1), font_bold),
                ("FONTNAME", (2, 1), (2, -1), font_bold),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_table)

    # Category Analysis Table
    story.append(Paragraph("Category Breakdown", h2_style))
    if report["category_rows"]:
        cat_rows = [["Type", "Category", "Count", "Total", "Average", "Share"]]
        for item in report["category_rows"]:
            cat_rows.append(
                [
                    item["type"].capitalize(),
                    item["category"],
                    str(item["count"]),
                    _pdf_money(item["total"], currency_code, has_unicode),
                    _pdf_money(item["average"], currency_code, has_unicode),
                    f"{item['share_pct']}%",
                ]
            )
        cat_tbl = Table(cat_rows, colWidths=[24 * mm, 56 * mm, 18 * mm, 30 * mm, 30 * mm, 20 * mm])
        cat_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), font_bold),
                    ("FONTNAME", (0, 1), (-1, -1), font_reg),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(cat_tbl)
    else:
        story.append(Paragraph("No category activity found for the selected criteria.", cell_style))

    # Monthly Trend Table
    if report["monthly_rows"]:
        story.append(Paragraph("Monthly Cashflow Trend", h2_style))
        mon_rows = [["Month", "Income", "Expenses", "Net Savings", "Savings Rate"]]
        for item in report["monthly_rows"]:
            mon_rows.append(
                [
                    item["month"],
                    _pdf_money(item["income"], currency_code, has_unicode),
                    _pdf_money(item["expense"], currency_code, has_unicode),
                    _pdf_money(item["net_savings"], currency_code, has_unicode),
                    f"{item['savings_rate_pct']}%",
                ]
            )
        mon_tbl = Table(mon_rows, colWidths=[30 * mm, 37 * mm, 37 * mm, 37 * mm, 37 * mm])
        mon_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), font_bold),
                    ("FONTNAME", (0, 1), (-1, -1), font_reg),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(mon_tbl)

    # Transactions Ledger
    story.append(Paragraph("Detailed Transactions", h2_style))
    tx_rows_data = [["Date", "Type", "Category", "Title", "Method", "Amount"]]
    for tx in report["transactions"][:200]:
        tx_rows_data.append(
            [
                tx["date"],
                tx["type"].capitalize(),
                Paragraph(tx["category"], cell_style),
                Paragraph(tx["title"], cell_style),
                tx["payment_method"],
                _pdf_money(tx["amount"], currency_code, has_unicode),
            ]
        )
    if len(tx_rows_data) > 1:
        tx_tbl = Table(
            tx_rows_data,
            colWidths=[22 * mm, 18 * mm, 36 * mm, 50 * mm, 26 * mm, 26 * mm],
            repeatRows=1,
        )
        tx_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), font_bold),
                    ("FONTNAME", (0, 1), (-1, -1), font_reg),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (5, 1), (5, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tx_tbl)
    else:
        story.append(Paragraph("No transactions matched the selected filters.", cell_style))

    def _draw_footer(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFont(font_reg, 8)
        canvas_obj.setFillColor(colors.HexColor("#64748B"))
        canvas_obj.drawString(16 * mm, 10 * mm, "ExpenseIQ – Smart Expense Tracker & Analyzer")
        canvas_obj.drawRightString(A4[0] - 16 * mm, 10 * mm, f"Page {doc_obj.page}")
        canvas_obj.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buf.getvalue()


def generate_csv_bytes(report: dict[str, Any]) -> bytes:
    """Export filtered transaction dataset to CSV via Pandas."""
    df = report["df"].drop(columns=["id"], errors="ignore")
    return df.to_csv(index=False).encode("utf-8")
