"""Generates the dummy smartphone/laptop catalog (PRD 7.3: 150-300 listings
across several brands, realistic spec ranges and prices). Deterministic given
a seed, so the dataset regenerates identically after every
`terraform destroy` / `terraform apply` cycle.

product_id is assigned explicitly here rather than left to Product's column
default: SQLAlchemy only invokes a Python-side `default=uuid.uuid4` at INSERT
time, so a Product read back before its first flush would have `product_id`
still None -- generate_orders_reviews_views reads these ids before anything
is flushed, so they must already be real UUIDs at construction time.
"""
import random
import uuid
from datetime import date, timedelta

from backend.db.models import Product, ProductCategory

SMARTPHONE_BRANDS = ["Orison", "Novatel", "Kestrel", "Vantage", "Solace"]
LAPTOP_BRANDS = ["Orison", "Kestrel", "Meridian", "Vantage", "Ferrolight"]

SMARTPHONE_LINES = ["Pulse", "Aria", "Nimbus", "Halo", "Vector", "Ember"]
LAPTOP_LINES = ["Slate", "Forge", "Aerie", "Cascade", "Prism", "Atlas"]

SMARTPHONE_DESCRIPTION_TEMPLATE = (
    "The {brand} {model} pairs a {screen}\" {panel} display with a "
    "{processor} chipset, {ram}GB of RAM, and {storage}GB of storage. "
    "The {camera}MP main camera and {battery}mAh battery make it a solid "
    "pick for {use_case}."
)
LAPTOP_DESCRIPTION_TEMPLATE = (
    "The {brand} {model} is a {screen}\" laptop built around a "
    "{processor} processor with {ram}GB of RAM and a {storage}GB SSD. "
    "At {battery} hours of battery life, it's aimed at {use_case}."
)

SMARTPHONE_USE_CASES = ["everyday use", "mobile photography", "gaming on the go", "long battery life on travel"]
LAPTOP_USE_CASES = ["creative work", "everyday productivity", "portable gaming", "software development on the go"]

SMARTPHONE_PANELS = ["OLED", "AMOLED", "LCD"]
SMARTPHONE_PROCESSORS = ["Snapdragon-class", "Dimensity-class", "Bionic-class", "Exynos-class"]
LAPTOP_PROCESSORS = ["Core i5-class", "Core i7-class", "Ryzen 5-class", "Ryzen 7-class", "M-series-class"]


def _price_for(category: ProductCategory, ram: int, storage: int) -> float:
    base = 200 if category == ProductCategory.smartphone else 500
    ram_cost = ram * (8 if category == ProductCategory.smartphone else 15)
    storage_cost = storage * (0.3 if category == ProductCategory.smartphone else 0.5)
    jitter = random.uniform(-40, 60)
    return round(base + ram_cost + storage_cost + jitter, 2)


def _random_release_date(rng: random.Random) -> date:
    days_ago = rng.randint(0, 900)
    return date.today() - timedelta(days=days_ago)


def _generate_smartphone(rng: random.Random, index: int) -> Product:
    brand = rng.choice(SMARTPHONE_BRANDS)
    line = rng.choice(SMARTPHONE_LINES)
    model = f"{line} {rng.choice(['S', 'X', 'Pro', 'Lite', ''])}{rng.randint(1, 15)}".strip()
    ram = rng.choice([4, 6, 8, 12, 16])
    storage = rng.choice([64, 128, 256, 512])
    screen = round(rng.uniform(5.8, 6.9), 1)
    battery = rng.choice([3500, 4000, 4500, 5000, 5500])
    camera = rng.choice([12, 48, 50, 64, 108])
    processor = rng.choice(SMARTPHONE_PROCESSORS)
    panel = rng.choice(SMARTPHONE_PANELS)
    use_case = rng.choice(SMARTPHONE_USE_CASES)

    specs = {
        "ram_gb": ram,
        "storage_gb": storage,
        "screen_inches": screen,
        "processor": processor,
        "battery_mah": battery,
        "camera_mp": camera,
        "panel": panel,
    }
    description = SMARTPHONE_DESCRIPTION_TEMPLATE.format(
        brand=brand, model=model, screen=screen, panel=panel, processor=processor,
        ram=ram, storage=storage, camera=camera, battery=battery, use_case=use_case,
    )

    return Product(
        product_id=uuid.uuid4(),
        category=ProductCategory.smartphone,
        brand=brand,
        model_name=model,
        price=_price_for(ProductCategory.smartphone, ram, storage),
        specs=specs,
        stock_quantity=rng.randint(0, 250),
        release_date=_random_release_date(rng),
        description=description,
        rating=0,
    )


def _generate_laptop(rng: random.Random, index: int) -> Product:
    brand = rng.choice(LAPTOP_BRANDS)
    line = rng.choice(LAPTOP_LINES)
    model = f"{line} {rng.randint(13, 17)}{rng.choice(['', ' Pro', ' Air', ' Studio'])}".strip()
    ram = rng.choice([8, 16, 32, 64])
    storage = rng.choice([256, 512, 1024, 2048])
    screen = rng.choice([13.3, 14.0, 15.6, 16.0, 17.3])
    battery = rng.choice([6, 8, 10, 12, 14])
    processor = rng.choice(LAPTOP_PROCESSORS)
    use_case = rng.choice(LAPTOP_USE_CASES)

    specs = {
        "ram_gb": ram,
        "storage_gb": storage,
        "screen_inches": screen,
        "processor": processor,
        "battery_hours": battery,
    }
    description = LAPTOP_DESCRIPTION_TEMPLATE.format(
        brand=brand, model=model, screen=screen, processor=processor,
        ram=ram, storage=storage, battery=battery, use_case=use_case,
    )

    return Product(
        product_id=uuid.uuid4(),
        category=ProductCategory.laptop,
        brand=brand,
        model_name=model,
        price=_price_for(ProductCategory.laptop, ram, storage),
        specs=specs,
        stock_quantity=rng.randint(0, 150),
        release_date=_random_release_date(rng),
        description=description,
        rating=0,
    )


def generate_products(count: int = 220, seed: int = 42) -> list[Product]:
    rng = random.Random(seed)
    smartphone_count = count // 2
    laptop_count = count - smartphone_count

    products = [_generate_smartphone(rng, i) for i in range(smartphone_count)]
    products += [_generate_laptop(rng, i) for i in range(laptop_count)]
    return products
