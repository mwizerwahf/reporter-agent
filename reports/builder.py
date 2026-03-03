"""
PDF builder — KIIN INNOVATION branded report.
Reads shift times from notes (set by Notion client).
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, Paragraph, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

log = logging.getLogger("builder")

COMPANY = "KIIN INNOVATION"
NAVY    = colors.HexColor("#1E3A5F")
BLUE    = colors.HexColor("#2D7DD2")
LIGHT   = colors.HexColor("#EEF4FB")
DARK    = colors.HexColor("#1A1A2E")
GREY    = colors.HexColor("#6B7280")
WHITE   = colors.white

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)


class ReportBuilder:
    def __init__(self, user):
        """user: db.models.User ORM object"""
        self.user   = user
        self.styles = self._make_styles()

    def build(self, report: dict, notes: list, report_type: str) -> str:
        date_tag = datetime.now().strftime("%Y-%m-%d")
        filename = f"{self.user.username}_{report_type}_{date_tag}.pdf"
        out_path = str(OUTPUT_DIR / filename)

        doc = SimpleDocTemplate(
            out_path, pagesize=A4,
            leftMargin=1.5*cm, rightMargin=1.5*cm,
            topMargin=1.5*cm,  bottomMargin=1.5*cm,
        )

        story  = []
        story += self._page_title(report_type)
        story += self._header_table(notes, report_type)
        story.append(Spacer(1, 10))
        story += self._activities_table(report.get("activities", []))
        story.append(Spacer(1, 10))
        story += self._summary_section(report)
        story += self._footer()

        doc.build(story)
        log.info(f"PDF: {out_path}")
        return out_path

    # ── Page title ────────────────────────────────────────────────────────
    def _page_title(self, report_type: str) -> list:
        labels = {"daily": "Daily Activity Report", "weekly": "Weekly Activity Report", "monthly": "Monthly Activity Report"}
        s = self.styles
        return [
            Paragraph(COMPANY, s["rpt_company"]),
            Paragraph(labels.get(report_type, "Activity Report"), s["rpt_main_title"]),
            Paragraph(self.user.department, s["rpt_dept"]),
            HRFlowable(width="100%", thickness=2, color=NAVY, spaceAfter=6),
        ]

    # ── Header info table ─────────────────────────────────────────────────
    def _header_table(self, notes: list, report_type: str) -> list:
        now      = datetime.now()
        date_str = now.strftime("%#d %B, %Y") if hasattr(now, 'strftime') else now.strftime("%d %B, %Y")

        # Get shift from first note that has it, else fallback dashes
        shift_start, shift_end, duration = "—", "—", "—"
        for n in notes:
            if n.get("shift_start") and n["shift_start"] != "—":
                shift_start = n["shift_start", "08:00"]
                shift_end   = n.get("shift_end", "17:00")
                duration    = n.get("duration", "9 h")
                break

        # Period label
        if report_type == "weekly":
            monday     = now - timedelta(days=now.weekday())
            period     = f"{monday.strftime('%b %d')} - {now.strftime('%b %d, %Y')}"
            shift_label = "Week Period"
        elif report_type == "monthly":
            period      = now.strftime("%B %Y")
            shift_label = "Month"
        else:
            period      = date_str
            shift_label = "Date"

        contact = f"{self.user.phone} | {self.user.gmail_sender}".strip(" |")
        s = self.styles

        def hdr(t): return Paragraph(t, s["rpt_th"])
        def cel(t): return Paragraph(str(t or ""), s["rpt_td"])

        col_w = [3.6*cm, 3.6*cm, 3.6*cm, 3.6*cm, 4.6*cm]

        def tbl(rows):
            t = Table(rows, colWidths=col_w, hAlign="LEFT")
            t.setStyle(TableStyle([
                ("BACKGROUND",    (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
                ("BACKGROUND",    (0, 1), (-1, 1), LIGHT),
                ("GRID",          (0, 0), (-1, -1), 0.5, colors.grey),
                ("TOPPADDING",    (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING",   (0, 0), (-1, -1), 5),
            ]))
            return t

        row1 = [
            [hdr("Employee Name"), hdr("Department / Team"), hdr("Position / Role"), hdr("Supervisor"), hdr(shift_label)],
            [cel(self.user.full_name), cel(self.user.department), cel(self.user.position), cel(self.user.supervisor_name), cel(period)],
        ]
        row2 = [
            [hdr("Shift Start"), hdr("Shift End"), hdr("Total Hours"), hdr("Location"), hdr("Contact (Phone / Email)")],
            [cel(shift_start), cel(shift_end), cel(duration), cel(self.user.work_location), cel(contact)],
        ]
        return [tbl(row1), Spacer(1, 4), tbl(row2)]

    # ── Activities table ──────────────────────────────────────────────────
    def _activities_table(self, activities: list) -> list:
        s = self.styles

        def hdr(t): return Paragraph(t, s["rpt_th"])
        def cel(t): return Paragraph(str(t or ""), s["rpt_td"])

        rows = [[hdr("Activity / Task"), hdr("Description / Notes"), hdr("Outcome / Deliverable"), hdr("Follow-Up Owner\nand Due Date")]]
        for a in activities:
            rows.append([cel(a.get("activity","")), cel(a.get("description","")), cel(a.get("outcome","")), cel(a.get("followup",""))])
        while len(rows) < 5:
            rows.append([cel(""), cel(""), cel(""), cel("")])

        t = Table(rows, colWidths=[3.8*cm, 5.8*cm, 4.4*cm, 4.5*cm], hAlign="LEFT", repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
            ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS",(0, 1), (-1, -1), [WHITE, LIGHT]),
            ("GRID",          (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN",        (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING",    (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING",   (0, 0), (-1, -1), 5),
        ]))
        return [Paragraph("Activity / Task Log", s["rpt_section"]), t]

    # ── Summary ───────────────────────────────────────────────────────────
    def _summary_section(self, report: dict) -> list:
        s     = self.styles
        story = [Paragraph("End of Day Summary", s["rpt_section"])]
        if report.get("summary"):
            story.append(Paragraph(report["summary"], s["rpt_body"]))
        return story

    # ── Footer ────────────────────────────────────────────────────────────
    def _footer(self) -> list:
        return [
            Spacer(1, 16),
            HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey),
            Paragraph(
                f"{COMPANY}  ·  Auto-generated by Mwizerwa Agent  ·  {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                self.styles["rpt_footer"]
            ),
        ]

    # ── Styles ────────────────────────────────────────────────────────────
    def _make_styles(self) -> dict:
        base = getSampleStyleSheet()
        return {
            "rpt_company":    ParagraphStyle("rpt_company", parent=base["Title"], fontSize=20, textColor=NAVY, spaceAfter=1, fontName="Helvetica-Bold", alignment=1),
            "rpt_main_title": ParagraphStyle("rpt_main_title", parent=base["Normal"], fontSize=13, textColor=BLUE, spaceAfter=2, fontName="Helvetica-Bold", alignment=1),
            "rpt_dept":       ParagraphStyle("rpt_dept", parent=base["Normal"], fontSize=10, textColor=GREY, spaceAfter=4, alignment=1),
            "rpt_section":    ParagraphStyle("rpt_section", parent=base["Heading2"], fontSize=11, textColor=NAVY, spaceBefore=8, spaceAfter=4, fontName="Helvetica-Bold"),
            "rpt_th":         ParagraphStyle("rpt_th", parent=base["Normal"], fontSize=8, textColor=WHITE, fontName="Helvetica-Bold"),
            "rpt_td":         ParagraphStyle("rpt_td", parent=base["Normal"], fontSize=9, textColor=DARK, leading=13),
            "rpt_body":       ParagraphStyle("rpt_body", parent=base["Normal"], fontSize=10, leading=16, textColor=DARK),
            "rpt_footer":     ParagraphStyle("rpt_footer", parent=base["Normal"], fontSize=8, textColor=GREY, alignment=1, spaceBefore=4),
        }
