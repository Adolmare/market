# Paquete de cumplimiento legal SahaGo 0.9.9

Los siete documentos de plantilla son **plantillas**, no conceptos jurídicos ni contratos listos para firmar. Antes de publicarlos:

1. Definir la persona jurídica operadora de SahaGo, NIT, domicilio, representante, correo legal/PQR y política de atención.
2. Obtener concepto jurídico sobre si el modelo real de comisión por ventas y coordinación de reparto sitúa a SahaGo bajo obligaciones del artículo 50 de la Ley 1480 y/o del Título de plataformas digitales de reparto de la Ley 2466 de 2025. La SIC ha diferenciado portales de contacto y portales de comercio electrónico; no basta con llamar a SahaGo “intermediario”.
3. Definir contratos de transmisión de datos con hosting, correo, almacenamiento, mapas y otros encargados; países, subencargados y matriz de retención.
4. Completar obligaciones de cada categoría comercial (alimentos, droguerías, servicios, etc.) y los requisitos de permisos/licencias.
5. Determinar la modalidad real de cada relación de domiciliarios y la entidad responsable de aportes, ARL, reporte de horas e ingresos, accidentes, capacitación, EPP, SG-SST y registro ante MinTrabajo. Revisar la Ley 2466 de 2025 y el Decreto 991 de 2026: la exigibilidad de las obligaciones sustantivas de cotización, retención, reporte y recaudo se condiciona a la certificación oficial de operatividad de PILA y al término legal de doce meses; confirmar esa fecha antes de poner en marcha la liquidación.
6. Revisar RNBD: la obligación de inscripción depende de los criterios legales vigentes; no asumir que toda empresa pequeña está obligada ni que ninguna lo está.
7. Revisar obligaciones tributarias, RUT, facturación electrónica, IVA/INC, retenciones, contabilidad y contratos con un contador/asesor tributario.
8. Cargar cada texto revisado en `LegalDocument` como una nueva versión y publicarlo desde Django Admin. Para publicar, el administrador debe registrar que la revisión jurídica se completó, su referencia y el usuario responsable. El comando `seed_legal_templates` crea borradores; nunca los publica.

Las tres barreras están activadas por defecto en producción. No abras tráfico hasta completar la publicación legal, verificación de comercios/domiciliarios y enrolamiento TOTP. No desactives estas barreras para saltarte la preparación.
