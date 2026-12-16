"""
pms/cbv/weight_actions.py

Acoes deliberadas de peso de KR numa OKR -- equivalente a confirm-weights/
redistribute-proportionally de okrs.routes.js no turi_plan. Ate esta rodada,
weight_status so virava "confirmed" sozinho quando a soma das KRs ja batia 100%
(EmployeeKeyResult.save(), event="auto") -- nao havia nenhum jeito de um gestor
confirmar ou redistribuir pesos deliberadamente quando a soma nao fecha sozinha.
"""

from django.contrib import messages
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views import View

from horilla.decorators import manager_can_enter
from horilla.http.response import HorillaRedirect
from horilla_views.cbv_methods import login_required

from pms import okr_integration
from pms.models import EmployeeObjective


@method_decorator(login_required, name="dispatch")
@method_decorator(manager_can_enter(perm="pms.change_employeeobjective"), name="dispatch")
class ConfirmObjectiveWeightsView(View):
    """
    Confirma deliberadamente a distribuicao de pesos das KRs de uma OKR. So aceita
    quando a soma ja bate 100% (okr_integration.compute_weight_summary) -- nunca
    normaliza nada sozinho, igual ao confirm-weights do turi_plan.
    """

    def post(self, request, *args, **kwargs):
        objective = EmployeeObjective.objects.filter(pk=kwargs.get("pk")).first()
        if not objective:
            messages.error(request, _("Objective not found."))
            return HorillaRedirect(request)

        weights = list(objective.employee_key_result.values_list("weight", flat=True))
        summary = okr_integration.compute_weight_summary(weights)
        if not summary["valid"]:
            if summary["sum"] < 100:
                detail = _("%(remaining)s%% left to reach 100%%.") % {
                    "remaining": summary["remaining"]
                }
            else:
                detail = _("%(excess)s%% over 100%% -- reduce it.") % {
                    "excess": summary["excess"]
                }
            messages.error(
                request,
                _("Current sum: %(sum)s%%. %(detail)s")
                % {"sum": summary["sum"], "detail": detail},
            )
            return HorillaRedirect(request)

        objective.weight_status = okr_integration.resolve_weight_status(
            weights, objective.weight_status, event="confirm"
        )
        objective.save(update_fields=["weight_status"])
        objective.update_objective_progress()
        messages.success(request, _("Weights confirmed."))
        return HorillaRedirect(request)


@method_decorator(login_required, name="dispatch")
@method_decorator(manager_can_enter(perm="pms.change_employeeobjective"), name="dispatch")
class RedistributeObjectiveWeightsView(View):
    """
    Redistribui o peso das KRs restantes proporcionalmente ao peso atual de cada uma
    (okr_integration.redistribute_proportionally). A soma sempre fecha em 100% por
    construcao -- cada EmployeeKeyResult.save() ja recalcula weight_status sozinho
    (pms/models.py), entao a ultima KR salva no loop confirma a OKR automaticamente.
    """

    def post(self, request, *args, **kwargs):
        objective = EmployeeObjective.objects.filter(pk=kwargs.get("pk")).first()
        if not objective:
            messages.error(request, _("Objective not found."))
            return HorillaRedirect(request)

        krs = list(objective.employee_key_result.order_by("id"))
        if not krs:
            messages.error(request, _("This Objective has no Key Results."))
            return HorillaRedirect(request)

        new_weights = okr_integration.redistribute_proportionally(
            [kr.weight for kr in krs]
        )
        for kr, new_weight in zip(krs, new_weights):
            if kr.weight != new_weight:
                kr.weight = new_weight
                kr.save()

        # redistribute_proportionally sempre fecha a soma em 100% por construcao --
        # confirma explicitamente aqui em vez de confiar no save() de alguma KR ter
        # mudado (se os pesos ja estivessem exatamente proporcionais, nenhum kr.save()
        # acima dispara, e sem isto a OKR ficaria presa no weight_status anterior).
        objective.refresh_from_db()
        objective.weight_status = okr_integration.resolve_weight_status(
            new_weights, objective.weight_status, event="redistribute"
        )
        objective.save(update_fields=["weight_status"])
        objective.update_objective_progress()

        messages.success(request, _("Weights redistributed proportionally."))
        return HorillaRedirect(request)
