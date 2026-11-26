from django.core.management.base import BaseCommand, CommandError

from apps.catalog.models import Store
from apps.integrations import services
from apps.integrations.models import ImportRun, ImportSource


class Command(BaseCommand):
    help = "Importación manual de una fuente configurada, o de N ofertas sintéticas (--synthetic)."

    def add_arguments(self, parser):
        parser.add_argument("--source", help="Slug de la fuente (ImportSource).")
        parser.add_argument("--synthetic", type=int, metavar="N", help="Genera/usa la fuente sintética con N ofertas.")
        parser.add_argument("--day", type=int, default=0, help="Desplaza los cambios de precio (simula otro día).")
        parser.add_argument("--skip-last", type=int, default=0, help="Omite N registros del final (simula ausentes).")
        parser.add_argument("--fail-after", type=int, default=None, help="Simula fallo de fuente tras N registros.")

    def handle(self, *args, **opts):
        if opts["synthetic"] is not None:
            store, _ = Store.objects.get_or_create(
                slug="synthetic-store", defaults={"name": "Supermercado sintético", "store_type": Store.Type.EXTERNAL}
            )
            config = {"count": opts["synthetic"], "day": opts["day"], "skip_last": opts["skip_last"]}
            if opts["fail_after"] is not None:
                config["fail_after"] = opts["fail_after"]
            source, _ = ImportSource.objects.update_or_create(
                slug="synthetic",
                defaults={"name": "Sintética", "store": store, "adapter": "synthetic", "config": config, "enabled": True},
            )
        elif opts["source"]:
            source = ImportSource.objects.select_related("store").filter(slug=opts["source"]).first()
            if source is None:
                raise CommandError("Fuente inexistente.")
        else:
            raise CommandError("Indique --source o --synthetic.")

        try:
            run = services.run_import(source, ImportRun.Trigger.MANUAL)
        except services.ImportAlreadyRunning:
            raise CommandError("Ya hay una importación en curso para esta fuente.")
        except services.TransientImportError as exc:
            raise CommandError(f"Fallo transitorio de la fuente: {exc}")

        self.stdout.write(
            f"run={run.pk} status={run.status} complete={run.is_complete} found={run.found} valid={run.valid} "
            f"created={run.created} updated={run.updated} unchanged={run.unchanged} rejected={run.rejected} "
            f"absent_marked={run.absent_marked} duration={run.duration_seconds}s alerts={run.alerts}"
        )
