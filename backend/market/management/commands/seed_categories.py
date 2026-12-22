from django.core.management.base import BaseCommand
from market.models import Category
class Command(BaseCommand):
    help='Crea categorías iniciales'
    def handle(self,*args,**options):
        for name in ['Restaurantes','Supermercados','Droguerías','Ferreterías','Moda y calzado','Tecnología','Belleza','Panaderías','Veterinarias','Repuestos','Servicios','Variedades']:
            Category.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS('Categorías listas.'))
