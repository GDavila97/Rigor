# Seguridad

Qué amenazas se consideran, cómo se mitiga cada una y qué queda fuera. El uso de las cuentas está en [cuentas y acceso](auth.md), y los datos que salen del equipo, en [privacidad](privacy.md).

## Qué se protege y de quién

Rigor guarda documentos sin publicar y sus análisis. Corre en un equipo propio, y puede quedar al alcance de otras personas por la red local o por un túnel.

| Quién | Qué se supone |
|---|---|
| Visitante sin cuenta | Puede enviar cualquier petición a la API |
| Página web maliciosa | Puede lanzar peticiones desde el navegador de alguien con sesión |
| Persona con cuenta | Puede intentar llegar a proyectos ajenos o a la administración |
| Quien obtiene una copia de la base | Puede leer lo guardado y probar contraseñas sin límite |
| Quien administra el equipo | Es de confianza: tiene acceso a la base, al disco y a la configuración |

## Amenazas y medidas

### Acceso

| Amenaza | Medida |
|---|---|
| Alguien se adelanta a crear el primer administrador | Exige un código aleatorio que solo aparece en la consola del equipo ([ADR-0018](adr/0018-codigo-de-configuracion.md)) |
| Adivinar contraseñas de una cuenta | Bloqueo progresivo desde el quinto fallo: 1, 2, 4, 8 y 15 minutos. El intento se cuenta antes de comprobarlo, así que enviar varios a la vez no lo elude |
| Probar contraseñas en muchas cuentas | 30 peticiones por minuto y dirección IP en las rutas de acceso públicas (`AUTH_REQUESTS_PER_MINUTE`). En IPv6 cuenta la red `/64` completa |
| Falsear la dirección IP para eludir el límite | Las cabeceras de proxy solo se aceptan desde `TRUSTED_PROXIES` |
| Averiguar qué correos tienen cuenta | Mismo mensaje, mismo bloqueo y el mismo cálculo de contraseña, exista o no la cuenta |
| Contraseñas débiles | Mínimo de 12 caracteres y lista local de contraseñas comunes |
| Agotar la memoria con inicios de sesión | Cuatro cálculos de Argon2id a la vez como máximo |

### Sesiones y enlaces

| Amenaza | Medida |
|---|---|
| Robar la sesión con JavaScript inyectado | Cookie `HttpOnly`, inaccesible para la página |
| Interceptar la sesión en la red | Cookie `Secure` con prefijo `__Host-`, y HSTS cuando la conexión es HTTPS |
| Enviar peticiones desde otro sitio (CSRF) | Cookie `SameSite=Strict` y token en la cabecera `X-CSRF-Token`, ligado a la sesión |
| Leer respuestas desde otro sitio | CORS solo admite el origen de `WEB_ORIGIN` |
| Imponer una sesión conocida de antemano | Cada inicio de sesión genera un token nuevo |
| Aprovechar una sesión olvidada | Caduca por inactividad y tiene una duración máxima |
| Mantener el acceso tras un cambio de contraseña | Cambiarla cierra las demás sesiones y anula los enlaces pendientes |
| Reutilizar un enlace de invitación o restablecimiento | Un solo uso, también con dos peticiones simultáneas, y vencimiento |
| Que un enlace quede en el registro de un servidor | El token va después de `#`, que el navegador no envía |
| Usar los tokens de una copia de la base | Solo se guardan sus hashes |

### Google y GitHub

| Amenaza | Medida |
|---|---|
| Completar en un navegador el acceso iniciado en otro | `state` y PKCE, guardados en una cookie firmada que dura 10 minutos |
| Entrar con un correo que no es propio | Solo se admiten correos verificados por el proveedor |
| Crear cuentas sin permiso | Hace falta una cuenta o una invitación vigente |
| Tomar una cuenta con otra identidad del mismo correo | Cada cuenta admite una sola identidad por proveedor |
| Filtrar tokens del proveedor | Solo existen mientras se lee el perfil; nunca se guardan |

La cookie de este trámite es `SameSite=Lax` y no `Strict`, porque el regreso llega desde el sitio del proveedor. No da acceso a nada por sí sola.

### Datos de cada persona

| Amenaza | Medida |
|---|---|
| Abrir un proyecto ajeno | Toda consulta filtra por el propietario, que se toma de la sesión |
| Indicar otro propietario en la petición | `owner_id` se rechaza, igual que cualquier campo desconocido |
| Averiguar si un proyecto existe | Uno ajeno y uno inexistente responden lo mismo: 404 |
| Que un administrador lea documentos ajenos | Su rol no da acceso a proyectos ([ADR-0019](adr/0019-proyectos-privados-tambien-para-el-administrador.md)) |
| Usar funciones de administración sin serlo | El rol se lee de la cuenta en cada petición, así que retirarlo surte efecto al momento |

### Archivos subidos

Toda subida pasa por `application/uploads.py` antes de guardarse. La lectura posterior tiene sus propias [garantías](extraction.md#garantías-de-seguridad).

| Amenaza | Medida |
|---|---|
| Un archivo que no es lo que dice | Se comprueba su contenido, no su extensión |
| Archivos enormes | 50 MiB como máximo, y 10 MiB para un `.tex` o un `.bib`. La recepción se corta al superar el límite, y nada se recibe sin sesión |
| Peticiones JSON enormes | 1 MiB como máximo |
| ZIP bombs | Límites de archivos contenidos (2000), de tamaño descomprimido (300 MiB) y de compresión. Se cuenta lo que de verdad se descomprime, no lo que el archivo declara |
| Rutas que escapan de la carpeta | Se rechazan `..`, rutas absolutas y enlaces simbólicos, y los nombres en disco los genera la app |
| LaTeX que ejecuta órdenes o lee archivos del equipo | Se lee como texto, sin compilar. `\input` solo encuentra archivos del propio proyecto |
| DOCX con macros o contenido externo | No se abren |
| XML con entidades externas o expansivas | Se rechaza cualquier DTD |
| Documentos hechos para ocupar el worker sin fin | Límites de longitud, de profundidad y de cantidad de citas |
| Enviar el PDF a un servidor ajeno por error | `GROBID_URL` solo admite direcciones locales o privadas, y no se usan proxies del entorno |

### Respuestas y configuración

| Amenaza | Medida |
|---|---|
| Que el navegador ejecute o incruste una respuesta | CSP que no permite nada, `nosniff` y prohibición de marcos |
| Que quede contenido en la caché | `Cache-Control: no-store` en todas las respuestas |
| Que un error revele datos | Mensajes genéricos; el registro guarda el tipo de error y dónde ocurrió |
| Arrancar con una configuración insegura | Las variables se validan antes de iniciar, sin mostrar su valor |
| Exponer la documentación de la API | `/docs`, `/redoc` y `/openapi.json` están desactivados |

## Registro de eventos de seguridad

Se escriben en los registros en JSON, con `"logger": "rigor.security"`, aunque `LOG_LEVEL` pida solo advertencias. Llevan identificadores, nunca correos, contraseñas ni tokens.

| Tipo | Cuándo |
|---|---|
| `administrator_created`, `setup_code_rejected` | Se crea el primer administrador o se rechaza el código |
| `login_succeeded`, `login_failed`, `account_locked`, `logged_out` | Entradas, intentos fallidos, bloqueos y salidas |
| `sessions_closed` | Se cierra una sesión concreta o las demás |
| `password_changed`, `password_reset_created`, `password_reset_used` | Cambios de contraseña |
| `invitation_created`, `invitation_regenerated`, `invitation_revoked`, `invitation_used` | Vida de una invitación |
| `external_identity_linked`, `external_login_rejected` | Acceso con Google o GitHub |
| `role_changed`, `user_disabled`, `user_enabled` | Cambios en una cuenta; `actor_id` indica quién los hizo |

### Rotación

Docker Compose limita los registros de cada contenedor a 5 archivos de 10 MB (`max-file` y `max-size` en `infra/docker-compose.yml`). Al llenarse, se descarta el más antiguo. Un contenedor creado antes de este ajuste lo recibe la próxima vez que se ejecute `docker compose up -d`, que lo recrea sin tocar sus datos.

La API y los workers todavía se ejecutan fuera de Docker y escriben en la consola. Guardar y rotar esa salida depende de quien los inicie.

## Riesgos aceptados

- **Bloqueo provocado.** Quien conozca un correo puede fallar a propósito y bloquear el acceso con contraseña, hasta 15 minutos cada vez. Las sesiones abiertas siguen funcionando.
- **Límite por IP en memoria.** Se reinicia con la API y supone un solo proceso. A cambio, no guarda direcciones IP en la base.
- **Acceso al equipo.** Quien controle el equipo puede leer la base y los archivos. Rigor no los cifra: conviene activar el cifrado del disco.
- **Correo comprometido.** Quien controle el buzón de una persona invitada puede aceptar su invitación, y si Google o GitHub están activos, entrar en su cuenta.
- **Servicios sin autenticación.** GROBID y Ollama no la tienen. El puerto de GROBID se publica solo en el propio equipo. Si corre en otro, conviene llegar a él por un túnel SSH.
