# ADR-0008: GROBID para PDF y lectores propios para DOCX y LaTeX

- **Estado:** Aceptada
- **Fecha:** 2026-12-25

## Contexto

Rigor necesita las citas del texto enlazadas con su referencia. Los documentos llegan en PDF, DOCX o LaTeX. Los DOCX escritos con Zotero o Mendeley llevan incrustados los datos de cada cita.

## Decisión

Usar GROBID para los PDF y escribir lectores propios para DOCX y LaTeX. El LaTeX se lee como texto: nunca se compila ni se ejecuta.

## Alternativas consideradas

- **Solo extracción de texto plano.** Pierde el enlace entre las citas y la bibliografía.

## Consecuencias

- GROBID enlaza citas y bibliografía, con un F1 reportado de 0.76 a 0.91.
- Los DOCX con citas incrustadas y el LaTeX con `.bib` dan datos más precisos que un PDF.
- La extracción de PDF puede fallar con formatos raros, así que el usuario confirma y corrige lo detectado antes de analizar.
- Hay tres lectores que mantener y un servicio más en Docker.
