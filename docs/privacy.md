# Privacidad

**El texto del documento nunca sale del equipo donde se analiza.** Los modelos que lo leen corren en esa misma máquina.

Rigor está en desarrollo. Este documento es el compromiso que cada función debe cumplir. Hoy el proyecto todavía no procesa documentos ni consulta fuentes externas.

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
| Entrada con Google o GitHub | Los datos del inicio de sesión con ese proveedor |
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

## Modo sin conexión

Desactiva toda consulta externa. El análisis usa entonces solo lo aportado: el documento, el archivo de referencias y los PDF.

## Registros y errores

- Los registros guardan identificadores, nunca texto de los documentos. De un error guardan su tipo y dónde ocurrió, no su mensaje, porque podría citar el contenido.
- Sentry está apagado por defecto y solo se activa con un DSN propio. Aun así, antes de enviar un error se eliminan el mensaje, las variables, los cuerpos de petición, las direcciones visitadas, los registros y las métricas. Pruebas automáticas lo comprueban en la API y en la web.

## Borrado

Borrar un análisis, una versión o un proyecto elimina sus filas, sus archivos, sus vectores y sus temporales. El borrado se confirma solo después de comprobar que no quedó nada. También se puede borrar todo el historial.

Las copias de seguridad hechas fuera de Rigor no entran en ese borrado.

## Cómo se comprueba

- Los procesos solo pueden conectarse a una lista de hosts permitidos.
- Una prueba automática analizará un documento con marcas únicas y fallará si alguna aparece en una petición saliente.
- Otra prueba creará, analizará y borrará un proyecto, y exigirá cero residuos en base, disco y registros.

Estas tres medidas se incorporan junto con las funciones que protegen. La decisión está en el [ADR-0014](adr/0014-hosts-permitidos-y-prueba-de-no-fuga.md).
