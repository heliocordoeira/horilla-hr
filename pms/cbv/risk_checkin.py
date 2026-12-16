"""
pms/cbv/risk_checkin.py

CBVs para a Fase 2 (okr_risks/okr_checkins do turi_plan) que ate esta rodada so existia
como modelo + admin: ObjectiveRiskFormView/ObjectiveRiskListView,
EmployeeObjectiveCheckinFormView/EmployeeObjectiveCheckinListView,
EmployeeKeyResultCheckinFormView/EmployeeKeyResultCheckinListView.
"""

from django.contrib import messages
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _

from horilla.decorators import manager_can_enter
from horilla_views.cbv_methods import login_required
from horilla_views.generic.cbv.views import HorillaFormView, HorillaListView

from pms.forms import (
    EmployeeKeyResultCheckinForm,
    EmployeeObjectiveCheckinForm,
    ObjectiveRiskForm,
)
from pms.models import (
    EmployeeKeyResult,
    EmployeeKeyResultCheckin,
    EmployeeObjective,
    EmployeeObjectiveCheckin,
    ObjectiveRisk,
)


@method_decorator(login_required, name="dispatch")
@method_decorator(manager_can_enter(perm="pms.view_objectiverisk"), name="dispatch")
class ObjectiveRiskFormView(HorillaFormView):
    """
    Form view to create/update a strategic risk linked to an OKR.
    """

    model = ObjectiveRisk
    form_class = ObjectiveRiskForm
    new_display_title = _("Register risk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if not self.form.instance.pk:
            emp_obj_id = self.request.GET.get(
                "employee_objective_id"
            ) or self.request.POST.get("employee_objective_id")
            if emp_obj_id:
                self.form.fields["employee_objective_id"].initial = emp_obj_id
        return context

    def form_valid(self, form: ObjectiveRiskForm) -> HttpResponse:
        if form.is_valid():
            is_new = not form.instance.pk
            if is_new and not form.instance.created_by_id:
                form.instance.created_by = self.request.user.employee_get
            form.save()
            messages.success(
                self.request,
                _("Risk registered successfully.")
                if is_new
                else _("Risk updated successfully."),
            )
            return self.HttpResponse(
                "<script>$('.reload-record').click();$('.reload-field').click();</script>"
            )
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
@method_decorator(manager_can_enter(perm="pms.view_objectiverisk"), name="dispatch")
class ObjectiveRiskListView(HorillaListView):
    """
    Risks of a single EmployeeObjective (via ?employee_objective_id=).
    """

    model = ObjectiveRisk
    columns = [
        (_("Title"), "title"),
        (_("Probability"), "probabilidade"),
        (_("Impact"), "impacto"),
        (_("Severity"), "severity"),
        (_("Status"), "status"),
        (_("Owner"), "responsavel_id"),
    ]
    bulk_select_option = False
    show_filter_tags = False
    show_header = False

    def get_queryset(self, queryset=None, filtered=False, *args, **kwargs):
        qs = super().get_queryset(queryset, filtered, *args, **kwargs)
        emp_obj_id = self.request.GET.get("employee_objective_id")
        if emp_obj_id:
            qs = qs.filter(employee_objective_id=emp_obj_id)
        return qs.order_by("-id")


@method_decorator(login_required, name="dispatch")
class EmployeeObjectiveCheckinFormView(HorillaFormView):
    """
    Form view to register a weekly strategic-confidence check-in for an EmployeeObjective.
    """

    model = EmployeeObjectiveCheckin
    form_class = EmployeeObjectiveCheckinForm
    new_display_title = _("Register check-in")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if not self.form.instance.pk:
            emp_obj_id = self.request.GET.get(
                "employee_objective_id"
            ) or self.request.POST.get("employee_objective_id")
            if emp_obj_id:
                self.form.fields["employee_objective_id"].initial = emp_obj_id
                emp_objective = EmployeeObjective.objects.filter(pk=emp_obj_id).first()
                if emp_objective:
                    self.form.fields["employee_id"].initial = (
                        emp_objective.employee_id_id
                    )
        return context

    def form_valid(self, form: EmployeeObjectiveCheckinForm) -> HttpResponse:
        if form.is_valid():
            form.save()
            messages.success(self.request, _("Check-in registered successfully."))
            return self.HttpResponse(
                "<script>$('.reload-record').click();$('.reload-field').click();</script>"
            )
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
class EmployeeObjectiveCheckinListView(HorillaListView):
    """
    Check-in history of a single EmployeeObjective (via ?employee_objective_id=).
    """

    model = EmployeeObjectiveCheckin
    columns = [
        (_("Week"), "week_start_date"),
        (_("Confidence"), "confianca_estrategica"),
        (_("Comment"), "comentario"),
    ]
    bulk_select_option = False
    show_filter_tags = False
    show_header = False

    def get_queryset(self, queryset=None, filtered=False, *args, **kwargs):
        qs = super().get_queryset(queryset, filtered, *args, **kwargs)
        emp_obj_id = self.request.GET.get("employee_objective_id")
        if emp_obj_id:
            qs = qs.filter(employee_objective_id=emp_obj_id)
        return qs.order_by("-week_start_date")


@method_decorator(login_required, name="dispatch")
class EmployeeKeyResultCheckinFormView(HorillaFormView):
    """
    Form view to register a weekly confidence check-in for an EmployeeKeyResult.
    """

    model = EmployeeKeyResultCheckin
    form_class = EmployeeKeyResultCheckinForm
    new_display_title = _("Register check-in")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if not self.form.instance.pk:
            emp_kr_id = self.request.GET.get(
                "employee_key_result_id"
            ) or self.request.POST.get("employee_key_result_id")
            if emp_kr_id:
                self.form.fields["employee_key_result_id"].initial = emp_kr_id
                emp_kr = EmployeeKeyResult.objects.filter(pk=emp_kr_id).first()
                if emp_kr:
                    self.form.fields["employee_id"].initial = (
                        emp_kr.employee_objective_id.employee_id_id
                    )
        return context

    def form_valid(self, form: EmployeeKeyResultCheckinForm) -> HttpResponse:
        if form.is_valid():
            form.save()
            messages.success(self.request, _("Check-in registered successfully."))
            return self.HttpResponse(
                "<script>$('.reload-record').click();$('.reload-field').click();</script>"
            )
        return super().form_valid(form)


@method_decorator(login_required, name="dispatch")
class EmployeeKeyResultCheckinListView(HorillaListView):
    """
    Check-in history of a single EmployeeKeyResult (via ?employee_key_result_id=).
    """

    model = EmployeeKeyResultCheckin
    columns = [
        (_("Week"), "week_start_date"),
        (_("Confidence"), "confianca"),
        (_("Comment"), "comentario"),
    ]
    bulk_select_option = False
    show_filter_tags = False
    show_header = False

    def get_queryset(self, queryset=None, filtered=False, *args, **kwargs):
        qs = super().get_queryset(queryset, filtered, *args, **kwargs)
        emp_kr_id = self.request.GET.get("employee_key_result_id")
        if emp_kr_id:
            qs = qs.filter(employee_key_result_id=emp_kr_id)
        return qs.order_by("-week_start_date")
