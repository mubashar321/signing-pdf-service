"""
Generates a professional BAA PDF with all party data embedded.
Returns (pdf_bytes, field_positions) so the caller can embed signature fields
at the exact positions calculated during generation.
"""
import io
from dataclasses import dataclass
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas

W, H = letter  # 612 x 792 pts
MARGIN = 72    # 1 inch margins

@dataclass
class FieldPosition:
    name: str
    page: int
    x: float      # fraction of page width (browser coords, top-left origin)
    y: float      # fraction of page height (browser coords)
    width: float
    height: float

    def to_dict(self):
        return {"name": self.name, "page": self.page, "x": self.x, "y": self.y,
                "width": self.width, "height": self.height}


def _pdf_to_browser_y(pdf_y: float, page_height: float = H) -> float:
    """Convert PDF Y (bottom-left origin) to browser Y fraction (top-left origin)."""
    return (page_height - pdf_y) / page_height


def _draw_wrapped(c, text, x, y, max_w, font="Helvetica", size=9.5, leading=14) -> float:
    """Draw wrapped text, return Y after last line."""
    c.setFont(font, size)
    words = text.split()
    line = []
    for word in words:
        test = " ".join(line + [word])
        if c.stringWidth(test, font, size) > max_w:
            c.drawString(x, y, " ".join(line))
            y -= leading
            line = [word]
        else:
            line.append(word)
    if line:
        c.drawString(x, y, " ".join(line))
        y -= leading
    return y


def _section(c, title, body, y, max_w=W - 2 * MARGIN) -> float:
    c.setFont("Helvetica-Bold", 10)
    c.drawString(MARGIN, y, title)
    y -= 15
    y = _draw_wrapped(c, body, MARGIN, y, max_w, leading=13)
    return y - 8


def generate_baa(
    owner_name: str,
    owner_title: str,
    director_name: str,
    agreement_date: str,
    tribeawl_name: str = "TribeAWL Inc.",
) -> tuple[bytes, list[FieldPosition]]:
    """
    Generates the BAA PDF with all party information embedded.
    Returns (pdf_bytes, [FieldPosition, ...]) where field positions point
    to the exact signature boxes for each party.
    """
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=letter)

    # ── HEADER ────────────────────────────────────────────────────────────────
    c.setFont("Helvetica-Bold", 15)
    c.drawCentredString(W / 2, H - 55, "BUSINESS ASSOCIATE AGREEMENT")
    c.setFont("Helvetica", 9.5)
    c.drawCentredString(W / 2, H - 72, f"Effective Date: {agreement_date}")

    # Divider
    c.setLineWidth(0.8)
    c.line(MARGIN, H - 80, W - MARGIN, H - 80)

    # Parties intro
    y = H - 100
    intro = (
        f"This Business Associate Agreement (\"Agreement\") is entered into as of {agreement_date} "
        f"by and between {tribeawl_name} (\"Platform\" or \"Business Associate\"), "
        f"{owner_name}, {owner_title} (\"Covered Entity\"), and "
        f"{director_name} (\"Medical Director\"), collectively referred to as the \"Parties.\""
    )
    y = _draw_wrapped(c, intro, MARGIN, y, W - 2 * MARGIN, leading=13)
    y -= 6

    # ── SECTIONS ──────────────────────────────────────────────────────────────
    y = _section(c, "1.  DEFINITIONS", (
        '"Protected Health Information" (PHI) means individually identifiable health information '
        'transmitted or maintained in any form by a Covered Entity or its Business Associate. '
        '"Business Associate" means an entity that creates, receives, maintains, or transmits PHI '
        'on behalf of a Covered Entity. "Covered Entity" means a health plan, health care clearinghouse, '
        'or health care provider that transmits health information in electronic form.'
    ), y)

    y = _section(c, "2.  OBLIGATIONS OF BUSINESS ASSOCIATE", (
        'Business Associate agrees to: (a) not use or disclose PHI other than as permitted or required '
        'by this Agreement or applicable law; (b) implement appropriate administrative, physical, and '
        'technical safeguards to prevent unauthorized use or disclosure of PHI; (c) report to Covered '
        'Entity any use or disclosure of PHI not provided for by this Agreement, including breaches of '
        'unsecured PHI, within 60 days of discovery; (d) ensure that any subcontractors or agents that '
        'create, receive, maintain, or transmit PHI on behalf of Business Associate agree to the same '
        'restrictions and conditions.'
    ), y)

    y = _section(c, "3.  PERMITTED USES AND DISCLOSURES", (
        'Business Associate may use or disclose PHI only (a) to perform functions, activities, or '
        'services specified in the underlying service agreement between the Parties; (b) as required '
        'by law; or (c) for the proper management and administration of Business Associate, provided '
        'that disclosures are required by law or Business Associate obtains reasonable assurances from '
        'the person to whom the information is disclosed that it will be held confidentially.'
    ), y)

    y = _section(c, "4.  OBLIGATIONS OF COVERED ENTITY", (
        'Covered Entity shall: (a) notify Business Associate of any limitation in its notice of privacy '
        'practices that may affect Business Associate\'s use or disclosure of PHI; (b) notify Business '
        'Associate of any changes in, or revocation of, permissions by an individual relating to PHI; '
        '(c) not request Business Associate to use or disclose PHI in any manner that would not be '
        'permissible under applicable law if done by Covered Entity.'
    ), y)

    y = _section(c, "5.  TERM AND TERMINATION", (
        'This Agreement shall be effective as of the date set forth above and shall remain in effect '
        'until terminated. Either Party may terminate this Agreement with 30 days written notice. Upon '
        'termination, Business Associate shall return or destroy all PHI received from, or created on '
        'behalf of, Covered Entity, and shall retain no copies in any form. If return or destruction is '
        'not feasible, Business Associate shall extend protections under this Agreement for as long as '
        'PHI is retained.'
    ), y)

    y = _section(c, "6.  MISCELLANEOUS", (
        'This Agreement shall be interpreted as broadly as necessary to implement and comply with HIPAA, '
        'the HITECH Act, and any regulations promulgated thereunder. The Parties agree to take such '
        'action as necessary to amend this Agreement as required by law. Any ambiguity shall be resolved '
        'in favor of a meaning that permits the Parties to comply with HIPAA. This Agreement constitutes '
        'the entire agreement between the Parties with respect to its subject matter.'
    ), y)

    # ── SIGNATURE BLOCK ───────────────────────────────────────────────────────
    # Each party column: label(18) + sig row(32) + name row(32) + title row(32) + date row(32) = 146
    # Plus divider + heading overhead = ~40 pts. Total ~186 pts needed below current y.
    SIG_BLOCK_HEIGHT = 186
    sig_page = 0
    if y - SIG_BLOCK_HEIGHT < MARGIN:
        c.showPage()
        y = H - MARGIN
        sig_page = 1

    y -= 4
    c.setLineWidth(0.8)
    c.line(MARGIN, y, W - MARGIN, y)
    y -= 14

    c.setFont("Helvetica-Bold", 11)
    c.drawString(MARGIN, y, "SIGNATURES")
    y -= 20

    # Layout constants
    col_w      = (W - 2 * MARGIN) / 3   # three equal columns
    label_size = 8
    value_size = 9.5
    row_gap    = 32   # vertical space between label+value rows within one party block

    field_positions: list[FieldPosition] = []

    parties = [
        {
            "col": 0,
            "field_name": "tribeawl_signature",
            "party_label": "TribeAWL Inc. (Platform)",
            "name_value": tribeawl_name,
            "title_value": "Platform",
            "date_value": agreement_date,
        },
        {
            "col": 1,
            "field_name": "covered_entity_signature",
            "party_label": "Covered Entity",
            "name_value": owner_name,
            "title_value": owner_title,
            "date_value": agreement_date,
        },
        {
            "col": 2,
            "field_name": "medical_director_signature",
            "party_label": "Medical Director",
            "name_value": director_name,
            "title_value": "Medical Director",
            "date_value": agreement_date,
        },
    ]

    sig_top_y = y   # Y where signature rows begin (PDF coords, bottom-left)

    for party in parties:
        col_x = MARGIN + party["col"] * col_w
        col_inner_w = col_w - 12   # small right margin between columns
        row_y = sig_top_y

        # Party label (bold)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(col_x, row_y, party["party_label"])
        row_y -= 18

        # Signature line
        c.setFont("Helvetica", label_size)
        c.drawString(col_x, row_y, "Signature:")
        line_start_x = col_x + 55
        line_end_x   = col_x + col_inner_w
        line_y       = row_y - 1
        c.setLineWidth(0.4)
        c.line(line_start_x, line_y, line_end_x, line_y)

        # ── Record signature field position ──────────────────────────────────
        # Field sits ±14 pts around the line
        f_top    = row_y + 14
        f_bottom = row_y - 14
        f_height = f_top - f_bottom

        field_positions.append(FieldPosition(
            name=party["field_name"],
            page=sig_page,
            x=round(line_start_x / W, 4),
            y=round(_pdf_to_browser_y(f_top), 4),
            width=round((line_end_x - line_start_x) / W, 4),
            height=round(f_height / H, 4),
        ))
        row_y -= row_gap

        # Name
        c.setFont("Helvetica", label_size)
        c.drawString(col_x, row_y, "Name:")
        c.setLineWidth(0.4)
        c.line(col_x + 38, row_y - 1, col_x + col_inner_w, row_y - 1)
        c.setFont("Helvetica", value_size)
        c.drawString(col_x + 40, row_y, party["name_value"])
        row_y -= row_gap

        # Title
        c.setFont("Helvetica", label_size)
        c.drawString(col_x, row_y, "Title:")
        c.setLineWidth(0.4)
        c.line(col_x + 30, row_y - 1, col_x + col_inner_w, row_y - 1)
        c.setFont("Helvetica", value_size)
        c.drawString(col_x + 32, row_y, party["title_value"])
        row_y -= row_gap

        # Date
        c.setFont("Helvetica", label_size)
        c.drawString(col_x, row_y, "Date:")
        c.setLineWidth(0.4)
        c.line(col_x + 30, row_y - 1, col_x + col_inner_w, row_y - 1)
        c.setFont("Helvetica", value_size)
        c.drawString(col_x + 32, row_y, party["date_value"])

    c.save()
    buf.seek(0)
    return buf.read(), field_positions
