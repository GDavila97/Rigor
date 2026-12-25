# ADR-0013: Logs estructurados y Sentry opcional

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Hace falta diagnosticar errores, pero Sentry es un servicio externo y Rigor promete privacidad.

## Decisión

Registrar logs estructurados con structlog. Sentry está apagado por defecto y solo se activa con un DSN, sin datos personales ni contenido.

## Alternativas consideradas

- **Sentry siempre activo.** Enviaría errores a un servicio externo sin que el usuario lo haya decidido.

## Consecuencias

- Quien instala Rigor decide si envía errores.
- Los eventos pasan por una lista de campos permitidos: solo salen el tipo de error y dónde ocurrió. El mensaje se descarta porque podría contener texto del documento.
- Diagnosticar es más difícil, porque los reportes llevan poco contexto.
- Sin Sentry, los errores solo se ven en los logs locales.
