"""Vistas HTTP del recurso Inscripciones."""

import json
from datetime import datetime, timezone

from common.nucleo_client import validar_sesion_nucleo
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from pymongo.errors import PyMongoError

from .auth import requiere_perfiles
from .serializers import (
    ErrorSalidaInscripcion,
    ErrorValidacionInscripcion,
    InscripcionSerializer,
)
from .services import (
    ErrorInscripciones,
    cambiar_estado_inscripcion,
    crear_inscripcion,
    listar_inscripciones,
)
from operativos.services import listar_operativos, obtener_operativos_por_ids


PERFILES_INSCRIPCIONES = ("funcionario", "vecino", "comunitario")
PERFILES_CONSULTA_WEB = {"vecino", "comunitario"}


@require_GET
def pagina_mis_inscripciones(request):
    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    if request.session.get("perfil_usuario") not in PERFILES_CONSULTA_WEB:
        return HttpResponseForbidden(
            "Solo vecinos y comunitarios pueden acceder a esta página."
        )

    try:
        _, documentos = listar_operativos(page=1, limit=100)
    except (PyMongoError, RuntimeError):
        documentos = []
        error_operativos = (
            "No fue posible consultar los operativos disponibles."
        )
    else:
        error_operativos = None

    operativos = []
    for documento in documentos:
        cupos = documento.get("cuposPorEspecie", [])
        tiene_cupos = False
        if isinstance(cupos, list):
            tiene_cupos = any(
                isinstance(cupo, dict)
                and isinstance(cupo.get("disponibles"), int)
                and not isinstance(cupo.get("disponibles"), bool)
                and cupo["disponibles"] > 0
                for cupo in cupos
            )
        operativos.append({
            "id": str(documento.get("_id", "")),
            "tipo": documento.get("tipoOperativo", "Operativo"),
            "fecha": documento.get("fechaHora"),
            "disponible": (
                documento.get("cerrado") is not True and tiene_cupos
            ),
        })

    return render(
        request,
        "Inscripciones/inscripciones.html",
        {
            "api_url": reverse("api_mis_inscripciones_web"),
            "crear_url": reverse("api_crear_inscripcion_web"),
            "operativos": operativos,
            "error_operativos": error_operativos,
        },
    )


def _validar_sesion_web(request):
    token = request.session.get("token_nucleo")
    if not token:
        return None, None, None, _respuesta_error(
            "TOKEN_REQUERIDO",
            "Debe iniciar sesión nuevamente.",
            401
        )

    try:
        usuario = validar_sesion_nucleo(token)
    except RuntimeError:
        return None, None, None, _respuesta_error(
            "NUCLEO_NO_DISPONIBLE",
            "No fue posible validar la sesión.",
            503
        )
    except ValueError:
        return None, None, None, _respuesta_error(
            "RESPUESTA_NUCLEO_INVALIDA",
            "No fue posible procesar la respuesta del núcleo.",
            502
        )

    if usuario is None:
        request.session.flush()
        return None, None, None, _respuesta_error(
            "TOKEN_INVALIDO",
            "Su sesión ha expirado.",
            401
        )

    if not isinstance(usuario, dict):
        return None, None, None, _respuesta_error(
            "RESPUESTA_NUCLEO_INVALIDA",
            "La respuesta del núcleo no contiene un usuario válido.",
            502
        )

    rut = usuario.get("rut")
    perfil = usuario.get("perfil")
    if (
        not isinstance(rut, str)
        or not rut.strip()
        or not isinstance(perfil, str)
        or not perfil.strip()
    ):
        return None, None, None, _respuesta_error(
            "RESPUESTA_NUCLEO_INVALIDA",
            "La respuesta del núcleo no contiene un usuario y perfil válidos.",
            502
        )

    rut = rut.strip()
    perfil = perfil.strip().lower()
    perfil_sesion = request.session.get("perfil_usuario")
    if (
        rut != request.session.get("rut_usuario")
        or not isinstance(perfil_sesion, str)
        or perfil != perfil_sesion.strip().lower()
    ):
        request.session.flush()
        return None, None, None, _respuesta_error(
            "SESION_INVALIDA",
            "La información de su sesión no coincide.",
            401
        )

    if perfil not in PERFILES_CONSULTA_WEB:
        return None, None, None, _respuesta_error(
            "PERFIL_NO_AUTORIZADO",
            "Su perfil no tiene permisos para este recurso.",
            403
        )

    return token, rut, perfil, None


def _representar_detalle_operativo(documento):
    fecha = documento.get("fechaHora")
    if isinstance(fecha, datetime):
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        fecha = fecha.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    elif isinstance(fecha, str):
        try:
            fecha_parseada = datetime.fromisoformat(fecha.replace("Z", "+00:00"))
        except ValueError:
            fecha = None
        else:
            if fecha_parseada.tzinfo is None:
                fecha_parseada = fecha_parseada.replace(tzinfo=timezone.utc)
            fecha = (
                fecha_parseada.astimezone(timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )
    else:
        fecha = None

    tipo = documento.get("tipoOperativo")
    sede = documento.get("sedeId")
    return {
        "tipo": tipo if isinstance(tipo, str) else None,
        "fechaHora": fecha,
        "sede": sede if isinstance(sede, str) else None,
        "cerrado": (
            documento.get("cerrado")
            if isinstance(documento.get("cerrado"), bool)
            else None
        ),
    }


@require_GET
def api_mis_inscripciones_web(request):
    _, rut, _, error_respuesta = _validar_sesion_web(request)
    if error_respuesta is not None:
        return error_respuesta

    try:
        page = int(request.GET.get("page", "1"))
        limit = int(request.GET.get("limit", "20"))

        estado = InscripcionSerializer.validar_filtro_estado(
            request.GET.get("estado")
        )

        animal_id = InscripcionSerializer.validar_filtro_animal_id(
            request.GET.get("animalId")
        )

    except (TypeError, ValueError):
        return _respuesta_error(
            "PAGINACION_INVALIDA",
            "page y limit deben ser números enteros.",
            400
        )
    except ErrorValidacionInscripcion as error:
        return _respuesta_error(
            error.codigo,
            error.mensaje,
            error.estado_http
        )

    if page < 1 or limit < 1 or limit > 100:
        return _respuesta_error(
            "PAGINACION_INVALIDA",
            "page debe ser mayor que cero y limit debe estar entre 1 y 100.",
            400
        )

    try:
        total, documentos = listar_inscripciones(
            page,
            limit,
            rut,
            estado,
            animal_id,
        )
        operativos = obtener_operativos_por_ids(
            [
                documento.get("operativoId")
                for documento in documentos
                if isinstance(documento.get("operativoId"), str)
            ]
        )
    except (PyMongoError, RuntimeError):
        return _respuesta_error(
            "ERROR_BASE_DATOS",
            "No fue posible consultar las inscripciones.",
            500
        )

    try:
        datos = []
        for documento in documentos:
            inscripcion = InscripcionSerializer.representar(documento)
            operativo = operativos.get(inscripcion["operativoId"])
            inscripcion["operativo"] = (
                _representar_detalle_operativo(operativo)
                if operativo is not None
                else None
            )
            datos.append(inscripcion)
    except ErrorSalidaInscripcion:
        return _respuesta_error(
            "ERROR_RESPUESTA",
            "No fue posible representar las inscripciones.",
            500
        )

    return JsonResponse({
        "page": page,
        "limit": limit,
        "total": total,
        "totalPaginas": (total + limit - 1) // limit,
        "datos": datos,
    })


@require_POST
def api_crear_inscripcion_web(request):
    token, rut, perfil, error_respuesta = _validar_sesion_web(request)
    if error_respuesta is not None:
        return error_respuesta

    try:
        datos = InscripcionSerializer.validar_creacion(_leer_json(request))
        documento = crear_inscripcion(
            operativo_id=datos["operativoId"],
            animal_id=datos["animalId"],
            rut_solicitante=rut,
            perfil=perfil,
            token=token,
        )
    except ErrorValidacionInscripcion as error:
        return _respuesta_error(
            error.codigo,
            error.mensaje,
            error.estado_http
        )
    except ErrorInscripciones as error:
        return _respuesta_error(
            error.codigo,
            error.mensaje,
            error.estado_http
        )
    except (PyMongoError, RuntimeError):
        return _respuesta_error(
            "ERROR_BASE_DATOS",
            "No fue posible guardar la inscripción.",
            500
        )

    try:
        datos_salida = InscripcionSerializer.representar(documento)
    except ErrorSalidaInscripcion:
        return _respuesta_error(
            "ERROR_RESPUESTA",
            "No fue posible representar la inscripción guardada.",
            500
        )

    return JsonResponse({"datos": datos_salida}, status=201)


def _respuesta_error(codigo: str, mensaje: str, estado: int) -> JsonResponse:
    return JsonResponse(
        {"error": {"codigo": codigo, "mensaje": mensaje}},
        status=estado
    )


def _rechazar_constante_json(valor: str):
    raise ValueError(f"Constante JSON no permitida: {valor}")


def _leer_json(request):
    if request.content_type != "application/json":
        raise ErrorValidacionInscripcion(
            "TIPO_CONTENIDO_INVALIDO",
            "El tipo de contenido debe ser application/json.",
            415
        )

    try:
        return json.loads(request.body, parse_constant=_rechazar_constante_json)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        raise ErrorValidacionInscripcion(
            "JSON_INVALIDO",
            "El cuerpo de la petición debe contener JSON válido."
        )


@csrf_exempt
@requiere_perfiles(*PERFILES_INSCRIPCIONES)
def api_inscripciones(request):
    if request.method == "POST":
        try:
            datos = InscripcionSerializer.validar_creacion(_leer_json(request))
            documento = crear_inscripcion(
                operativo_id=datos["operativoId"],
                animal_id=datos["animalId"],
                rut_solicitante=request.usuario["rut"],
                perfil=request.perfil,
                token=request.token_bearer,
            )
        except ErrorValidacionInscripcion as error:
            return _respuesta_error(
                error.codigo,
                error.mensaje,
                error.estado_http
            )
        except ErrorInscripciones as error:
            return _respuesta_error(
                error.codigo,
                error.mensaje,
                error.estado_http
            )
        except (PyMongoError, RuntimeError):
            return _respuesta_error(
                "ERROR_BASE_DATOS",
                "No fue posible guardar la inscripción.",
                500
            )

        try:
            datos_salida = InscripcionSerializer.representar(documento)
        except ErrorSalidaInscripcion:
            return _respuesta_error(
                "ERROR_RESPUESTA",
                "No fue posible representar la inscripción guardada.",
                500
            )
        return JsonResponse({"datos": datos_salida}, status=201)

    if request.method == "GET":
        try:
            page = int(request.GET.get("page", "1"))
            limit = int(request.GET.get("limit", "20"))
            estado = InscripcionSerializer.validar_filtro_estado(
                request.GET.get("estado")
            )
            animal_id = InscripcionSerializer.validar_filtro_animal_id(
                request.GET.get("animalId")
            )
        except (TypeError, ValueError):
            return _respuesta_error(
                "PAGINACION_INVALIDA",
                "page y limit deben ser números enteros.",
                400
            )
        except ErrorValidacionInscripcion as error:
            return _respuesta_error(
                error.codigo,
                error.mensaje,
                error.estado_http
            )

        if page < 1 or limit < 1 or limit > 100:
            return _respuesta_error(
                "PAGINACION_INVALIDA",
                "page debe ser mayor que cero y limit debe estar entre 1 y 100.",
                400
            )

        rut = (
            request.usuario["rut"]
            if request.perfil in {"vecino", "comunitario"}
            else None
        )
        try:
            total, documentos = listar_inscripciones(
                page,
                limit,
                rut,
                estado,
                animal_id,
            )
        except (PyMongoError, RuntimeError):
            return _respuesta_error(
                "ERROR_BASE_DATOS",
                "No fue posible consultar las inscripciones.",
                500
            )

        try:
            datos = [
                InscripcionSerializer.representar(documento)
                for documento in documentos
            ]
        except ErrorSalidaInscripcion:
            return _respuesta_error(
                "ERROR_RESPUESTA",
                "No fue posible representar las inscripciones.",
                500
            )

        return JsonResponse({
            "page": page,
            "limit": limit,
            "total": total,
            "totalPaginas": (total + limit - 1) // limit,
            "datos": datos,
        })

    return _respuesta_error(
        "METODO_NO_PERMITIDO",
        "Este endpoint solamente acepta GET y POST.",
        405
    )


@csrf_exempt
@requiere_perfiles(*PERFILES_INSCRIPCIONES)
def api_inscripcion_estado(request, inscripcion_id: str):
    if request.method != "PATCH":
        return _respuesta_error(
            "METODO_NO_PERMITIDO",
            "Este endpoint solamente acepta PATCH.",
            405
        )

    try:
        estado = InscripcionSerializer.validar_cambio_estado(_leer_json(request))
        documento = cambiar_estado_inscripcion(
            inscripcion_id=inscripcion_id,
            nuevo_estado=estado,
            usuario=request.usuario,
            perfil=request.perfil,
            token=request.token_bearer,
        )
    except ErrorValidacionInscripcion as error:
        return _respuesta_error(
            error.codigo,
            error.mensaje,
            error.estado_http
        )
    except ErrorInscripciones as error:
        return _respuesta_error(error.codigo, error.mensaje, error.estado_http)
    except (PyMongoError, RuntimeError):
        return _respuesta_error(
            "ERROR_BASE_DATOS",
            "No fue posible actualizar la inscripción.",
            500
        )

    try:
        datos_salida = InscripcionSerializer.representar(documento)
    except ErrorSalidaInscripcion:
        return _respuesta_error(
            "ERROR_RESPUESTA",
            "No fue posible representar la inscripción actualizada.",
            500
        )
    return JsonResponse({"datos": datos_salida}, status=200)
