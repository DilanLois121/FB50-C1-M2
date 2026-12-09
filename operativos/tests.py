from unittest.mock import patch

from bson import ObjectId
from django.test import TestCase
from django.urls import reverse


class LoginPageTests(TestCase):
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
