#!/usr/bin/env python3
"""Seed a large, clearly labeled construction demo through the Stockroom API."""

import argparse
import getpass
import http.cookiejar
import json
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta


DEFAULT_URL = "https://stockroom-production-ac27cb95.up.railway.app"
DATA_VERSION = "construction-v1"
ORDER_COUNT = 100
PURCHASE_ORDER_COUNT = 25
RECEIVED_PURCHASE_ORDER_COUNT = 10
PARTIALLY_RECEIVED_PURCHASE_ORDER_COUNT = 5

SUPPLIERS = (
    "Demo - Ridge Cement & Mortar",
    "Demo - Valley Aggregates",
    "Demo - Rebar Trade Supply",
    "Demo - Structural Steel Depot",
    "Demo - Block & Brick Supply",
    "Demo - Roofline Materials",
    "Demo - Flow Plumbing Trade",
    "Demo - Pipeworks Fittings",
    "Demo - Volt Electrical Wholesale",
    "Demo - Conduit & Cable Trade",
    "Demo - Switchboard Supplies",
    "Demo - Fastener Hub",
    "Demo - Site Hand Tools",
    "Demo - Industrial Power Tools",
    "Demo - WorkSafe Site Gear",
    "Demo - Colour & Coat Trade",
    "Demo - Seal & Waterproof Supply",
    "Demo - Tile & Stone Trade",
    "Demo - Timber Yard Supply",
    "Demo - Building Envelope Trade",
)

# category, product family, unit abbreviation/name/type, base cost, markup,
# stock range, reorder range, supplier index, and ten realistic specifications.
FAMILIES = (
    (
        "Cement & Mortar", "Portland Cement", "bag", "Bag", "count",
        340, 0.24, 35, 180, 18, 55, 0,
        ("OPC 43 Grade, 50 kg", "OPC 53 Grade, 50 kg", "PPC, 50 kg",
         "PSC, 50 kg", "White Cement, 1 kg", "White Cement, 5 kg",
         "Rapid Set Mortar, 25 kg", "Masonry Mortar, 40 kg",
         "Tile Adhesive C1T, 20 kg", "Tile Adhesive C2TE, 20 kg"),
    ),
    (
        "Sand & Aggregates", "Construction Aggregate", "t", "Tonne", "mass",
        1350, 0.22, 3, 25, 2, 8, 1,
        ("M-Sand, Fine", "M-Sand, Coarse", "River Sand, Washed",
         "Crushed Sand, Fine", "Stone Aggregate, 10 mm",
         "Stone Aggregate, 20 mm", "Stone Aggregate, 40 mm",
         "Stone Dust", "Gravel, 10-20 mm", "Gravel, 20-40 mm"),
    ),
    (
        "Reinforcement Steel", "TMT Reinforcement Bar", "bar", "Bar", "count",
        610, 0.19, 20, 140, 16, 45, 2,
        ("Fe 500D, 8 mm x 12 m", "Fe 500D, 10 mm x 12 m",
         "Fe 500D, 12 mm x 12 m", "Fe 500D, 16 mm x 12 m",
         "Fe 500D, 20 mm x 12 m", "Fe 500D, 25 mm x 12 m",
         "Fe 500D, 32 mm x 12 m", "Fe 550D, 12 mm x 12 m",
         "Fe 550D, 16 mm x 12 m", "Binding Wire Coil, 25 kg"),
    ),
    (
        "Structural Steel", "Mild Steel Section", "length", "Length", "length",
        1850, 0.23, 5, 45, 4, 14, 3,
        ("Equal Angle, 25 x 25 x 3 mm, 6 m",
         "Equal Angle, 40 x 40 x 5 mm, 6 m",
         "Equal Angle, 50 x 50 x 6 mm, 6 m",
         "Unequal Angle, 50 x 30 x 5 mm, 6 m",
         "C Channel, 75 mm, 6 m", "C Channel, 100 mm, 6 m",
         "I Beam, 100 mm, 6 m", "I Beam, 150 mm, 6 m",
         "MS Flat, 25 x 6 mm, 6 m", "MS Flat, 50 x 6 mm, 6 m"),
    ),
    (
        "Bricks & Blocks", "Masonry Unit", "pc", "Piece", "count",
        13, 0.36, 150, 1000, 80, 260, 4,
        ("Red Clay Brick, Standard", "Red Clay Brick, Modular",
         "Fly Ash Brick, Standard", "Fly Ash Brick, Heavy Duty",
         "AAC Block, 600 x 200 x 100 mm",
         "AAC Block, 600 x 200 x 150 mm",
         "AAC Block, 600 x 200 x 200 mm",
         "Concrete Solid Block, 400 x 200 x 150 mm",
         "Concrete Hollow Block, 400 x 200 x 200 mm",
         "Paving Block, 200 x 100 x 60 mm"),
    ),
    (
        "Roofing & Cladding", "Roofing Sheet", "sheet", "Sheet", "count",
        920, 0.31, 8, 75, 5, 22, 5,
        ("Galvanized Corrugated, 0.35 mm x 2 m",
         "Galvanized Corrugated, 0.45 mm x 2.5 m",
         "Galvanized Corrugated, 0.50 mm x 3 m",
         "Pre-Painted Roofing, 0.45 mm x 2 m",
         "Pre-Painted Roofing, 0.50 mm x 2.5 m",
         "Polycarbonate Sheet, 2 mm x 2 m",
         "Polycarbonate Sheet, 4 mm x 3 m",
         "Fibre Cement Sheet, 6 mm x 2.4 m",
         "Ridge Cap, 0.45 mm x 2 m",
         "Roof Flashing, 0.50 mm x 2 m"),
    ),
    (
        "PVC & CPVC Pipes", "Pressure Pipe", "length", "Length", "length",
        260, 0.38, 20, 160, 12, 42, 6,
        ("CPVC SDR 11, 15 mm x 3 m", "CPVC SDR 11, 20 mm x 3 m",
         "CPVC SDR 11, 25 mm x 3 m", "CPVC SDR 11, 32 mm x 3 m",
         "PVC Class 3, 25 mm x 6 m", "PVC Class 3, 50 mm x 6 m",
         "PVC Class 3, 75 mm x 6 m", "PVC Class 3, 110 mm x 6 m",
         "SWR Pipe, 75 mm x 3 m", "SWR Pipe, 110 mm x 3 m"),
    ),
    (
        "Plumbing Fittings", "Plumbing Fitting", "pc", "Piece", "count",
        75, 0.45, 35, 250, 18, 70, 7,
        ("CPVC Elbow, 15 mm", "CPVC Elbow, 20 mm",
         "CPVC Tee, 20 mm", "CPVC Tee, 25 mm",
         "CPVC Brass Adapter, 20 mm", "PVC Elbow, 50 mm",
         "PVC Tee, 75 mm", "PVC Reducer, 110 x 75 mm",
         "SWR Door Bend, 110 mm", "PVC Ball Valve, 25 mm"),
    ),
    (
        "Electrical Wire & Cable", "Copper Building Wire", "roll", "Roll", "count",
        890, 0.32, 8, 70, 5, 22, 8,
        ("FR Wire, 1.0 sq mm, 90 m, Red",
         "FR Wire, 1.0 sq mm, 90 m, Black",
         "FR Wire, 1.5 sq mm, 90 m, Red",
         "FR Wire, 1.5 sq mm, 90 m, Black",
         "FR Wire, 2.5 sq mm, 90 m, Red",
         "FR Wire, 2.5 sq mm, 90 m, Green",
         "FRLS Wire, 4 sq mm, 90 m, Red",
         "FRLS Wire, 4 sq mm, 90 m, Black",
         "Flexible Cable, 2 Core, 1.5 sq mm, 50 m",
         "Armoured Cable, 4 Core, 6 sq mm, 25 m"),
    ),
    (
        "Conduit & Trunking", "Electrical Conduit", "length", "Length", "length",
        105, 0.42, 30, 210, 18, 65, 9,
        ("PVC Conduit, 20 mm, 3 m, Light",
         "PVC Conduit, 20 mm, 3 m, Heavy",
         "PVC Conduit, 25 mm, 3 m, Light",
         "PVC Conduit, 25 mm, 3 m, Heavy",
         "Flexible Conduit, 20 mm, 25 m",
         "Flexible Conduit, 25 mm, 25 m",
         "PVC Trunking, 25 x 16 mm, 2 m",
         "PVC Trunking, 40 x 25 mm, 2 m",
         "Cable Tray, 50 mm x 2.5 m",
         "Cable Tray, 100 mm x 2.5 m"),
    ),
    (
        "Switches & Sockets", "Electrical Accessory", "pc", "Piece", "count",
        95, 0.43, 20, 150, 12, 45, 10,
        ("One-Way Switch, 6 A", "Two-Way Switch, 6 A",
         "Bell Push Switch, 6 A", "Socket Outlet, 6 A",
         "Socket Outlet, 16 A", "Fan Regulator, 4 Step",
         "Indicator Module, Red", "Blanking Plate, 1 Module",
         "Modular Plate, 4 Module", "Weatherproof Socket, 16 A"),
    ),
    (
        "Fasteners & Fixings", "Trade Fastener", "box", "Box", "count",
        185, 0.39, 20, 180, 12, 55, 11,
        ("Anchor Bolt, M8 x 75 mm, 50 pc",
         "Anchor Bolt, M10 x 100 mm, 25 pc",
         "Hex Bolt, M8 x 40 mm, 100 pc",
         "Hex Bolt, M10 x 60 mm, 50 pc",
         "Self-Drilling Screw, 25 mm, 200 pc",
         "Self-Drilling Screw, 50 mm, 100 pc",
         "Wood Screw, 25 mm, 200 pc", "Wood Screw, 50 mm, 100 pc",
         "Nylon Wall Plug, 8 mm, 100 pc",
         "Nylon Wall Plug, 10 mm, 100 pc"),
    ),
    (
        "Hand Tools", "Construction Hand Tool", "pc", "Piece", "count",
        340, 0.43, 5, 60, 3, 18, 12,
        ("Brick Trowel, 7 in", "Pointing Trowel, 6 in",
         "Mason's Level, 600 mm", "Mason's Level, 1200 mm",
         "Tape Measure, 5 m", "Tape Measure, 8 m",
         "Plumb Bob, 500 g", "Club Hammer, 1.5 kg",
         "Cold Chisel, 250 mm", "Heavy-Duty Spirit Level, 1800 mm"),
    ),
    (
        "Power Tools", "Corded Power Tool", "pc", "Piece", "count",
        3650, 0.32, 2, 24, 1, 7, 13,
        ("Angle Grinder, 750 W, 100 mm",
         "Angle Grinder, 1400 W, 125 mm",
         "Impact Drill, 650 W, 13 mm",
         "Rotary Hammer, 800 W, SDS-Plus",
         "Circular Saw, 1400 W, 185 mm",
         "Jigsaw, 650 W, Variable Speed",
         "Demolition Hammer, 1500 W",
         "Bench Grinder, 350 W, 150 mm",
         "Tile Cutter, 1200 W, 110 mm",
         "Hot Air Gun, 2000 W"),
    ),
    (
        "Site Safety & PPE", "Personal Protective Equipment", "pc", "Piece", "count",
        180, 0.46, 12, 110, 8, 35, 14,
        ("Safety Helmet, Ratchet, White",
         "Safety Helmet, Ratchet, Yellow",
         "Reflective Vest, Standard, L",
         "Reflective Vest, Standard, XL",
         "Cut-Resistant Gloves, Size 8, Pair",
         "Cut-Resistant Gloves, Size 10, Pair",
         "Safety Goggles, Clear Lens",
         "Steel-Toe Safety Shoe, Size 8, Pair",
         "Steel-Toe Safety Shoe, Size 9, Pair",
         "Particulate Respirator, FFP2, 10 pc"),
    ),
    (
        "Paint & Coatings", "Interior Wall Coating", "pail", "Pail", "count",
        780, 0.34, 5, 55, 3, 17, 15,
        ("Interior Emulsion, White, 1 L",
         "Interior Emulsion, White, 4 L",
         "Interior Emulsion, White, 20 L",
         "Interior Emulsion, Ivory, 4 L",
         "Interior Emulsion, Ivory, 20 L",
         "Exterior Acrylic, White, 4 L",
         "Exterior Acrylic, White, 20 L",
         "Metal Primer, Red Oxide, 4 L",
         "Enamel Paint, White, 1 L",
         "Enamel Paint, Grey, 4 L"),
    ),
    (
        "Waterproofing", "Waterproofing Compound", "pail", "Pail", "count",
        1150, 0.36, 4, 45, 2, 14, 16,
        ("Cementitious Coating, 5 kg",
         "Cementitious Coating, 20 kg",
         "Acrylic Waterproof Membrane, 5 L",
         "Acrylic Waterproof Membrane, 20 L",
         "Bituminous Coating, 4 L", "Bituminous Coating, 20 L",
         "Roof Leak Repair Compound, 1 kg",
         "Crystalline Waterproofing, 25 kg",
         "Elastomeric Roof Coating, 10 L",
         "Waterproofing Primer, 5 L"),
    ),
    (
        "Tiles & Flooring", "Ceramic Floor Tile", "box", "Box", "count",
        680, 0.35, 5, 85, 3, 24, 17,
        ("Ceramic, Matt, 300 x 300 mm",
         "Ceramic, Gloss, 300 x 300 mm",
         "Ceramic, Matt, 600 x 600 mm",
         "Vitrified, Polished, 600 x 600 mm",
         "Vitrified, Matt, 600 x 600 mm",
         "Porcelain, Anti-Skid, 300 x 300 mm",
         "Porcelain, Anti-Skid, 600 x 600 mm",
         "Wall Tile, Gloss, 300 x 450 mm",
         "Wall Tile, Satin, 300 x 600 mm",
         "Outdoor Paver Tile, 400 x 400 mm"),
    ),
    (
        "Timber & Boards", "Plywood Board", "sheet", "Sheet", "count",
        1450, 0.29, 5, 65, 3, 19, 18,
        ("Commercial Plywood, 6 mm, 8 x 4 ft",
         "Commercial Plywood, 9 mm, 8 x 4 ft",
         "Commercial Plywood, 12 mm, 8 x 4 ft",
         "Commercial Plywood, 18 mm, 8 x 4 ft",
         "BWP Plywood, 12 mm, 8 x 4 ft",
         "BWP Plywood, 18 mm, 8 x 4 ft",
         "MDF Board, 6 mm, 8 x 4 ft",
         "MDF Board, 12 mm, 8 x 4 ft",
         "Laminated Board, 18 mm, 8 x 4 ft",
         "Hardboard, 3 mm, 8 x 4 ft"),
    ),
    (
        "Doors & Hardware", "Interior Flush Door", "pc", "Piece", "count",
        4950, 0.31, 2, 26, 1, 8, 18,
        ("Flush Door, 30 mm, 700 x 2100 mm",
         "Flush Door, 30 mm, 800 x 2100 mm",
         "Flush Door, 30 mm, 900 x 2100 mm",
         "Flush Door, 35 mm, 800 x 2100 mm",
         "Flush Door, 35 mm, 900 x 2100 mm",
         "Fire-Rated Door, 45 mm, 900 x 2100 mm",
         "Door Hinge, SS, 100 mm, 3 pc",
         "Mortise Lock Set, 60 mm",
         "Tower Bolt, SS, 150 mm",
         "Door Closer, Hydraulic, Size 3"),
    ),
    (
        "Glass & Glazing", "Float Glass Sheet", "sheet", "Sheet", "count",
        1850, 0.32, 2, 42, 1, 12, 19,
        ("Clear Float, 4 mm, 8 x 4 ft",
         "Clear Float, 5 mm, 8 x 4 ft",
         "Clear Float, 6 mm, 8 x 4 ft",
         "Tinted Float, 5 mm, 8 x 4 ft",
         "Tinted Float, 6 mm, 8 x 4 ft",
         "Frosted Glass, 5 mm, 8 x 4 ft",
         "Laminated Safety Glass, 6.38 mm, 8 x 4 ft",
         "Toughened Glass, 8 mm, 8 x 4 ft",
         "Mirror Glass, 4 mm, 6 x 3 ft",
         "Wired Glass, 6 mm, 6 x 3 ft"),
    ),
    (
        "HVAC & Ventilation", "Ventilation Equipment", "pc", "Piece", "count",
        2850, 0.31, 2, 24, 1, 7, 19,
        ("Exhaust Fan, 150 mm, 25 W",
         "Exhaust Fan, 200 mm, 35 W",
         "Exhaust Fan, 250 mm, 45 W",
         "Ceiling Fan, 1200 mm, 75 W",
         "Axial Ventilation Fan, 300 mm",
         "Flexible Duct, 150 mm x 10 m",
         "Flexible Duct, 200 mm x 10 m",
         "Air Filter Panel, 300 x 300 mm",
         "Air Filter Panel, 600 x 600 mm",
         "Weather Louver, 300 x 300 mm"),
    ),
    (
        "Thermal Insulation", "Insulation Material", "roll", "Roll", "count",
        920, 0.32, 4, 48, 2, 15, 19,
        ("Glass Wool, 25 mm, 1.2 x 15 m",
         "Glass Wool, 50 mm, 1.2 x 7.5 m",
         "Rockwool, 50 mm, 1.2 x 5 m",
         "Rockwool, 75 mm, 1.2 x 5 m",
         "XLPE Foam, 6 mm, 1 x 20 m",
         "XLPE Foam, 10 mm, 1 x 15 m",
         "Reflective Bubble Insulation, 4 mm, 1.2 x 20 m",
         "Roof Insulation Blanket, 50 mm, 1.2 x 10 m",
         "Acoustic Insulation Board, 25 mm, 1.2 x 2.4 m",
         "Pipe Insulation, 19 mm, 2 m"),
    ),
    (
        "Sanitary Ware", "Bathroom Fixture", "pc", "Piece", "count",
        2850, 0.33, 2, 28, 1, 8, 6,
        ("Wash Basin, Wall Hung, 550 mm",
         "Wash Basin, Countertop, 600 mm",
         "Close-Coupled Toilet, S-Trap",
         "Close-Coupled Toilet, P-Trap",
         "Concealed Cistern, Dual Flush",
         "Basin Mixer, Single Lever",
         "Pillar Tap, Brass, Chrome",
         "Shower Mixer, Exposed, Chrome",
         "Hand Shower Set, 3 Function",
         "Floor Drain, SS, 100 mm"),
    ),
    (
        "Site Consumables", "Construction Consumable", "pack", "Pack", "count",
        230, 0.44, 12, 120, 8, 38, 11,
        ("Cutting Disc, 100 mm, 10 pc",
         "Cutting Disc, 125 mm, 10 pc",
         "Grinding Disc, 100 mm, 10 pc",
         "Grinding Disc, 180 mm, 5 pc",
         "Flap Disc, 115 mm, 5 pc",
         "Sandpaper Sheet, 120 Grit, 50 pc",
         "Masking Tape, 24 mm, 6 Roll",
         "Duct Tape, 48 mm, 6 Roll",
         "Nylon Cable Tie, 200 mm, 100 pc",
         "Polyethylene Sheet, 200 GSM, 4 x 5 m"),
    ),
)

CUSTOMER_NAMES = (
    "Demo - Northline Civil Works",
    "Demo - Cedar Ridge Builders",
    "Demo - Summit Site Contractors",
    "Demo - Stonebridge Projects",
    "Demo - Greenfield Construction",
    "Demo - Westgate Property Works",
    "Demo - Bluebeam Renovations",
    "Demo - Ironwood Infrastructure",
    "Demo - Riverside Build Group",
    "Demo - Cornerstone Contractors",
    "Demo - Metroline Developments",
    "Demo - Highland Project Services",
    "Demo - Oakview Construction",
    "Demo - Eastbank Civil Projects",
    "Demo - Silverline Site Works",
    "Demo - Redbrick Contracting",
    "Demo - Parkside Building Group",
    "Demo - Landmark Renovations",
    "Demo - Crossroads Construction",
    "Demo - Fieldstone Project Co",
)

UNIT_CATALOG = {
    "bag": ("Bag", "count"),
    "t": ("Tonne", "mass"),
    "bar": ("Bar", "count"),
    "length": ("Length", "length"),
    "pc": ("Piece", "count"),
    "sheet": ("Sheet", "count"),
    "roll": ("Roll", "count"),
    "box": ("Box", "count"),
    "pail": ("Pail", "count"),
    "pack": ("Pack", "count"),
}


def build_products():
    rng = random.Random(20261220)
    products = []
    category_names = []
    for family_index, family in enumerate(FAMILIES):
        (
            category,
            item_name,
            unit,
            _unit_name,
            _measurement_type,
            base_cost,
            markup,
            stock_min,
            stock_max,
            reorder_min,
            reorder_max,
            supplier_index,
            specifications,
        ) = family
        category_name = f"Demo - Construction - {category}"
        category_names.append(category_name)
        if len(specifications) != 10:
            raise RuntimeError(f"{category} must define exactly ten products.")
        for variant_index, specification in enumerate(specifications):
            number = len(products) + 1
            cost_factor = 0.72 + variant_index * 0.075
            unit_cost = round(base_cost * cost_factor, 2)
            unit_price = round(unit_cost * (1 + markup), 2)
            products.append(
                {
                    "sku": f"DEMO-CON-{number:04d}",
                    "name": f"{item_name} - {specification}",
                    "description": (
                        "Staged construction inventory for product demo; "
                        "not verified stock."
                    ),
                    "brand": ("DemoBuild", "DemoSite", "DemoTrade")[
                        (family_index + variant_index) % 3
                    ],
                    "category": category_name,
                    "unit": unit,
                    "unit_cost": unit_cost,
                    "unit_price": unit_price,
                    "stock_quantity": rng.randint(stock_min, stock_max),
                    "reorder_level": rng.randint(reorder_min, reorder_max),
                    "supplier": SUPPLIERS[supplier_index],
                }
            )
    if len(products) != 250:
        raise RuntimeError(f"Expected 250 products, generated {len(products)}.")
    return category_names, products


def build_sales_plan(products, purchase_order_plan):
    rng = random.Random(20261221)
    remaining_by_sku = {
        product["sku"]: product["stock_quantity"] for product in products
    }
    for purchase_order in purchase_order_plan:
        for sku, quantity in purchase_order["receipt_targets"].items():
            remaining_by_sku[sku] += quantity
    plan = []
    for index in range(ORDER_COUNT):
        available = [
            product
            for product in products
            if remaining_by_sku[product["sku"]] > 0
        ]
        if len(available) < 4:
            raise RuntimeError("Not enough sample stock to build sales orders.")
        selected = rng.sample(available, 4)
        items = []
        for product in selected:
            sku = product["sku"]
            quantity = min(
                remaining_by_sku[sku],
                rng.choice((1, 1, 1, 2, 2, 3)),
            )
            remaining_by_sku[sku] -= quantity
            items.append({"sku": sku, "quantity": quantity})
        plan.append(
            {
                "key": f"stockroom-demo-{DATA_VERSION}-sale-{index + 1:03d}",
                "customer_name": (
                    f"{CUSTOMER_NAMES[index % len(CUSTOMER_NAMES)]} - "
                    f"Project {index // len(CUSTOMER_NAMES) + 1:02d}"
                ),
                "items": items,
            }
        )
    return plan


def build_purchase_order_plan(products):
    rng = random.Random(20261222)
    plan = []
    for index in range(PURCHASE_ORDER_COUNT):
        category_products = products[index * 10 : (index + 1) * 10]
        selected = [category_products[position] for position in (0, 3, 6, 9)]
        items = [
            {
                "sku": product["sku"],
                "quantity": rng.randint(6, 24),
                "unit_cost": product["unit_cost"],
            }
            for product in selected
        ]
        if index < RECEIVED_PURCHASE_ORDER_COUNT:
            receipt_targets = {
                item["sku"]: item["quantity"] for item in items
            }
        elif (
            index
            < RECEIVED_PURCHASE_ORDER_COUNT
            + PARTIALLY_RECEIVED_PURCHASE_ORDER_COUNT
        ):
            receipt_targets = {
                item["sku"]: max(1, item["quantity"] // 3)
                for item in items[:2]
            }
        else:
            receipt_targets = {}
        plan.append(
            {
                "supplier": selected[0]["supplier"],
                "items": items,
                "receipt_targets": receipt_targets,
                "expected_at": (
                    date.today() + timedelta(days=4 + index % 14)
                ).isoformat(),
            }
        )
    return plan


def purchase_order_signature(supplier_name, items):
    return (
        supplier_name,
        tuple(
            sorted(
                (
                    item["sku"],
                    int(item.get("quantity_ordered", item.get("quantity"))),
                    round(float(item["unit_cost"]), 2),
                )
                for item in items
            )
        ),
    )


class StockroomAPI:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def request(
        self,
        path,
        method="GET",
        payload=None,
        csrf=False,
        extra_headers=None,
    ):
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        if csrf:
            token = next(
                (
                    cookie.value
                    for cookie in self.cookies
                    if cookie.name == "stockroom_csrf"
                ),
                None,
            )
            if not token:
                raise RuntimeError("The server did not issue a CSRF token.")
            headers["X-CSRF-Token"] = token
        if extra_headers:
            headers.update(extra_headers)

        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(detail)
                detail = parsed.get("detail", detail)
            except (json.JSONDecodeError, AttributeError):
                pass
            raise RuntimeError(
                f"Stockroom API returned HTTP {error.code}: {detail}"
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Could not reach Stockroom: {error.reason}") from error
        return json.loads(body) if body else None


def choose_organization(api, requested_id):
    organizations = api.request("/api/auth/organizations")
    if not organizations:
        raise RuntimeError("Your account has no active workspaces.")

    for index, organization in enumerate(organizations, start=1):
        print(
            f"  {index}. {organization['name']} "
            f"(ID {organization['id']}, {organization['role']})"
        )

    if requested_id is not None:
        selected = next(
            (item for item in organizations if item["id"] == requested_id),
            None,
        )
        if selected is None:
            raise RuntimeError(
                f"Workspace ID {requested_id} is not available to this account."
            )
    elif len(organizations) == 1:
        selected = organizations[0]
    else:
        while True:
            answer = input("Choose the workspace number to seed: ").strip()
            try:
                selected = organizations[int(answer) - 1]
                break
            except (ValueError, IndexError):
                print("Enter one of the workspace numbers shown above.")

    current = api.request("/api/auth/me")
    current_organization = current.get("organization")
    current_organization_id = (
        current_organization.get("id")
        if isinstance(current_organization, dict)
        else current.get("organization_id")
    )
    if current_organization_id is None:
        raise RuntimeError(
            "Stockroom did not return the current workspace ID after login."
        )
    if current_organization_id != selected["id"]:
        api.request(
            "/api/auth/switch-organization",
            method="POST",
            payload={"organization_id": selected["id"]},
            csrf=True,
        )
    return selected


def ensure_demo_categories(api, category_names, existing_categories):
    category_ids = {
        name: item["id"] for name, item in existing_categories.items()
    }
    for name in category_names:
        if name not in category_ids:
            item = api.request(
                "/api/categories",
                method="POST",
                payload={
                    "name": name,
                    "description": "Staged construction demo category.",
                },
                csrf=True,
            )
            category_ids[name] = item["id"]
    return category_ids


def ensure_demo_suppliers(api, existing_suppliers):
    supplier_ids = {
        name: item["id"] for name, item in existing_suppliers.items()
    }
    for name in SUPPLIERS:
        if name not in supplier_ids:
            item = api.request(
                "/api/suppliers",
                method="POST",
                payload={
                    "name": name,
                    "contact_name": "Demo Purchasing Desk",
                    "email": None,
                    "phone": None,
                    "address": None,
                },
                csrf=True,
            )
            supplier_ids[name] = item["id"]
    return supplier_ids


def ensure_demo_units(api, existing_units):
    unit_ids = {
        item["abbreviation"]: item["id"] for item in existing_units
    }
    for abbreviation, (name, measurement_type) in UNIT_CATALOG.items():
        if abbreviation not in unit_ids:
            item = api.request(
                "/api/units",
                method="POST",
                payload={
                    "name": name,
                    "abbreviation": abbreviation,
                    "measurement_type": measurement_type,
                },
                csrf=True,
            )
            unit_ids[abbreviation] = item["id"]
    return unit_ids


def add_product_supplier(api, product, product_id, supplier_id, preferred):
    api.request(
        f"/api/products/{product_id}/suppliers",
        method="PUT",
        payload={
            "supplier_id": supplier_id,
            "supplier_sku": product["sku"],
            "unit_cost": product["unit_cost"],
            "lead_time_days": 5,
            "is_preferred": preferred,
        },
        csrf=True,
    )


def main():
    category_names, products = build_products()
    purchase_order_plan = build_purchase_order_plan(products)
    sales_plan = build_sales_plan(products, purchase_order_plan)

    parser = argparse.ArgumentParser(
        description="Add a large, staged construction demo to Stockroom."
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=f"Stockroom base URL (default: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--organization-id",
        type=int,
        help="Select a workspace ID instead of prompting when several are available.",
    )
    args = parser.parse_args()

    base_url = args.url.rstrip("/")
    if base_url.endswith("/landingpage"):
        base_url = base_url[: -len("/landingpage")]
    parsed_url = urllib.parse.urlsplit(base_url)
    if parsed_url.scheme not in ("https", "http") or not parsed_url.netloc:
        parser.error("--url must be an absolute http:// or https:// URL")
    if parsed_url.scheme != "https" and parsed_url.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):
        parser.error("Use HTTPS when connecting to a non-local Stockroom server")

    api = StockroomAPI(base_url)
    print(f"Sign in to Stockroom at {base_url}")
    email = input("Account email: ").strip()
    password = getpass.getpass("Account password (not saved): ")
    api.request(
        "/api/auth/login",
        method="POST",
        payload={"email": email, "password": password},
    )

    print("\nWorkspaces available to this account:")
    organization = choose_organization(api, args.organization_id)

    existing_categories = {
        item["name"]: item for item in api.request("/api/categories")
    }
    existing_suppliers = {
        item["name"]: item for item in api.request("/api/suppliers")
    }
    existing_products = {
        item["sku"]: item for item in api.request("/api/products")
    }
    existing_units = api.request("/api/units")
    existing_orders = api.request("/api/orders")
    existing_purchase_orders = api.request("/api/purchase-orders")

    for product in products:
        existing = existing_products.get(product["sku"])
        if existing and existing["name"] != product["name"]:
            raise RuntimeError(
                f"SKU {product['sku']} already exists with a different name; "
                "no data was changed."
            )

    category_names_to_add = [
        name for name in category_names if name not in existing_categories
    ]
    suppliers_to_add = [
        name for name in SUPPLIERS if name not in existing_suppliers
    ]
    unit_ids_present = {
        item["abbreviation"] for item in existing_units
    }
    units_to_add = [
        abbreviation
        for abbreviation in UNIT_CATALOG
        if abbreviation not in unit_ids_present
    ]
    products_to_add = [
        product for product in products if product["sku"] not in existing_products
    ]
    supplier_links_to_add = len(products_to_add)
    for product in products:
        existing = existing_products.get(product["sku"])
        if not existing:
            continue
        current_links = api.request(
            f"/api/products/{existing['id']}/suppliers"
        )
        if not any(
            link["supplier_name"] == product["supplier"]
            for link in current_links
        ):
            supplier_links_to_add += 1

    sales_customer_names = {
        order["customer_name"] for order in sales_plan
    }
    existing_demo_customer_names = {
        order["customer_name"]
        for order in existing_orders
        if order["customer_name"] in sales_customer_names
    }
    sales_orders_to_add = len(sales_customer_names - existing_demo_customer_names)

    existing_po_signatures = {}
    for purchase_order in existing_purchase_orders:
        signature = purchase_order_signature(
            purchase_order["supplier_name"],
            purchase_order["items"],
        )
        existing_po_signatures.setdefault(signature, purchase_order)
    purchase_orders_to_add = 0
    receipts_to_post = 0
    for plan in purchase_order_plan:
        signature = purchase_order_signature(plan["supplier"], plan["items"])
        current_po = existing_po_signatures.get(signature)
        if current_po is None:
            purchase_orders_to_add += 1
            receipts_to_post += bool(plan["receipt_targets"])
            continue
        if current_po["status"] == "cancelled":
            continue
        items_by_sku = {item["sku"]: item for item in current_po["items"]}
        if any(
            item["sku"] in items_by_sku
            and items_by_sku[item["sku"]]["quantity_received"]
            < target_quantity
            for item in plan["items"]
            for target_quantity in (plan["receipt_targets"].get(item["sku"], 0),)
        ):
            receipts_to_post += 1

    print(f"\nPreview for workspace: {organization['name']}")
    print("  Dataset: construction supplies, all names visibly marked Demo")
    print(f"  Categories to add:             {len(category_names_to_add)}")
    print(f"  Suppliers to add:              {len(suppliers_to_add)}")
    print(f"  Units to add:                  {len(units_to_add)}")
    print(f"  Products to add:               {len(products_to_add)} / 250")
    print(f"  Supplier links to add:         {supplier_links_to_add}")
    print(f"  Sales orders to add:           {sales_orders_to_add} / {ORDER_COUNT}")
    print(
        f"  Purchase orders to add:        "
        f"{purchase_orders_to_add} / {PURCHASE_ORDER_COUNT}"
    )
    print(f"  Receipts to post:              {receipts_to_post}")
    print("  Sales orders consume stock; purchase receipts add stock.")
    print("  All new transaction timestamps will be the current time.")
    print("  Existing records are not deleted; same-version reruns avoid duplicates.")

    if not (
        category_names_to_add
        or suppliers_to_add
        or units_to_add
        or products_to_add
        or supplier_links_to_add
        or sales_orders_to_add
        or purchase_orders_to_add
        or receipts_to_post
    ):
        print("This construction demo dataset is already present.")
        return

    confirmation = input(
        f"\nType ADD DEMO DATA to add this dataset to "
        f"'{organization['name']}': "
    )
    if confirmation != "ADD DEMO DATA":
        print("Cancelled. No records were added.")
        return

    category_ids = ensure_demo_categories(
        api,
        category_names,
        existing_categories,
    )
    supplier_ids = ensure_demo_suppliers(api, existing_suppliers)
    unit_ids = ensure_demo_units(api, existing_units)

    products_by_sku = dict(existing_products)
    for index, product in enumerate(products, start=1):
        existing = existing_products.get(product["sku"])
        if existing:
            created = existing
        else:
            payload = {
                key: value
                for key, value in product.items()
                if key not in ("category", "supplier", "unit")
            }
            payload["category_id"] = category_ids[product["category"]]
            payload["base_unit_id"] = unit_ids[product["unit"]]
            created = api.request(
                "/api/products",
                method="POST",
                payload=payload,
                csrf=True,
            )
            products_by_sku[product["sku"]] = created
        product_id = created["id"]
        needs_link = True
        if existing:
            links = api.request(
                f"/api/products/{product_id}/suppliers"
            )
            needs_link = not any(
                link["supplier_name"] == product["supplier"]
                for link in links
            )
        if needs_link:
            add_product_supplier(
                api,
                product,
                product_id,
                supplier_ids[product["supplier"]],
                preferred=not bool(existing),
            )
        if not existing and index % 25 == 0:
            print(f"  Created {index} of 250 construction products...")

    for index, plan in enumerate(purchase_order_plan, start=1):
        signature = purchase_order_signature(plan["supplier"], plan["items"])
        purchase_order = existing_po_signatures.get(signature)
        if purchase_order is None:
            purchase_order = api.request(
                "/api/purchase-orders",
                method="POST",
                payload={
                    "supplier_id": supplier_ids[plan["supplier"]],
                    "expected_at": plan["expected_at"],
                    "items": [
                        {
                            "product_id": products_by_sku[item["sku"]]["id"],
                            "quantity": item["quantity"],
                            "unit_cost": item["unit_cost"],
                        }
                        for item in plan["items"]
                    ],
                },
                csrf=True,
            )
            existing_po_signatures[signature] = purchase_order

        if purchase_order["status"] == "cancelled":
            continue
        items_by_sku = {item["sku"]: item for item in purchase_order["items"]}
        receipt_items = []
        for item in plan["items"]:
            target_quantity = plan["receipt_targets"].get(item["sku"], 0)
            current_item = items_by_sku[item["sku"]]
            remaining_target = (
                target_quantity - current_item["quantity_received"]
            )
            if remaining_target > 0:
                receipt_items.append(
                    {"item_id": current_item["id"], "quantity": remaining_target}
                )
        if receipt_items:
            api.request(
                f"/api/purchase-orders/{purchase_order['id']}/receive",
                method="POST",
                payload={"items": receipt_items},
                csrf=True,
            )
        if index % 5 == 0:
            print(f"  Processed {index} of 25 construction purchase orders...")

    for index, plan in enumerate(sales_plan, start=1):
        api.request(
            "/api/orders",
            method="POST",
            payload={
                "customer_name": plan["customer_name"],
                "items": [
                    {
                        "product_id": products_by_sku[item["sku"]]["id"],
                        "quantity": item["quantity"],
                    }
                    for item in plan["items"]
                ],
            },
            csrf=True,
            extra_headers={"Idempotency-Key": plan["key"]},
        )
        if index % 10 == 0:
            print(f"  Processed {index} of 100 construction sales orders...")

    print(
        f"\nDemo seed complete for {organization['name']}: "
        "250 construction products, 20 suppliers, 25 categories, "
        "100 sales orders, and 25 purchase orders."
    )
    print(
        "Ten purchase orders were received, five were partially received, "
        "and ten remain open. All data is staged."
    )


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, json.JSONDecodeError) as error:
        print(f"Seed failed: {error}", file=sys.stderr)
        sys.exit(1)
