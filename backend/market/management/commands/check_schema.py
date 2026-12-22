from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
class Command(BaseCommand):
    help='Detecta columnas ausentes y migraciones pendientes sin modificar datos.'
    def handle(self,*args,**options):
        executor=MigrationExecutor(connection)
        plan=executor.migration_plan(executor.loader.graph.leaf_nodes())
        issues=[f'Migración pendiente: {migration.app_label}.{migration.name}' for migration,_ in plan]
        with connection.cursor() as cursor:
            tables=set(connection.introspection.table_names(cursor))
            for label in ('market','platform_admin'):
                if not apps.is_installed(label): continue
                for model in apps.get_app_config(label).get_models():
                    table=model._meta.db_table
                    if table not in tables: issues.append(f'Tabla ausente: {table}');continue
                    columns={c.name for c in connection.introspection.get_table_description(cursor,table)}
                    issues.extend(f'Columna ausente: {table}.{f.column}' for f in model._meta.local_concrete_fields if f.column not in columns)
        if issues: raise CommandError('\n'.join(issues))
        self.stdout.write(self.style.SUCCESS('Esquema y migraciones comprobados.'))
