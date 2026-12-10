import json
from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from bson import ObjectId
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import OperativoForm


class LoginPageTests(TestCase):
    def test_home_muestra_inicio_de_sesion_sin_accion_de_cierre(self):
        respuesta = self.client.get(reverse("home"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Iniciar sesión")
        self.assertContains(respuesta, 'name="rut"')
        self.assertNotContains(respuesta, "Cerrar sesión")

    def test_vecino_y_comunitario_son_enviados_a_mis_inscripciones(self):
        for perfil, rut in (
            ("vecino", "12345678-9"),
            ("comunitario", "98765432-1"),
        ):
            with self.subTest(perfil=perfil):
                with (
                    patch(
                        "operativos.views.iniciar_sesion_nucleo",
                        return_value="token-prueba",
                    ),
                    patch(
                        "operativos.views.validar_sesion_nucleo",
                        return_value={"rut": rut, "perfil": perfil},
                    ),
                ):
                    respuesta = self.client.post(
                        reverse("iniciar_sesion"),
                        {"rut": rut, "clave": "clave-prueba"},
                    )

                self.assertEqual(respuesta.status_code, 302)
                self.assertEqual(
                    respuesta.url,
                    reverse("mis_inscripciones"),
                )
                self.assertEqual(
                    self.client.session["token_nucleo"],
                    "token-prueba",
                )
                self.assertEqual(
                    self.client.session["rut_usuario"],
                    rut,
                )
                self.assertEqual(
                    self.client.session["perfil_usuario"],
                    perfil,
                )

    def test_funcionario_conserva_su_destino_actual(self):
        with (
            patch(
                "operativos.views.iniciar_sesion_nucleo",
                return_value="token-prueba",
            ),
            patch(
                "operativos.views.validar_sesion_nucleo",
                return_value={
                    "rut": "12345678-9",
                    "perfil": " Funcionario ",
                },
            ),
        ):
            respuesta = self.client.post(
                reverse("iniciar_sesion"),
                {"rut": "12345678-9", "clave": "clave-prueba"},
            )

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta.url, reverse("crear_operativo"))
        self.assertEqual(
            self.client.session["perfil_usuario"],
            "funcionario",
        )


class OperativosListPageTests(TestCase):
    def setUp(self):
        session = self.client.session
        session["token_nucleo"] = "token-prueba"
        session.save()

    @patch(
        "operativos.views.obtener_especies",
        return_value=[{"id": "perro", "nombre": "Perro"}],
    )
    @patch(
        "operativos.views.obtener_sedes",
        return_value=[{"id": "sede-1", "nombre": "Sede Central"}],
    )
    @patch("operativos.views.listar_operativos")
    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={"perfil": "funcionario"},
    )
    def test_lista_consulta_mongo_y_muestra_datos_del_operativo(
        self,
        validar_sesion,
        listar,
        obtener_sedes,
        obtener_especies,
    ):
        listar.return_value = (
            1,
            [
                {
                    "_id": ObjectId("65a000000000000000000001"),
                    "tipoOperativo": "esterilizacion",
                    "fechaHora": None,
                    "sedeId": "sede-1",
                    "cuposPorEspecie": [
                        {
                            "especieId": "perro",
                            "total": 12,
                            "disponibles": 8,
                        }
                    ],
                }
            ],
        )

        respuesta = self.client.get(reverse("listar_operativos"))

        self.assertEqual(respuesta.status_code, 200)
        listar.assert_called_once_with(page=1)
        self.assertContains(respuesta, "Sede Central")
        self.assertContains(respuesta, "Perro")
        self.assertContains(respuesta, "12")

    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={"perfil": "vecino"},
    )
    @patch("operativos.views.listar_operativos")
    def test_usuario_sin_permisos_no_consulta_operativos(
        self,
        listar,
        validar_sesion,
    ):
        respuesta = self.client.get(reverse("listar_operativos"))

        self.assertRedirects(respuesta, reverse("iniciar_sesion"))
        listar.assert_not_called()


class OperativoEditPageTests(TestCase):
    operativo_id = "65a000000000000000000002"

    def setUp(self):
        session = self.client.session
        session["token_nucleo"] = "token-prueba"
        session.save()

    @patch(
        "operativos.views.actualizar_operativo",
        return_value=True,
    )
    @patch(
        "operativos.views.obtener_especies",
        return_value=[{"id": "perro", "nombre": "Perro"}],
    )
    @patch(
        "operativos.views.obtener_sedes",
        return_value=[{"id": "sede-1", "nombre": "Sede Central"}],
    )
    @patch("operativos.views.obtener_operativo")
    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={"perfil": "funcionario"},
    )
    def test_post_actualiza_operativo_en_mongo(
        self,
        validar_sesion,
        obtener_operativo,
        obtener_sedes,
        obtener_especies,
        actualizar,
    ):
        obtener_operativo.return_value = {
            "_id": ObjectId(self.operativo_id),
            "tipoOperativo": "esterilizacion",
            "fechaHora": datetime(
                2026, 1, 15, 13, 30, tzinfo=datetime_timezone.utc
            ),
            "sedeId": "sede-1",
            "cuposPorEspecie": [
                {
                    "especieId": "perro",
                    "total": 10,
                    "disponibles": 10,
                }
            ],
        }
        fecha_futura = timezone.localtime() + timedelta(days=30)

        respuesta = self.client.post(
            reverse("editar_operativo", args=[self.operativo_id]),
            {
                "tipo_operativo": "chipeo",
                "fecha_hora": fecha_futura.strftime("%Y-%m-%dT%H:%M"),
                "sede_id": "sede-1",
                "cupos_perro": "15",
            },
        )

        self.assertRedirects(respuesta, reverse("listar_operativos"))
        actualizar.assert_called_once()
        self.assertEqual(actualizar.call_args.args[0], self.operativo_id)
        datos_actualizados = actualizar.call_args.args[1]
        self.assertEqual(datos_actualizados["tipoOperativo"], "chipeo")
        self.assertEqual(datos_actualizados["sedeId"], "sede-1")
        self.assertEqual(
            datos_actualizados["cuposPorEspecie"],
            [{"especieId": "perro", "total": 15}],
        )
        self.assertEqual(
            datos_actualizados["fechaHora"].utcoffset().total_seconds(),
            0,
        )


class OperativoDateValidationTests(TestCase):
    def test_formulario_rechaza_fecha_del_ano_uno(self):
        formulario = OperativoForm(
            {
                "tipo_operativo": "esterilizacion",
                "fecha_hora": "0001-01-01T00:00",
                "sede_id": "sede-1",
                "cupos_perro": "5",
            },
            sedes=[{"id": "sede-1", "nombre": "Sede Central"}],
            especies=[{"id": "perro", "nombre": "Perro"}],
        )

        self.assertFalse(formulario.is_valid())
        self.assertIn(
            "La fecha y hora del operativo debe ser futura.",
            formulario.errors["fecha_hora"],
        )

    def test_api_rechaza_fecha_del_ano_uno_al_crear(self):
        with (
            patch(
                "operativos.api_views.validar_sesion_nucleo",
                return_value={"perfil": "funcionario"},
            ),
            patch("operativos.api_views.guardar_operativo") as guardar,
        ):
            respuesta = self.client.post(
                reverse("api_crear_operativo"),
                data=json.dumps({
                    "tipoOperativo": "esterilizacion",
                    "fechaHora": "0001-01-01T00:00:00Z",
                    "sedeId": "sede-1",
                    "cuposPorEspecie": [
                        {"especieId": "perro", "total": 5}
                    ],
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer token-prueba",
            )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json()["error"]["codigo"],
            "FECHA_INVALIDA",
        )
        guardar.assert_not_called()

    def test_api_rechaza_fecha_del_ano_uno_al_actualizar(self):
        with (
            patch(
                "operativos.api_views.validar_sesion_nucleo",
                return_value={"perfil": "funcionario"},
            ),
            patch(
                "operativos.api_views.actualizar_operativo"
            ) as actualizar,
        ):
            respuesta = self.client.patch(
                reverse(
                    "api_actualizar_operativo",
                    args=["65a000000000000000000003"],
                ),
                data=json.dumps({
                    "fechaHora": "0001-01-01T00:00:00Z",
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer token-prueba",
            )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json()["error"]["codigo"],
            "FECHA_INVALIDA",
        )
        actualizar.assert_not_called()


class OperativoCapacityValidationTests(TestCase):
    def formulario(self, cupos_perro, cupos_gato):
        fecha_futura = timezone.localtime() + timedelta(days=30)
        return OperativoForm(
            {
                "tipo_operativo": "esterilizacion",
                "fecha_hora": fecha_futura.strftime("%Y-%m-%dT%H:%M"),
                "sede_id": "sede-1",
                "cupos_perro": str(cupos_perro),
                "cupos_gato": str(cupos_gato),
            },
            sedes=[{"id": "sede-1", "nombre": "Sede Central"}],
            especies=[
                {"id": "perro", "nombre": "Perro"},
                {"id": "gato", "nombre": "Gato"},
            ],
        )

    def test_formulario_rechaza_cero_cupos_para_todas_las_especies(self):
        formulario = self.formulario(0, 0)

        self.assertFalse(formulario.is_valid())
        self.assertIn(
            "Debe asignar al menos un cupo para alguna especie.",
            formulario.errors["cupos_perro"],
        )
        self.assertNotIn("__all__", formulario.errors)

    def test_formulario_permite_cero_cupos_para_una_especie(self):
        formulario = self.formulario(5, 0)

        self.assertTrue(formulario.is_valid(), formulario.errors)

    def test_api_rechaza_cero_cupos_para_todas_las_especies_al_crear(self):
        fecha_futura = (
            timezone.now() + timedelta(days=30)
        ).isoformat()
        with (
            patch(
                "operativos.api_views.validar_sesion_nucleo",
                return_value={"perfil": "funcionario"},
            ),
            patch(
                "operativos.api_views.obtener_sedes",
                return_value=[{"id": "sede-1", "nombre": "Sede Central"}],
            ),
            patch(
                "operativos.api_views.obtener_especies",
                return_value=[
                    {"id": "perro", "nombre": "Perro"},
                    {"id": "gato", "nombre": "Gato"},
                ],
            ),
            patch("operativos.api_views.guardar_operativo") as guardar,
        ):
            respuesta = self.client.post(
                reverse("api_crear_operativo"),
                data=json.dumps({
                    "tipoOperativo": "esterilizacion",
                    "fechaHora": fecha_futura,
                    "sedeId": "sede-1",
                    "cuposPorEspecie": [
                        {"especieId": "perro", "total": 0},
                        {"especieId": "gato", "total": 0},
                    ],
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer token-prueba",
            )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json()["error"]["codigo"],
            "CUPOS_INVALIDOS",
        )
        guardar.assert_not_called()

    def test_api_rechaza_cero_cupos_para_todas_las_especies_al_actualizar(self):
        with (
            patch(
                "operativos.api_views.validar_sesion_nucleo",
                return_value={"perfil": "funcionario"},
            ),
            patch(
                "operativos.api_views.obtener_sedes",
                return_value=[{"id": "sede-1", "nombre": "Sede Central"}],
            ),
            patch(
                "operativos.api_views.obtener_especies",
                return_value=[
                    {"id": "perro", "nombre": "Perro"},
                    {"id": "gato", "nombre": "Gato"},
                ],
            ),
            patch(
                "operativos.api_views.actualizar_operativo"
            ) as actualizar,
        ):
            respuesta = self.client.patch(
                reverse(
                    "api_actualizar_operativo",
                    args=["65a000000000000000000004"],
                ),
                data=json.dumps({
                    "cuposPorEspecie": [
                        {"especieId": "perro", "total": 0},
                        {"especieId": "gato", "total": 0},
                    ],
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer token-prueba",
            )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json()["error"]["codigo"],
            "CUPOS_INVALIDOS",
        )
        actualizar.assert_not_called()
