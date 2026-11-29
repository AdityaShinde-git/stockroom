import re
import unittest

from stockroom.documents import build_purchase_order_pdf


class PurchaseOrderDocumentTests(unittest.TestCase):
    def test_pdf_wraps_many_items_across_pages_and_writes_valid_xref_offsets(self):
        order = {
            "organization_name": "Stockroom",
            "po_number": "PO-000021",
            "currency": "INR",
            "created_at": "2026-11-29",
            "supplier_name": "Tea (and coffee) supplier",
            "location_name": "Main warehouse",
            "subtotal": 21,
            "tax": 0,
            "total": 21,
            "items": [
                {
                    "product_name": f"Tea item {index}",
                    "sku": f"TEA-{index}",
                    "quantity_ordered": 1,
                    "unit_cost": 1.0,
                    "line_total": 1.0,
                }
                for index in range(21)
            ],
        }

        pdf = build_purchase_order_pdf(order)

        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"Tea \\(and coffee\\) supplier", pdf)
        self.assertIn(b"/Count 2", pdf)
        startxref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
        self.assertEqual(pdf[startxref:startxref + 5], b"xref\n")
        xref = pdf[startxref:].splitlines()
        object_count = int(xref[1].split()[1])
        for object_id, line in enumerate(xref[3:3 + object_count - 1], start=1):
            offset = int(line[:10])
            self.assertTrue(pdf[offset:].startswith(f"{object_id} 0 obj\n".encode("ascii")))


if __name__ == "__main__":
    unittest.main()
