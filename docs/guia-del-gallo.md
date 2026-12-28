# Guía del gallo

El **gallo** es la sesión de Claude Code que orquesta: prepara, encarga, revisa e integra. Las **gallinas** son los encargos a OpenCode o a Vibe. Esta guía explica cómo desarrollar con ellas.

Las herramientas se nombran aquí con el prefijo `opencode_`; las de Vibe son iguales, con `vibe_`. Un encargo se consulta y se cancela con las del agente que lo lleva. Si tienes las dos, da el código a una y las pruebas de aceptación a la otra: así tampoco comparten modelo. No es obligatorio, y aún no se ha ensayado.

No dice qué hay que producir ni en qué orden: eso es del método. Aquí se usa [miRUP](https://github.com/mmasias/mirup), y el gallo lee de su `protocolo-iteracion.md` la pausa arquitectónica, el patrón de delegabilidad, el espacio de gobierno y los pasos 7 (implementación) y 8 (pruebas). Las gallinas no leen miRUP: solo su encargo y los documentos que nombre.

Sale de dos ensayos, contados en la [discussion #53](https://github.com/mmasias/pyCorral/discussions/53); el segundo lo llevó un gallo que solo tenía esta guía. Lo que no funcione en el siguiente se corrige aquí.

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

Todo lo de este apartado se hace en la original: base, pausa y contrato.

1. **Elige un ramillete,** no casos de uso sueltos. Dos gallinas a la vez no pueden escribir el mismo fichero.
2. **Comprueba que el proyecto arranca** y que sus pruebas se ejecutan. Si no, prepara tú la base. Llega hasta donde haga falta para que el ramillete se ejecute y se pruebe: tablas y piezas ajenas, sin su lógica, y marcadas como provisionales. Si parte de las pruebas ya fallaba, anota cuáles: esa es la línea de partida, y no debe empeorar.
3. **Compara los documentos entre sí:** requisito, análisis, diseño y diagramas, y también con el código que ya exista, incluido el cliente que vaya a usar lo que construyas. Busca lo que se contradice y lo que ninguno dice.
4. **Registra la pausa** en `corral-rup/{fase}/{iteracion}/pausa-implementacion.md`: solo las decisiones que has tenido que tomar, quién las propone y los defectos encontrados en disciplinas anteriores. Si no hay nada de eso, no se crea.
5. **Decide si hay que parar,** según la región que describe miRUP. Delegada: sigue. Banda: propón y sigue, pero nada se da por bueno sin confirmación humana. Retenida: para y pregunta. Sin historial, implementación y pruebas arrancan en banda, salvo que te digan otra cosa. Si tienes que preguntar, junta todas las preguntas en una sola tanda, después de comparar los documentos, cada una con tu recomendación.
6. **Escribe el contrato** en `corral-rup/{fase}/{iteracion}/implementacion/contrato.md`. Reúne en un solo sitio lo que las gallinas necesitan, ya sin contradicciones:
   - operaciones, entradas, salidas y errores;
   - reglas numeradas, y de dónde sale cada una: requisito, diseño o pausa;
   - textos literales, si alguien los va a comprobar;
   - firmas completas de las piezas que otra gallina vaya a usar o sustituir, y el módulo desde el que se importan;
   - qué se prueba y qué basta para aceptarlo.

## 2. Encargar

**Una copia del proyecto por gallina,** hecha después de preparar la base y el contrato (`cp -a proyecto gallina-codigo`). Desde ese momento, la original no se toca hasta el cierre, salvo para corregir el contrato. Un worktree no sirve: su `.git` está fuera de la carpeta y la gallina no lo ve. La gallina solo ve su directorio de trabajo, así que todo va dentro: encargo, documentos y entorno con las dependencias instaladas. Un entorno de Python copiado conserva las rutas del original: usa `.venv/bin/python -m pytest`, no `.venv/bin/pytest`.

**Cada encargo empieza en una carpeta nueva,** también las revisiones: créala vacía y copia solo lo que toca. Si quedan restos de otro encargo, la gallina los leerá como si fueran parte del suyo. La excepción es una corrección, que sigue en la copia de quien la escribió.

Los ficheros comunes, como el que monta la aplicación, los toca una sola gallina, y su encargo lo dice.

El encargo se guarda como `ENCARGO.md` en la raíz de su copia:

```markdown
[Qué hay que hacer, en una frase. Qué hace otra persona a la vez y no debe tocar.]

Tu carpeta de trabajo es [ruta absoluta de la copia]. Todas las rutas parten de ella.
No leas ni busques nada fuera: no lo verás, y el intento puede terminar el encargo sin acabar.
Ejecuta las órdenes desde ella, sin `cd` ni rutas con `../`: pueden tomarse por un intento de salir.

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

A la gallina de pruebas de aceptación le falta el código, así que sus pruebas no pueden pasar todavía. Su `PRUEBA` es ejecutar su fichero, y su `TERMINADO`, que se cargue sin errores, que cada regla tenga al menos una prueba y que los fallos se deban solo a lo que aún no existe. Añádele que pruebe comportamiento observable, que cada prueba cite su regla y que, ante una regla ambigua, no la invente y lo diga.

La gallina recibe el contrato del becario (`servers/opencode-config/AGENTS.md`), que solo la obliga a ella, y el `AGENTS.md` y el `CLAUDE.md` del proyecto (Vibe no carga este último: el contrato le pide que lo lea), pero no tus normas personales (`~/.claude/CLAUDE.md`). Si alguna de estas importa, como las de seguridad, va en el contrato o en el encargo.

## 3. Vigilar

- **A los pocos segundos, consulta `opencode_done`.** Un error de preparación aparece enseguida. No supongas que sigue trabajando.
- `pendiente`: sigue. `error: ...`: lee la causa que lo acompaña. Si es "terminó sin respuesta", busca `rejected` en el `log`: suele ser una orden que parecía salir de la carpeta. `listo: <ruta>`: ha terminado, no significa que esté bien, ni que la respuesta esté completa.
- **Para esperar sin preguntar continuamente,** deja en segundo plano una orden que acabe cuando aparezca el fichero `resultado` del encargo, y después consulta `opencode_done`:

  ```bash
  until [ -e ~/.local/share/corral/jobs/<job_id>/resultado ]; do sleep 2; done
  ```
- `error: superado el tiempo máximo...`: divide el encargo. Lo que ya haya escrito sigue en su copia.
- `opencode_cancel` detiene un encargo mal planteado; después responde `cancelado`.

## 4. Revisar e integrar

En Linux, el sistema impide que una gallina vea la copia de otra. Si el `log` del encargo dice "sin aislar", como en macOS, busca en él si la leyó: en ese caso, sus pruebas ya no son independientes.

1. **Compara su copia con la original:** solo deben cambiar los ficheros del encargo. Aparte quedan `ENCARGO.md`, las correcciones y lo que genera ejecutar las pruebas:

   ```bash
   diff -rq proyecto gallina-codigo -x .git -x .venv -x __pycache__ -x .pytest_cache -x ENCARGO.md -x 'CORRECCION-*.md'
   ```

2. **Lee el código** contra las reglas del contrato. Lo que la gallina dice haber comprobado es una pista, no una prueba.
3. **Integra en otra copia** de la original, con los ficheros de cada gallina, y ejecuta tú todas las pruebas.
4. **Comprueba que las pruebas detectan errores:** introduce al menos uno por regla, uno cada vez, y mira que falle la prueba de esa regla. Comprueba con `diff` que has cambiado solo lo que querías. Hazlo por separado con las de aceptación y las de unidad: juntas, unas tapan los huecos de las otras.
5. **Prueba de verdad lo que las pruebas simulan,** por ejemplo dos peticiones a la vez. Después quita la protección del código y repite: si tu comprobación no falla, no demuestra nada.

## 5. Devolver

Termina antes toda la revisión, para devolver en una sola vuelta los fallos y los casos que falten. Cuenta con una vuelta para las pruebas de aceptación: quien las escribe no puede ejecutarlas contra el código.

Decide de quién es cada fallo:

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

Conserva las copias de las gallinas y la de integración hasta el visto bueno; después, pregunta si se borran.

Los commits los hace el gallo, y solo cuando el humano lo pida. Las gallinas, nunca, aunque se les pida.
