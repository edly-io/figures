"""Test figures.pipeline.site_monthly_metrics module

This is initial test coverage

"""
from __future__ import absolute_import
from datetime import datetime
from dateutil.relativedelta import relativedelta
from datetime import timezone
from freezegun import freeze_time
import pytest

from figures.compat import RELEASE_LINE, StudentModule
from figures.models import SiteMonthlyMetrics
from figures.pipeline.site_monthly_metrics import fill_month, fill_last_month

from tests.factories import (
    SiteFactory,
    StudentModuleFactory,
)
from six.moves import range


@pytest.fixture
@pytest.mark.django_db
def smm_test_data(db):
    """
    Minimal test data for very simple test case
    """
    site = SiteFactory()
    mock_today = datetime.now()
    last_month = mock_today - relativedelta(months=1)
    month_before = last_month - relativedelta(months=1)
    month_before_sm = [StudentModuleFactory(created=month_before,
                                            modified=month_before)]
    last_month_sm = [StudentModuleFactory(created=last_month,
                                          modified=last_month) for i in range(2)]
    return dict(site=site,
                mock_today=mock_today,
                last_month=last_month,
                month_before=month_before,
                last_month_sm=last_month_sm,
                month_before_sm=month_before_sm)


def test_fill_month_with_sm_wo_overwrite(monkeypatch, smm_test_data):
    """
    """
    assert SiteMonthlyMetrics.objects.count() == 0
    mock_today = smm_test_data['mock_today']
    freezer = freeze_time(mock_today)
    freezer.start()

    site = smm_test_data['site']

    def mock_get_student_modules_for_site(site):
        assert site == site
        return StudentModule.objects.all()

    monkeypatch.setattr('figures.pipeline.site_monthly_metrics.get_student_modules_for_site',
                        mock_get_student_modules_for_site)

    obj, created = fill_month(site=site,
                              month_for=smm_test_data['month_before'],
                              student_modules=StudentModule.objects.all())
    freezer.stop()

    assert obj and created
    assert obj.active_user_count == len(smm_test_data['month_before_sm'])
    assert obj.site == site
    expected_month_before = smm_test_data['month_before'].date()
    assert obj.month_for.month  == expected_month_before.month
    assert obj.month_for.year == expected_month_before.year


@pytest.mark.skipif(RELEASE_LINE=='ginkgo',
                    reason='Freezegun breaks the StudentModule query')
def test_fill_last_month_wo_overwrite(monkeypatch, smm_test_data):
    """
    This test breaks when run in the Ginkgo environment. The problem is that
    after `freezer.start()`, StudentModule queries on `modified` fields return
    empty results when there are data for the modified fields set for the filter
    values. See tests/test_ginkgo.py
    """
    assert SiteMonthlyMetrics.objects.count() == 0
    mock_today = smm_test_data['mock_today']
    freezer = freeze_time(mock_today)
    year_check = smm_test_data['last_month_sm'][0].modified.year
    assert StudentModule.objects.filter(modified__year=year_check), \
        'before freezegun start'
    freezer.start()
    assert StudentModule.objects.filter(modified__year=year_check), \
        'after freezegun start'

    site = smm_test_data['site']

    def mock_get_student_modules_for_site(site):
        assert site == site
        return StudentModule.objects.all()

    monkeypatch.setattr('figures.pipeline.site_monthly_metrics.get_student_modules_for_site',
                        mock_get_student_modules_for_site)

    obj, created = fill_last_month(site=site)
    freezer.stop()

    assert obj and created
    assert obj.active_user_count == len(smm_test_data['last_month_sm'])
    assert obj.site == site
    expected_last_month = smm_test_data['last_month'].date()
    assert obj.month_for.month  == expected_last_month.month
    assert obj.month_for.year == expected_last_month.year


def test_fill_month_counts_an_empty_queryset_as_zero(monkeypatch, smm_test_data):
    """An empty queryset passed in counts as zero: it isn't evaluated, and it
    isn't swapped for a fresh fetch of every StudentModule row for the site.
    """
    monkeypatch.setattr('figures.pipeline.site_monthly_metrics.get_student_modules_for_site',
                        lambda site: StudentModule.objects.all())
    student_modules = StudentModule.objects.none()

    obj, created = fill_month(site=smm_test_data['site'],
                              month_for=smm_test_data['last_month'],
                              student_modules=student_modules)

    assert created
    assert obj.active_user_count == 0
    assert student_modules._result_cache is None


def test_fill_month_does_not_evaluate_the_queryset(smm_test_data):
    """The count runs in the database; the passed-in rows are never loaded into Python.
    """
    student_modules = StudentModule.objects.all()

    obj, created = fill_month(site=smm_test_data['site'],
                              month_for=smm_test_data['last_month'],
                              student_modules=student_modules)

    assert created
    assert obj.active_user_count == len(smm_test_data['last_month_sm'])
    assert student_modules._result_cache is None


def test_fill_month_keeps_an_existing_month_without_counting(monkeypatch, smm_test_data):
    """Without overwrite, an existing month is returned as is and nothing is counted.
    """
    site = smm_test_data['site']
    month_for = smm_test_data['last_month']
    existing, _ = SiteMonthlyMetrics.add_month(site=site,
                                               year=month_for.year,
                                               month=month_for.month,
                                               active_user_count=42)

    def fail_if_called(site):
        raise AssertionError('StudentModule should not be queried for an existing month')

    monkeypatch.setattr('figures.pipeline.site_monthly_metrics.get_student_modules_for_site',
                        fail_if_called)

    obj, created = fill_month(site=site, month_for=month_for)

    assert not created
    assert obj.pk == existing.pk
    assert obj.active_user_count == 42


@pytest.mark.django_db
def test_fill_month_counts_only_rows_inside_the_month():
    """The month is [first day 00:00, next month's first day 00:00) in UTC.
    """
    site = SiteFactory()
    month_start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    next_month = month_start + relativedelta(months=1)
    for modified in (month_start - relativedelta(seconds=1),
                     month_start,
                     next_month - relativedelta(seconds=1),
                     next_month):
        StudentModuleFactory(created=modified, modified=modified)

    obj, created = fill_month(site=site,
                              month_for=month_start,
                              student_modules=StudentModule.objects.all())

    assert created
    assert obj.active_user_count == 2
