"""
pms/okr_integration.py

Fase 2 da integracao OKRs x turi_plan -- porte das funcoes PURAS (sem IO) dos
servicos equivalentes do turi_plan (backend/src/services/keyResultWeight.js,
okrHierarchy.js, okrRiskStateMachine.js). Mesma logica, mesmos nomes de conceito
(so os identificadores viram snake_case). Nenhuma dessas funcoes faz query --
quem chama aqui passa os dados ja carregados (querysets .values()/listas de dict).
"""
from datetime import date, timedelta

TOLERANCE = 0.01

WEIGHT_CRITERIA_KEYS = ["impacto", "essencialidade", "abrangencia", "urgencia_risco", "dependencia"]

LEVEL_RANK = {"anual": 0, "semestral": 1, "trimestral": 2, "operacional": 3}

RISK_TRANSITIONS = {
    "IDENTIFICADO": ["EM_TRATAMENTO", "CANCELADO"],
    "EM_TRATAMENTO": ["MITIGADO", "OCORRIDO", "CANCELADO"],
    "MITIGADO": ["ENCERRADO"],
    "OCORRIDO": ["ENCERRADO"],
    "ENCERRADO": [],
    "CANCELADO": [],
}
TERMINAL_RISK_STATUSES = ["ENCERRADO", "CANCELADO"]


def monday_of(day: date) -> date:
    """Segunda-feira ISO da semana de `day` -- mesma convencao do turi_plan
    (week_start_date e sempre uma segunda-feira)."""
    return day - timedelta(days=day.weekday())


def compute_weight_summary(weights: list) -> dict:
    """`weights`: lista de valores (Decimal/float/None) -- um por key result."""
    total_count = len(weights)
    defined = [w for w in weights if w is not None]
    defined_count = len(defined)
    total_sum = sum(float(w) for w in defined)
    rounded_sum = round(total_sum, 2)
    all_defined = total_count > 0 and defined_count == total_count
    valid = all_defined and abs(rounded_sum - 100) < TOLERANCE
    return {
        "sum": rounded_sum,
        "defined_count": defined_count,
        "total_count": total_count,
        "all_defined": all_defined,
        "valid": valid,
        "remaining": max(0.0, round(100 - rounded_sum, 2)),
        "excess": max(0.0, round(rounded_sum - 100, 2)),
    }


def resolve_weight_status(weights: list, previous_status: str, event: str) -> str:
    """`event`: "confirm" | "auto" | "redistribute" | "mutation". Uma mutacao nunca
    confirma sozinha; uma distribuicao ja confirmada regride pra "outdated" diante de
    qualquer mutacao, mesmo que a soma continue valida."""
    summary = compute_weight_summary(weights)
    if event in ("confirm", "auto", "redistribute"):
        return "confirmed" if summary["valid"] else previous_status
    if previous_status == "confirmed":
        return "outdated"
    if summary["total_count"] == 0 or summary["defined_count"] == 0:
        return "not_defined"
    return "incomplete"


def distribute_equally(count: int) -> list:
    if count <= 0:
        return []
    base = int((100 / count) * 100) / 100
    values = [base] * count
    used_sum = round(base * count, 2)
    remainder = round(100 - used_sum, 2)
    values[-1] = round(base + remainder, 2)
    return values


def redistribute_proportionally(weights: list) -> list:
    """Preserva a proporcao relativa entre os pesos atuais; cai pra distribuicao
    igualitaria se a soma atual for 0 (nenhum peso pra preservar proporcao)."""
    current_sum = sum(float(w) if w is not None else 0.0 for w in weights)
    if current_sum <= 0:
        return distribute_equally(len(weights))
    raw = [((float(w) if w is not None else 0.0) / current_sum) * 100 for w in weights]
    rounded = [int(v * 100) / 100 for v in raw]
    used_sum = round(sum(rounded), 2)
    remainder = round(100 - used_sum, 2)
    correction_index = len(rounded) - 1
    for i in range(len(rounded) - 1, -1, -1):
        if rounded[i] > 0:
            correction_index = i
            break
    rounded[correction_index] = round(rounded[correction_index] + remainder, 2)
    return rounded


def suggest_weights_from_criteria(kr_scores: dict) -> dict:
    """`kr_scores`: {kr_id: {"impacto": 1-5, "essencialidade": 1-5, ...}}. Nunca
    escreve em `weight` -- so sugere `calculated_weight`."""
    ids = list(kr_scores.keys())
    scores = [sum(float(kr_scores[i].get(k) or 0) for k in WEIGHT_CRITERIA_KEYS) for i in ids]
    total_score = sum(scores)

    if not ids or total_score <= 0:
        return {i: {"score": scores[idx], "calculated_weight": None} for idx, i in enumerate(ids)}

    raw = [(s / total_score) * 100 for s in scores]
    rounded = [int(v * 100) / 100 for v in raw]
    used_sum = round(sum(rounded), 2)
    remainder = round(100 - used_sum, 2)
    max_index = max(range(len(scores)), key=lambda i: scores[i])
    rounded[max_index] = round(rounded[max_index] + remainder, 2)

    return {i: {"score": scores[idx], "calculated_weight": rounded[idx]} for idx, i in enumerate(ids)}


def would_create_hierarchy_cycle(objectives: list, objective_id, new_parent_id) -> bool:
    """`objectives`: lista de dicts com "id"/"parent_id" (todo o grafo da empresa --
    poucas centenas de linhas esperadas, sem paginacao necessaria, mesmo espirito do
    turi_plan). Inclui o caso trivial de auto-referencia."""
    if not new_parent_id:
        return False
    if new_parent_id == objective_id:
        return True
    by_id = {o["id"]: o for o in objectives}
    seen = set()
    current = by_id.get(new_parent_id)
    while current:
        if current["id"] == objective_id:
            return True
        if current["id"] in seen:
            return False  # ciclo pre-existente alhures -- nao e este que esta criando
        seen.add(current["id"])
        current = by_id.get(current["parent_id"]) if current.get("parent_id") else None
    return False


def validate_level_coherence(child_cycle_type, parent_cycle_type):
    """Coerencia de nivel e soft -- so bloqueia quando o filho reivindica um nivel MAIS
    AMPLO que o pai. Retorna None (ok) ou uma mensagem de erro."""
    if not child_cycle_type or not parent_cycle_type:
        return None
    child_rank = LEVEL_RANK.get(child_cycle_type)
    parent_rank = LEVEL_RANK.get(parent_cycle_type)
    if child_rank is None or parent_rank is None:
        return None
    if child_rank < parent_rank:
        return (
            f'Nivel incoerente: um objetivo "{child_cycle_type}" nao deveria ser '
            f'filho de um objetivo "{parent_cycle_type}" (nivel mais granular).'
        )
    return None


def compute_severity(probabilidade: int, impacto: int, severidade_override=None) -> int:
    if severidade_override is not None:
        return severidade_override
    return probabilidade * impacto


def is_owner_or_risk_manager(risk_responsavel_id, risk_created_by, user_employee_id, is_manager: bool) -> bool:
    if user_employee_id is None:
        return False
    if user_employee_id == risk_responsavel_id:
        return True
    if user_employee_id == risk_created_by:
        return True
    return is_manager


def get_available_risk_transitions(status: str, is_allowed: bool) -> list:
    if not is_allowed:
        return []
    return RISK_TRANSITIONS.get(status, [])


# "Erigir uma Tarefa/Projeto como KR ou OKR" (porte minimo do deliverable_target do
# turi_plan, migration 078_okr_deliverable_target.sql) -- aqui so a parte imprescindivel:
# quando um EmployeeObjective/EmployeeKeyResult tem um alvo entregavel vinculado, seu
# progresso vem direto do alvo, nao da media/calculo manual de current_value/target_value.
# Nao porta a maquinaria de pesos/contribuicao estrategica do turi_plan (strategicContribution.js/
# strategicEffort.js) -- decisao de arquitetura: so o imprescindivel vai pro fork publico.
def compute_deliverable_target_progress(target_type: str, task_status: str = None, project_task_statuses: list = None):
    """target_type: "task" | "project". task_status: Task.status do alvo, quando target_type
    == "task". project_task_statuses: lista de Task.status das tarefas do projeto-alvo, quando
    target_type == "project". Pura -- quem chama ja carrega os dados do banco."""
    if target_type == "task":
        return 100 if task_status == "completed" else 0
    if target_type == "project":
        statuses = project_task_statuses or []
        if not statuses:
            return 0
        done = sum(1 for s in statuses if s == "completed")
        return round((done / len(statuses)) * 100)
    return None


# Progresso ponderado da OKR (Workspace de OKR, Parte 16 do turi_plan -- computeOkrProgress) --
# so usado quando o EmployeeObjective tem weight_status == confirmed (okr_integration.
# resolve_weight_status). Pura: recebe pares (peso, progresso) ja resolvidos por KR, nunca
# normaliza peso sozinha -- quem decide se a soma de pesos e valida o suficiente pra confiar
# nessa media e o weight_status, nao esta funcao.
def compute_weighted_okr_progress(weighted_progress: list) -> int:
    total_weight = sum(float(w) for w, _p in weighted_progress if w is not None)
    if total_weight <= 0:
        return 0
    weighted_sum = sum(float(w) * p for w, p in weighted_progress if w is not None)
    return round(weighted_sum / total_weight)
