# Cuentas y acceso

Cómo se crea la primera cuenta, cómo entran las demás personas y cómo se recupera el acceso. Las amenazas que cubre cada medida están en [seguridad](security.md).

La app web todavía no tiene pantallas para estas funciones. La API ya las ofrece todas, y la consola permite crear el administrador y cambiar una contraseña.

## Primer arranque

Una instalación nueva no tiene cuentas ni una contraseña de fábrica. Hay dos formas de crear el primer administrador.

### Desde la consola

```bash
uv run --env-file .env python -m rigor.cli create-admin --name "Nombre" --email persona@example.org
```

El comando pide la contraseña sin mostrarla. No la acepta como argumento, porque quedaría en el historial de la consola. Si ya hay un administrador, termina con error.

### Con el código de configuración

Mientras no exista un administrador, la API escribe un código en la consola cada vez que arranca:

```
Rigor todavía no tiene administrador.
Código de configuración, válido hasta el próximo arranque: XXXX-XXXX-XXXX-XXXX-XXXX
```

`POST /auth/setup` crea el administrador con ese código, un nombre, un correo y una contraseña, y abre su sesión.

- El código sirve una vez y cambia en cada arranque. La base solo guarda su hash.
- Aparece en la consola, no en los registros en JSON. Si la salida de la consola se guarda en un archivo, el código queda ahí hasta que se use o se reinicie la API.
- Se exige siempre, sin importar desde qué dirección llegue la petición.
- Cuando existe un administrador, la ruta responde 404.

El motivo está en el [ADR-0018](adr/0018-codigo-de-configuracion.md).

## Contraseñas

- De 12 a 128 caracteres, con al menos 5 distintos. No se exigen mayúsculas, números ni símbolos.
- Se rechazan las contraseñas comunes, también con adornos (`Password2026!`) o repetidas, y las que coinciden con el correo. La comprobación usa una lista incluida en el proyecto y no consulta ningún servicio.
- Se guardan con Argon2id: 64 MiB de memoria, 3 pasadas y 4 hilos, el segundo perfil recomendado por el RFC 9106.

## Sesiones

| Regla | Valor por defecto | Variable |
|---|---|---|
| Caduca sin actividad | 24 horas | `SESSION_IDLE_HOURS` |
| Duración máxima, aunque se use | 14 días | `SESSION_MAX_DAYS` |

El token es aleatorio y viaja en la cookie `__Host-rigor_session`: `HttpOnly`, `Secure` y `SameSite=Strict`. La base solo guarda su hash. Cada inicio de sesión crea un token nuevo y anula el anterior de ese navegador.

Cada persona puede ver sus sesiones activas, con su dirección IP, navegador y última actividad, y cerrar una o todas las demás.

| Acción | Efecto en las sesiones |
|---|---|
| Cambiar la contraseña | Cierra todas menos la actual |
| Restablecer la contraseña | Cierra todas |
| Desactivar la cuenta | Cierra todas, y no reviven al reactivarla |
| Cambiar el rol | Ninguna se cierra; el rol nuevo se aplica en la siguiente petición |

### Direcciones y navegadores

Las cookies `Secure` exigen HTTPS. Chromium hace una excepción con `http://127.0.0.1`, comprobada con la API. Otros navegadores pueden no hacerla, en especial Safari, y entonces hace falta HTTPS también en el mismo equipo. Por la red local sin HTTPS no se puede iniciar sesión en ningún navegador.

La app y la API deben compartir sitio. En desarrollo, ambas se abren con `127.0.0.1`: mezclar `localhost` y `127.0.0.1` impide que la cookie llegue.

### Peticiones que modifican datos

Toda petición que no sea de lectura lleva la cabecera `X-CSRF-Token`. El token se obtiene en `GET /auth/csrf`. También lo incluyen `GET /auth/session` y las respuestas que abren una sesión. Cambia al entrar y al salir.

## Invitaciones

No hay registro abierto: solo entra quien recibe una invitación de un administrador.

1. El administrador indica un correo y un rol (`admin` o `member`).
2. La API devuelve un enlace de un solo uso, que vence en 7 días (`INVITATION_DAYS`).
3. El enlace se copia y se entrega por cualquier medio. Con SMTP configurado, además se envía por correo.
4. Quien lo abre elige su nombre y su contraseña, y queda con la sesión iniciada. También puede entrar con Google o GitHub, si están activos y el correo coincide.

El enlace solo se muestra al crearlo, porque la base guarda su hash. Si se pierde, regenerar la invitación da uno nuevo y anula el anterior. Una invitación sin usar se puede revocar. Hay una abierta por correo como máximo.

Si el correo no se puede enviar, la invitación se crea igual: la respuesta trae el enlace y `email_sent: false`.

## Administración de cuentas

Un administrador puede ver la lista de cuentas, cambiar su rol, desactivarlas, reactivarlas y generar enlaces de restablecimiento.

- Desactivar una cuenta conserva sus proyectos.
- Siempre queda al menos un administrador activo: el último no se puede desactivar ni pasar a miembro.
- Nadie puede desactivar su propia cuenta.
- Un administrador no ve los proyectos de otras personas ([ADR-0019](adr/0019-proyectos-privados-tambien-para-el-administrador.md)).

## Recuperar el acceso

| Situación | Solución |
|---|---|
| Una persona olvidó su contraseña | Un administrador genera un enlace de un solo uso, válido 24 horas (`PASSWORD_RESET_HOURS`) |
| El administrador perdió el acceso | Cambiar la contraseña desde la consola |
| La cuenta está bloqueada por intentos fallidos | Esperar, 15 minutos como máximo, o restablecer la contraseña |

```bash
uv run --env-file .env python -m rigor.cli reset-password --email persona@example.org
```

Generar otro enlace para la misma cuenta anula el anterior. Restablecer la contraseña no reactiva una cuenta desactivada.

## Correo

Es opcional. Se activa con `SMTP_HOST` y `SMTP_FROM`, y si el servidor lo pide, `SMTP_USERNAME` y `SMTP_PASSWORD`. La conexión siempre va cifrada, con STARTTLS (puerto 587) o TLS directo (`SMTP_SECURITY=tls`, normalmente en el puerto 465).

## Google y GitHub

Son opcionales y se activan por separado. Sin sus credenciales, el proveedor no aparece en `GET /auth/options`.

Entra quien tenga una cuenta o una invitación vigente con el mismo correo, siempre que el proveedor lo dé por verificado. Rigor guarda el identificador de la persona en el proveedor, nunca sus tokens. Cada cuenta admite una identidad por proveedor.

### Registrar la aplicación en Google

1. En [Google Cloud Console](https://console.cloud.google.com/), crear un proyecto y configurar la pantalla de consentimiento. Los permisos necesarios son `openid`, `email` y `profile`.
2. Crear un cliente de OAuth de tipo **aplicación web**.
3. En las URI de redireccionamiento autorizadas, añadir `{API_PUBLIC_URL}/auth/oauth/google/callback`. En local: `http://127.0.0.1:8000/auth/oauth/google/callback`.
4. Guardar el identificador y el secreto en `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`.

Mientras la aplicación esté en modo de prueba, Google solo admite a las personas añadidas como usuarios de prueba.

### Registrar la aplicación en GitHub

1. En GitHub, abrir **Settings → Developer settings → OAuth Apps** y crear una aplicación.
2. Como página principal, indicar `WEB_ORIGIN`.
3. Como dirección de regreso, `{API_PUBLIC_URL}/auth/oauth/github/callback`. En local: `http://127.0.0.1:8000/auth/oauth/github/callback`.
4. Generar un secreto y guardar ambos valores en `GITHUB_CLIENT_ID` y `GITHUB_CLIENT_SECRET`.

GitHub entrega el correo principal de la cuenta, que debe estar verificado.

### Si no se completa

La API devuelve a la persona a `{WEB_ORIGIN}/login?error=…`:

| Valor | Motivo |
|---|---|
| `not_invited` | No hay cuenta activa ni invitación vigente, o la cuenta ya tiene otra identidad de ese proveedor |
| `unverified_email` | El proveedor no da el correo por verificado |
| `failed` | Se canceló, pasaron más de 10 minutos o el proveedor no respondió bien |

## Acceso con un túnel

Un túnel de Cloudflare sin dominio propio recibe una dirección distinta en cada arranque. Eso afecta a tres cosas:

- **Google y GitHub no funcionan de forma estable**, porque exigen registrar de antemano una dirección de regreso fija. Hace falta un dominio propio; sin él, se entra con correo y contraseña.
- **`WEB_ORIGIN` debe actualizarse** con la dirección nueva y la API, reiniciarse. Si no, el navegador bloquea las peticiones.
- **Los enlaces entregados antes dejan de abrir**, porque apuntan a la dirección anterior. Regenerarlos da uno con la dirección vigente.

### Dirección IP del visitante

Detrás de un proxy, la API ve la dirección del proxy y no la del visitante. Cloudflare indica la real en `CF-Connecting-IP`, pero cualquiera puede escribir esa cabecera. Por eso solo se acepta si la conexión llega desde una dirección de `TRUSTED_PROXIES`; en otro caso se ignora. `X-Forwarded-For` nunca se usa.

`TRUSTED_PROXIES` debe contener solo el proxy que conecta directamente con la API. Ese proxy tiene que quitar la cabecera a lo que no llegue por el túnel.

La API se inicia con `python -m rigor.api`. Iniciarla con `uvicorn` directamente haría que confiara en cabeceras de proxy enviadas desde el propio equipo.

## Rutas

| Ruta | Quién | Para qué |
|---|---|---|
| `GET /auth/options` | Cualquiera | Saber si falta el primer administrador y qué proveedores hay |
| `GET /auth/csrf` | Cualquiera | Obtener el token CSRF |
| `POST /auth/setup` | Quien tenga el código | Crear el primer administrador |
| `POST /auth/login` | Cualquiera | Entrar con correo y contraseña |
| `POST /auth/invitations/lookup`, `/accept` | Quien tenga el enlace | Ver una invitación y aceptarla |
| `POST /auth/password-reset` | Quien tenga el enlace | Elegir una contraseña nueva |
| `POST /auth/oauth/{provider}`, `GET …/callback` | Cualquiera | Entrar con Google o GitHub |
| `GET /auth/session`, `POST /auth/logout` | Con sesión | Ver la sesión actual y salir |
| `GET /auth/sessions`, `DELETE /auth/sessions`, `DELETE /auth/sessions/{id}` | Con sesión | Ver las sesiones, cerrar las demás o cerrar una |
| `POST /auth/password` | Con sesión | Cambiar la contraseña |
| `GET /admin/users`, `PUT …/{id}/role`, `POST …/{id}/disable`, `/enable`, `/password-reset` | Administrador | Administrar cuentas |
| `GET /admin/invitations`, `POST /admin/invitations`, `POST …/{id}/regenerate`, `DELETE …/{id}` | Administrador | Administrar invitaciones |
