from pathlib import Path
from django.core.management.base import BaseCommand
from platform_admin.models import LegalDocument

FILES={
 'terms':('Términos y condiciones de uso','terminos_de_uso.md'),
 'privacy':('Política de tratamiento de datos personales','politica_tratamiento_datos.md'),
 'cookies':('Política de cookies y almacenamiento','politica_cookies.md'),
 'seller_terms':('Condiciones de vinculación de comercios','condiciones_comercios.md'),
 'courier_terms':('Condiciones e información para domiciliarios','condiciones_domiciliarios.md'),
 'algorithm_notice':('Información sobre sistemas automatizados','informacion_sistemas_automatizados.md'),
 'consumer_policy':('Compras, retracto, garantías y reclamaciones','politica_compras_y_reembolsos.md'),
}
class Command(BaseCommand):
    help='Crea documentos legales de ejemplo como BORRADORES no publicables sin revisión jurídica.'
    def handle(self,*args,**opts):
        root=Path(__file__).resolve().parents[4]/'docs'/'legal'
        created=0
        for slug,(title,filename) in FILES.items():
            content=(root/filename).read_text(encoding='utf-8')
            _,new=LegalDocument.objects.get_or_create(slug=slug,version='0.9.9-draft-1',defaults={'title':title,'content':content,'status':LegalDocument.Status.DRAFT})
            created+=int(new)
            self.stdout.write(f'{slug}: '+('borrador creado' if new else 'ya existe; no se modificó'))
        self.stdout.write(self.style.SUCCESS(f'{created} borradores creados. Ninguno fue publicado.'))
