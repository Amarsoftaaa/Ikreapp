from django.core.management.base import BaseCommand

from notifikacije.zadaci import provjeri_rokove


class Command(BaseCommand):
    help = "Šalje podsjetnike (24h prije roka) i obavijesti o kašnjenju. Inače ovo radi qcluster svakih 15 minuta."

    def handle(self, *args, **options):
        poslano = provjeri_rokove()
        self.stdout.write(
            f"Podsjetnika: {poslano['podsjetnici']}, obavijesti o kašnjenju: {poslano['kasnjenja']}."
        )
