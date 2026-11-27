"""Motor de workflow tipo BPM (dominio puro, sin BD).

Un workflow es un grafo dirigido de pasos. Cada paso:

- se asigna a un actor: un rol (cola compartida), un usuario o quien inició
  el proceso;
- tiene un SLA en horas (fecha de vencimiento de la tarea);
- ofrece acciones (aprobar, rechazar, devolver, completar…). Cada acción lleva
  a otro paso o al fin (``__fin__``) y puede fijar el resultado del documento
  asociado (``aprobado`` / ``rechazado``).

Al iniciar un proceso se guarda una *copia* de la definición en la instancia,
así editar el workflow no rompe los procesos en curso.
"""

from __future__ import annotations

import re
from collections import deque
from typing import Any

END = "__fin__"
KEY_RE = re.compile(r"^[a-z0-9_]{1,64}$")
STEP_TYPES = {"revision", "aprobacion", "tarea"}
ASSIGNMENT_TYPES = {"rol", "usuario", "iniciador"}
RESULTS = {None, "aprobado", "rechazado"}


class WorkflowError(ValueError):
    """La definición del workflow es inválida o la transición no existe."""


def validate_definition(pasos: list[dict[str, Any]], paso_inicial: str) -> list[str]:
    """Devuelve la lista de errores (vacía si la definición es válida)."""
    errors: list[str] = []
    if not pasos:
        return ["El workflow debe tener al menos un paso"]

    keys: list[str] = [str(p.get("key", "")) for p in pasos]
    for key in keys:
        if not KEY_RE.match(key):
            errors.append(f"Clave de paso inválida: «{key}» (use minúsculas, números y _)")
    duplicated = {k for k in keys if keys.count(k) > 1}
    if duplicated:
        errors.append(f"Claves de paso repetidas: {', '.join(sorted(duplicated))}")
    known = set(keys)
    if paso_inicial not in known:
        errors.append(f"El paso inicial «{paso_inicial}» no existe")

    for paso in pasos:
        nombre = paso.get("nombre") or paso.get("key")
        if paso.get("tipo", "tarea") not in STEP_TYPES:
            errors.append(f"Paso «{nombre}»: tipo inválido")
        asignacion = paso.get("asignacion") or {}
        a_tipo = asignacion.get("tipo")
        if a_tipo not in ASSIGNMENT_TYPES:
            errors.append(f"Paso «{nombre}»: indique a quién se asigna (rol, usuario o iniciador)")
        elif a_tipo in {"rol", "usuario"} and not asignacion.get("id"):
            errors.append(f"Paso «{nombre}»: seleccione el {a_tipo} responsable")
        sla = paso.get("sla_horas")
        if sla is not None and (not isinstance(sla, int) or sla <= 0 or sla > 24 * 365):
            errors.append(f"Paso «{nombre}»: el SLA debe ser un número de horas positivo")
        acciones = paso.get("acciones") or []
        if not acciones:
            errors.append(f"Paso «{nombre}»: debe tener al menos una acción")
        action_keys = [str(a.get("key", "")) for a in acciones]
        if len(action_keys) != len(set(action_keys)):
            errors.append(f"Paso «{nombre}»: acciones repetidas")
        for accion in acciones:
            if not KEY_RE.match(str(accion.get("key", ""))):
                errors.append(f"Paso «{nombre}»: clave de acción inválida «{accion.get('key')}»")
            destino = accion.get("destino")
            if destino != END and destino not in known:
                errors.append(
                    f"Paso «{nombre}»: la acción «{accion.get('etiqueta') or accion.get('key')}» "
                    f"apunta a un paso inexistente «{destino}»"
                )
            if accion.get("resultado") not in RESULTS:
                errors.append(f"Paso «{nombre}»: resultado inválido en «{accion.get('key')}»")

    if errors:
        return errors

    # Alcanzabilidad: todos los pasos accesibles y el fin alcanzable.
    graph = {p["key"]: [a["destino"] for a in p["acciones"]] for p in pasos}
    seen: set[str] = set()
    reaches_end = False
    queue: deque[str] = deque([paso_inicial])
    while queue:
        node = queue.popleft()
        if node == END:
            reaches_end = True
            continue
        if node in seen:
            continue
        seen.add(node)
        queue.extend(graph[node])
    unreachable = known - seen
    if unreachable:
        errors.append(f"Pasos inalcanzables desde el inicio: {', '.join(sorted(unreachable))}")
    if not reaches_end:
        errors.append("Ningún camino lleva al fin del proceso")
    return errors


def get_step(snapshot: dict[str, Any], key: str) -> dict[str, Any]:
    for paso in snapshot["pasos"]:
        if paso["key"] == key:
            return dict(paso)
    raise WorkflowError(f"Paso inexistente: {key}")


def transition(
    snapshot: dict[str, Any], current: str, action_key: str
) -> tuple[str | None, dict[str, Any]]:
    """Aplica una acción sobre el paso actual.

    Devuelve (siguiente paso, o None si el proceso termina; acción aplicada).
    """
    paso = get_step(snapshot, current)
    for accion in paso.get("acciones", []):
        if accion["key"] == action_key:
            destino = accion["destino"]
            return (None if destino == END else destino), dict(accion)
    raise WorkflowError(f"La acción «{action_key}» no existe en el paso «{paso.get('nombre')}»")
