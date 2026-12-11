# Módulo 2: Operativos de Esterilización y Chipeo

Sistema municipal de tenencia responsable de mascotas (TI3043 · ES4). Aplicación web y API REST en Django conectada al Núcleo común, al Módulo 1 simulado y a MongoDB Atlas.

## Stack tecnológico

- **Lenguaje y framework:** Python + Django 5.2.19
- **Base de datos:** MongoDB Atlas (PyMongo 4.20.1)
- **Interfaz:** Django Templates + HTML/CSS/JavaScript
- **Despliegue:** Render + Gunicorn + WhiteNoise

## Ejecución local

1. Clonar el repositorio y entrar al directorio:
   ```bash
   git clone https://github.com/DilanLois121/FB50-C1-M2.git
   cd FB50-C1-M2
   ```
2. Crear y activar un entorno virtual:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # Linux / macOS:
   source .venv/bin/activate
   ```
3. Instalar dependencias:
   ```bash
   pip install -r requirements.txt
   ```
4. Crear el archivo `.env` en la raíz del proyecto (sin subir claves al repositorio):
   ```env
   MONGO_URI=<tu_uri_de_mongodb_atlas>
   MONGO_DB_NAME=tr_operativos
   NUCLEO_BASE_URL=https://nucleo-tr.onrender.com
   M1_BASE_URL=https://nucleo-tr.onrender.com
   ```
5. Preparar la base local de sesiones y levantar el servidor:
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```
6. Abrir `http://127.0.0.1:8000/login/`.

## Usuarios de prueba del Núcleo

Todos los usuarios publicados en el Núcleo (`https://nucleo-tr.onrender.com`) usan la clave común `tenencia2026`:

| Perfil | RUT de prueba | Uso en el módulo |
|---|---|---|
| `vecino` | `11111111-1` | Solicitar inscripciones (`HU-02`) y consultar estado propio en `/mis-inscripciones/` (`HU-06`) |
| `comunitario` | `13333333-9` | Solicitar inscripciones (`HU-02`) y consultar estado propio en `/mis-inscripciones/` (`HU-06`) |
| `funcionario` | `17777777-3` | Crear/listar/editar operativos (`HU-01`), confirmar/cancelar inscripciones (`HU-03`) y consultar cuidados sin detalle quirúrgico (`HU-05`) |
| `jefatura` | `19999999-0` | Crear, listar y actualizar operativos (`HU-01`) |
| `veterinario` | `15555555-6` | Registrar atenciones, microchip, cierre de operativos (`HU-04`) y cuidados postoperatorios (`HU-05`) |

## Historias del módulo

| ID | Historia | Responsable | Estado |
|---|---|---|---|
| `HU-01` | Como funcionario o jefatura quiero crear, listar y actualizar operativos por sede y cupos para planificar la disponibilidad de atención a la comunidad. | `yamill22` | Funciona |
| `HU-02` | Como vecino o comunitario quiero solicitar inscripción a un operativo con cupos disponibles para asegurar la atención de mi mascota. | `JJBars23` | Funciona |
| `HU-03` | Como funcionario quiero confirmar o cancelar las solicitudes de inscripción previas al operativo para mantener el control real de los cupos disponibles. | `JJBars23` | Funciona |
| `HU-04` | Como veterinario quiero registrar la esterilización y el chipeo el día del operativo y cerrarlo con inasistencias para actualizar el estado y cumplir la normativa. | `GTAPIA14` | Funciona |
| `HU-05` | Como veterinario quiero registrar las indicaciones de cuidado y control postoperatorio inmutables para proveer un seguimiento médico formal. | `juanssAC` | Funciona |
| `HU-06` | Como vecino o comunitario quiero consultar el estado de las inscripciones y procedimientos de mis animales mediante un listado paginado y filtrable para verificar su avance oficial. | `DilanLois121` | Funciona |

## Despliegue y entrega 

- **Prototipo en línea:** https://fb50-c1-m2.onrender.com/login/
- **Repositorio:** https://github.com/DilanLois121/FB50-C1-M2
- **SHA del commit mostrado en el video:** 73afa1f39dbc9cd496211e1219f7cbd22a5fcf1a
- **Video demo (máx. 4 min):** https://www.youtube.com/watch?v=5Df6ye-ULl8
- **Diapositivas de presentación:** https://inacapmailcl-my.sharepoint.com/:p:/g/personal/yamil_nayen_inacapmail_cl/IQAepajA5jEFQ7ug2sC9nNrHAT4B0SRHGBHu5LHZiEDJLeI?e=Dcgv5g

## Nota Complementaria

A peticion de las instrucciones de la ES4 no se subieron credenciales como la URI de la bbdd de Mongo Atlas, por lo cual, si se desea probar las funcionalidades del modulo, se debe utilizar la app desplegada en Render
