"""Populate Figures site monthly metrics data

"""

from __future__ import absolute_import
from datetime import date, datetime, timezone
from django.db import connection
from django.db.models import IntegerField
from dateutil.relativedelta import relativedelta

from figures.compat import RELEASE_LINE
from figures.models import SiteMonthlyMetrics
from figures.sites import get_student_modules_for_site
from edx_django_utils.db.read_replica import read_replica_or_default


def _get_fill_month_raw_sql_for_month(site_ids, month_for):
    """Return a string for the raw SQL statement to get distinct student_id counts.
    """
    # this is just a separate function so it can be patched in test to acccommodate sqlite
    return """\
    SELECT COUNT(DISTINCT student_id) from courseware_studentmodule
    where id in {}
    and MONTH(modified) = {}
    and YEAR(modified) = {}
    """.format(site_ids, month_for.month, month_for.year)


def fill_month(site, month_for, student_modules=None, overwrite=False, use_raw=False):
    """Fill a month's site monthly metrics for the specified site
    """
    if not overwrite:
        # add_month() keeps an existing row as is, so skip the COUNT DISTINCT for it.
        existing = SiteMonthlyMetrics.objects.using(read_replica_or_default()).filter(
            site=site, month_for=date(year=month_for.year, month=month_for.month, day=1)).first()
        if existing is not None:
            return existing, False

    # Compare with None rather than testing the queryset's truth value: `if qs:`
    # fetches every row, and a site's StudentModule rows run into the millions.
    if student_modules is None:
        student_modules = get_student_modules_for_site(site)

    # A half-open range on `modified` can use its index; `modified__month` compiles
    # to EXTRACT(MONTH ...), which can't.
    month_start = datetime(year=month_for.year, month=month_for.month, day=1, tzinfo=timezone.utc)
    month_sm = student_modules.filter(
        modified__gte=month_start,
        modified__lt=month_start + relativedelta(months=1)).using(read_replica_or_default())
    mau_count = month_sm.values_list('student_id',
                                     flat=True).distinct().count()

    obj, created = SiteMonthlyMetrics.add_month(site=site,
                                                year=month_for.year,
                                                month=month_for.month,
                                                active_user_count=mau_count,
                                                overwrite=overwrite)
    return obj, created


def fill_last_month(site, overwrite=False):
    """Convenience function to fill previous month's site monthly metrics
    """
    # Maybe we want to make 'last_month' a 'figures.helpers' method
    last_month = datetime.utcnow().replace(tzinfo=timezone.utc) - relativedelta(months=1)
    return fill_month(site=site, month_for=last_month, overwrite=overwrite)
