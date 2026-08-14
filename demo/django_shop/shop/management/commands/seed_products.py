from django.core.management.base import BaseCommand
from shop.models import Product


class Command(BaseCommand):
    help = "Seed the database with the demo laptop product (KES 75,000)."

    def handle(self, *args, **options):
        product, created = Product.create_demo_laptop()
        if created:
            self.stdout.write(self.style.SUCCESS(
                f"Created product: {product.name} — KES {product.price:,.0f}"
            ))
        else:
            self.stdout.write(self.style.WARNING(
                f"Product already exists: {product.name} — KES {product.price:,.0f}"
            ))
