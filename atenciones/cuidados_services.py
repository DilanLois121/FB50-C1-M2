"""Reglas de negocio y persistencia para los cuidados veterinarios."""

# Juan Alvarez

from datetime import datetime, timezone

from common.mongo import db

from .services import ErrorAtenciones, _validar_id


def registrar_cuidado(inscripcion_id, usuario, datos):
    """Registra los cuidados de una inscripción que ya fue atendida."""
    if db is None:
        raise RuntimeError("La conexión con MongoDB no está configurada.")

    inscripcion_object_id = _validar_id(
        inscripcion_id,
        "inscripcion"
    )
    inscripcion = db["inscripciones"].find_one(
        {"_id": inscripcion_object_id}
    )

    if inscripcion is None:
        raise ErrorAtenciones(
            "INSCRIPCION_NO_ENCONTRADA",
            "No existe la inscripción indicada.",
            404
        )

    if inscripcion.get("estado") != "atendida":
        raise ErrorAtenciones(
            "INSCRIPCION_NO_ATENDIDA",
            "Solo se pueden registrar cuidados para una inscripción atendida.",
            400
        )

    documento = {
        "inscripcion_id": inscripcion_object_id,
        "veterinario_rut": usuario["rut"],
        "indicaciones": datos.get("indicaciones"),
        "medicamentos": datos.get("medicamentos"),
        "detalle_quirurgico": datos.get("detalle_quirurgico"),
        "fecha_registro": (
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ),
        "notas_complementarias": [],
    }

    resultado = db["cuidados"].insert_one(documento)
    documento["_id"] = resultado.inserted_id
    return documento


def agregar_nota_complementaria(cuidado_id, usuario, texto_nota):
    """Agrega una nota sin modificar los datos originales del cuidado."""
    if db is None:
        raise RuntimeError("La conexión con MongoDB no está configurada.")

    cuidado_object_id = _validar_id(cuidado_id, "cuidado")
    cuidados = db["cuidados"]

    if cuidados.find_one({"_id": cuidado_object_id}, {"_id": 1}) is None:
        raise ErrorAtenciones(
            "CUIDADO_NO_ENCONTRADO",
            "No existe el cuidado indicado.",
            404
        )

    if not isinstance(texto_nota, str) or not texto_nota.strip():
        raise ErrorAtenciones(
            "NOTA_VACIA",
            "La nota complementaria no puede estar vacía.",
            400
        )

    nueva_nota = {
        "nota": texto_nota,
        "autor_rut": usuario["rut"],
        "fecha": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    }

    cuidados.update_one(
        {"_id": cuidado_object_id},
        {"$push": {"notas_complementarias": nueva_nota}}
    )
    return nueva_nota


def _formatear_cuidado_para_perfil(cuidado, perfil_solicitante):
    """Formatea un documento de cuidado y oculta datos sensibles a funcionarios."""
    cuidado_formateado = dict(cuidado)
    cuidado_id = str(cuidado_formateado["_id"])
    cuidado_formateado["_id"] = cuidado_id
    cuidado_formateado["id"] = cuidado_id
    cuidado_formateado["inscripcion_id"] = str(
        cuidado_formateado["inscripcion_id"]
    )

    if perfil_solicitante == "funcionario":
        cuidado_formateado.pop("detalle_quirurgico", None)

    return cuidado_formateado


def existe_cuidado_para_inscripcion(inscripcion_id):
    """Indica si la inscripción ya tiene un registro de cuidado."""
    if db is None:
        raise RuntimeError("La conexión con MongoDB no está configurada.")

    inscripcion_object_id = _validar_id(inscripcion_id, "inscripcion")
    return db["cuidados"].find_one(
        {"inscripcion_id": inscripcion_object_id},
        {"_id": 1}
    ) is not None


def listar_atendidas_con_cuidados():
    """Lista inscripciones atendidas junto con su cuidado asociado, si existe."""
    if db is None:
        raise RuntimeError("La conexión con MongoDB no está configurada.")

    inscripciones = list(
        db["inscripciones"].find(
            {"estado": "atendida"},
            {
                "_id": 1,
                "operativoId": 1,
                "animalId": 1,
                "rutSolicitante": 1,
                "estado": 1,
            }
        )
    )

    if not inscripciones:
        return []

    inscripcion_ids = [inscripcion["_id"] for inscripcion in inscripciones]
    cuidados_cursor = db["cuidados"].find(
        {"inscripcion_id": {"$in": inscripcion_ids}}
    )
    cuidados_por_inscripcion = {
        str(cuidado["inscripcion_id"]): _formatear_cuidado_para_perfil(
            cuidado,
            "veterinario"
        )
        for cuidado in cuidados_cursor
    }

    resultado = []
    for inscripcion in inscripciones:
        inscripcion_id = str(inscripcion["_id"])
        resultado.append({
            "id": inscripcion_id,
            "operativoId": str(inscripcion.get("operativoId", "")),
            "animalId": str(inscripcion.get("animalId", "")),
            "rutSolicitante": inscripcion.get("rutSolicitante", ""),
            "estado": inscripcion.get("estado", ""),
            "cuidado": cuidados_por_inscripcion.get(inscripcion_id),
        })

    return resultado


def listar_cuidados_por_perfil(perfil_solicitante, inscripcion_id=None):
    """Lista cuidados aplicando las reglas de confidencialidad según perfil."""
    if db is None:
        raise RuntimeError("La conexión con MongoDB no está configurada.")

    if inscripcion_id and inscripcion_id.strip():
        return [
            obtener_cuidado_por_inscripcion(
                inscripcion_id.strip(),
                perfil_solicitante
            )
        ]

    cuidados = list(db["cuidados"].find())
    cuidados_formateados = [
        _formatear_cuidado_para_perfil(cuidado, perfil_solicitante)
        for cuidado in cuidados
    ]
    cuidados_formateados.sort(
        key=lambda item: item.get("fecha_registro", ""),
        reverse=True
    )
    return cuidados_formateados


def obtener_cuidado_por_inscripcion(
    inscripcion_id,
    perfil_solicitante,
    usuario=None
):
    """Obtiene los cuidados y valida el acceso según el perfil."""

    if db is None:
        raise RuntimeError(
            "La conexión con MongoDB no está configurada."
        )

    inscripcion_object_id = _validar_id(
        inscripcion_id,
        "inscripcion"
    )

    if perfil_solicitante in {"vecino", "comunitario"}:

        inscripcion = db["inscripciones"].find_one(
            {"_id": inscripcion_object_id},
            {"rutSolicitante": 1}
        )

        if inscripcion is None:
            raise ErrorAtenciones(
                "INSCRIPCION_NO_ENCONTRADA",
                "No existe la inscripción indicada.",
                404
            )

        rut_usuario = usuario.get("rut") if usuario else None

        if inscripcion.get("rutSolicitante") != rut_usuario:
            raise ErrorAtenciones(
                "INSCRIPCION_AJENA",
                "Solo puede consultar los cuidados de sus propias inscripciones.",
                403
            )

    cuidado = db["cuidados"].find_one({
        "inscripcion_id": inscripcion_object_id
    })

    if cuidado is None:
        raise ErrorAtenciones(
            "CUIDADO_NO_ENCONTRADO",
            "No existe un cuidado para la inscripción indicada.",
            404
        )

    return _formatear_cuidado_para_perfil(cuidado, perfil_solicitante)
