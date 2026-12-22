from django.contrib.admin.apps import AdminConfig
class SuperAdminConfig(AdminConfig):
    default_site='platform_admin.admin_site.PlatformSite'
