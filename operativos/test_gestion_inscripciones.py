from unittest.mock import patch

from bson import ObjectId
from django.test import TestCase
from django.urls import reverse


class GestionInscripcionesTests(TestCase):
    def setUp(self):
        session = self.client.session
        session["token_nucleo"] = "token-funcionario"
        session.save()

    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={
            "rut": "12345678-9",
            "perfil": "funcionario",
        },
    )
    @patch("operativos.views.db")
    def test_lista_solicitadas_y_confirmadas_con_sede(self, mock_db, _validar):
        operativo_id = ObjectId("65a000000000000000000001")
        inscripciones = [
            {
                "_id": ObjectId("65a000000000000000000011"),
                "operativoId": str(operativo_id),
                "animalId": "animal-solicitado",
                "rutSolicitante": "11111111-1",
                "estado": "solicitada",
            },
            {
                "_id": ObjectId("65a000000000000000000012"),
                "operativoId": str(operativo_id),
                "animalId": "animal-confirmado",
                "rutSolicitante": "22222222-2",
                "estado": "confirmada",
            },
        ]
        mock_db["inscripciones"].find.return_value = inscripciones
        mock_db["operativos"].find_one.return_value = {
            "tipoOperativo": "esterilizacion",
            "sedeId": "sede-central",
        }

        respuesta = self.client.get(reverse("gestionar_inscripciones"))

        self.assertEqual(respuesta.status_code, 200)
        mock_db["inscripciones"].find.assert_called_once_with({
            "estado": {"$in": ["solicitada", "confirmada"]},
        })
        self.assertContains(respuesta, "animal-solicitado")
        self.assertContains(respuesta, "animal-confirmado")
        self.assertContains(respuesta, "sede-central")
        self.assertContains(respuesta, "value=\"confirmada\"")
        self.assertContains(respuesta, "value=\"cancelada\"")

    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={
            "rut": "12345678-9",
            "perfil": "funcionario",
        },
    )
    @patch("operativos.views.db")
    @patch("operativos.views.cambiar_estado_inscripcion")
    def test_funcionario_puede_confirmar_o_cancelar(
        self,
        cambiar_estado,
        _db,
        _validar,
    ):
        for accion in ("confirmada", "cancelada"):
            with self.subTest(accion=accion):
                cambiar_estado.reset_mock()
                inscripcion_id = "65a000000000000000000011"
                respuesta = self.client.post(
                    reverse("gestionar_inscripciones"),
                    {
                        "inscripcion_id": inscripcion_id,
                        "accion": accion,
                    },
                )

                self.assertEqual(respuesta.status_code, 302)
                self.assertEqual(
                    respuesta.url,
                    reverse("gestionar_inscripciones"),
                )
                cambiar_estado.assert_called_once_with(
                    inscripcion_id,
                    accion,
                    {
                        "rut": "12345678-9",
                        "perfil": "funcionario",
                    },
                    "funcionario",
                    "token-funcionario",
                )

    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={
            "rut": "12345678-9",
            "perfil": "funcionario",
        },
    )
    @patch("operativos.views.db")
    @patch("operativos.views.cambiar_estado_inscripcion")
    def test_accion_desconocida_no_modifica_la_inscripcion(
        self,
        cambiar_estado,
        _db,
        _validar,
    ):
        respuesta = self.client.post(
            reverse("gestionar_inscripciones"),
            {
                "inscripcion_id": "65a000000000000000000011",
                "accion": "atendida",
            },
        )

        self.assertEqual(respuesta.status_code, 302)
        cambiar_estado.assert_not_called()

    @patch(
        "operativos.views.validar_sesion_nucleo",
        return_value={
            "rut": "12345678-9",
            "perfil": "vecino",
        },
    )
    @patch("operativos.views.db")
    @patch("operativos.views.cambiar_estado_inscripcion")
    def test_perfil_vecino_no_puede_gestionar_solicitudes(
        self,
        cambiar_estado,
        _db,
        _validar,
    ):
        respuesta = self.client.post(
            reverse("gestionar_inscripciones"),
            {
                "inscripcion_id": "65a000000000000000000011",
                "accion": "cancelada",
            },
        )

        self.assertRedirects(respuesta, reverse("iniciar_sesion"))
        cambiar_estado.assert_not_called()
