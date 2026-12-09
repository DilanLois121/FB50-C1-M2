from django import forms
from django.utils import timezone

from .validators import (
    CuposInsuficientesError,
    validar_cupos_minimos,
    validar_fecha_hora_futura,
)

class OperativoForm(forms.Form):

    tipo_operativo = forms.ChoiceField(
    label="Tipo de operativo",
    choices=[
        ("", "Seleccione el tipo de operativo"),
        ("esterilizacion", "Esterilización"),
        ("chipeo", "Chipeo"),
        ]
    )

    fecha_hora = forms.DateTimeField(
        label="Fecha y hora del operativo",
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M"
        ),
        input_formats=["%Y-%m-%dT%H:%M"]
    )
    sede_id = forms.ChoiceField(
        label="Sede vecinal",
        choices=(),
    )
    def __init__(self, *args, sedes=None, especies=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha_hora"].widget.attrs["min"] = (
            timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        )

        opciones_sedes = [
            (sede["id"], sede["nombre"])
            for sede in (sedes or [])
        ]

        self.fields["sede_id"].choices = [
            ("", "Seleccione una sede")
        ] + opciones_sedes

        for especie in especies or []:
            self.fields[f"cupos_{especie['id']}"] = forms.IntegerField(
                label=f"Cupos para {especie['nombre']}",
                min_value=0,
                initial=0
            )

    def clean_fecha_hora(self):
        fecha_hora = self.cleaned_data["fecha_hora"]
        validar_fecha_hora_futura(fecha_hora)
        return fecha_hora

    def clean(self):
        cleaned_data = super().clean()
        nombres_cupos = [
            nombre for nombre in self.fields if nombre.startswith("cupos_")
        ]

        if all(nombre in cleaned_data for nombre in nombres_cupos):
            try:
                validar_cupos_minimos([
                    {"total": cleaned_data[nombre]}
                    for nombre in nombres_cupos
                ])
            except CuposInsuficientesError as error:
                campo_error = nombres_cupos[0] if nombres_cupos else None
                self.add_error(campo_error, str(error))

        return cleaned_data