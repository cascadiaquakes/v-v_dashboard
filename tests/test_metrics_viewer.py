import io
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError
from cachelib import SimpleCache
from dash import Dash

from callbacks.metrics import (
    heatmap,
    load_scores,
    metrics_modal,
    paper_slice,
    parse_metrics,
    register_metrics_callbacks,
    score_table,
    select_datasets,
)

CSV = (
    "benchmark_id,receiver_type,receiver_id,x_km,y_km,variable,dataset_a,dataset_b,metric,value,display_excluded\n"
    "ttpv1,ac_ss_body,example,3,10,z-vel,A,B,nrmse,2.41,0\n"
    "ttpv1,ac_ss_body,example,3,10,z-vel,A,C,nrmse,5.12,1\n"
    "ttpv1,ac_ss_body,other,12,10,z-vel,B,C,nrmse,0.07,0\n"
)


class TestPublishedMetrics(unittest.TestCase):
    def test_scope_dataset_and_display_exclusions(self):
        frame = parse_metrics(io.StringIO(CSV), "ttpv1")
        self.assertTrue(select_datasets(frame, []).empty)
        self.assertTrue(select_datasets(frame, ["A"]).empty)
        self.assertEqual(len(select_datasets(frame, ["A", "B"])), 1)
        self.assertEqual(len(select_datasets(frame, ["A", "B", "C"])), 3)
        selected = paper_slice(frame)
        matrix = heatmap(selected, "nrmse", True)
        rows = matrix.children[-1].children.children[1].children
        value, excluded = rows[1].children[1:]
        self.assertEqual(value.children, "2.41")
        self.assertEqual(value.style["backgroundColor"], "rgb(255,179,179)")
        self.assertEqual(excluded.title, "Excluded")
        self.assertEqual(score_table(selected).data[1]["value"], 5.12)
        with self.assertRaises(ValueError):
            parse_metrics(io.StringIO(CSV), "ttpv2")

    def test_revision_cache_and_benchmark_key(self):
        client = Mock()
        client.head_object.side_effect = [{"ETag": '"one"'}, {"ETag": '"one"'}, {"ETag": '"two"'}]
        client.get_object.side_effect = [{"Body": io.BytesIO(CSV.encode())},
                                        {"Body": io.BytesIO(CSV.replace("2.41", "1.01").encode())}]
        utils = SimpleNamespace(cache=SimpleCache(), s3_client=client)
        with patch.dict(sys.modules, {"callbacks.utils": utils}):
            for expected in (2.41, 2.41, 1.01):
                self.assertEqual(load_scores("ttpv1")[0].iloc[0]["value"], expected)
        self.assertEqual(client.get_object.call_count, 2)
        client.get_object.assert_called_with(Bucket="benchmark-vv-data", Key="public_ds/ttpv1/metrics.csv",
                                             IfMatch='"two"')

    def test_missing_or_different_benchmark_in_modal(self):
        app = Dash(__name__)
        app.layout = metrics_modal()
        register_metrics_callbacks(app)
        load = next(v["callback"].__wrapped__ for k, v in app.callback_map.items() if "metrics-message" in k)
        render = app.callback_map["metrics-result.children"]["callback"].__wrapped__
        missing = ClientError({"Error": {"Code": "404", "Message": "Not found"}}, "HeadObject")
        utils = SimpleNamespace(parse_benchmark_id=lambda s: s.split("=")[-1])
        with patch.dict(sys.modules, {"callbacks.utils": utils}), patch("callbacks.metrics.load_scores",
                                                                       side_effect=missing) as read:
            title, context, message, hidden, *_ = load(True, "?benchmark_id=ttpv1", ["A", "B"])
            self.assertIn("TTPV1", title)
            self.assertIsNone(context)
            self.assertTrue(hidden)
            self.assertIn("yet", message)
            self.assertIsNone(render({"benchmark": "ttpv2"}, "eg", "paper", "all", "Heatmap",
                                     "?benchmark_id=ttpv1", None))
            read.assert_called_once_with("ttpv1")

    def test_visibility_and_pair_options(self):
        app = Dash(__name__)
        register_metrics_callbacks(app)
        hidden = next(v["callback"].__wrapped__ for k, v in app.callback_map.items() if "metrics-publication" in k)
        load = next(v["callback"].__wrapped__ for k, v in app.callback_map.items() if "metrics-message" in k)
        client = Mock()
        utils = SimpleNamespace(s3_client=client, parse_benchmark_id=lambda s: s.split("=")[-1])
        with patch.dict(sys.modules, {"callbacks.utils": utils}):
            self.assertEqual(hidden(""), (True, None))
            client.head_object.assert_not_called()
            client.head_object.return_value = {"ETag": '"one"'}
            self.assertEqual(hidden("?benchmark_id=ttpv1"), (False, {"benchmark": "ttpv1", "etag": '"one"'}))
            client.head_object.assert_called_once_with(Bucket="benchmark-vv-data", Key="public_ds/ttpv1/metrics.csv")
            client.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
            self.assertEqual(hidden("?benchmark_id=ttpv2"), (True, None))
            client.get_object.assert_not_called()
            frame = parse_metrics(io.StringIO(CSV), "ttpv1")
            with patch("callbacks.metrics.load_scores", return_value=(frame, '"one"')) as read:
                self.assertTrue(load(True, "?benchmark_id=ttpv1", ["A"])[3])
                read.assert_not_called()
                response = load(True, "?benchmark_id=ttpv1", ["A", "B"])
                self.assertEqual(response[-2:], ([{"label": "A × B", "value": "0"}], "0"))

    def test_hover_matches_available_pairs(self):
        app = Dash(__name__)
        register_metrics_callbacks(app)
        hint = next(v["callback"].__wrapped__ for k, v in app.callback_map.items() if "metrics-button-hint" in k)
        frame = parse_metrics(io.StringIO(CSV.replace("A,C,nrmse,5.12", "A,C,nrmse,nan")), "ttpv1")
        publication = {"benchmark": "ttpv1", "etag": '"one"'}
        utils = SimpleNamespace(cache=SimpleCache())
        with patch.dict(sys.modules, {"callbacks.utils": utils}), patch("callbacks.metrics.load_scores",
                                                                       return_value=(frame, '"one"')) as read:
            self.assertIn("at least two", hint([], publication)[1])
            self.assertIn("one more dataset to compare with A", hint(["A"], publication)[1])
            read.assert_not_called()
            for selection, disabled, message in [
                (["A", "B"], False, "A and B"),
                (["A", "D"], True, "Only A has published metrics"),
                (["A", "C"], True, "no published comparison with each other"),
                (["D", "E"], True, "None of the selected datasets"),
                (["A", "B", "C"], False, "2 of 3 selected pairs"),
                (["A", "B", "D"], False, "1 of 3 selected pairs. No published metrics for D"),
            ]:
                with self.subTest(selection=selection):
                    state, text, tab_index = hint(selection, publication)
                    self.assertEqual(state, disabled)
                    self.assertIn(message, text)
                    self.assertEqual(tab_index, 0 if disabled else -1)
            read.assert_called_once_with("ttpv1", '"one"')
            self.assertTrue(select_datasets(frame, ["A", "C"]).empty)
