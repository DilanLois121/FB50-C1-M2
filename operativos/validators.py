from django.core.exceptions import ValidationError
from django.utils import timezone


class CuposInsuficientesError(ValueError):
    pass


def validar_fecha_hora_futura(fecha_hora):
    if timezone.is_naive(fecha_hora):
        fecha_hora = timezone.make_aware(
            fecha_hora,
            timezone.get_current_timezone(),
        )

    if fecha_hora <= timezone.now():
        raise ValidationError(
            "La fecha y hora del operativo debe ser futura."
        )


def validar_cupos_minimos(cupos):
    tiene_cupo = isinstance(cupos, list) and any(
        isinstance(cupo, dict)
        and isinstance(cupo.get("total"), int)
        and not isinstance(cupo.get("total"), bool)
        and cupo["total"] > 0
        for cupo in cupos
    )

    if not tiene_cupo:
        raise CuposInsuficientesError(
            "Debe asignar al menos un cupo para alguna especie."
        )
