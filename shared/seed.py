"""
Idempotent seed data loader for GlowCart cosmetics catalog, inventory, users, and sample orders.
"""

from __future__ import annotations

from shared.auth import hash_password
from shared.db import db_transaction, ensure_schema

SEED_CATEGORIES = [
    ("Skincare", "Serums, cleansers, moisturizers, and daily SPF essentials"),
    ("Haircare", "Nourishing shampoos, conditioners, and botanical hair elixirs"),
    ("Body Care", "Hydrating body lotions, exfoliating scrubs, and washes"),
    ("Fragrances", "Signature eau de parfum and refreshing floral mists"),
]

SEED_PRODUCTS = [
    {
        "name": "HydraGlow Vitamin C Serum",
        "brand": "Lumiere Botanics",
        "description": "15% stabilized L-Ascorbic Acid brightening serum with hyaluronic acid for radiant, even-toned skin.",
        "category": "Skincare",
        "price": 32.00,
        "discount_price": 26.50,
        "ingredients": "Aqua, Ascorbic Acid, Sodium Hyaluronate, Ferulic Acid, Glycerin, Tocopherol",
        "skin_type": "All Skin Types",
        "size_volume": "30 ml",
        "image_url": "/assets/images/vitamin-c-serum.svg",
        "stock": 45,
        "threshold": 10,
    },
    {
        "name": "Velvet Barrier Ceramide Cream",
        "brand": "Aurelia Skin",
        "description": "Rich daily barrier-repair moisturizer formulated with 5 essential ceramides and squalane.",
        "category": "Skincare",
        "price": 38.00,
        "discount_price": None,
        "ingredients": "Aqua, Ceramide NP, Ceramide AP, Squalane, Shea Butter, Panthenol",
        "skin_type": "Dry",
        "size_volume": "50 ml",
        "image_url": "/assets/images/ceramide-cream.svg",
        "stock": 8,
        "threshold": 10,
    },
    {
        "name": "Rosewater Gentle Gel Cleanser",
        "brand": "PureDew",
        "description": "Sulfate-free pH-balanced botanical cleanser that removes impurities without stripping moisture.",
        "category": "Skincare",
        "price": 19.00,
        "discount_price": 16.00,
        "ingredients": "Rosa Damascena Flower Water, Coco-Glucoside, Aloe Barbadensis, Glycerin",
        "skin_type": "Sensitive",
        "size_volume": "150 ml",
        "image_url": "/assets/images/rosewater-cleanser.svg",
        "stock": 52,
        "threshold": 12,
    },
    {
        "name": "MatteCloud Daily Sunscreen SPF 50",
        "brand": "Solari Beauty",
        "description": "Weightless, zero-white-cast broad-spectrum UV shield infused with niacinamide.",
        "category": "Skincare",
        "price": 24.00,
        "discount_price": None,
        "ingredients": "Aqua, Zinc Oxide, Niacinamide, Centella Asiatica Extract, Silica",
        "skin_type": "Oily",
        "size_volume": "50 ml",
        "image_url": "/assets/images/sunscreen-spf50.svg",
        "stock": 36,
        "threshold": 10,
    },
    {
        "name": "Argan & Silk Repair Shampoo",
        "brand": "VelvetStrand",
        "description": "Cold-pressed Moroccan argan oil shampoo that restores shine and reduces frizz.",
        "category": "Haircare",
        "price": 22.00,
        "discount_price": 18.50,
        "ingredients": "Aqua, Argania Spinosa Kernel Oil, Hydrolyzed Silk, Rosemary Extract",
        "skin_type": "All Skin Types",
        "size_volume": "250 ml",
        "image_url": "/assets/images/argan-shampoo.svg",
        "stock": 30,
        "threshold": 10,
    },
    {
        "name": "Botanical Rosemary Scalp Elixir",
        "brand": "VelvetStrand",
        "description": "Lightweight concentrated scalp treatment with rosemary leaf oil and biotin.",
        "category": "Haircare",
        "price": 29.00,
        "discount_price": None,
        "ingredients": "Rosmarinus Officinalis Oil, Biotin, Jojoba Seed Oil, Peppermint Oil",
        "skin_type": "All Skin Types",
        "size_volume": "60 ml",
        "image_url": "/assets/images/rosemary-elixir.svg",
        "stock": 6,
        "threshold": 10,
    },
    {
        "name": "Keratin Gloss Hair Mask",
        "brand": "SilkRoot",
        "description": "Deep-conditioning weekly hair mask for heat-styled and color-treated strands.",
        "category": "Haircare",
        "price": 27.00,
        "discount_price": 23.00,
        "ingredients": "Aqua, Hydrolyzed Keratin, Shea Butter, Avocado Oil, Panthenol",
        "skin_type": "All Skin Types",
        "size_volume": "200 g",
        "image_url": "/assets/images/keratin-mask.svg",
        "stock": 24,
        "threshold": 8,
    },
    {
        "name": "Whipped Vanilla Shea Body Butter",
        "brand": "Nectar & Bloom",
        "description": "24-hour indulgent hydration whipped with unrefined shea butter and Madagascar vanilla.",
        "category": "Body Care",
        "price": 25.00,
        "discount_price": 21.00,
        "ingredients": "Butyrospermum Parkii Butter, Sweet Almond Oil, Vanilla Planifolia Extract, Vitamin E",
        "skin_type": "Dry",
        "size_volume": "200 ml",
        "image_url": "/assets/images/vanilla-body-butter.svg",
        "stock": 40,
        "threshold": 10,
    },
    {
        "name": "Pink Himalayan Sugar Body Polish",
        "brand": "Nectar & Bloom",
        "description": "Gentle exfoliating scrub blending fine sugar crystals, rosehip oil, and hibiscus.",
        "category": "Body Care",
        "price": 21.00,
        "discount_price": None,
        "ingredients": "Sucrose, Rosa Canina Seed Oil, Hibiscus Sabdariffa Extract, Jojoba Esters",
        "skin_type": "Combination",
        "size_volume": "220 g",
        "image_url": "/assets/images/sugar-body-polish.svg",
        "stock": 28,
        "threshold": 10,
    },
    {
        "name": "Oat & Chamomile Soothing Body Wash",
        "brand": "PureDew",
        "description": "Creamy fragrance-gentle body cleanser designed to calm reactive skin.",
        "category": "Body Care",
        "price": 17.00,
        "discount_price": None,
        "ingredients": "Colloidal Oatmeal, Chamomilla Recutita Extract, Glycerin, Cocamidopropyl Betaine",
        "skin_type": "Sensitive",
        "size_volume": "300 ml",
        "image_url": "/assets/images/oat-body-wash.svg",
        "stock": 55,
        "threshold": 12,
    },
    {
        "name": "Blush Peony Eau de Parfum",
        "brand": "Maison Fleur",
        "description": "Luminous floral perfume featuring pink peony, white peach, and warm cedarwood.",
        "category": "Fragrances",
        "price": 64.00,
        "discount_price": 54.00,
        "ingredients": "Alcohol Denat., Parfum, Aqua, Linalool, Citronellol, Limonene",
        "skin_type": "All Skin Types",
        "size_volume": "50 ml",
        "image_url": "/assets/images/peony-parfum.svg",
        "stock": 18,
        "threshold": 8,
    },
    {
        "name": "Amber Bergamot Mist",
        "brand": "Maison Fleur",
        "description": "Crisp everyday body & hair mist blending Calabrian bergamot with golden amber.",
        "category": "Fragrances",
        "price": 34.00,
        "discount_price": None,
        "ingredients": "Aqua, Alcohol Denat., Citrus Bergamia Oil, Amber Resin Extract, Glycerin",
        "skin_type": "All Skin Types",
        "size_volume": "100 ml",
        "image_url": "/assets/images/bergamot-mist.svg",
        "stock": 9,
        "threshold": 10,
    },
]


def seed_initial_data() -> None:
    """Populate initial categories, products, inventory, demo users, and sample orders once."""
    ensure_schema()
    with db_transaction() as db:
        # 1. Categories & Products
        cat_count = db.query_one("SELECT COUNT(*) AS cnt FROM categories")["cnt"]
        category_map = {}
        if cat_count == 0:
            for name, desc in SEED_CATEGORIES:
                cat_id = db.execute_insert(
                    "INSERT INTO categories (name, description) VALUES (?, ?)",
                    (name, desc),
                )
                category_map[name] = cat_id
        else:
            for row in db.query_all("SELECT id, name FROM categories"):
                category_map[row["name"]] = row["id"]

        prod_count = db.query_one("SELECT COUNT(*) AS cnt FROM products")["cnt"]
        if prod_count == 0:
            for item in SEED_PRODUCTS:
                cat_id = category_map[item["category"]]
                prod_id = db.execute_insert(
                    """
                    INSERT INTO products
                    (name, brand, description, category_id, price, discount_price, ingredients, skin_type, size_volume, image_url, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["name"],
                        item["brand"],
                        item["description"],
                        cat_id,
                        item["price"],
                        item["discount_price"],
                        item["ingredients"],
                        item["skin_type"],
                        item["size_volume"],
                        item["image_url"],
                        True if db.postgres else 1,
                    ),
                )
                inv_exists = db.query_one(
                    "SELECT id FROM inventory WHERE product_id = ?", (prod_id,)
                )
                if not inv_exists:
                    db.execute_insert(
                        "INSERT INTO inventory (product_id, quantity_available, low_stock_threshold) VALUES (?, ?, ?)",
                        (prod_id, item["stock"], item["threshold"]),
                    )
                    db.execute_insert(
                        """
                        INSERT INTO inventory_transactions
                        (product_id, change_type, quantity_change, balance_after, reference_note)
                        VALUES (?, 'INITIAL', ?, ?, ?)
                        """,
                        (prod_id, item["stock"], item["stock"], "Initial catalog stock"),
                    )

        # 2. Demo Users (Admin + Customer)
        user_count = db.query_one("SELECT COUNT(*) AS cnt FROM users")["cnt"]
        if user_count == 0:
            admin_id = db.execute_insert(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Rohan Verma (Admin)", "admin@glowcart.com", hash_password("Admin@123"), "admin"),
            )
            customer_id = db.execute_insert(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Ananya Sharma", "ananya@glowcart.com", hash_password("Glow@123"), "customer"),
            )
            db.execute_insert("INSERT INTO carts (user_id) VALUES (?)", (admin_id,))
            db.execute_insert("INSERT INTO carts (user_id) VALUES (?)", (customer_id,))

            # 3. Sample historical orders for rich dashboard & order history on boot
            order1_id = db.execute_insert(
                """
                INSERT INTO orders (order_number, user_id, status, payment_method, payment_status, total_amount, shipping_address)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "GC-20261201-8412A",
                    customer_id,
                    "Delivered",
                    "SIMULATED_CARD",
                    "Paid (Simulated)",
                    80.50,
                    "24 Rose Avenue, Sector 5, Raipur, CG 492001",
                ),
            )
            db.execute_insert(
                """
                INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (order1_id, 1, "HydraGlow Vitamin C Serum", 1, 26.50, 26.50),
            )
            db.execute_insert(
                """
                INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (order1_id, 11, "Blush Peony Eau de Parfum", 1, 54.00, 54.00),
            )

            order2_id = db.execute_insert(
                """
                INSERT INTO orders (order_number, user_id, status, payment_method, payment_status, total_amount, shipping_address)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "GC-20261202-9931B",
                    customer_id,
                    "Shipped",
                    "COD",
                    "Pending on Delivery",
                    37.00,
                    "24 Rose Avenue, Sector 5, Raipur, CG 492001",
                ),
            )
            db.execute_insert(
                """
                INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (order2_id, 3, "Rosewater Gentle Gel Cleanser", 1, 16.00, 16.00),
            )
            db.execute_insert(
                """
                INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (order2_id, 8, "Whipped Vanilla Shea Body Butter", 1, 21.00, 21.00),
            )
