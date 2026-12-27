# ADR-0019: El administrador no ve proyectos ajenos

- **Estado:** Aceptada
- **Fecha:** 2026-12-27

## Contexto

Una instalación puede tener varias cuentas, con documentos sin publicar en cada una. El rol de administrador existe para gestionar el acceso, y eso no exige leer esos documentos.

## Decisión

Cada persona ve solo sus proyectos, también quien administra. El propietario se toma siempre de la sesión y nunca de la petición. Un proyecto ajeno responde 404, igual que uno inexistente.

El administrador gestiona cuentas e invitaciones. Desactivar una cuenta conserva sus proyectos, y nadie más puede abrirlos.

## Alternativas consideradas

- **Acceso total del administrador.** Facilita el soporte, pero expone documentos sin que su autor lo sepa.
- **Acceso con aviso y registro.** Es más transparente, pero añade permisos y pantallas que hoy nadie necesita.
- **Responder 403 en los proyectos ajenos.** Confirma que existen.

## Consecuencias

- La regla se aplica en las consultas, no en la interfaz, y las pruebas la comprueban con un administrador.
- Los proyectos de una cuenta desactivada solo se recuperan reactivándola.
- No protege frente a quien controla el equipo, que puede leer la base y el disco directamente. Un administrador también puede generar un enlace de restablecimiento y entrar en una cuenta ajena; queda registrado, y su titular lo nota porque su contraseña deja de servir.
- Compartir proyectos exigiría un permiso explícito y un ADR nuevo.
