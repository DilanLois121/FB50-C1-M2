import json
from datetime import datetime, timezone
from unittest.mock import patch

from bson import ObjectId
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from .services import ErrorInscripciones
from .views import (
    api_crear_inscripcion_web,
    api_mis_inscripciones_web,
    pagina_mis_inscripciones,
)


class InscripcionWebPageTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_pagina_muestra_formulario_y_operativos_disponibles(self):
        operativo_disponible = {
            "_id": ObjectId("65a000000000000000000001"),
            "tipoOperativo": "esterilizacion",
            "fechaHora": datetime(2026, 12, 20, tzinfo=timezone.utc),
            "cuposPorEspecie": [{"disponibles": 2}],
        }
        operativo_sin_cupos = {
            "_id": ObjectId("65a000000000000000000002"),
            "tipoOperativo": "chipeo",
            "fechaHora": datetime(2026, 12, 21, tzinfo=timezone.utc),
            "cuposPorEspecie": [{"disponibles": 0}],
        }

        for perfil in ("vecino", "comunitario"):
            with self.subTest(perfil=perfil):
                request = self.factory.get(reverse("mis_inscripciones"))
                request.session = {
                    "token_nucleo": "token-prueba",
                    "perfil_usuario": perfil,
                }

                with patch(
                    "inscripciones.views.listar_operativos",
                    return_value=(2, [
                        operativo_disponible,
                        operativo_sin_cupos,
                    ]),
                ) as listar:
                    respuesta = pagina_mis_inscripciones(request)

                contenido = respuesta.content.decode()
                listar.assert_called_once_with(page=1, limit=100)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(
                    "/api/operativos/mis-inscripciones/crear/",
                    contenido,
                )
                self.assertIn('name="operativoId"', contenido)
                self.assertIn('name="animalId"', contenido)
                self.assertIn('id="operative-details"', contenido)
                self.assertIn(
                    'detailsButton.textContent = "Ver detalle"',
                    contenido,
                )
                self.assertIn(
                    'value="65a000000000000000000001"',
                    contenido,
                )
                self.assertIn(
                    'value="65a000000000000000000002"',
                    contenido,
                )
                self.assertIn("disabled", contenido)
                self.assertNotIn('"token-prueba"', contenido)

    def test_error_al_listar_operativos_se_muestra_en_la_pagina(self):
        request = self.factory.get(reverse("mis_inscripciones"))
        request.session = {
            "token_nucleo": "token-prueba",
            "perfil_usuario": "comunitario",
        }

        with patch(
            "inscripciones.views.listar_operativos",
            side_effect=RuntimeError("MongoDB no disponible"),
        ):
            respuesta = pagina_mis_inscripciones(request)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            "No fue posible consultar los operativos disponibles.",
        )


class InscripcionWebCreateTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @staticmethod
    def crear_request(perfil):
        request = RequestFactory().post(
            reverse("api_crear_inscripcion_web"),
            data=json.dumps({
                "operativoId": "operativo-1",
                "animalId": "animal-1",
            }),
            content_type="application/json",
        )
        request.session = {
            "token_nucleo": "token-prueba",
            "rut_usuario": "12345678-9",
            "perfil_usuario": perfil,
        }
        return request

    def test_vecino_y_comunitario_pueden_enviar_solicitud_con_su_sesion(self):
        documento = {
            "_id": ObjectId("65a000000000000000000001"),
            "operativoId": "operativo-1",
            "animalId": "animal-1",
            "rutSolicitante": "12345678-9",
            "estado": "solicitada",
            "fechaCreacion": "2026-12-10T12:00:00Z",
        }

        for perfil in ("vecino", "comunitario"):
            with self.subTest(perfil=perfil):
                request = self.crear_request(perfil)
                with (
                    patch(
                        "inscripciones.views.validar_sesion_nucleo",
                        return_value={
                            "rut": "12345678-9",
                            "perfil": perfil,
                        },
                    ),
                    patch(
                        "inscripciones.views.crear_inscripcion",
                        return_value=documento,
                    ) as crear,
                ):
                    respuesta = api_crear_inscripcion_web(request)

                self.assertEqual(respuesta.status_code, 201)
                crear.assert_called_once_with(
                    operativo_id="operativo-1",
                    animal_id="animal-1",
                    rut_solicitante="12345678-9",
                    perfil=perfil,
                    token="token-prueba",
                )

    def test_restriccion_de_negocio_se_devuelve_al_usuario(self):
        request = self.crear_request("vecino")
        with (
            patch(
                "inscripciones.views.validar_sesion_nucleo",
                return_value={
                    "rut": "12345678-9",
                    "perfil": "vecino",
                },
            ),
            patch(
                "inscripciones.views.crear_inscripcion",
                side_effect=ErrorInscripciones(
                    "BLOQUEO_POR_INASISTENCIAS",
                    "El solicitante registra más de dos inasistencias.",
                    409,
                ),
            ) as crear,
        ):
            respuesta = api_crear_inscripcion_web(request)

        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(
            json.loads(respuesta.content)["error"]["codigo"],
            "BLOQUEO_POR_INASISTENCIAS",
        )
        crear.assert_called_once()

    def test_funcionario_no_puede_usar_el_endpoint_vecinal_de_creacion(self):
        request = self.crear_request("funcionario")
        with (
            patch(
                "inscripciones.views.validar_sesion_nucleo",
                return_value={
                    "rut": "12345678-9",
                    "perfil": "funcionario",
                },
            ),
            patch("inscripciones.views.crear_inscripcion") as crear,
        ):
            respuesta = api_crear_inscripcion_web(request)

        self.assertEqual(respuesta.status_code, 403)
        crear.assert_not_called()


class MisInscripcionesDetailsTests(SimpleTestCase):
    def test_api_incluye_detalle_del_operativo_asociado(self):
        request = RequestFactory().get(
            reverse("api_mis_inscripciones_web"),
        )
        request.session = {
            "token_nucleo": "token-prueba",
            "rut_usuario": "12345678-9",
            "perfil_usuario": "vecino",
        }
        inscripcion = {
            "_id": ObjectId("65a000000000000000000010"),
            "operativoId": "65a000000000000000000001",
            "animalId": "SIM-000009",
            "rutSolicitante": "12345678-9",
            "estado": "solicitada",
            "fechaCreacion": "2026-12-10T12:00:00Z",
        }
        operativo = {
            "tipoOperativo": "esterilizacion",
            "fechaHora": datetime(2026, 12, 20, 15, 30),
            "sedeId": "sede-central",
            "cerrado": False,
        }

        with (
            patch(
                "inscripciones.views.validar_sesion_nucleo",
                return_value={"rut": "12345678-9", "perfil": "vecino"},
            ),
            patch(
                "inscripciones.views.listar_inscripciones",
                return_value=(1, [inscripcion]),
            ),
            patch(
                "inscripciones.views.obtener_operativos_por_ids",
                return_value={inscripcion["operativoId"]: operativo},
            ) as obtener_operativos,
        ):
            respuesta = api_mis_inscripciones_web(request)

        self.assertEqual(respuesta.status_code, 200)
        datos = json.loads(respuesta.content)["datos"]
        self.assertEqual(
            datos[0]["operativo"],
            {
                "tipo": "esterilizacion",
                "fechaHora": "2026-12-20T15:30:00Z",
                "sede": "sede-central",
                "cerrado": False,
            },
        )
        obtener_operativos.assert_called_once_with(
            [inscripcion["operativoId"]],
        )
