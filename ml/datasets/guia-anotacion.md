# Guía de anotación del conjunto de evaluación en español

**Versión 1.0** · Rigor

Esta guía define cómo se etiquetan los pares *afirmación–fragmento* que sirven para entrenar y evaluar el modelo de decisión de Rigor. El objetivo es que dos personas que lean la guía pongan la misma etiqueta al mismo par.

---

## 1. Qué se anota

Cada registro es un **par**:

- **Afirmación:** una idea, tal como aparece en un documento que cita, por ejemplo: "La retroalimentación inmediata mejora el rendimiento en matemáticas (Navarro, 2020)". Se anota sin el marcador de la cita.
- **Fragmento:** de 1 a 4 oraciones de la fuente citada, o de su resumen, que se evalúan contra la afirmación.

La pregunta que responde la etiqueta es siempre la misma:

> **¿Este fragmento, por sí solo, respalda lo que dice la afirmación?**

Se juzga **solo con el fragmento**. No se usa lo que el anotador sabe del tema ni lo que diría el resto del artículo. Si el fragmento no basta, eso también es una respuesta (ver `sin_conclusion`).

## 2. Las cinco etiquetas

| Etiqueta | Definición | Pregunta clave |
|---|---|---|
| `respalda` | El fragmento afirma o implica directamente **todos los elementos esenciales** de la afirmación | ¿Podría una persona escribir la afirmación usando solo este fragmento, sin exagerar? |
| `respalda_en_parte` | El fragmento respalda **algún** elemento esencial, pero otro **falta, se exagera o no coincide del todo** (alcance, magnitud, certeza, población, causalidad) | ¿Hay una parte confirmada y otra que el fragmento no sostiene? |
| `no_respalda` | El fragmento trata un tema **relacionado** pero **no sostiene ningún elemento esencial** de la afirmación, ni la contradice | ¿Habla de otra cosa, aunque se parezca? |
| `contradice` | El fragmento afirma **lo contrario** o un valor **incompatible** sobre lo mismo | ¿Si el fragmento es cierto, la afirmación tiene que ser falsa? |
| `sin_conclusion` | Con el fragmento **no se puede decidir**: es ambiguo, depende de algo que no está (una tabla, una figura, una definición), o la afirmación es demasiado vaga para evaluarla | ¿Haría falta información fuera del fragmento para decidir? |

### 2.1 Elementos esenciales

Antes de etiquetar, se identifican los **elementos esenciales** de la afirmación: lo que, si cambia, cambia lo que se está diciendo. Normalmente son:

1. **Quién o qué:** la población, el objeto de estudio o el fenómeno.
2. **Qué pasa:** el efecto, la relación o la propiedad.
3. **Cuánto:** magnitud, cifras, dirección (aumenta o disminuye).
4. **Con qué certeza:** "demuestra", "sugiere", "podría".
5. **En qué condiciones:** contexto, nivel educativo, país, periodo.

No todas las afirmaciones tienen los cinco. Los adornos de redacción ("cabe destacar que…") no son esenciales.

### 2.2 Árbol de decisión

```
1. ¿El fragmento permite decidir con lo que dice?
   └─ No → sin_conclusion
2. ¿El fragmento dice lo contrario o un valor incompatible sobre lo mismo?
   └─ Sí → contradice
3. ¿El fragmento sostiene algún elemento esencial?
   └─ No → no_respalda
4. ¿Sostiene TODOS los elementos esenciales, sin exagerar?
   ├─ Sí → respalda
   └─ No → respalda_en_parte
```

El orden importa: primero se descarta que no se pueda decidir, luego que contradiga, y al final se distingue entre respaldo total y parcial.

## 3. Reglas para casos frecuentes

### 3.1 Certeza

Cuando la afirmación es **más segura** que la fuente, el resultado es `respalda_en_parte`.
- Fuente: "los resultados *sugieren* una mejora". Afirmación: "se *demostró* una mejora".

Cuando la afirmación es **igual o menos segura**, la regla no aplica y se juzga lo demás.

### 3.2 Alcance y población

Generalizar más allá de lo que estudió la fuente es `respalda_en_parte`.
- Fuente: estudiantes de secundaria en una escuela. Afirmación: "en estudiantes de educación básica".

Si la población es **otra**, sin solaparse, el resultado es `no_respalda`.
- Fuente: adultos mayores. Afirmación: sobre niños.

### 3.3 Causalidad

Una fuente que reporta **asociación o correlación** frente a una afirmación que dice **"causa", "provoca" o "produce"** da `respalda_en_parte`.

### 3.4 Cifras

| Situación | Etiqueta |
|---|---|
| La cifra coincide, o difiere solo por redondeo razonable (23.6 % y "cerca de 24 %") | `respalda` |
| El rango de la afirmación se solapa con el de la fuente sin coincidir (afirmación de 20 a 30 %, fuente de 18 a 24 %) | `respalda_en_parte` |
| La dirección coincide pero la magnitud se exagera claramente (afirmación "duplica", fuente "aumenta 15 %") | `respalda_en_parte` |
| La dirección es opuesta (afirmación "aumenta", fuente "disminuye") | `contradice` |
| La magnitud es incompatible y sin solape (afirmación "más del 50 %", fuente "menos del 10 %") | `contradice` |
| La cifra está en una tabla o figura que el fragmento no muestra | `sin_conclusion` |

### 3.5 Afirmaciones compuestas

Lo ideal es que cada afirmación tenga una sola idea; la separación se hace antes de anotar. Si queda una compuesta (dos ideas unidas con "y"), se aplica la regla general: si el fragmento sostiene una parte y la otra no aparece, es `respalda_en_parte`. En `notas` se marca `compuesta`.

### 3.6 Idiomas distintos

La afirmación puede estar en español y el fragmento en inglés u otro idioma. Se juzga el **significado**, no las palabras. Una traducción fiel cuenta como respaldo.

### 3.7 Definiciones y términos

Si la afirmación usa un término con un significado distinto al de la fuente, por ejemplo "aprendizaje adaptativo" con otro sentido, se trata como alcance distinto: `respalda_en_parte` o `no_respalda`, según cuánto se aleje.

### 3.8 Citas de segunda mano

Si el fragmento dice "según X…" y la afirmación atribuye la idea a la fuente citada como hallazgo propio, la etiqueta se pone por el contenido y en `notas` se escribe `segunda_mano`.

### 3.9 Lo que no se anota en este conjunto

- **Citas textuales** (texto entre comillas): Rigor las verifica con otra regla, por coincidencia exacta.
- **Existencia de la referencia o sus datos** (autor, año): es otra parte de Rigor.
- **Calidad de la fuente:** no se juzga si el estudio está bien hecho, solo si dice lo que se afirma.

## 4. Registro

Los pares se registran en un archivo CSV en UTF-8, con una fila por par y estas columnas. La [equivalencia en inglés](../../docs/glossary.md#veredictos) de cada etiqueta está en el glosario.

| Columna | Contenido |
|---|---|
| `id` | Identificador único, como `es-0001` |
| `afirmacion` | Texto de la afirmación, sin el marcador de cita |
| `fragmento` | Texto del fragmento de la fuente |
| `idioma_afirmacion` / `idioma_fragmento` | Código ISO: `es`, `en`, `pt` |
| `etiqueta` | Una de las cinco, escrita exactamente como en esta guía |
| `justificacion` | Una oración: por qué esa etiqueta |
| `elemento_faltante` | En `respalda_en_parte`, qué elemento falta o se exagera (`certeza`, `alcance`, `magnitud`, `causalidad`, `poblacion`, `condiciones`, `otro`) |
| `confianza` | Seguridad del anotador: `1` dudosa, `2` razonable, `3` clara |
| `fuente_citante` | Referencia del documento que contiene la afirmación |
| `fuente_citada` | DOI o URL de la fuente del fragmento |
| `pagina` | Página del fragmento, si existe |
| `licencia_citante` / `licencia_citada` | Licencia de cada texto, por ejemplo `CC BY 4.0` |
| `origen` | `real` (cita auténtica), `pareado` (afirmación real con otro fragmento de la misma fuente), `perturbado` (afirmación modificada a propósito) o `traducido` |
| `anotador` | Identificador del anotador, como `A1` |
| `fecha` | AAAA-MM-DD |
| `notas` | Marcas libres: `compuesta`, `segunda_mano`, `duda_guia` |

## 5. Cómo conseguir los pares

### 5.1 Fuentes permitidas

Solo textos cuya licencia permita usarlos para investigación y, de preferencia, redistribuirlos:
- Tesis en repositorios institucionales con licencia Creative Commons.
- Artículos de acceso abierto con licencia CC BY o similar.
- Fuentes citadas con su texto completo o su resumen disponibles legalmente.

**No se usan** borradores ni documentos privados (tesis en revisión, trabajos de estudiantes) sin el consentimiento expreso de su autor. Se registra la licencia de cada texto.

### 5.2 Tipos de pares

| Origen | Cómo se obtiene | Para qué sirve |
|---|---|---|
| `real` | Una oración con cita en un documento y el fragmento más relevante de la fuente citada | Casos naturales; la mayoría de `respalda` y `respalda_en_parte` |
| `pareado` | La misma afirmación con un fragmento de la misma fuente que trata otra cosa | Casos difíciles de `no_respalda` |
| `perturbado` | Copia de una afirmación real modificada a propósito: se exagera la certeza, se amplía la población, se invierte la dirección o se cambia una cifra | Equilibrar `contradice` y `respalda_en_parte`, que escasean en citas reales |
| `traducido` | Afirmación en español frente a un fragmento en inglés (o viceversa) | Evaluar el respaldo entre idiomas |

Una afirmación perturbada nunca se presenta como cita auténtica, y su `origen` lo deja claro.

### 5.3 Distribución objetivo

Meta inicial de **400 pares**:

| Etiqueta | Proporción aproximada | Pares |
|---|---|---|
| `respalda` | 30 % | 120 |
| `respalda_en_parte` | 25 % | 100 |
| `no_respalda` | 20 % | 80 |
| `contradice` | 15 % | 60 |
| `sin_conclusion` | 10 % | 40 |

Además, **al menos un 30 %** de los pares debe ser entre idiomas, y deben cubrir **al menos 5 áreas** del conocimiento (educación, salud, ingeniería, ciencias sociales, ciencias naturales…).

## 6. Calidad

### 6.1 Piloto

1. Anotar los primeros **30 pares**.
2. Revisar los casos con `confianza` 1 o la nota `duda_guia`.
3. Si aparece un caso que la guía no resuelve, se agrega una regla, se sube la versión de la guía y se revisan los pares afectados.

### 6.2 Doble anotación

- Un **20 %** de los pares, elegido al azar y equilibrado por etiqueta, lo anota una segunda persona **sin ver** la primera etiqueta.
- Se calcula el acuerdo con **kappa de Cohen**. Meta: **0.60 o más**, lo que se considera acuerdo sustancial.
- Los desacuerdos se discuten, se fija una etiqueta final y, si la causa fue la guía, se ajusta la guía.
- Si no hay una segunda persona disponible, el mismo anotador repite la muestra **al menos dos semanas después** y sin ver sus etiquetas anteriores. Así se mide la consistencia propia. Es una medida más débil y debe reportarse como tal.

### 6.3 Separación de los datos

- Los pares se reparten en **entrenamiento, validación y prueba** (70/15/15 aproximadamente) **por documento citante**, nunca al azar por par. Así una misma fuente no queda en entrenamiento y en prueba a la vez.
- El conjunto de **prueba no se mira** mientras se ajusta el modelo.

## 7. Relación con otros conjuntos

| Conjunto | Equivalencia de etiquetas |
|---|---|
| SciFact | `SUPPORT` → `respalda`; `CONTRADICT` → `contradice`; sin evidencia → `no_respalda`. **No tiene `respalda_en_parte`**: esa etiqueta sale de este conjunto |
| NLI multilingüe del modelo base | `entailment` → `respalda`; `contradiction` → `contradice`; `neutral` → `no_respalda` |

## 8. Ejemplos

Los ejemplos de esta sección son **ilustrativos y ficticios**: sirven para entender las reglas, no forman parte del conjunto.

**1 · `respalda`**
- Afirmación: "La retroalimentación inmediata mejoró el rendimiento en álgebra de estudiantes de secundaria."
- Fragmento: "Students in the immediate-feedback group scored significantly higher on the algebra post-test than the control group (grade 8, n = 214)."
- Por qué: coinciden población (secundaria y grado 8), efecto (mejora) y tema (álgebra); el idioma distinto no importa.

**2 · `respalda_en_parte` (certeza)**
- Afirmación: "Se demostró que la gamificación aumenta la motivación."
- Fragmento: "Los resultados sugieren un posible aumento de la motivación en el grupo con gamificación, aunque las diferencias no fueron significativas."
- Por qué: el tema y la dirección coinciden, pero la afirmación es mucho más segura que la fuente. `elemento_faltante`: `certeza`.

**3 · `respalda_en_parte` (magnitud)**
- Afirmación: "Las mejoras fueron de entre 20 y 30 %."
- Fragmento: "…se observaron mejoras de 18 a 24 % en las evaluaciones finales."
- Por qué: los rangos se solapan sin coincidir. `elemento_faltante`: `magnitud`.

**4 · `respalda_en_parte` (alcance)**
- Afirmación: "Los tutores inteligentes son eficaces en la educación básica."
- Fragmento: "In a sample of three middle schools, the intelligent tutor improved outcomes."
- Por qué: tres escuelas de secundaria no sostienen una afirmación sobre toda la educación básica. `elemento_faltante`: `alcance`.

**5 · `no_respalda`**
- Afirmación: "La gamificación reduce el abandono escolar."
- Fragmento: "Gamified activities increased time on task during the semester."
- Por qué: es un tema relacionado (gamificación), pero el fragmento habla de tiempo en la tarea, no de abandono.

**6 · `contradice`**
- Afirmación: "El efecto de la gamificación se mantuvo después de seis meses."
- Fragmento: "The effect disappeared at the six-month follow-up."
- Por qué: si el fragmento es cierto, la afirmación es falsa.

**7 · `sin_conclusion`**
- Afirmación: "El grupo experimental superó al control en un 40 %."
- Fragmento: "Results by group are shown in Table 3."
- Por qué: la cifra está en una tabla que el fragmento no muestra.

**8 · `respalda_en_parte` (causalidad)**
- Afirmación: "El uso de plataformas adaptativas provoca mejores calificaciones."
- Fragmento: "Platform usage was positively correlated with final grades (r = .41)."
- Por qué: correlación no es causalidad. `elemento_faltante`: `causalidad`.

## 9. Ritmo de trabajo

- Un par toma de 2 a 5 minutos una vez que se tiene la fuente a la mano.
- Sesiones de **30 a 40 pares** como máximo, para no perder consistencia por cansancio.
- 400 pares son de 20 a 30 horas de trabajo: unas dos o tres semanas a ritmo constante.

## 10. Historial de cambios

| Versión | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-25 | Primera versión |
