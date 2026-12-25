# Privacidad

**El texto de tu documento nunca sale de tu equipo.** Los modelos que lo leen corren en tu propia máquina.

Rigor está en desarrollo. Este documento es el compromiso que cada función debe cumplir. Hoy el proyecto todavía no procesa documentos ni consulta fuentes externas.

## Qué sale del equipo

Solo metadatos de las referencias, y solo para comprobar que existen y encontrar su texto:

| Dato | Para qué | A quién |
|---|---|---|
| DOI, título y autores de cada referencia | Comprobar que existe, comparar sus datos y detectar retracciones | Crossref, OpenAlex, arXiv, Semantic Scholar y OpenLibrary |
| DOI, título y autores de cada referencia | Encontrar una versión abierta y legal, o su resumen | OpenAlex, Unpaywall, arXiv, PubMed Central, CORE y repositorios institucionales |
| Correo de contacto de la instalación | Crossref lo pide para identificar a quien consulta | Crossref |

Las fuentes que consultas ven la dirección IP de tu conexión, como cualquier sitio web.

Hay además conexiones que solo existen si las activas:

| Función | Qué sale |
|---|---|
| Clave gratuita de OpenAlex | La clave, junto con las consultas a OpenAlex |
| Zotero por Web API | Tu clave de solo lectura, enviada a zotero.org para leer tu propia biblioteca |
| Entrada con Google o GitHub | Los datos del inicio de sesión con ese proveedor |
| Reporte de errores con Sentry | El tipo de error y la parte del código donde ocurrió |
| Acceso remoto con Cloudflare Tunnel | El tráfico entre tu navegador y tu instalación, que pasa por Cloudflare |

El último caso merece atención: si abres Rigor a través del túnel, lo que ves en pantalla viaja por la red de Cloudflare. El túnel está apagado salvo que lo enciendas.

## Qué nunca sale

- El documento, completo o en partes.
- Las frases con citas, las afirmaciones y los fragmentos que se comparan.
- Los PDF que subes o que vienen de tu biblioteca de Zotero.
- Los veredictos, las explicaciones, tus notas y tus correcciones.
- Los datos internos del modelo.

Rigor no envía nada de esto a servicios de inteligencia artificial, a fuentes bibliográficas ni a sistemas de monitoreo.

## Modo sin conexión

Desactiva toda consulta externa. El análisis usa entonces solo lo que aportes: el documento, tu archivo de referencias y tus PDF.

## Registros y errores

- Los logs guardan identificadores, nunca texto de los documentos.
- Sentry está apagado por defecto y solo se activa con un DSN propio. Aun así, Rigor elimina antes de enviar el mensaje del error, las variables, los cuerpos de petición, las direcciones visitadas, los logs y las métricas. Pruebas automáticas lo comprueban en la API y en la web.

## Borrado

Borrar un análisis, una versión o un proyecto elimina sus filas, sus archivos, sus vectores y sus temporales. Rigor comprueba que no quede nada antes de confirmarlo. También se puede borrar todo el historial.

Las copias de seguridad que hagas por tu cuenta quedan fuera de ese borrado.

## Cómo se comprueba

- Los procesos solo pueden conectarse a una lista de hosts permitidos.
- Una prueba automática analizará un documento con marcas únicas y fallará si alguna aparece en una petición saliente.
- Otra prueba creará, analizará y borrará un proyecto, y exigirá cero residuos en base, disco y logs.

Estas tres medidas se incorporan junto con las funciones que protegen. La decisión está en el [ADR-0014](adr/0014-hosts-permitidos-y-prueba-de-no-fuga.md).
