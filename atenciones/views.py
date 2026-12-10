
"""Vistas API y web para el registro de atenciones veterinarias."""

import json

from django.shortcuts import render, redirect
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.contrib import messages

from pymongo.errors import PyMongoError

from common.mongo import db
from common.nucleo_client import validar_sesion_nucleo

from inscripciones.auth import requiere_perfiles

from .cuidados_services import listar_atendidas_con_cuidados
from .services import (
    ErrorAtenciones,
    registrar_atencion,
    cerrar_operativo,
)


@require_GET
def pagina_veterinario(request):
    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)
    except (RuntimeError, ValueError):
        return render(
            request,
            "atenciones/veterinario.html",
            {
                "error": "No fue posible validar la sesión.",
                "inscripciones": [],
                "inscripciones_atendidas": [],
                "operativos_pendientes": [],
            }
        )

    if usuario is None:
        request.session.flush()
        return redirect("iniciar_sesion")

    perfil = usuario.get("perfil", "").strip().lower()
    rut = usuario.get("rut", "").strip()

    if (
        perfil != "veterinario"
        or perfil != request.session.get("perfil_usuario")
        or rut != request.session.get("rut_usuario")
    ):
        return render(
            request,
            "atenciones/veterinario.html",
            {
                "error": "No tiene permisos para acceder.",
                "inscripciones": [],
                "inscripciones_atendidas": [],
                "operativos_pendientes": [],
            }
        )

    try:
        if db is None:
            raise RuntimeError("MongoDB no está configurado.")

        inscripciones = list(
            db["inscripciones"].find(
                {"estado": "confirmada"},
                {
                    "_id": 1,
                    "operativoId": 1,
                    "animalId": 1,
                    "rutSolicitante": 1,
                    "estado": 1,
                }
            )
        )

        # Convertir los identificadores de MongoDB a texto.
        for inscripcion in inscripciones:
            inscripcion["id"] = str(inscripcion.pop("_id"))

            inscripcion["operativoId"] = str(
                inscripcion.get("operativoId", "")
            )

            inscripcion["animalId"] = str(
                inscripcion.get("animalId", "")
            )

        # Obtener operativos únicos con inscripciones pendientes.
        operativos_pendientes = []
        ids_operativos = set()

        for inscripcion in inscripciones:
            operativo_id = inscripcion.get("operativoId")

            if operativo_id and operativo_id not in ids_operativos:
                ids_operativos.add(operativo_id)

                operativos_pendientes.append({
                    "id": operativo_id
                })

        # Consultar inscripciones atendidas y sus cuidados.
        inscripciones_atendidas = listar_atendidas_con_cuidados()

    except (PyMongoError, RuntimeError):
        return render(
            request,
            "atenciones/veterinario.html",
            {
                "error": "No fue posible consultar las inscripciones.",
                "inscripciones": [],
                "inscripciones_atendidas": [],
                "operativos_pendientes": [],
            }
        )

    return render(
        request,
        "atenciones/veterinario.html",
        {
            "inscripciones": inscripciones,
            "inscripciones_atendidas": inscripciones_atendidas,
            "operativos_pendientes": operativos_pendientes,
            "rut": rut,
            "rut_veterinario": rut,
        }
    )


@csrf_exempt
@require_POST
@requiere_perfiles("veterinario")
def api_registrar_atencion(request, inscripcion_id):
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

    microchip = datos.get("microchip")

    try:
        atencion = registrar_atencion(
            inscripcion_id=inscripcion_id,
            usuario=request.usuario,
            perfil=request.perfil,
            microchip=microchip
        )

        return JsonResponse(
            {
                "mensaje": "Atención registrada correctamente.",
                "datos": {
                    "id": str(atencion["_id"]),
                    "inscripcionId": atencion["inscripcionId"],
                    "operativoId": atencion["operativoId"],
                    "animalId": atencion["animalId"],
                    "tipoOperativo": atencion["tipoOperativo"],
                    "estado": atencion["estado"],
                    "fechaAtencion": atencion["fechaAtencion"].isoformat(),
                    "veterinarioRut": atencion["veterinarioRut"],
                    "microchip": atencion.get("microchip")
                }
            },
            status=201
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


@csrf_exempt
@require_POST
@requiere_perfiles("veterinario")
def api_cerrar_operativo(request, operativo_id):
    try:
        resultado = cerrar_operativo(
            operativo_id=operativo_id,
            usuario=request.usuario,
            perfil=request.perfil
        )

        return JsonResponse(
            {
                "mensaje": "Operativo cerrado correctamente.",
                "datos": resultado
            },
            status=200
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


@require_POST
def registrar_atencion_web(request, inscripcion_id):
    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)
    except Exception:
        messages.error(request, "No se pudo validar tu sesión.")
        return redirect("/veterinario/")

    if not usuario:
        request.session.flush()
        return redirect("iniciar_sesion")

    perfil = request.session.get(
        "perfil_usuario", ""
    ).strip().lower()

    if perfil != "veterinario":
        messages.error(
            request,
            "Solo un veterinario puede registrar atenciones."
        )
        return redirect("/veterinario/")

    usuario["rut"] = (
        usuario.get("rut")
        or request.session.get("rut_usuario")
    )

    try:
        registrar_atencion(
            inscripcion_id=inscripcion_id,
            usuario=usuario,
            perfil=perfil,
            microchip=request.POST.get("microchip", "").strip() or None
        )

        messages.success(
            request,
            "Atención registrada correctamente."
        )

    except ErrorAtenciones as error:
        messages.error(request, error.mensaje)

    except Exception:
        messages.error(
            request,
            "Ocurrió un error al registrar la atención."
        )

    return redirect("/veterinario/")


@require_POST
def cerrar_operativo_web(request, operativo_id):
    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)
    except (RuntimeError, ValueError):
        messages.error(
            request,
            "No se pudo validar tu sesión."
        )
        return redirect("/veterinario/")

    if not usuario:
        request.session.flush()
        return redirect("iniciar_sesion")

    perfil = usuario.get("perfil", "").strip().lower()
    rut = usuario.get("rut", "").strip()

    if (
        perfil != "veterinario"
        or perfil != request.session.get("perfil_usuario")
        or rut != request.session.get("rut_usuario")
    ):
        messages.error(
            request,
            "No tienes permisos para cerrar operativos."
        )
        return redirect("/veterinario/")

    try:
        cerrar_operativo(
            operativo_id=operativo_id,
            usuario=usuario,
            perfil=perfil
        )

        messages.success(
            request,
            "Operativo cerrado correctamente."
        )

    except ErrorAtenciones as error:
        messages.error(request, error.mensaje)

    except Exception:
        messages.error(
            request,
            "Ocurrió un error al cerrar el operativo."
        )

    return redirect("/veterinario/")
