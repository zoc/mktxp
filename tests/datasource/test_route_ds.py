# coding=utf8
## Copyright (c) 2020 Arseniy Kuznetsov
##
## This program is free software; you can redistribute it and/or
## modify it under the terms of the GNU General Public License
## as published by the Free Software Foundation; either version 2
## of the License, or (at your option) any later version.
##
## This program is distributed in the hope that it will be useful,
## but WITHOUT ANY WARRANTY; without even the implied warranty of
## MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
## GNU General Public License for more details.

import pytest
from unittest.mock import Mock

from mktxp.datasource.route_ds import RouteMetricsDataSource
from mktxp.cli.config import MKTXPConfigKeys


class TestDefaultRouteRecords:

    @pytest.fixture
    def mock_router_entry(self):
        router_entry = Mock()
        router_entry.router_name = 'test_router'
        router_entry.config_entry.hostname = '192.168.1.1'
        router_entry.config_entry.custom_labels = None
        router_entry.router_id = {
            MKTXPConfigKeys.ROUTERBOARD_NAME: 'test_router',
            MKTXPConfigKeys.ROUTERBOARD_ADDRESS: '192.168.1.1'
        }

        resource = Mock()
        router_api = Mock()
        router_api.get_resource.return_value = resource
        router_entry.api_connection.router_api.return_value = router_api

        return router_entry, router_api, resource

    def test_default_route_records_ipv4(self, mock_router_entry):
        router_entry, router_api, resource = mock_router_entry
        resource.call.return_value = [
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.0.1', 'routing-table': 'main', 'comment': 'ISP1 primary', 'active': 'true', 'inactive': 'false'},
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.1.1', 'routing-table': 'backup', 'comment': 'ISP2 failover', 'active': 'false', 'inactive': 'false'},
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.2.1', 'routing-table': 'backup', 'comment': 'ISP3 dead', 'active': 'false', 'inactive': 'true'}
        ]

        records = RouteMetricsDataSource.default_route_records(router_entry)

        router_api.get_resource.assert_called_once_with('/ip/route')
        resource.call.assert_called_once_with('print', {}, {'dst-address': '0.0.0.0/0'})

        assert records == [
            {'gateway': '10.0.0.1', 'interface': '', 'routing_table': 'main', 'comment': 'ISP1 primary', 'state': 2, **router_entry.router_id},
            {'gateway': '10.0.1.1', 'interface': '', 'routing_table': 'backup', 'comment': 'ISP2 failover', 'state': 1, **router_entry.router_id},
            {'gateway': '10.0.2.1', 'interface': '', 'routing_table': 'backup', 'comment': 'ISP3 dead', 'state': 0, **router_entry.router_id}
        ]

    def test_default_route_records_ipv6(self, mock_router_entry):
        router_entry, router_api, resource = mock_router_entry
        resource.call.return_value = [
            {'dst-address': '::/0', 'gateway': 'fe80::1%ether1', 'routing-table': 'main', 'comment': 'ISP1 v6', 'active': 'true', 'inactive': 'false'}
        ]

        records = RouteMetricsDataSource.default_route_records(router_entry, ipv6 = True)

        router_api.get_resource.assert_called_once_with('/ipv6/route')
        resource.call.assert_called_once_with('print', {}, {'dst-address': '::/0'})

        assert records == [
            {'gateway': 'fe80::1%ether1', 'interface': 'ether1', 'routing_table': 'main', 'comment': 'ISP1 v6', 'state': 2, **router_entry.router_id}
        ]

    def test_default_route_records_filters_out_non_default_routes(self, mock_router_entry):
        router_entry, _, resource = mock_router_entry
        resource.call.return_value = [
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.0.1', 'routing-table': 'main', 'active': 'true'},
            {'dst-address': '192.168.88.0/24', 'gateway': 'bridge', 'routing-table': 'main', 'active': 'true'}
        ]

        records = RouteMetricsDataSource.default_route_records(router_entry)

        assert len(records) == 1
        assert records[0]['gateway'] == '10.0.0.1'

    def test_default_route_records_legacy_and_missing_fields(self, mock_router_entry):
        """ RouterOS v6 reports routing-mark, and omits it altogether for the main table
        """
        router_entry, _, resource = mock_router_entry
        resource.call.return_value = [
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.0.1', 'routing-mark': 'isp2', 'active': 'true'},
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.0.2', 'active': 'true'},
            {'dst-address': '0.0.0.0/0', 'active': 'false'}
        ]

        records = RouteMetricsDataSource.default_route_records(router_entry)

        assert records == [
            {'gateway': '10.0.0.1', 'interface': '', 'routing_table': 'isp2', 'comment': '', 'state': 2, **router_entry.router_id},
            {'gateway': '10.0.0.2', 'interface': '', 'routing_table': 'main', 'comment': '', 'state': 2, **router_entry.router_id},
            {'gateway': '', 'interface': '', 'routing_table': 'main', 'comment': '', 'state': 1, **router_entry.router_id}
        ]

    def test_default_route_records_no_default_route(self, mock_router_entry):
        router_entry, _, resource = mock_router_entry
        resource.call.return_value = []

        assert RouteMetricsDataSource.default_route_records(router_entry) == []

    def test_default_route_records_api_error(self, mock_router_entry):
        router_entry, _, resource = mock_router_entry
        resource.call.side_effect = Exception('API connection failed')

        assert RouteMetricsDataSource.default_route_records(router_entry) is None

    def test_default_route_records_with_custom_labels(self, mock_router_entry):
        router_entry, _, resource = mock_router_entry
        router_entry.config_entry.custom_labels = 'dc:london'
        resource.call.return_value = [
            {'dst-address': '0.0.0.0/0', 'gateway': '10.0.0.1', 'routing-table': 'main', 'active': 'true'}
        ]

        records = RouteMetricsDataSource.default_route_records(router_entry)

        assert records[0][MKTXPConfigKeys.CUSTOM_LABELS_METADATA_ID] == {'dc': 'london'}


class TestRouteInterface:

    @pytest.mark.parametrize('route_record, expected_interface', [
        ({'gateway': '10.0.0.1', 'immediate-gw': '10.0.0.1%V832-ORANGE'}, 'V832-ORANGE'),
        ({'gateway': 'pppoe-out1', 'immediate-gw': 'pppoe-out1'}, 'pppoe-out1'),
        ({'gateway': 'l2tp.milkywan@vrf-dmz', 'immediate-gw': 'l2tp.milkywan'}, 'l2tp.milkywan'),   # VRF tunnel
        ({'gateway': '10.0.0.1%V932-SOSH'}, 'V932-SOSH'),
        ({'gateway': 'fe80::1%ether1'}, 'ether1'),
        ({'gateway': '10.0.0.1'}, ''),
        ({}, ''),
    ])
    def test_route_interface(self, route_record, expected_interface):
        assert RouteMetricsDataSource._route_interface(route_record) == expected_interface


class TestDefaultRouteState:
    """ The tri-state mapping, straight off the RouterOS inactive / active flags """

    @pytest.mark.parametrize('route_record, expected_state', [
        ({'inactive': 'true', 'active': 'false'}, 0),
        ({'inactive': 'true', 'active': 'true'}, 0),     # inactive wins
        ({'inactive': 'false', 'active': 'false'}, 1),
        ({'inactive': 'false', 'active': 'true'}, 2),
        ({'active': 'true'}, 2),                          # no inactive field (ROS 6)
        ({'active': 'false'}, 1),
        ({}, 1),
    ])
    def test_default_route_state(self, route_record, expected_state):
        assert RouteMetricsDataSource._default_route_state(route_record) == expected_state


from unittest.mock import Mock, call, patch

from mktxp.datasource.route_ds import RouteMetricsDataSource


def test_route_datasource_counts_total_and_active_routes_ipv4():
    router_entry = Mock()

    with patch(
        'mktxp.datasource.route_ds.BaseDSProcessor.count_records',
        side_effect=[17, 14, 6, 3, 5, 5],
    ) as count_records:
        result = RouteMetricsDataSource.metric_records(
            router_entry,
            metric_labels=['static', 'ospf'],
        )

    assert result == {
        'total_routes': 17,
        'active_routes': 14,
        'routes_per_protocol': {'static': 6, 'ospf': 5},
        'active_routes_per_protocol': {'static': 3, 'ospf': 5},
    }
    assert count_records.call_args_list == [
        call(router_entry, api_path='/ip/route'),
        call(router_entry, api_path='/ip/route', api_query={'active': 'yes'}),
        call(router_entry, api_path='/ip/route', api_query={'static': 'yes'}),
        call(router_entry, api_path='/ip/route', api_query={'static': 'yes', 'active': 'yes'}),
        call(router_entry, api_path='/ip/route', api_query={'ospf': 'yes'}),
        call(router_entry, api_path='/ip/route', api_query={'ospf': 'yes', 'active': 'yes'}),
    ]


def test_route_datasource_counts_total_and_active_routes_ipv6():
    router_entry = Mock()

    with patch(
        'mktxp.datasource.route_ds.BaseDSProcessor.count_records',
        side_effect=[10, 8, 4, 2],
    ) as count_records:
        result = RouteMetricsDataSource.metric_records(
            router_entry,
            metric_labels=['static'],
            ipv6=True,
        )

    assert result == {
        'total_routes': 10,
        'active_routes': 8,
        'routes_per_protocol': {'static': 4},
        'active_routes_per_protocol': {'static': 2},
    }
    assert count_records.call_args_list[0] == call(router_entry, api_path='/ipv6/route')
    assert count_records.call_args_list[1] == call(
        router_entry, api_path='/ipv6/route', api_query={'active': 'yes'}
    )


def test_route_datasource_returns_none_on_count_error():
    router_entry = Mock()

    with patch(
        'mktxp.datasource.route_ds.BaseDSProcessor.count_records',
        side_effect=[10, None],
    ):
        assert RouteMetricsDataSource.metric_records(router_entry, metric_labels=['static']) is None
