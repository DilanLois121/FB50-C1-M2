
from django.urls import path

from .views import (
    registrar_atencion_web,
    cerrar_operativo_web,
    api_registrar_atencion,
    api_cerrar_operativo,
)

from .cuidados_views import (
    api_agregar_nota_cuidado,
    api_obtener_cuidado,
    api_registrar_cuidado,
)

urlpatterns = [
    # HU-04: Registro de atenciones
    path(
        "atenciones/<str:inscripcion_id>",
        api_registrar_atencion,
        name="api_registrar_atencion"
    ),

    path(
        "atenciones/<str:inscripcion_id>/registrar-web/",
        registrar_atencion_web,
        name="registrar_atencion_web"
    ),

    # HU-04: Cierre de operativos
    path(
        "operativos/<str:operativo_id>/cerrar",
        api_cerrar_operativo,
        name="api_cerrar_operativo"
    ),

    path(
        "operativos/<str:operativo_id>/cerrar-web/",
        cerrar_operativo_web,
        name="cerrar_operativo_web"
    ),

    # HU-05: Registro y consulta de cuidados
    path(
        "cuidados/<str:inscripcion_id>",
        api_registrar_cuidado,
        name="api_registrar_cuidado"
    ),

    path(
        "cuidados/<str:cuidado_id>/notas",
        api_agregar_nota_cuidado,
        name="api_agregar_nota_cuidado"
    ),

    path(
        "cuidados/inscripcion/<str:inscripcion_id>",
        api_obtener_cuidado,
        name="api_obtener_cuidado"
    ),
]
