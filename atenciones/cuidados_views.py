"""Vistas API para el registro de cuidados veterinarios."""

import json
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from pymongo.errors import PyMongoError

from common.nucleo_client import validar_sesion_nucleo
from inscripciones.auth import requiere_perfiles

from .services import ErrorAtenciones
from .cuidados_services import (
    agregar_nota_complementaria,
    existe_cuidado_para_inscripcion,
    listar_cuidados_por_perfil,
    obtener_cuidado_por_inscripcion,
    registrar_cuidado,
)

@csrf_exempt
@require_POST
@requiere_perfiles("veterinario")
def api_registrar_cuidado(request, inscripcion_id):
    try:
        datos = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse(
            {
                "error": {
                    "codigo": "JSON_INVALIDO",
                    "mensaje": "El cuerpo de la solicitud no contiene JSON válido."
                }
            },
            status=400
        )

    if not isinstance(datos, dict):
        return JsonResponse(
            {
                "error": {
                    "codigo": "DATOS_INVALIDOS",
                    "mensaje": "La solicitud debe contener un objeto JSON."
                }
            },
            status=400
        )

    try:
        cuidado = registrar_cuidado(
            inscripcion_id=inscripcion_id,
            usuario=request.usuario,
            datos=datos
        )
    except ErrorAtenciones as error:
        return JsonResponse(
            {
                "error": {
                    "codigo": error.codigo,
                    "mensaje": error.mensaje
                }
            },
            status=error.estado_http
        )

    return JsonResponse(
        {
            "mensaje": "Cuidado registrado correctamente.",
            "datos": {
                "id": str(cuidado["_id"]),
                "inscripcion_id": str(cuidado["inscripcion_id"]),
                "veterinario_rut": cuidado["veterinario_rut"],
                "indicaciones": cuidado["indicaciones"],
                "medicamentos": cuidado["medicamentos"],
                "detalle_quirurgico": cuidado["detalle_quirurgico"],
                "fecha_registro": cuidado["fecha_registro"],
                "notas_complementarias": cuidado["notas_complementarias"],
            }
        },
        status=201
    )


@csrf_exempt
@require_POST
@requiere_perfiles("veterinario")
def api_agregar_nota_cuidado(request, cuidado_id):
    try:
        datos = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse(
            {
                "error": {
                    "codigo": "JSON_INVALIDO",
                    "mensaje": "El cuerpo de la solicitud no contiene JSON válido."
                }
            },
            status=400
        )

    if not isinstance(datos, dict):
        return JsonResponse(
            {
                "error": {
                    "codigo": "DATOS_INVALIDOS",
                    "mensaje": "La solicitud debe contener un objeto JSON."
                }
            },
            status=400
        )

    try:
        nota = agregar_nota_complementaria(
            cuidado_id=cuidado_id,
            usuario=request.usuario,
            texto_nota=datos.get("nota")
        )
    except ErrorAtenciones as error:
        return JsonResponse(
            {
                "error": {
                    "codigo": error.codigo,
                    "mensaje": error.mensaje
                }
            },
            status=error.estado_http
        )

    return JsonResponse(
        {
            "mensaje": "Nota complementaria agregada exitosamente.",
            "datos": nota
        },
        status=201
    )


@require_GET
@requiere_perfiles(
    "veterinario",
    "funcionario"
)
def api_obtener_cuidado(request, inscripcion_id):
    try:
        cuidado = obtener_cuidado_por_inscripcion(
            inscripcion_id,
            request.perfil,
            request.usuario
        )
    except ErrorAtenciones as error:
        return JsonResponse(
            {
                "error": {
                    "codigo": error.codigo,
                    "mensaje": error.mensaje
                }
            },
            status=error.estado_http
        )

    return JsonResponse(
        {
            "mensaje": "Cuidado obtenido.",
            "datos": cuidado
        },
        status=200
    )


def _validar_sesion_web(request, *perfiles_permitidos):
    """Valida la sesión de navegador contra Núcleo y comprueba el perfil."""
    token = request.session.get("token_nucleo")
    if not token:
        return None, None, redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)
    except (RuntimeError, ValueError):
        return None, None, "No fue posible validar la sesión."

    if not usuario:
        request.session.flush()
        return None, None, redirect("iniciar_sesion")

    perfil = usuario.get("perfil", "").strip().lower()
    rut = usuario.get("rut", "").strip()
    if (
        not rut
        or perfil not in perfiles_permitidos
        or perfil != request.session.get("perfil_usuario")
        or rut != request.session.get("rut_usuario")
    ):
        return None, None, "No tiene permisos para acceder a esta sección."

    return {**usuario, "rut": rut}, perfil, None


@require_POST
def registrar_cuidado_web(request, inscripcion_id):
    """Registra cuidados postoperatorios desde el panel web veterinario."""
    usuario, _perfil, error_sesion = _validar_sesion_web(request, "veterinario")
    if error_sesion is not None:
        if isinstance(error_sesion, str):
            messages.error(request, error_sesion)
            return redirect("pagina_veterinario")
        return error_sesion

    indicaciones = request.POST.get("indicaciones", "").strip()
    detalle_quirurgico = request.POST.get("detalle_quirurgico", "").strip()
    medicamentos_raw = request.POST.get("medicamentos", "")
    medicamentos = [
        item.strip()
        for item in medicamentos_raw.replace("\n", ",").split(",")
        if item.strip()
    ]

    if not indicaciones:
        messages.error(request, "Debe ingresar las indicaciones de cuidado.")
        return redirect("pagina_veterinario")

    if not detalle_quirurgico:
        messages.error(request, "Debe ingresar el detalle quirúrgico.")
        return redirect("pagina_veterinario")

    try:
        if existe_cuidado_para_inscripcion(inscripcion_id):
            messages.error(
                request,
                "Esta inscripción ya tiene un cuidado registrado; solo puedes agregar notas complementarias."
            )
            return redirect("pagina_veterinario")

        registrar_cuidado(
            inscripcion_id=inscripcion_id,
            usuario=usuario,
            datos={
                "indicaciones": indicaciones,
                "medicamentos": medicamentos,
                "detalle_quirurgico": detalle_quirurgico,
            },
        )
        messages.success(request, "Cuidado postoperatorio registrado correctamente.")
    except ErrorAtenciones as error:
        messages.error(request, error.mensaje)
    except (PyMongoError, RuntimeError):
        messages.error(request, "No fue posible registrar el cuidado.")

    return redirect("pagina_veterinario")


@require_POST
def agregar_nota_cuidado_web(request, cuidado_id):
    """Agrega una nota complementaria sin alterar el registro original."""
    usuario, _perfil, error_sesion = _validar_sesion_web(request, "veterinario")
    if error_sesion is not None:
        if isinstance(error_sesion, str):
            messages.error(request, error_sesion)
            return redirect("pagina_veterinario")
        return error_sesion

    try:
        agregar_nota_complementaria(
            cuidado_id=cuidado_id,
            usuario=usuario,
            texto_nota=request.POST.get("nota", ""),
        )
        messages.success(request, "Nota complementaria agregada correctamente.")
    except ErrorAtenciones as error:
        messages.error(request, error.mensaje)
    except (PyMongoError, RuntimeError):
        messages.error(request, "No fue posible agregar la nota complementaria.")

    return redirect("pagina_veterinario")


@require_GET
def pagina_cuidados(request):
    """Muestra los cuidados registrados aplicando confidencialidad por perfil."""
    usuario, perfil, error_sesion = _validar_sesion_web(
        request,
        "veterinario",
        "funcionario",
    )
    if error_sesion is not None:
        if isinstance(error_sesion, str):
            return render(
                request,
                "atenciones/cuidados.html",
                {"error": error_sesion, "cuidados": []},
                status=403,
            )
        return error_sesion

    inscripcion_id = request.GET.get("inscripcion_id", "").strip()
    error = None
    cuidados = []

    try:
        cuidados = listar_cuidados_por_perfil(
            perfil_solicitante=perfil,
            inscripcion_id=inscripcion_id or None,
        )
    except ErrorAtenciones as err:
        error = err.mensaje
    except (PyMongoError, RuntimeError):
        error = "No fue posible consultar los cuidados registrados."

    return render(
        request,
        "atenciones/cuidados.html",
        {
            "cuidados": cuidados,
            "perfil": perfil,
            "rut": usuario["rut"],
            "inscripcion_id": inscripcion_id,
            "error": error,
        },
    )
