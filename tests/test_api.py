import os
import tempfile
import unittest
from sqlalchemy import create_engine, inspect, text

# Isolate test database before importing app modules
_TEMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = os.path.join(_TEMP_DIR.name, "test_listings.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import ensure_schema_compatibility  # noqa: E402
from app.utils import FILES_DIR, custom_slugify  # noqa: E402
from seed import seed_data  # noqa: E402


class SoffBackendIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_ctx = TestClient(app)
        cls.client = cls.client_ctx.__enter__()
        cls.created_files = []

    @classmethod
    def tearDownClass(cls):
        cls.client_ctx.__exit__(None, None, None)
        for fname in cls.created_files:
            fpath = os.path.join(FILES_DIR, fname)
            if os.path.exists(fpath):
                os.remove(fpath)
        _TEMP_DIR.cleanup()

    def test_01_root_health_and_docs(self):
        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertEqual(r_root.json()["status"], "online")

        r_health = self.client.get("/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json(), {"status": "ok", "database_type": "sqlite"})

        r_openapi = self.client.get("/openapi.json")
        self.assertEqual(r_openapi.status_code, 200)
        self.assertIn("/api/v1/categories", r_openapi.json()["paths"])
        self.assertIn("/api/v1/listings", r_openapi.json()["paths"])
        self.assertIn("/api/v1/upload/image", r_openapi.json()["paths"])

        r_docs = self.client.get("/docs")
        self.assertEqual(r_docs.status_code, 200)

    def test_02_slugify_uzbek_characters(self):
        self.assertEqual(
            custom_slugify("O'zbekiston & Toshkent №1!"),
            "ozbekiston-and-toshkent-no1",
        )
        self.assertEqual(custom_slugify("G'olibjon Shohruh"), "golibjon-shohruh")

    def test_03_three_level_categories_and_tree(self):
        r_parents = self.client.get("/api/v1/categories")
        self.assertEqual(r_parents.status_code, 200)
        parents = r_parents.json()
        self.assertEqual(len(parents), 6)
        for p in parents:
            self.assertEqual(p["level"], 1)
            self.assertEqual(p["listings_count"], 20)
            self.assertEqual(p["children"], [])

        r_tree = self.client.get("/api/v1/categories?include_children=true")
        self.assertEqual(r_tree.status_code, 200)
        tree = r_tree.json()
        self.assertEqual(len(tree), 6)
        for parent in tree:
            self.assertEqual(len(parent["children"]), 10)
            for inner in parent["children"]:
                self.assertEqual(inner["level"], 2)
                self.assertEqual(len(inner["children"]), 2)
                for sub in inner["children"]:
                    self.assertEqual(sub["level"], 3)
                    self.assertEqual(sub["listings_count"], 1)

        r_web = self.client.get("/api/v1/categories/web-dasturlash")
        self.assertEqual(r_web.status_code, 200)
        self.assertEqual(len(r_web.json()["children"]), 10)

        r_inner = self.client.get("/api/v1/categories/landing-page-saytlar")
        self.assertEqual(r_inner.status_code, 200)
        self.assertEqual(len(r_inner.json()["children"]), 2)

        r_subs = self.client.get("/api/v1/categories/web-dasturlash/subcategories")
        self.assertEqual(r_subs.status_code, 200)
        self.assertEqual(len(r_subs.json()), 10)

        r_404 = self.client.get("/api/v1/categories/mavjud-emas")
        self.assertEqual(r_404.status_code, 404)

    def test_04_recursive_listing_filtering_and_pagination(self):
        r_all = self.client.get("/api/v1/listings?limit=100")
        self.assertEqual(r_all.status_code, 200)
        self.assertEqual(r_all.json()["total"], 120)

        r_parent = self.client.get("/api/v1/listings?category_slug=ilmiy-ishlar")
        self.assertEqual(r_parent.status_code, 200)
        self.assertEqual(r_parent.json()["total"], 20)

        r_inner = self.client.get("/api/v1/listings?category_slug=iqtisodiyot-va-moliya")
        self.assertEqual(r_inner.status_code, 200)
        self.assertEqual(r_inner.json()["total"], 2)

        r_sub = self.client.get("/api/v1/listings?category_slug=iqtisodiyot-kurs-ishlari")
        self.assertEqual(r_sub.status_code, 200)
        self.assertEqual(r_sub.json()["total"], 1)

        r_cat_listings = self.client.get("/api/v1/categories/dizayn/listings")
        self.assertEqual(r_cat_listings.status_code, 200)
        self.assertEqual(r_cat_listings.json()["total"], 20)

        r_search = self.client.get("/api/v1/listings?search=FastAPI")
        self.assertEqual(r_search.status_code, 200)
        self.assertGreaterEqual(r_search.json()["total"], 1)

        r_price = self.client.get("/api/v1/listings?min_price=50&max_price=100")
        self.assertEqual(r_price.status_code, 200)
        for item in r_price.json()["items"]:
            self.assertGreaterEqual(item["price"], 50.0)
            self.assertLessEqual(item["price"], 100.0)

    def test_05_listing_crud_views_and_uploads(self):
        r_web = self.client.get("/api/v1/categories/web-dasturlash").json()
        parent_id = r_web["id"]
        inner_id = r_web["children"][0]["id"]
        sub_id = r_web["children"][0]["children"][0]["id"]

        # Create listing
        payload = {
            "title": "Test Loyiha API 2026",
            "short_description": "Qisqa test tavsifi",
            "description": "Batafsil test tavsifi",
            "price": 49.5,
            "file_format": "ZIP, Python",
            "category_id": parent_id,
            "inner_category_id": inner_id,
            "subcategory_id": sub_id,
            "is_featured": True,
        }
        r_create = self.client.post("/api/v1/listings", json=payload)
        self.assertEqual(r_create.status_code, 201)
        created = r_create.json()
        slug = created["slug"]
        self.assertEqual(slug, "test-loyiha-api-2026")
        self.assertEqual(created["views_count"], 0)

        # Detail increments views_count
        r_detail = self.client.get(f"/api/v1/listings/{slug}")
        self.assertEqual(r_detail.status_code, 200)
        detail = r_detail.json()
        self.assertEqual(detail["views_count"], 1)
        self.assertEqual(detail["category"]["id"], parent_id)
        self.assertEqual(detail["inner_category"]["id"], inner_id)
        self.assertEqual(detail["subcategory"]["id"], sub_id)

        # Patch title updates slug
        r_patch = self.client.patch(
            f"/api/v1/listings/{slug}",
            json={"title": "Test Loyiha API Yangilandi", "price": 59.0},
        )
        self.assertEqual(r_patch.status_code, 200)
        new_slug = r_patch.json()["slug"]
        self.assertEqual(new_slug, "test-loyiha-api-yangilandi")
        self.assertEqual(r_patch.json()["price"], 59.0)

        # Standalone image upload + static serving
        fake_jpg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00\xff\xd9"
        r_up = self.client.post(
            "/api/v1/upload/image",
            files={"file": ("sample.jpg", fake_jpg, "image/jpeg")},
        )
        self.assertEqual(r_up.status_code, 201)
        up_data = r_up.json()
        self.created_files.append(up_data["filename"])

        r_static = self.client.get(up_data["url"])
        self.assertEqual(r_static.status_code, 200)
        self.assertEqual(r_static.content, fake_jpg)

        # Reject invalid image extension
        r_bad_up = self.client.post(
            "/api/v1/upload/image",
            files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
        )
        self.assertEqual(r_bad_up.status_code, 400)

        # Attach images to listing
        r_imgs = self.client.post(
            f"/api/v1/listings/{new_slug}/images",
            files=[("files", ("cover.png", fake_jpg, "image/png"))],
        )
        self.assertEqual(r_imgs.status_code, 201)
        self.assertEqual(len(r_imgs.json()), 1)
        img_url = r_imgs.json()[0]["image_url"]
        self.created_files.append(os.path.basename(img_url))

        # Delete listing and verify 404
        r_del = self.client.delete(f"/api/v1/listings/{new_slug}")
        self.assertEqual(r_del.status_code, 200)
        r_after_del = self.client.get(f"/api/v1/listings/{new_slug}")
        self.assertEqual(r_after_del.status_code, 404)

    def test_06_seed_idempotency(self):
        res = seed_data()
        self.assertEqual(res["parents_created"], 0)
        self.assertEqual(res["inner_created"], 0)
        self.assertEqual(res["sub_created"], 0)
        self.assertEqual(res["listings_created"], 0)

    def test_07_legacy_schema_compatibility_migration(self):
        legacy_db_path = os.path.join(_TEMP_DIR.name, "legacy.db")
        legacy_engine = create_engine(f"sqlite:///{legacy_db_path}")
        with legacy_engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE categories (id INTEGER PRIMARY KEY, name VARCHAR(150) NOT NULL, slug VARCHAR(200) NOT NULL)"
            ))
            conn.execute(text(
                "CREATE TABLE listings (id INTEGER PRIMARY KEY, title VARCHAR(255) NOT NULL, slug VARCHAR(300) NOT NULL, category VARCHAR(100) NOT NULL)"
            ))

        ensure_schema_compatibility(legacy_engine)
        insp = inspect(legacy_engine)
        cat_cols = {c["name"] for c in insp.get_columns("categories")}
        listing_cols = {c["name"] for c in insp.get_columns("listings")}
        self.assertIn("level", cat_cols)
        self.assertIn("parent_id", cat_cols)
        self.assertIn("category_id", listing_cols)
        self.assertIn("inner_category_id", listing_cols)
        self.assertIn("views_count", listing_cols)
        legacy_engine.dispose()


if __name__ == "__main__":
    unittest.main()
