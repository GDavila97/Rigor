# ADR-0004: Backend hexagonal con pipeline por etapas

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Los modelos y los proveedores bibliográficos van a cambiar. Los análisis son largos y pueden interrumpirse.

## Decisión

Organizar el backend con puertos y adaptadores: el dominio y los casos de uso no conocen FastAPI, PostgreSQL ni PyTorch. El análisis es un pipeline de etapas pequeñas, idempotentes y reanudables, cada una con su punto de control.

## Alternativas consideradas

- **Capas clásicas.** Aíslan peor los modelos y los proveedores.
- **Microservicios.** Separan los componentes a costa de más servicios que operar.

## Consecuencias

- Cambiar un proveedor o un modelo solo afecta a su adaptador.
- Un análisis interrumpido continúa donde quedó.
- Se puede desarrollar sin GPU, con adaptadores de prueba.
- Hay más interfaces y archivos que en un diseño por capas.
