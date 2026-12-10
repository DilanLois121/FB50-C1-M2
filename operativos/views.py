
from datetime import timezone as datetime_timezone

from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError

from common.mongo import db
from common.nucleo_client import (
    obtener_sedes,
    obtener_especies,
    iniciar_sesion_nucleo,
    validar_sesion_nucleo,
)

from inscripciones.services import (
    cambiar_estado_inscripcion,
    ErrorInscripciones,
)

from .forms import OperativoForm

from .services import (
    CuposReservadosError,
    actualizar_operativo,
    guardar_operativo,
    listar_operativos,
    obtener_operativo,
)
from .validators import CuposInsuficientesError


def iniciar_sesion(request):

    if request.method == "POST":

        rut = request.POST.get("rut", "").strip()
        clave = request.POST.get("clave", "")

        if not rut or not clave:
            messages.error(request, "Debe ingresar RUT y clave.")

        else:
            try:
                token = iniciar_sesion_nucleo(rut, clave)

                if token is None:
                    messages.error(request, "RUT o clave incorrectos.")

                else:
                    usuario = validar_sesion_nucleo(token)

                    if usuario is None:
                        messages.error(
                            request,
                            "No fue posible validar la sesión."
                        )

                    elif not isinstance(usuario, dict) or (
                        not isinstance(usuario.get("rut"), str)
                        or not isinstance(usuario.get("perfil"), str)
                    ):
                        messages.error(
                            request,
                            "No fue posible validar la sesión."
                        )

                    else:
                        rut_usuario = usuario["rut"].strip()
                        perfil = usuario["perfil"].strip().lower()

                        perfiles_permitidos = {
                            "funcionario",
                            "jefatura",
                            "vecino",
                            "comunitario",
                            "veterinario",
                        }

                        if not rut_usuario or perfil not in perfiles_permitidos:
                            messages.error(
                                request,
                                "No tiene permisos para acceder a esta sección."
                            )

                        else:
                            request.session.cycle_key()
                            request.session["token_nucleo"] = token
                            request.session["rut_usuario"] = rut_usuario
                            request.session["perfil_usuario"] = perfil

                            if perfil in {"vecino", "comunitario"}:
                                return redirect("mis_inscripciones")

                            if perfil == "veterinario":
                                return redirect("pagina_veterinario")

                            return redirect("crear_operativo")

            except (RuntimeError, ValueError):
                messages.error(
                    request,
                    "No fue posible comunicarse con el núcleo. Intente nuevamente."
                )

    return render(request, "operativos/login.html")


@require_POST
def cerrar_sesion(request):

    request.session.flush()

    return redirect("iniciar_sesion")


def crear_operativo(request):

    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)

    except RuntimeError:
        messages.error(
            request,
            "No fue posible validar la sesión. Intente nuevamente."
        )
        return redirect("iniciar_sesion")

    if usuario is None:
        request.session.flush()
        messages.warning(
            request,
            "Su sesión ha expirado. Inicie sesión nuevamente."
        )
        return redirect("iniciar_sesion")

    if usuario["perfil"] not in ("funcionario", "jefatura"):
        request.session.flush()
        messages.error(
            request,
            "No tiene permisos para crear operativos."
        )
        return redirect("iniciar_sesion")

    error = None

    try:
        sedes = obtener_sedes()
        especies = obtener_especies()

    except (RuntimeError, ValueError):
        sedes = []
        especies = []
        error = "No fue posible cargar los catálogos. Intente nuevamente."

    if request.method == "POST":

        formulario = OperativoForm(
            request.POST,
            sedes=sedes,
            especies=especies
        )

        if formulario.is_valid() and error is None:

            fecha_hora = formulario.cleaned_data["fecha_hora"]

            if timezone.is_naive(fecha_hora):
                fecha_hora = timezone.make_aware(
                    fecha_hora,
                    timezone.get_current_timezone()
                )

            fecha_hora_utc = fecha_hora.astimezone(datetime_timezone.utc)

            cupos_por_especie = []

            for especie in especies:

                cantidad = formulario.cleaned_data[
                    f"cupos_{especie['id']}"
                ]

                cupos_por_especie.append({
                    "especieId": especie["id"],
                    "total": cantidad,
                    "disponibles": cantidad
                })

            datos_operativo = {
                "tipoOperativo": formulario.cleaned_data["tipo_operativo"],
                "fechaHora": fecha_hora_utc,
                "sedeId": formulario.cleaned_data["sede_id"],
                "cuposPorEspecie": cupos_por_especie
            }

            try:
                guardar_operativo(datos_operativo)

            except CuposInsuficientesError as cupos_error:
                error = str(cupos_error)

            except (RuntimeError, PyMongoError):
                error = (
                    "No fue posible guardar el operativo. Intente nuevamente."
                )

            else:
                messages.success(
                    request,
                    "¡Operativo registrado correctamente!"
                )

                return redirect("crear_operativo")

    else:
        formulario = OperativoForm(
            sedes=sedes,
            especies=especies
        )

    return render(
        request,
        "operativos/crear.html",
        {
            "formulario": formulario,
            "error": error
        }
    )


# Gestionar inscripciones pendientes de confirmación

@require_http_methods(["GET", "POST"])
def gestionar_inscripciones(request):

    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)

    except RuntimeError:
        messages.error(
            request,
            "No fue posible validar la sesión."
        )
        return redirect("iniciar_sesion")

    if not usuario:
        request.session.flush()
        return redirect("iniciar_sesion")

    perfil = usuario.get("perfil", "").strip().lower()

    if perfil != "funcionario":
        messages.error(
            request,
            "No tienes permiso para acceder."
        )
        return redirect("iniciar_sesion")

    if db is None:
        messages.error(
            request,
            "No hay conexión con MongoDB."
        )
        return redirect("crear_operativo")

    if request.method == "POST":
        inscripcion_id = request.POST.get("inscripcion_id", "")
        nuevo_estado = request.POST.get("accion", "")
        mensajes_exito = {
            "confirmada": "Inscripción confirmada correctamente.",
            "cancelada": "Inscripción cancelada correctamente.",
        }

        if nuevo_estado not in mensajes_exito:
            messages.error(request, "La acción solicitada no es válida.")
            return redirect("gestionar_inscripciones")

        try:
            cambiar_estado_inscripcion(
                inscripcion_id,
                nuevo_estado,
                usuario,
                perfil,
                token
            )

            messages.success(request, mensajes_exito[nuevo_estado])

        except ErrorInscripciones as error:
            messages.error(request, error.mensaje)

        except (PyMongoError, RuntimeError):
            messages.error(
                request,
                "Ocurrió un error al actualizar la inscripción."
            )

        return redirect("gestionar_inscripciones")

    inscripciones = []

    estados_activos = {"$in": ["solicitada", "confirmada"]}
    for documento in db["inscripciones"].find({"estado": estados_activos}):
        operativo_id = documento.get("operativoId", "")
        try:
            operativo_object_id = ObjectId(str(operativo_id))
        except (InvalidId, TypeError):
            operativo_object_id = None

        operativo = (
            db["operativos"].find_one({"_id": operativo_object_id})
            if operativo_object_id is not None
            else None
        )

        inscripciones.append({
            "id": str(documento["_id"]),
            "animal_id": documento.get("animalId", "No disponible"),
            "rut": documento.get("rutSolicitante", "No disponible"),
            "operativo_id": str(documento.get("operativoId", "")),
            "estado": documento.get("estado", "No disponible"),
            "tipo_operativo": (
                operativo.get("tipoOperativo", "No disponible")
                if operativo else "No disponible"
            ),
            "sede_id": (
                operativo.get("sedeId", "No disponible")
                if operativo else "No disponible"
            ),
        })

    return render(
        request,
        "operativos/gestionar_inscripciones.html",
        {"inscripciones": inscripciones}
    )


# Listar operativos con paginación

def listar_operativos_pagina(request):

    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)

    except (RuntimeError, ValueError):
        messages.error(
            request,
            "No fue posible validar la sesión. Intente nuevamente."
        )
        return redirect("iniciar_sesion")

    if usuario is None:
        request.session.flush()
        messages.warning(
            request,
            "Su sesión ha expirado. Inicie sesión nuevamente."
        )
        return redirect("iniciar_sesion")

    perfil = str(usuario.get("perfil", "")).strip().lower()

    if perfil not in ("funcionario", "jefatura"):
        messages.error(
            request,
            "No tiene permisos para consultar los operativos."
        )
        return redirect("iniciar_sesion")

    try:
        page = int(request.GET.get("page", "1"))

        if page < 1:
            raise ValueError

    except ValueError:
        messages.error(
            request,
            "El número de página no es válido."
        )
        return redirect("listar_operativos")

    try:
        total, documentos = listar_operativos(page=page)

    except (RuntimeError, PyMongoError):
        messages.error(
            request,
            "No fue posible consultar los operativos en la base de datos."
        )

        return render(
            request,
            "operativos/listar.html",
            {"error": "No fue posible cargar los operativos."}
        )

    try:
        sedes = obtener_sedes()
        especies = obtener_especies()
        error_catalogos = None

    except (RuntimeError, ValueError):
        sedes = []
        especies = []

        error_catalogos = (
            "No fue posible consultar los catálogos del núcleo; "
            "se muestran los identificadores."
        )

    sedes_por_id = {
        sede["id"]: sede["nombre"]
        for sede in sedes
    }

    especies_por_id = {
        especie["id"]: especie["nombre"]
        for especie in especies
    }

    operativos = []

    for documento in documentos:

        operativo = documento.copy()
        operativo["id"] = str(documento["_id"])

        fecha_hora = documento.get("fechaHora")

        if fecha_hora is not None and timezone.is_naive(fecha_hora):
            fecha_hora = timezone.make_aware(
                fecha_hora,
                datetime_timezone.utc
            )

        operativo["fechaHora"] = fecha_hora

        operativo["sedeNombre"] = sedes_por_id.get(
            documento.get("sedeId"),
            documento.get("sedeId", "Sin sede")
        )

        operativo["cupos"] = [
            {
                "nombre": especies_por_id.get(
                    cupo.get("especieId"),
                    cupo.get("especieId", "Especie desconocida")
                ),
                "total": cupo.get("total", 0),
                "disponibles": cupo.get("disponibles", 0),
            }
            for cupo in documento.get("cuposPorEspecie", [])
        ]

        operativos.append(operativo)

    limit = 20
    total_paginas = (total + limit - 1) // limit

    return render(
        request,
        "operativos/listar.html",
        {
            "operativos": operativos,
            "page": page,
            "total": total,
            "total_paginas": total_paginas,
            "pagina_anterior": page > 1,
            "pagina_siguiente": page < total_paginas,
            "error_catalogos": error_catalogos,
        }
    )


# Editar operativos

def editar_operativo(request, id_operativo):

    token = request.session.get("token_nucleo")

    if not token:
        return redirect("iniciar_sesion")

    try:
        usuario = validar_sesion_nucleo(token)

    except (RuntimeError, ValueError):
        messages.error(
            request,
            "No fue posible validar la sesión. Intente nuevamente."
        )
        return redirect("iniciar_sesion")

    if usuario is None:
        request.session.flush()
        messages.warning(
            request,
            "Su sesión ha expirado. Inicie sesión nuevamente."
        )
        return redirect("iniciar_sesion")

    perfil = str(usuario.get("perfil", "")).strip().lower()

    if perfil not in ("funcionario", "jefatura"):
        messages.error(
            request,
            "No tiene permisos para actualizar operativos."
        )
        return redirect("iniciar_sesion")

    try:
        operativo = obtener_operativo(id_operativo)

    except ValueError:
        messages.error(
            request,
            "El identificador del operativo no es válido."
        )
        return redirect("listar_operativos")

    except (RuntimeError, PyMongoError):
        messages.error(
            request,
            "No fue posible consultar el operativo en la base de datos."
        )
        return redirect("listar_operativos")

    if operativo is None:
        messages.error(
            request,
            "No se encontró el operativo solicitado."
        )
        return redirect("listar_operativos")

    try:
        sedes = obtener_sedes()
        especies = obtener_especies()

    except (RuntimeError, ValueError):
        messages.error(
            request,
            "No fue posible cargar los catálogos del núcleo. Intente nuevamente."
        )
        return redirect("listar_operativos")

    fecha_hora = operativo["fechaHora"]

    if timezone.is_naive(fecha_hora):
        fecha_hora = timezone.make_aware(
            fecha_hora,
            datetime_timezone.utc
        )

    valores_iniciales = {
        "tipo_operativo": operativo["tipoOperativo"],
        "fecha_hora": timezone.localtime(fecha_hora),
        "sede_id": operativo["sedeId"],
    }

    valores_iniciales.update({
        f"cupos_{cupo['especieId']}": cupo["total"]
        for cupo in operativo.get("cuposPorEspecie", [])
    })

    formulario = OperativoForm(
        request.POST or None,
        initial=valores_iniciales,
        sedes=sedes,
        especies=especies,
    )

    error = None

    if request.method == "POST" and formulario.is_valid():

        fecha_hora_actualizada = formulario.cleaned_data["fecha_hora"]

        if timezone.is_naive(fecha_hora_actualizada):
            fecha_hora_actualizada = timezone.make_aware(
                fecha_hora_actualizada,
                timezone.get_current_timezone()
            )

        datos_actualizados = {
            "tipoOperativo": formulario.cleaned_data["tipo_operativo"],
            "fechaHora": fecha_hora_actualizada.astimezone(
                datetime_timezone.utc
            ),
            "sedeId": formulario.cleaned_data["sede_id"],
            "cuposPorEspecie": [
                {
                    "especieId": especie["id"],
                    "total": formulario.cleaned_data[
                        f"cupos_{especie['id']}"
                    ],
                }
                for especie in especies
            ],
        }

        try:
            actualizado = actualizar_operativo(
                id_operativo,
                datos_actualizados
            )
        except CuposInsuficientesError as error_cupos:
            error = str(error_cupos)
        except CuposReservadosError:
            error = (
                "No se pueden reducir ni eliminar cupos que ya están "
                "reservados."
            )

        except (RuntimeError, PyMongoError):
            error = (
                "No fue posible actualizar el operativo. Intente nuevamente."
            )

        else:
            if actualizado:
                messages.success(
                    request,
                    "Operativo actualizado correctamente."
                )
                return redirect("listar_operativos")

            error = "No se encontró el operativo solicitado."

    return render(
        request,
        "operativos/editar.html",
        {
            "formulario": formulario,
            "error": error,
            "id_operativo": id_operativo,
        }
    )
