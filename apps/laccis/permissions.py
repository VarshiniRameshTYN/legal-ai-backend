from rest_framework.permissions import IsAuthenticated

LACCIS_MODULE_ID = 'laccis'

class LaccisModulePermission(IsAuthenticated):
    module_id = LACCIS_MODULE_ID
