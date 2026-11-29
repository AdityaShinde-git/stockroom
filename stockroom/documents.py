import textwrap
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation


_PAGE_WIDTH = 595
_PAGE_HEIGHT = 842
_ROWS_PER_PAGE = 20


def _ascii_text(value):
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    return normalized.encode("ascii", "replace").decode("ascii").replace("\r", " ").replace("\n", " ")


def _pdf_literal(value):
    return _ascii_text(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _money(value, currency):
    try:
        amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        amount = Decimal("0.00")
    return f"{currency} {amount:,.2f}"


def _date_label(value):
    if not value:
        return "—"
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d %b %Y")
    except ValueError:
        return _ascii_text(text)[:40]


def _text(content, x, y, value, size=9, bold=False):
    font = "F2" if bold else "F1"
    content.extend(
        f"BT /{font} {size} Tf 1 0 0 1 {x} {y} Tm ({_pdf_literal(value)}) Tj ET\n".encode("ascii")
    )


def _rule(content, y):
    content.extend(f"0.83 G 42 {y} m 553 {y} l S 0 G\n".encode("ascii"))


def _wrapped(value, width, max_lines=2):
    lines = textwrap.wrap(_ascii_text(value), width=width) or [""]
    return lines[:max_lines]


def _page_content(order, items, page_index, page_count):
    content = bytearray(b"0.18 0.39 0.27 rg\n")
    organization = _ascii_text(order.get("organization_name") or "Stockroom")
    po_number = _ascii_text(order["po_number"])
    currency = _ascii_text(order.get("currency") or "INR")

    _text(content, 42, 801, organization[:72], size=11, bold=True)
    _text(content, 42, 766, "PURCHASE ORDER", size=22, bold=True)
    _text(content, 440, 774, po_number, size=12, bold=True)
    content.extend(b"0 g\n")

    if page_index == 0:
        _text(content, 42, 744, f"Issued: {_date_label(order.get('created_at'))}", size=9)
        expected_at = _date_label(order.get("expected_at")) if order.get("expected_at") else "Not specified"
        _text(content, 320, 744, f"Expected: {expected_at}", size=9)
        _rule(content, 727)

        _text(content, 42, 705, "SUPPLIER", size=8, bold=True)
        _text(content, 320, 705, "DELIVER TO", size=8, bold=True)
        _text(content, 42, 685, order["supplier_name"], size=10, bold=True)
        _text(content, 320, 685, order.get("location_name") or "Primary location", size=10, bold=True)

        supplier_details = [
            order.get("supplier_contact_name"),
            order.get("supplier_email"),
            order.get("supplier_phone"),
        ]
        supplier_y = 669
        for detail in supplier_details:
            if detail:
                _text(content, 42, supplier_y, detail, size=8)
                supplier_y -= 14
        for line in _wrapped(order.get("supplier_address"), 44, max_lines=2):
            _text(content, 42, supplier_y, line, size=8)
            supplier_y -= 12

        for line_index, line in enumerate(_wrapped(order.get("location_address"), 36, max_lines=3)):
            _text(content, 320, 669 - line_index * 14, line, size=8)

        _rule(content, 622)
        header_y = 600
        row_y = 578
    else:
        _text(content, 42, 741, f"{po_number} · continued", size=10)
        _rule(content, 719)
        header_y = 697
        row_y = 675

    _text(content, 42, header_y, "PRODUCT", size=8, bold=True)
    _text(content, 326, header_y, "QTY", size=8, bold=True)
    _text(content, 386, header_y, "UNIT COST", size=8, bold=True)
    _text(content, 493, header_y, "AMOUNT", size=8, bold=True)
    _rule(content, header_y - 8)

    for item in items:
        name = _ascii_text(item["product_name"])
        if len(name) > 40:
            name = name[:37] + "..."
        _text(content, 42, row_y, name, size=8.5, bold=True)
        _text(content, 42, row_y - 11, f"SKU {item.get('sku') or '—'}", size=7)
        _text(content, 326, row_y, item["quantity_ordered"], size=8.5)
        _text(content, 386, row_y, _money(item["unit_cost"], currency), size=7.5)
        _text(content, 493, row_y, _money(item["line_total"], currency), size=7.5)
        _rule(content, row_y - 16)
        row_y -= 23

    if page_index == page_count - 1:
        total_y = max(row_y - 5, 82)
        _text(content, 388, total_y, "Subtotal", size=9)
        _text(content, 493, total_y, _money(order.get("subtotal"), currency), size=9)
        if order.get("tax"):
            _text(content, 388, total_y - 17, "Tax", size=9)
            _text(content, 493, total_y - 17, _money(order["tax"], currency), size=9)
        total_offset = 34 if order.get("tax") else 17
        _text(content, 388, total_y - total_offset, "TOTAL", size=10, bold=True)
        _text(content, 493, total_y - total_offset, _money(order.get("total"), currency), size=10, bold=True)
        _text(
            content,
            42,
            49,
            "Tax and delivery charges are not calculated; confirm applicable charges with the supplier.",
            size=7,
        )

    _text(content, 492, 25, f"Page {page_index + 1} of {page_count}", size=7)
    return bytes(content)


def build_purchase_order_pdf(order):
    items = order["items"]
    pages = [
        _page_content(
            order,
            items[index:index + _ROWS_PER_PAGE],
            page_index,
            (len(items) + _ROWS_PER_PAGE - 1) // _ROWS_PER_PAGE,
        )
        for page_index, index in enumerate(range(0, len(items), _ROWS_PER_PAGE))
    ]
    page_ids = [5 + page_index * 2 for page_index in range(len(pages))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    for page_id, content in zip(page_ids, pages):
        content_id = page_id + 1
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PAGE_WIDTH} {_PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"endstream"
        )

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_id} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)
