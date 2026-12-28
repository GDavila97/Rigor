# Privacidad

**El texto del documento nunca sale del equipo donde se analiza.** Los modelos que lo leen corren en esa misma máquina.

Rigor está en desarrollo. Este documento es el compromiso que cada función debe cumplir. Hoy el proyecto extrae las citas y referencias de un documento, y todavía no consulta fuentes externas.

## Qué sale del equipo

Solo metadatos de las referencias, y solo para comprobar que existen y encontrar su texto:

| Dato | Para qué | A quién |
|---|---|---|
| DOI, título y autores de cada referencia | Comprobar que existe, comparar sus datos y detectar retracciones | Crossref, OpenAlex, arXiv, Semantic Scholar y OpenLibrary |
| DOI, título y autores de cada referencia | Encontrar una versión abierta y legal, o su resumen | OpenAlex, Unpaywall, arXiv, PubMed Central, CORE y repositorios institucionales |
| Correo de contacto de la instalación | Crossref lo pide para identificar a quien consulta | Crossref |

Las fuentes consultadas ven la dirección IP de la conexión, como cualquier sitio web.

Otras conexiones existen solo si se activan:

| Función | Qué sale |
|---|---|
| Clave gratuita de OpenAlex | La clave, junto con las consultas a OpenAlex |
| Zotero por Web API | La clave de solo lectura, enviada a zotero.org para leer la biblioteca de su titular |
| Entrada con Google o GitHub | La petición de inicio de sesión. El proveedor sabe quién entra y cuándo; devuelve su identificador, nombre y correo |
| Envío de enlaces por correo (SMTP) | El correo de la persona y su enlace de un solo uso, a través del servidor configurado |
| Reporte de errores con Sentry | El tipo de error y la parte del código donde ocurrió |
| Acceso remoto con Cloudflare Tunnel | El tráfico entre el navegador y la instalación, que pasa por Cloudflare |

El último caso merece atención: al abrir Rigor a través del túnel, lo que se ve en pantalla viaja por la red de Cloudflare. El túnel está apagado salvo que alguien lo encienda.

## Qué nunca sale

- El documento, completo o en partes.
- Las frases con citas, las afirmaciones y los pasajes que se comparan.
- Los PDF subidos o tomados de una biblioteca de Zotero.
- Los veredictos, las explicaciones, las notas y las correcciones.
- Los datos internos del modelo.

Rigor no envía nada de esto a servicios de inteligencia artificial, a fuentes bibliográficas ni a sistemas de monitoreo.

## Lectura del documento

La [extracción](extraction.md) ocurre en el propio equipo. Los PDF se envían a GROBID, que corre junto a la app: `GROBID_URL` solo admite direcciones locales o privadas, y sus consultas a servicios externos están desactivadas. GROBID recibe el archivo sin su nombre original y, con el Docker Compose incluido, solo lo guarda en memoria mientras lo lee.

El texto extraído se guarda en la carpeta del proyecto, y las frases con citas y la bibliografía, en la base de datos.

## Modo sin conexión

Desactiva toda consulta externa. El análisis usa entonces solo lo aportado: el documento, el archivo de referencias y los PDF.

## Datos de las cuentas

| Dato | Para qué | Cuándo se borra |
|---|---|---|
| Nombre, correo y rol | Identificar la cuenta | Con la cuenta |
| Hash de la contraseña | Comprobarla sin guardarla | Con la cuenta, o al cambiarla |
| Identificador en Google o GitHub | Reconocer a la persona. Sus tokens no se guardan | Con la cuenta |
| IP y navegador de cada sesión | Que la persona reconozca sus sesiones | Al cerrarla. Las caducadas, cuando alguien vuelve a entrar con contraseña |
| Correo de una invitación | Saber a quién se invitó | Con la cuenta de quien la creó |
| Intentos fallidos | Frenar a quien prueba contraseñas. El correo se guarda como un hash con clave | Tras 24 horas sin intentos, con el siguiente inicio de sesión |

Desactivar una cuenta no borra sus datos ni sus proyectos.

## Registros y errores

- Los registros guardan identificadores y cantidades, nunca texto de los documentos, correos, contraseñas ni enlaces. De un error guardan su tipo y dónde ocurrió, no su mensaje, porque podría citar el contenido.
- El registro de peticiones incluye la dirección IP de la conexión y la ruta, sin sus parámetros.
- Sentry está apagado por defecto y solo se activa con un DSN propio. Aun así, antes de enviar un error se eliminan el mensaje, las variables, los cuerpos de petición, las direcciones visitadas, los registros y las métricas. Pruebas automáticas lo comprueban en la API y en la web.

## Borrado

Borrar un análisis, una versión o un proyecto elimina sus filas, sus archivos, sus vectores y sus temporales. El borrado se confirma solo después de comprobar que no quedó nada. También se puede borrar todo el historial.

Las copias de seguridad hechas fuera de Rigor no entran en ese borrado.

## Cómo se comprueba

- Los procesos solo pueden conectarse a una lista de hosts permitidos.
- Una prueba automática analizará un documento con marcas únicas y fallará si alguna aparece en una petición saliente.
- Otra prueba creará, analizará y borrará un proyecto, y exigirá cero residuos en base, disco y registros.

Estas tres medidas se incorporan junto con las funciones que protegen. La decisión está en el [ADR-0014](adr/0014-hosts-permitidos-y-prueba-de-no-fuga.md).
