# Guía del gallo

El **gallo** es el agente que orquesta: prepara, encarga, revisa e integra. Las **gallinas** son los encargos a OpenCode. Esta guía explica cómo desarrollar con ellas.

No dice qué hay que producir ni en qué orden: eso es del método. Aquí se usa [miRUP](https://github.com/mmasias/mirup), y el gallo lee de su `protocolo-iteracion.md` la pausa arquitectónica, el patrón de delegabilidad, el espacio de gobierno y los pasos 7 (implementación) y 8 (pruebas). Las gallinas no leen miRUP: solo su encargo y los documentos que nombre.

Sale de un único ensayo, contado en la [discussion #53](https://github.com/mmasias/pyCorral/discussions/53). Lo que no funcione en el siguiente se corrige aquí.

## Quién hace qué

| Tarea | Quién | miRUP |
|---|---|---|
| Resolver contradicciones y huecos antes de empezar | Gallo o humano, según la región | Pausa |
| Base que arranca | Gallo | I1 |
| Código y pruebas de unidad | Gallina | I3, I4 |
| Decidir qué se prueba y qué basta para aceptarlo | Gallo | T1 |
| Pruebas de aceptación, sin ver el código | Otra gallina | T2, T3 |
| Integrar, ejecutar y decidir de quién es cada fallo | Gallo | I2, T4 |
| Visto bueno final | Humano | Milestone |

Que código y pruebas sean de gallinas distintas no lo exige miRUP. Se hace para que nadie corrija su propio examen. Tampoco es de miRUP adelantar T2 y T3: aquí las pruebas de aceptación se escriben a la vez que el código, a partir del mismo contrato, y se ejecutan al integrar.

## 1. Preparar

1. **Elige un ramillete,** no casos de uso sueltos. Dos gallinas a la vez no pueden escribir el mismo fichero.
2. **Comprueba que el proyecto arranca** y que sus pruebas se ejecutan. Si no, prepara tú la base mínima y anota lo que sea provisional.
3. **Compara los documentos entre sí:** requisito, análisis, diseño y diagramas. Busca lo que se contradice y lo que ninguno dice.
4. **Registra la pausa** en `corral-rup/{fase}/{iteracion}/pausa-implementacion.md`: solo las decisiones que has tenido que tomar, quién las propone y los defectos encontrados en disciplinas anteriores. Si no hay nada de eso, no se crea.
5. **Decide si hay que parar,** según la región que describe miRUP. Delegada: sigue. Banda: propón y sigue, pero nada se da por bueno sin confirmación humana. Retenida: para y pregunta. Si el proyecto no tiene historial o no sabes la región, pregunta.
6. **Escribe el contrato** en `corral-rup/{fase}/{iteracion}/implementacion/contrato.md`. Reúne en un solo sitio lo que las gallinas necesitan, ya sin contradicciones:
   - operaciones, entradas, salidas y errores;
   - reglas numeradas, y de dónde sale cada una: requisito, diseño o pausa;
   - textos literales, si alguien los va a comprobar;
   - firmas completas de las piezas que otra gallina vaya a usar o sustituir;
   - qué se prueba y qué basta para aceptarlo.

## 2. Encargar

**Una copia del proyecto por gallina,** hecha después de preparar la base y el contrato (`cp -a proyecto gallina-codigo`). La original no se toca hasta el cierre. Un worktree también sirve, pero solo si la base ya está en un commit: si no, saldría sin ella. La gallina no puede leer fuera de su directorio de trabajo, así que todo va dentro: encargo, documentos y entorno con las dependencias instaladas.

El encargo se guarda como `ENCARGO.md` en la raíz de su copia:

```markdown
[Qué hay que hacer, en una frase. Qué hace otra persona a la vez y no debe tocar.]

LEE, en este orden:
1. [El contrato]. Ya resuelve las contradicciones de los demás documentos: si discrepan, prevalece este.
2. [Documentos concretos, por su ruta]
3. [Un ejemplo de estilo dentro del proyecto]

ESCRIBE solo estos ficheros:
- [ruta]

NO instales nada, no modifiques otros ficheros y no hagas commits.
Si crees que hace falta, dilo al final.

PRUEBA: [orden exacta, y desde qué carpeta]

TERMINADO cuando [condición que se pueda comprobar]. Tienes 15 minutos como máximo.

RESPONDE en menos de 25 líneas: ficheros escritos, resultado de las pruebas,
qué has asumido y qué no has comprobado.
```

El `prompt` de `opencode_run_async` solo le dice que lea ese fichero y lo ejecute.

A la gallina de pruebas añádele que pruebe comportamiento observable, que cada prueba cite su regla y que, ante una regla ambigua, no la invente y lo diga.

La gallina recibe el contrato del becario y el `AGENTS.md` y el `CLAUDE.md` del proyecto, pero no tus normas personales (`~/.claude/CLAUDE.md`). Si alguna de estas importa, como las de seguridad, va en el contrato o en el encargo.

## 3. Vigilar

- **A los pocos segundos, consulta `opencode_done`.** Un error de preparación aparece enseguida. No supongas que sigue trabajando.
- `pendiente`: sigue. `error: ...`: lee la causa que lo acompaña. `listo: <ruta>`: ha terminado, no significa que esté bien.
- `error: superado el tiempo máximo...`: divide el encargo. Lo que ya haya escrito sigue en su copia.
- `opencode_cancel` detiene un encargo mal planteado; después responde `cancelado`.

## 4. Revisar e integrar

1. **Compara su copia con la original:** solo deben cambiar los ficheros del encargo.
2. **Lee el código** contra las reglas del contrato. Lo que la gallina dice haber comprobado es una pista, no una prueba.
3. **Integra en otra copia** de la original, con los ficheros de cada gallina, y ejecuta tú todas las pruebas.
4. **Comprueba que las pruebas detectan errores:** introduce varios a propósito, uno cada vez, y mira que alguna prueba falle.
5. **Prueba de verdad lo que las pruebas simulan,** por ejemplo dos peticiones a la vez.

## 5. Devolver

Antes de devolver nada, decide de quién es el fallo:

| Origen | Qué hacer |
|---|---|
| El contrato o el encargo | Corrígelo tú, y actualiza el contrato en la original y en todas las copias |
| El código | A la gallina de código |
| La prueba | A la gallina de pruebas |
| Requisitos, análisis o diseño | Anótalo para el cierre; no se arregla en silencio |

- La corrección va en `CORRECCION-1.md`, `CORRECCION-2.md`..., en la raíz de su copia, con el fallo concreto y los mismos límites.
- **Quien corrige el código no modifica las pruebas de aceptación.**
- **Si el mismo fallo vuelve, no insistas:** el diagnóstico estaba mal. Cámbialo una vez; si vuelve otra, decide el humano. Es la propuesta de la [discussion #44](https://github.com/mmasias/pyCorral/discussions/44), aún sin validar.

## 6. Cerrar

Lleva lo integrado a la original y entrega al humano lo que necesita para evaluar el milestone, en `corral-rup/{fase}/{iteracion}/cierre.md`:

- resultado de las pruebas y qué se comprobó aparte;
- decisiones provisionales que debe confirmar;
- defectos de requisitos, análisis o diseño;
- deuda conocida y lo que no se ha comprobado.

Los commits los hace el gallo, cuando el humano lo pida. Las gallinas, nunca.
