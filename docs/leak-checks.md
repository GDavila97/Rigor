# Revisión de fugas

El repositorio es público, así que nada de lo que se sube puede contener secretos ni datos personales. [gitleaks](https://github.com/gitleaks/gitleaks) lo revisa con las reglas de `.gitleaks.toml`.

## Qué revisa

| Regla | Qué detecta |
|---|---|
| Reglas incluidas en gitleaks | Claves de API, tokens, llaves privadas y otras credenciales |
| `ruta-personal` | Rutas de carpetas personales en macOS, Linux y Windows |
| `ip-privada` | Direcciones de redes privadas: `10.x.x.x`, `172.16.x.x` a `172.31.x.x` y `192.168.x.x` |

La dirección `127.0.0.1` está permitida. La revisión no detecta nombres, correos ni otros datos personales en texto libre: eso depende de leer los cambios antes de subirlos.

## Cómo ejecutarla

1. Instalar gitleaks 8.30.1, la versión que usa el CI. En macOS, `brew install gitleaks`; en otros sistemas, desde sus [versiones publicadas](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1).
2. Preparar los cambios con `git add`.
3. Ejecutar desde cualquier carpeta del repositorio:

```bash
scripts/check-leaks.sh
```

El script revisa los cambios preparados y todo el historial. Termina con error si encuentra algo, y muestra el archivo y la línea sin revelar el valor. Los archivos sin preparar no se revisan. En Windows se ejecuta con Git Bash.

Para que se ejecute solo antes de cada commit:

```bash
ln -s ../../scripts/check-leaks.sh .git/hooks/pre-commit
```

El CI ejecuta el mismo script sobre el historial completo en cada push a `main`.

## Si encuentra algo

- **Antes del commit:** quitar el dato y volver a preparar los cambios.
- **En un commit sin subir:** corregir ese commit antes del push. Otro commit que borre el dato no basta, porque queda en el historial.
- **En un commit ya subido:** dar el dato por expuesto. Si es una credencial, revocarla de inmediato. Reescribir el historial se decide aparte, porque afecta a todas las copias.
- **Falso positivo:** añadir una excepción concreta en `.gitleaks.toml`, con su motivo. Nunca desactivar una regla completa.
