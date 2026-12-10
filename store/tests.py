from datetime import timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from orders.models import Order, OrderItem
from .models import Brand, Category, FlashSale, Product, ProductImage, Review, WishlistItem

class StoreTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Electronics", slug="electronics", icon="🎧"
        )
        self.product = Product.objects.create(
            category=self.category,
            name="Test Phone",
            slug="test-phone",
            price=Decimal("999.00"),
            original_price=Decimal("1199.00"),
            stock=5,
            featured=True,
            available=True,
        )
        self.user = User.objects.create_user(username="raj", password="StrongPass123")

    def create_order_with_product(self, status="placed"):
        order = Order.objects.create(
            user=self.user,
            full_name="Raj Mohan",
            email="raj@example.com",
            phone="9999999999",
            address="1 Test Street",
            city="Kolkata",
            postal_code="700001",
            subtotal=self.product.price,
            total=self.product.price,
            status=status,
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            price=self.product.price,
            quantity=1,
        )
        return order

    def test_home_page(self):
        response = self.client.get(reverse("store:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Phone")

    def test_discount_percentage(self):
        self.assertEqual(self.product.discount_percentage, 17)

    def test_wishlist_requires_login(self):
        response = self.client.get(reverse("store:wishlist"))
        self.assertEqual(response.status_code, 302)

    def test_review_average(self):
        Review.objects.create(
            product=self.product,
            user=self.user,
            rating=5,
            title="Excellent",
            comment="Excellent product.",
        )
        self.assertEqual(self.product.average_rating, 5.0)

    def test_review_is_blocked_without_a_delivered_purchase(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("store:add_review", args=[self.product.id]),
            {"rating": 5, "title": "Great", "comment": "A useful product."},
        )
        self.assertRedirects(
            response,
            f"{self.product.get_absolute_url()}#reviews",
            fetch_redirect_response=False,
        )
        self.assertFalse(Review.objects.filter(user=self.user, product=self.product).exists())

    def test_placed_order_does_not_unlock_review_form(self):
        self.create_order_with_product(status="placed")
        self.client.force_login(self.user)
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "Available after delivery")
        self.assertNotContains(response, "Publish review")

    def test_delivered_purchase_unlocks_and_creates_verified_review(self):
        order = self.create_order_with_product(status="delivered")
        self.product.available = False
        self.product.stock = 0
        self.product.save(update_fields=["available", "stock"])
        self.client.force_login(self.user)
        detail = self.client.get(self.product.get_absolute_url())
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Publish review")

        order_detail = self.client.get(reverse("orders:order_detail", args=[order.id]))
        self.assertContains(order_detail, "Write review")

        response = self.client.post(
            reverse("store:add_review", args=[self.product.id]),
            {"rating": 5, "title": "Excellent", "comment": "Delivered and tested."},
        )
        self.assertRedirects(response, self.product.get_absolute_url())
        review = Review.objects.get(user=self.user, product=self.product)
        self.assertTrue(review.verified_purchase)

    def test_verified_purchase_requires_delivered_status(self):
        order = self.create_order_with_product(status="shipped")
        review = Review.objects.create(
            product=self.product,
            user=self.user,
            rating=4,
            title="Still waiting",
            comment="Not delivered yet.",
        )
        self.assertFalse(review.verified_purchase)
        order.status = "delivered"
        order.save()
        self.assertTrue(review.verified_purchase)

    def test_advanced_price_and_stock_filters(self):
        response = self.client.get(
            reverse("store:product_list"),
            {"min_price": "900", "max_price": "1000", "in_stock": "1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Phone")

    def test_ajax_wishlist_toggle(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("store:toggle_wishlist", args=[self.product.id]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["active"])
        self.assertEqual(WishlistItem.objects.filter(user=self.user).count(), 1)

    def test_recommendation_api_is_explainable(self):
        response = self.client.get(reverse("store:recommendation_api"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["engine"], "hybrid-affinity-v1")
        self.assertIn("reason", payload["items"][0])

    def test_catalogue_uses_sticker_design_system_and_mobile_filters(self):
        response = self.client.get(reverse("store:product_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "css/sticker.css")
        self.assertContains(response, 'id="mobileFilterToggle"')
        self.assertContains(response, 'id="catalogueFilterPanel"')
        with open("static/css/sticker.css", encoding="utf-8") as stylesheet:
            css = stylesheet.read()
        self.assertIn(".sk-filters.is-open", css)

    def test_dark_mode_redefines_design_tokens(self):
        response = self.client.get(reverse("store:product_list"))
        self.assertContains(response, "20261101.3")
        with open("static/css/sticker.css", encoding="utf-8") as stylesheet:
            css = stylesheet.read()
        dark_block = css.split('html[data-theme="dark"] {', 1)[1].split("}", 1)[0]
        for token in ("--sk-bg", "--sk-surface", "--sk-ink", "--sk-muted", "--sk-accent"):
            self.assertIn(token, dark_block)

    def test_pwa_install_fallback_and_cache_upgrade_are_present(self):
        response = self.client.get(reverse("store:home"))
        self.assertContains(response, "data-install-app")
        self.assertContains(response, 'id="installHelpModal"')
        self.assertContains(response, "20261101.3")
        worker = self.client.get(reverse("service_worker"))
        self.assertEqual(worker.status_code, 200)
        self.assertContains(worker, "swiftcart-phase2-v29")
        self.assertContains(worker, "networkFirst")


class HomeSectionTests(TestCase):
    def test_home_sections_do_not_repeat_products(self):
        category = Category.objects.create(name="Mixed", slug="mixed")
        for index in range(20):
            Product.objects.create(
                category=category,
                name=f"Item {index}",
                slug=f"item-{index}",
                price=Decimal("100.00"),
                stock=5,
                featured=index < 10,
            )
        response = self.client.get(reverse("store:home"))
        sections = [
            [product.id for product in response.context["featured_products"]],
            [product.id for product in response.context["recommended_products"]],
            [product.id for product in response.context["new_products"]],
        ]
        all_ids = [product_id for section in sections for product_id in section]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual([len(section) for section in sections], [8, 4, 8])


class FlashSaleTests(TestCase):
    def test_running_sale_is_shown_with_its_real_end_time(self):
        ends_at = timezone.now() + timedelta(hours=30)
        FlashSale.objects.create(title="Diwali deals", ends_at=ends_at)
        response = self.client.get(reverse("store:home"))
        self.assertContains(response, "Diwali deals")
        self.assertContains(response, timezone.localtime(ends_at).isoformat())

    def test_no_banner_when_sale_is_over_inactive_or_missing(self):
        response = self.client.get(reverse("store:home"))
        self.assertNotContains(response, "flash-sale-section")
        FlashSale.objects.create(title="Ended sale", ends_at=timezone.now() - timedelta(minutes=1))
        FlashSale.objects.create(title="Paused sale", ends_at=timezone.now() + timedelta(days=1), active=False)
        FlashSale.objects.create(title="Future sale", starts_at=timezone.now() + timedelta(days=1), ends_at=timezone.now() + timedelta(days=2))
        response = self.client.get(reverse("store:home"))
        self.assertNotContains(response, "flash-sale-section")


class HelpPageTests(TestCase):
    def test_help_page_and_footer_links(self):
        Category.objects.create(name="Audio", slug="audio")
        response = self.client.get(reverse("store:help"))
        self.assertEqual(response.status_code, 200)
        for anchor in ['id="delivery"', 'id="returns"', 'id="payments"', 'id="contact"']:
            self.assertContains(response, anchor)
        help_url = reverse("store:help")
        self.assertContains(response, f'href="{help_url}#returns"')
        self.assertContains(response, "data-open-chat")
        self.assertContains(response, 'href="/category/audio/"')
        self.assertNotContains(response, "Popular brands")


class ServiceWorkerTests(TestCase):
    def test_service_worker_only_caches_static_files(self):
        worker = self.client.get(reverse("service_worker")).content.decode()
        self.assertIn('if (!url.pathname.startsWith("/static/")) return;', worker)
        # Pages fall back to the offline screen but are never written to the cache.
        page_handler = worker.split("async function pageOrOffline", 1)[1].split("}\n}", 1)[0]
        self.assertNotIn("cache.put", page_handler)


class BrandTests(TestCase):
    def setUp(self):
        self.fashion = Category.objects.create(name="Fashion", slug="fashion")
        self.home = Category.objects.create(name="Home", slug="home")
        self.zara = Brand.objects.create(name="Zara", slug="zara", tagline="Runway-inspired everyday fashion.")
        self.nike = Brand.objects.create(name="Nike", slug="nike", tile_color="lime")
        self.unused = Brand.objects.create(name="Gucci", slug="gucci")
        self.zara_shirt = Product.objects.create(category=self.fashion, brand=self.zara, name="Linen Shirt", slug="linen-shirt", price=Decimal("2290"), stock=5)
        self.nike_tee = Product.objects.create(category=self.fashion, brand=self.nike, name="Training Tee", slug="training-tee", price=Decimal("1695"), stock=5)
        Product.objects.create(category=self.home, brand=self.zara, name="Zara Home Vase", slug="zara-home-vase", price=Decimal("999"), stock=5)

    def test_category_page_lists_only_brands_with_products_there(self):
        response = self.client.get(self.fashion.get_absolute_url())
        self.assertContains(response, "Shop Fashion by brand")
        names = [brand.name for brand in response.context["brands"]]
        self.assertEqual(names, ["Nike", "Zara"])
        self.assertContains(response, f'href="{self.fashion.get_absolute_url()}?brand=zara"')

    def test_brand_filter_inside_category(self):
        response = self.client.get(self.fashion.get_absolute_url(), {"brand": "zara"})
        products = list(response.context["products"])
        self.assertEqual(products, [self.zara_shirt])
        self.assertContains(response, "Runway-inspired everyday fashion.")
        self.assertContains(response, 'aria-current="true"')

    def test_brand_page_shows_all_its_products(self):
        response = self.client.get(reverse("store:product_list_by_brand", args=["zara"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["products"]), 2)
        self.assertNotContains(response, "Training Tee")
        self.assertEqual(self.client.get(reverse("store:product_list_by_brand", args=["nope"])).status_code, 404)

    def test_search_matches_brand_name(self):
        response = self.client.get(reverse("store:product_list"), {"q": "nike"})
        self.assertEqual(list(response.context["products"]), [self.nike_tee])

    def test_product_card_and_detail_show_brand(self):
        detail = self.client.get(self.zara_shirt.get_absolute_url())
        self.assertContains(detail, f'href="{self.zara.get_absolute_url()}"')
        listing = self.client.get(self.fashion.get_absolute_url())
        self.assertContains(listing, '<div class="sk-product-meta"><span>Zara</span>', html=False)


class SeedBrandTests(TestCase):
    def test_seed_gives_every_product_a_brand_and_every_category_a_brand_row(self):
        from django.core.management import call_command
        from io import StringIO

        call_command("seed_store", stdout=StringIO())
        self.assertFalse(Product.objects.filter(brand__isnull=True).exists())
        for slug in ["fashion", "electronics", "footwear", "beauty", "accessories", "home"]:
            category = Category.objects.get(slug=slug)
            response = self.client.get(category.get_absolute_url())
            with self.subTest(category=slug):
                self.assertContains(response, f"Shop {category.name} by brand")
                self.assertGreaterEqual(len(response.context["brands"]), 4)
        nike = self.client.get(reverse("store:product_list_by_brand", args=["nike"]))
        categories = {product.category.slug for product in nike.context["products"]}
        self.assertEqual(categories, {"fashion", "footwear"})


class ProductGalleryTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(category=category, name="Headphones", slug="headphones",
                                              price=Decimal("999.00"), stock=3, image_url="https://example.com/main.jpg")

    def test_single_photo_shows_no_gallery_controls(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, 'src="https://example.com/main.jpg"')
        self.assertNotContains(response, "data-gallery-thumb")
        self.assertNotContains(response, "Next photo")

    def test_gallery_lists_main_photo_first_then_extras_in_order(self):
        ProductImage.objects.create(product=self.product, image_url="https://example.com/b.jpg", position=2)
        ProductImage.objects.create(product=self.product, image_url="https://example.com/a.jpg", position=1)
        ProductImage.objects.create(product=self.product, image_url="https://example.com/main.jpg", position=3)
        self.assertEqual(self.product.gallery, [
            "https://example.com/main.jpg", "https://example.com/a.jpg", "https://example.com/b.jpg",
        ])
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "data-gallery-thumb", count=3)
        self.assertContains(response, "Headphones, photo 1 of 3")
        self.assertContains(response, "Next photo")


class SiteBasicsTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            category=category,
            name="Test Headphones",
            slug="test-headphones",
            price=Decimal("999.00"),
            stock=5,
            image_url="https://images.pexels.com/photos/1/p.jpeg?auto=compress&cs=tinysrgb&w=900",
        )

    def test_robots_txt_points_to_sitemap(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertContains(response, "Disallow: /admin/")
        self.assertContains(response, "Sitemap: http://testserver/sitemap.xml")

    def test_sitemap_lists_products_and_categories(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response["Content-Type"], "application/xml")
        self.assertContains(response, f"http://testserver{self.product.get_absolute_url()}")
        self.assertContains(response, "http://testserver/category/electronics/")

    def test_missing_page_uses_branded_404(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "This page wandered off", status_code=404)

    def test_product_page_has_share_preview_tags(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, '<meta property="og:type" content="product">')
        self.assertContains(response, "w=1200")

    def test_img_width_resizes_only_cdn_images(self):
        from .templatetags.store_extras import img_width

        self.assertEqual(
            img_width(self.product.image_url, 300),
            "https://images.pexels.com/photos/1/p.jpeg?auto=compress&cs=tinysrgb&w=300",
        )
        self.assertEqual(img_width("https://example.com/a.jpg?w=900", 300), "https://example.com/a.jpg?w=900")
        self.assertEqual(img_width("", 300), "")

    def test_favicon_redirects_to_the_app_icon(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response["Location"].endswith("images/pwa-icon.svg"))


class DesignSystemTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(category=category, name="Speaker", slug="speaker",
                                              price=Decimal("999.00"), stock=3)

    def test_site_uses_one_font_family(self):
        response = self.client.get(reverse("store:home"))
        self.assertContains(response, "family=Rubik")
        self.assertNotContains(response, "Figtree")
        with open("static/css/sticker.css", encoding="utf-8") as stylesheet:
            css = stylesheet.read()
        self.assertIn('--sk-font: "Rubik"', css)
        self.assertNotIn("Figtree", css)

    def test_header_order_is_logo_shop_search_account(self):
        html = self.client.get(reverse("store:home")).content.decode()
        positions = [html.index(mark) for mark in ('class="sk-logo"', 'class="sk-shop-menu"', 'class="sk-search"', 'class="sk-nav ')]
        self.assertEqual(positions, sorted(positions))

    def test_big_rating_only_shows_once_there_are_reviews(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertNotContains(response, "sk-big-rating")
        user = User.objects.create_user(username="reviewer", password="StrongPass123")
        Review.objects.create(product=self.product, user=user, rating=4, title="Nice", comment="Good sound.")
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "sk-big-rating")


class PrepareLiveSiteTests(TestCase):
    def run_command(self, **env):
        from io import StringIO
        from unittest import mock
        from django.core.management import call_command

        with mock.patch.dict("os.environ", env, clear=False):
            call_command("prepare_live_site", stdout=StringIO())

    def test_seeds_empty_store_and_creates_admin_once(self):
        from django.contrib.auth import get_user_model

        env = {"DJANGO_SUPERUSER_EMAIL": "Owner@Example.com", "DJANGO_SUPERUSER_PASSWORD": "S3cure-pass-123"}
        self.run_command(**env)
        self.assertTrue(Product.objects.exists())
        admin = get_user_model().objects.get(email="owner@example.com")
        self.assertTrue(admin.is_superuser and admin.is_staff)
        self.assertTrue(admin.check_password("S3cure-pass-123"))

        # Second deploy: no duplicate admin, and admin edits to products are kept.
        product = Product.objects.first()
        product.name = "Edited by admin"
        product.save()
        self.run_command(**env)
        self.assertEqual(get_user_model().objects.filter(is_superuser=True).count(), 1)
        product.refresh_from_db()
        self.assertEqual(product.name, "Edited by admin")

    def test_skips_admin_without_env(self):
        from django.contrib.auth import get_user_model
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DJANGO_SUPERUSER_EMAIL", None)
            os.environ.pop("DJANGO_SUPERUSER_PASSWORD", None)
            self.run_command()
        self.assertFalse(get_user_model().objects.filter(is_superuser=True).exists())
