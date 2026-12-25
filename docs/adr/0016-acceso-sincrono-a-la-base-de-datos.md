# ADR-0016: Acceso síncrono a la base de datos

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Los puertos, los repositorios y los casos de uso necesitan un solo modo de acceso a PostgreSQL. FastAPI, SQLAlchemy y Procrastinate admiten los dos. Rigor es una app local con pocos usuarios, y su trabajo pesado son modelos en PyTorch, que bloquean el hilo donde corren.

## Decisión

Usar acceso síncrono, con SQLAlchemy y psycopg, en todo el backend. FastAPI ejecuta las rutas síncronas en un grupo de hilos, y Procrastinate hace lo mismo con las tareas. La ruta de progreso en vivo (SSE) podrá ser asíncrona sin cambiar el resto.

## Alternativas consideradas

- **Acceso asíncrono.** Admite más conexiones simultáneas y encaja directamente con SSE. A cambio complica los puertos, los repositorios y las pruebas, y el trabajo de los modelos seguiría necesitando hilos.

## Consecuencias

- El código y las pruebas son más simples, y los casos de uso se comparten entre la API y los workers.
- El número de peticiones simultáneas está limitado por el grupo de hilos y el de conexiones, suficientes para una instalación local.
- Una ruta asíncrona no debe llamar directamente a un caso de uso, porque detendría a las demás.
