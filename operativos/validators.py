from django.core.exceptions import ValidationError
from django.utils import timezone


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
