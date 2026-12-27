# ADR-0018: Código de configuración para el primer administrador

- **Estado:** Aceptada
- **Fecha:** 2026-12-27

## Contexto

Una instalación nueva no tiene cuentas, y la primera debe ser de administrador. Si la ruta que la crea estuviera abierta, cualquiera que alcanzara la API antes podría quedarse con la instalación.

Limitarla a peticiones del propio equipo no basta: detrás de un proxy o de un túnel, todas parecen venir de él.

## Decisión

Mientras no haya un administrador, la API genera un código aleatorio en cada arranque y lo escribe solo en la consola. La base guarda su hash. Crear el administrador exige ese código, que se borra al usarlo. Con un administrador, la ruta responde 404.

Un comando de consola ofrece lo mismo sin código, porque quien lo ejecuta ya controla el equipo.

## Alternativas consideradas

- **Aceptar solo peticiones locales.** Depende de la dirección IP, que un proxy oculta.
- **Usuario y contraseña de fábrica.** Suelen quedarse sin cambiar.
- **Contraseña inicial en una variable de entorno.** Deja una credencial escrita en un archivo.

## Consecuencias

- Tener acceso a la consola demuestra que se controla la instalación.
- Reiniciar la API invalida el código anterior.
- Si la salida de la consola se guarda, contiene un código que deja de servir al usarlo o al reiniciar.
- La API consulta la base al arrancar: no inicia si no puede conectarse o si faltan migraciones.
