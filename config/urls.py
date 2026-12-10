from django.contrib import admin
from django.urls import include, path
from inscripciones import views as inscripciones_views
from operativos import views
from operativos import api_views
from atenciones import views as atenciones_views
from atenciones import cuidados_views


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.iniciar_sesion, name='home'),
    path('login/', views.iniciar_sesion, name='iniciar_sesion'),
    path('cerrar-sesion/', views.cerrar_sesion, name='cerrar_sesion'),
    path(
        'mis-inscripciones/',
        inscripciones_views.pagina_mis_inscripciones,
        name='mis_inscripciones',
    ),
    path('operativos/crear/', views.crear_operativo, name='crear_operativo'),
    path(
        'operativos/',
        views.listar_operativos_pagina,
        name='listar_operativos',
    ),
    path(
        'operativos/<str:id_operativo>/editar/',
        views.editar_operativo,
        name='editar_operativo',
    ),
    path('api/operativos', api_views.crear_operativo_api, name='api_crear_operativo'),
    path('api/operativos/', include('inscripciones.urls')),
    path('api/operativos/', include('atenciones.urls')),
    path('api/operativos/<str:id_operativo>', api_views.actualizar_operativo_api, name='api_actualizar_operativo'),
    path('veterinario/',atenciones_views.pagina_veterinario,name='pagina_veterinario'),
    path(
        'veterinario/cuidados/<str:inscripcion_id>/registrar/',
        cuidados_views.registrar_cuidado_web,
        name='registrar_cuidado_web',
    ),
    path(
        'veterinario/cuidados/<str:cuidado_id>/notas/',
        cuidados_views.agregar_nota_cuidado_web,
        name='agregar_nota_cuidado_web',
    ),
    path('cuidados/', cuidados_views.pagina_cuidados, name='pagina_cuidados'),
    path(
    "inscripciones/gestionar/",
    views.gestionar_inscripciones,
    name="gestionar_inscripciones",
),
]
