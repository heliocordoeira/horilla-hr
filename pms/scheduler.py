from datetime import datetime, timedelta

from apscheduler.triggers.cron import CronTrigger

from horilla.scheduling import register_job
from notifications.signals import notify


def cyclic_feedback_creation():
    from base.models import Company
    from horilla.horilla_middlewares import set_selected_company

    # Fase 3 (isolamento multi-tenant): manage.py run_scheduler nunca passa por
    # base/middleware.py, entao o ContextVar current_company_id fica sempre None
    # neste processo -- e HorillaCompanyManager.get_queryset() devolve a
    # queryset SEM NENHUM filtro quando a empresa selecionada e None (pior que
    # o fallback company__isnull=True, que so entra em jogo quando ha uma
    # empresa selecionada). Sem isso este job processava Feedback de toda
    # empresa de uma vez so. Itera empresa a empresa e restaura o contexto ao
    # sair, pra nao vazar pro proximo job do mesmo processo do scheduler.
    try:
        for company in Company.objects.all():
            set_selected_company(company.id)
            _create_cyclic_feedback_for_company()
    finally:
        set_selected_company(None)


def _create_cyclic_feedback_for_company():
    from pms.models import Feedback

    # O fallback Q(...__isnull=True) do HorillaCompanyManager ainda devolveria
    # Feedback sem empresa definida em CADA iteracao deste loop (duplicando a
    # criacao do cyclic) -- inofensivo hoje porque nao ha nenhuma linha assim
    # em producao, mas backfill de company_id teria prioridade sobre rodar
    # este job se isso mudar.
    feedbacks = Feedback.objects.filter(cyclic_next_start_date=datetime.today().date())
    for feedback in feedbacks:
        if feedback.cyclic_feedback:
            feedback_obj = Feedback()
            for field in feedback._meta.fields:
                if field.name not in [
                    'id',
                    'cyclic_next_start_date',
                    'cyclic_next_end_date',
                ]:
                    setattr(feedback_obj, field.name, getattr(feedback, field.name))
            title = (
                f"{feedback_obj.review_cycle.split('- cyclic')[0]} - cyclic {feedback_obj.start_date}"
                if '- cyclic' in feedback_obj.review_cycle
                else f"{feedback_obj.review_cycle} - cyclic {feedback_obj.start_date}"
            )
            feedback_obj.review_cycle = title
            feedback_obj.status = 'Not Started'
            feedback_obj.start_date = feedback.cyclic_next_start_date
            feedback_obj.end_date = feedback.cyclic_next_end_date
            feedback_obj.save()

            feedback.cyclic_feedback = False
            feedback.save()

    return


cron_trigger = CronTrigger(hour=8)
grace_time_seconds = int(timedelta(days=1).total_seconds())
register_job(
    cyclic_feedback_creation, cron_trigger, misfire_grace_time=grace_time_seconds
)
