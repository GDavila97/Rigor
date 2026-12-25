# ADR-0011: Sesiones propias con cookie httpOnly y OAuth por invitación

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

La app es local, pero el túnel puede exponerla a otras personas. Debe funcionar sin conexión y no dejar nada sensible en el navegador.

## Decisión

Usar sesiones propias: el token viaja en una cookie httpOnly y la base solo guarda su hash. Google y GitHub son opcionales y solo admiten correos invitados. No hay registro abierto.

## Alternativas consideradas

- **JWT en el navegador.** Deja credenciales al alcance de la página.
- **Proveedor externo de identidad.** No funciona sin conexión.

## Consecuencias

- El acceso con correo y contraseña funciona sin conexión.
- Una sesión se puede revocar desde la base.
- La seguridad de contraseñas, sesiones y CSRF es responsabilidad del proyecto.
- A través del túnel, Google y GitHub necesitan un dominio propio.
