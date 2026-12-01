"""Learner activity is updated once per site, not once per course"""
import datetime
from unittest import mock

from figures.pipeline import backfill, course_daily_metrics

DATE = datetime.date(2021, 3, 15)
COURSES = ['course-v1:A+B+C', 'course-v1:A+B+D', 'course-v1:A+B+E']


def test_backfill_updates_activity_once_per_site():
    sites = [mock.Mock(domain='a.example.com'), mock.Mock(domain='b.example.com')]
    loader = mock.Mock()
    loader.return_value.load.return_value = (mock.Mock(id=1), True)
    with mock.patch.object(backfill, 'courses_enrolled_on_or_before', return_value=COURSES), \
            mock.patch.object(backfill, 'CourseDailyMetricsLoader', loader), \
            mock.patch.object(backfill, 'update_learners_activity_for_date') as activity:
        for site in sites:
            backfill.backfill_daily_metrics_for_site_and_date(
                site, DATE, process_sdm=False, force_update=True)
    assert activity.call_count == 2
    assert loader.return_value.load.call_count == 6
    for call in loader.return_value.load.call_args_list:
        assert call.kwargs['update_activity'] is False


def test_load_skips_activity_when_disabled():
    loader = course_daily_metrics.CourseDailyMetricsLoader.__new__(
        course_daily_metrics.CourseDailyMetricsLoader)
    loader.course_id = COURSES[0]
    loader.site = mock.Mock()
    with mock.patch.object(course_daily_metrics, 'update_learners_activity_for_date') as activity, \
            mock.patch.object(course_daily_metrics.CourseDailyMetrics, 'objects') as objs, \
            mock.patch.object(loader, 'get_data'), mock.patch.object(loader, 'save_metrics'):
        objs.using.return_value.get.side_effect = course_daily_metrics.CourseDailyMetrics.DoesNotExist
        loader.load(date_for=DATE, update_activity=False)
        assert activity.call_count == 0
        loader.load(date_for=DATE)
        assert activity.call_count == 1
