import os
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Crea un superusuario. La contraseña sale de DJANGO_SUPERUSER_PASSWORD o se genera al azar "
        "y se imprime una sola vez. No existen contraseñas fijas."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", default=os.environ.get("DJANGO_SUPERUSER_EMAIL"))

    def handle(self, *args, **options):
        email = options["email"]
        if not email:
            raise CommandError("Indique --email o DJANGO_SUPERUSER_EMAIL.")
        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            self.stdout.write("El usuario ya existe; sin cambios.")
            return
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        generated = not password
        if generated:
            password = secrets.token_urlsafe(18)
        User.objects.create_superuser(email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Superusuario creado: {email}"))
        if generated:
            self.stdout.write(f"Contraseña generada (guárdela ahora, no se vuelve a mostrar): {password}")
