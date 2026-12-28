from dataclasses import replace
import json

import pytest

from pfrt.datasets.official_calendar_provider import OfficialCalendarPlanProvider
from pfrt.datasets.provider import Authorization
from pfrt.datasets.provider_access import (
    UsageEvidence, UsagePolicy, check_provider, describe_providers,
    load_local_providers, preview_page,
)
from pfrt.datasets.registry import DataRequest, ProviderRegistry


def catalog():
    auth = Authorization('calendar-test', 'project-test-only', ('calendar_plan',),
                         verified=True, synthetic=True)
    registry = ProviderRegistry(synthetic=True)
    registry.register(OfficialCalendarPlanProvider(auth),
                      capabilities={('calendar_plan', '1d')}, purposes={'read'})
    evidence = [UsageEvidence('calendar-test', 'calendar_plan', use, 'a' * 64,
                              'test-operator', 'APPROVED')
                for use in ('read_local', 'display_local')]
    return registry, UsagePolicy(evidence), {'calendar-test': ('EXCHANGE_CALENDAR_PLAN', {('calendar_plan', '1d')})}


def test_calendar_plan_pagination_and_unknown_year():
    cat = catalog()
    req = DataRequest('calendar_plan', ('XSHG',), '2026-01-03', '2026-01-06', batch_size=2)
    first = preview_page(cat, 'calendar-test', req)
    second = preview_page(cat, 'calendar-test', replace(req, cursor=first['next_cursor']))
    assert [r['state'] for r in first['records'] + second['records']] == [
        'PLANNED_HOLIDAY', 'PLANNED_WEEKEND', 'PLANNED_OPEN', 'PLANNED_OPEN']
    assert second['next_cursor'] is None
    assert all(r['available_at'] is None and r['published_at'] is None
               for r in first['records'] + second['records'])
    unknown = preview_page(cat, 'calendar-test', replace(req, start='2027-01-01', end='2027-01-01'))
    assert unknown['records'][0]['state'] == 'UNKNOWN'
    assert unknown['records'][0]['source_url'] is None
    assert check_provider(cat, 'calendar-test')['status'] == 'AVAILABLE'
    assert describe_providers(*cat)[0]['capabilities'][0]['ingest_ready'] is False


def test_scope_and_display_permission():
    registry, policy, entries = catalog()
    req = DataRequest('calendar_plan', ('600000',), '2026-01-01', '2026-01-02')
    with pytest.raises(RuntimeError, match='PROVIDER_FETCH_FAILED'):
        preview_page((registry, policy, entries), 'calendar-test', req)
    no_display = UsagePolicy([UsageEvidence('calendar-test', 'calendar_plan', 'read_local',
                                            'a' * 64, 'test-operator', 'APPROVED')])
    with pytest.raises(PermissionError):
        preview_page((registry, no_display, entries), 'calendar-test', req)


def test_config_does_not_grant_real_access(tmp_path):
    path = tmp_path / 'providers.json'
    path.write_text(json.dumps({'providers': [{
        'type': 'EXCHANGE_CALENDAR_PLAN',
        'authorization': {'provider_id': 'calendar', 'license_id': 'UNVERIFIED',
                          'datasets': ['calendar_plan']},
        'capabilities': [['calendar_plan', '1d']],
    }], 'usage_evidence': []}))
    path.chmod(0o600)
    cat = load_local_providers(path)
    assert describe_providers(*cat)[0]['health'] == 'BLOCKED'
    assert check_provider_denied(cat)


def check_provider_denied(cat):
    with pytest.raises(PermissionError):
        check_provider(cat, 'calendar')
    return True
