"""Browse published pairwise scores for the benchmark in the viewer URL."""

import logging
import math
import re
from contextlib import closing

import dash_bootstrap_components as dbc
import pandas as pd
from botocore.exceptions import BotoCoreError, ClientError
from dash import Input, Output, ctx, dash_table, dcc, html

BUCKET = "benchmark-vv-data"
logger = logging.getLogger(__name__)
PAPER_VARIABLES = {
    "ac_ss_body": ("z-vel", "z-disp", "pprime"),
    "ac_sf_body": ("z-vel", "z-disp", "pprime", "dp"),
    "el_sf_body": ("z-vel", "z-disp"),
}
TYPE_NAMES = {
    "ac_ss_body": "Acoustic sea surface", "ac_sf_body": "Acoustic seafloor",
    "el_sf_body": "Elastic seafloor", "faultst": "On-fault",
}
METRIC_NAMES = {"eg": "Envelope goodness of fit (EG)", "nrmse": "Normalized RMSE (NRMSE)"}
KEY_COLUMNS = ["benchmark_id", "receiver_type", "receiver_id", "variable", "dataset_a", "dataset_b", "metric"]


def parse_metrics(source, benchmark):
    frame = pd.read_csv(source, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    if {*KEY_COLUMNS, "value"} - set(frame.columns):
        raise ValueError("The published CSV is missing required comparison columns.")
    if frame[KEY_COLUMNS].eq("").any().any() or not frame.benchmark_id.eq(benchmark).all():
        raise ValueError("The published CSV contains missing identifiers or belongs to another benchmark.")
    if frame.duplicated(KEY_COLUMNS).any():
        raise ValueError("The published CSV has duplicate scores for the same comparison.")
    for name in ("x_km", "y_km", "w_km", "t_start_s", "t_end_s", "value"):
        frame[name] = pd.to_numeric(frame.get(name), errors="coerce")
    for name in ("sample_count", "dt_s", "lowpass_hz", "filter_order", "fmin_hz", "fmax_hz"):
        if name in frame:
            frame[name] = pd.to_numeric(frame[name], errors="coerce")
    if "status" not in frame:
        frame["status"] = "ok"
    frame["excluded"] = (frame["display_excluded"].str.lower().isin(["1", "true"])
                         if "display_excluded" in frame else False)
    return frame


def valid_benchmark(search):
    from callbacks.utils import parse_benchmark_id

    name = parse_benchmark_id(search or "")
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else ""


def metrics_etag(benchmark):
    from callbacks.utils import s3_client

    return s3_client.head_object(Bucket=BUCKET, Key=f"public_ds/{benchmark}/metrics.csv")["ETag"]


def load_scores(benchmark, etag=None):
    from callbacks.utils import cache, s3_client

    key = f"public_ds/{benchmark}/metrics.csv"
    if etag is None:
        etag = metrics_etag(benchmark)
    cache_key = f"published-metrics:{benchmark}:{etag}"
    frame = cache.get(cache_key)
    if frame is None:
        result = s3_client.get_object(Bucket=BUCKET, Key=key, IfMatch=etag)
        with closing(result["Body"]) as body:
            frame = parse_metrics(body, benchmark)
        cache.set(cache_key, frame, timeout=3600)
    return frame, etag


def select_datasets(frame, selection):
    selected = frame[frame.dataset_a.isin(selection) & frame.dataset_b.isin(selection)]
    has_score = valid_scores(selected).groupby([selected.dataset_a, selected.dataset_b]).transform("any")
    return selected[has_score]


def valid_scores(frame):
    return frame.status.eq("ok") & frame.value.between(-math.inf, math.inf, inclusive="neither")


def published_pairs(benchmark, etag):
    from callbacks.utils import cache

    key = f"published-metric-pairs:{benchmark}:{etag}"
    pairs = cache.get(key)
    if pairs is None:
        frame, _ = load_scores(benchmark, etag)
        labels = frame.loc[valid_scores(frame), ["dataset_a", "dataset_b"]].drop_duplicates()
        pairs = {tuple(sorted((a, b))) for a, b in labels.itertuples(index=False, name=None) if a != b}
        cache.set(key, pairs, timeout=3600)
    return pairs


def pair_hint(selected, pairs):
    known = {name for pair in pairs for name in pair}
    missing = sorted(selected - known)
    available = sum(a in selected and b in selected for a, b in pairs)
    possible = math.comb(len(selected), 2)
    if not available:
        covered = sorted(selected & known)
        if not covered:
            return True, "None of the selected datasets have published metrics yet."
        if len(covered) == 1:
            name = covered[0]
            return True, f"Only {name} has published metrics. Select a dataset with a published comparison to {name}."
        message = "These datasets have no published comparison with each other."
    elif possible == 1:
        a, b = sorted(selected)
        return False, f"View comparison metrics for {a} and {b}."
    else:
        message = f"View metrics for {available} of {possible} selected pairs."
    if missing:
        message += f" No published metrics for {', '.join(missing)}."
    return not available, message


def paper_slice(frame):
    mask = pd.Series(False, index=frame.index)
    for kind, variables in PAPER_VARIABLES.items():
        mask |= frame.receiver_type.eq(kind) & frame.variable.isin(variables)
    return frame[mask & frame.y_km.eq(10) & frame.x_km.between(-9, 9)]


def scope_options(frame, benchmark):
    options = []
    if benchmark in {"ttpv1", "ttpv2"} and not paper_slice(frame).empty:
        options.append({"label": "Paper selection · y = 10 km, x = −9 to 9 km", "value": "paper"})
    options.append({"label": "All receivers", "value": "all"})
    for kind in frame.receiver_type.unique():
        options.append({"label": TYPE_NAMES.get(kind, kind), "value": f"type:{kind}"})
    for y in sorted(frame.y_km.dropna().unique()):
        options.append({"label": f"y = {y:g} km", "value": f"y:{y}"})
    return options


def subset(frame, metric, scope, pair):
    frame = frame[frame.metric == metric]
    if scope == "paper":
        frame = paper_slice(frame)
    elif scope.startswith("type:"):
        frame = frame[frame.receiver_type == scope[5:]]
    elif scope.startswith("y:"):
        frame = frame[frame.y_km == float(scope[2:])]
    if pair != "all":
        frame = frame[(frame.dataset_a == pair[0]) & (frame.dataset_b == pair[1])]
    return frame


def position(row):
    if pd.notna(row.x_km) and pd.notna(row.y_km):
        return (0, row.y_km, row.x_km)
    if pd.notna(row.w_km) and pd.notna(row.y_km):
        return (1, row.y_km, row.w_km)
    return (2, row.receiver_id, "")


def position_label(pos, single_y):
    axis, y, coord = pos
    if axis == 2:
        return y
    prefix = "" if single_y else f"y = {y:g}, "
    return f"{prefix}{'x' if axis == 0 else 'w'} = {coord:g} km"


def color_for(value, low, high, colors):
    fraction = min(1.0, max(0.0, (value - low) / (high - low))) if high > low else 0.5
    left, right = colors[:2] if fraction < 0.5 else colors[1:]
    weight = 2 * fraction if fraction < 0.5 else 2 * fraction - 1
    rgb = [round(a + (b - a) * weight) for a, b in zip(left, right)]
    return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"


def heatmap(frame, metric, paper, color_max=None):
    pairs = sorted(set(zip(frame.dataset_a, frame.dataset_b)))
    positions = sorted({position(r) for r in frame.itertuples()})
    single_y = len({p[1] for p in positions if p[0] != 2}) == 1
    cells = {}
    for r in frame.itertuples():
        key = (r.receiver_type, r.variable, position(r), (r.dataset_a, r.dataset_b))
        if key in cells:
            return dbc.Alert("Multiple receivers share a position. Use the table to inspect their scores.", color="info")
        cells[key] = r
    green, cream, red = (193, 231, 196), (255, 249, 230), (255, 179, 179)
    if metric == "eg":
        low, high, colors, legend = 0, 10, (red, cream, green), "EG · higher is better"
    elif metric == "nrmse":
        low, high, colors, legend = 0, 0.22, (green, cream, red), "NRMSE · lower is better"
    else:
        valid = frame.loc[~frame.excluded & frame.status.eq("ok"), "value"].dropna()
        finite = [v for v in valid if math.isfinite(v)]
        low, high = (min(finite), max(finite)) if finite else (0, 1)
        colors, legend = ((245, 249, 253), (174, 207, 234), (83, 154, 199)), metric
    if color_max is not None:
        if not math.isfinite(color_max) or color_max <= low:
            return dbc.Alert(f"Choose a color maximum greater than {low:g}.", color="info")
        high = color_max
    header = html.Thead([
        html.Tr([html.Th("Receiver / variable", rowSpan=2)] + [
            html.Th(position_label(pos, single_y), colSpan=len(pairs), scope="colgroup") for pos in positions]),
        html.Tr([html.Th(str(i), title=" × ".join(pair), scope="col")
                 for _pos in positions for i, pair in enumerate(pairs, 1)]),
    ])
    body = []
    kinds = list(dict.fromkeys(frame.receiver_type))
    if paper:
        kinds = [kind for kind in PAPER_VARIABLES if kind in kinds]
    for kind in kinds:
        variables = list(frame.loc[frame.receiver_type == kind, "variable"].unique())
        if paper:
            variables = [v for v in PAPER_VARIABLES[kind] if v in variables]
        body.append(html.Tr(html.Th(TYPE_NAMES.get(kind, kind), colSpan=1 + len(positions) * len(pairs)),
                            className="metrics-group"))
        for var in variables:
            row = [html.Th(var, scope="row")]
            for pos in positions:
                for pair in pairs:
                    cell = cells.get((kind, var, pos, pair))
                    if cell is None or cell.excluded or cell.status != "ok" or not math.isfinite(cell.value):
                        reason = "No published score" if cell is None else "Excluded" if cell.excluded else cell.status
                        row.append(html.Td("—", title=reason, className="metrics-empty"))
                    else:
                        row.append(html.Td(f"{cell.value:.2f}", title=f"{cell.receiver_id} · {' × '.join(pair)} · {cell.value}",
                                           style={"backgroundColor": color_for(cell.value, low, high, colors)}))
            body.append(html.Tr(row))
    gradient = ", ".join(f"rgb{color}" for color in colors)
    return html.Div([
        html.Div([html.Span(f"{i}. {a} × {b}") for i, (a, b) in enumerate(pairs, 1)], className="metrics-pairs"),
        html.Div([legend, html.Span(f"{low:g}"), html.Span(className="metrics-gradient",
                  style={"background": f"linear-gradient(to right, {gradient})"}),
                  html.Span(f"≥ {high:g}" if metric == "nrmse" or color_max is not None else f"{high:g}")],
                 className="metrics-scale"),
        html.Div(html.Table([header, html.Tbody(body)], className="metrics-matrix"), className="metrics-scroll",
                 tabIndex=0, role="region", **{"aria-label": "Comparison scores"}),
    ])


def score_table(frame):
    columns = ["receiver_type", "receiver_id", "x_km", "y_km", "w_km", "variable", "dataset_a", "dataset_b",
               "metric", "value", "status", "excluded", "t_start_s", "t_end_s"]
    columns += [c for c in frame.columns if c not in {*columns, "benchmark_id", "display_excluded"}]
    data = frame[columns].astype(object).where(frame[columns].notna(), None)
    return dash_table.DataTable(
        columns=[{"name": c, "id": c, "type": "numeric" if pd.api.types.is_numeric_dtype(frame[c]) else "text"}
                 for c in columns], data=data.to_dict("records"), page_size=15,
        filter_action="native", sort_action="native", sort_mode="multi", style_table={"overflowX": "auto"},
        style_cell={"textAlign": "left", "padding": "6px"},
    )


def metrics_modal():
    def control(label, name):
        return dbc.Col([dbc.Label(label, html_for=name), dbc.Select(id=name)], md=4)

    return dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle(id="metrics-title"), close_button=False),
        dbc.ModalBody([
            dcc.Store(id="metrics-context"),
            dcc.Loading(html.Div(id="metrics-message", role="status")),
            html.Div([
                dbc.Row([control("Metric", "metrics-metric"), control("Receivers", "metrics-scope"),
                         control("Dataset pair", "metrics-pair")], className="g-2 mb-3"),
                html.Div([
                    dbc.RadioItems(id="metrics-view", options=["Heatmap", "Table"], value="Heatmap", inline=True),
                    html.Div([dbc.Label("Color maximum", html_for="metrics-color-max", className="mb-0"),
                              dbc.Input(id="metrics-color-max", type="number", step="any", debounce=True,
                                        placeholder="Metric default", size="sm", style={"width": "9rem"})],
                             id="metrics-color-control", className="d-flex align-items-center gap-2"),
                ], className="d-flex justify-content-between flex-wrap gap-2 mb-2"),
                dcc.Loading(html.Div(id="metrics-result")),
            ], id="metrics-controls", hidden=True),
        ]),
        dbc.ModalFooter(dbc.Button("Close", id="close-metrics", color="secondary")),
    ], id="metrics-modal", size="xl", scrollable=True)


def register_metrics_callbacks(app):
    @app.callback(Output("metrics-button-container", "hidden"), Output("metrics-publication", "data"),
                  Input("url", "search"))
    def hide_metrics_button(search):
        benchmark = valid_benchmark(search)
        if not benchmark:
            return True, None
        try:
            etag = metrics_etag(benchmark)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in {"404", "NoSuchKey", "NotFound"}:
                logger.exception("Checking metrics availability for %s", benchmark)
            return True, None
        except (BotoCoreError, OSError):
            logger.exception("Checking metrics availability for %s", benchmark)
            return True, None
        return False, {"benchmark": benchmark, "etag": etag}

    @app.callback(Output("open-metrics", "disabled"), Output("metrics-button-hint", "children"),
                  Output("metrics-button-container", "tabIndex"),
                  Input("dataset-choice", "value"), Input("metrics-publication", "data"))
    def button_hint(selection, publication):
        selected = set(selection or [])
        if not selected or not publication:
            return True, "Select at least two datasets to see their comparison metrics.", 0
        if len(selected) == 1:
            return True, f"Select one more dataset to compare with {next(iter(selected))}.", 0
        try:
            disabled, hint = pair_hint(selected, published_pairs(publication["benchmark"], publication["etag"]))
        except (ValueError, ClientError, BotoCoreError, OSError):
            logger.exception("Checking published pairs for %s", publication["benchmark"])
            return True, "Could not load comparison metrics. Refresh the page to retry.", 0
        return disabled, hint, 0 if disabled else -1

    @app.callback(Output("metrics-modal", "is_open"), Input("open-metrics", "n_clicks"),
                  Input("close-metrics", "n_clicks"), Input("url", "search"), prevent_initial_call=True)
    def toggle(_open, _close, search):
        return ctx.triggered_id == "open-metrics" and bool(valid_benchmark(search))

    @app.callback(
        Output("metrics-title", "children"), Output("metrics-context", "data"), Output("metrics-message", "children"),
        Output("metrics-controls", "hidden"), Output("metrics-metric", "options"), Output("metrics-metric", "value"),
        Output("metrics-scope", "options"), Output("metrics-scope", "value"), Output("metrics-pair", "options"),
        Output("metrics-pair", "value"), Input("metrics-modal", "is_open"), Input("url", "search"),
        Input("dataset-choice", "value"),
    )
    def open_metrics(is_open, search, selection):
        benchmark = valid_benchmark(search)
        title = f"{benchmark.upper()} comparison metrics"
        empty = ([], None, [], None, [], None)
        if not is_open or not benchmark:
            return title, None, "", True, *empty
        selected = list(selection or [])
        if len(selected) < 2:
            return title, None, "Select at least two datasets to compare.", True, *empty
        try:
            frame, etag = load_scores(benchmark)
            frame = select_datasets(frame, selected)
            if frame.empty:
                return title, None, "No published comparisons match this selection.", True, *empty
            metrics = [{"label": METRIC_NAMES.get(m, m.upper()), "value": m} for m in sorted(frame.metric.unique())]
            scopes = scope_options(frame, benchmark)
            pairs = sorted(set(zip(frame.dataset_a, frame.dataset_b)))
            options = [
                {"label": f"{a} × {b}", "value": str(i)} for i, (a, b) in enumerate(pairs)]
            if len(pairs) > 1:
                options.insert(0, {"label": "All selected pairs", "value": "all"})
            return (title, {"benchmark": benchmark, "etag": etag, "selected": selected}, "", False,
                    metrics, metrics[0]["value"], scopes, scopes[0]["value"], options, options[0]["value"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                message = "Comparison metrics aren’t available for this benchmark yet."
            else:
                logger.exception("Reading comparison scores for %s", benchmark)
                message = "The published metrics could not be loaded. Close and reopen to retry."
        except (ValueError, BotoCoreError, OSError) as exc:
            logger.exception("Reading comparison scores for %s", benchmark)
            message = str(exc) if isinstance(exc, ValueError) else "The published metrics could not be loaded."
        return title, None, message, True, *empty

    @app.callback(Output("metrics-color-max", "value"), Input("metrics-metric", "value"))
    def reset_color_max(_metric):
        return None

    @app.callback(Output("metrics-color-control", "hidden"), Input("metrics-view", "value"))
    def toggle_color_control(view):
        return view == "Table"

    @app.callback(
        Output("metrics-result", "children"), Input("metrics-context", "data"), Input("metrics-metric", "value"),
        Input("metrics-scope", "value"), Input("metrics-pair", "value"), Input("metrics-view", "value"),
        Input("url", "search"), Input("metrics-color-max", "value"),
    )
    def render(context, metric, scope, pair, view, search, color_max):
        if not context or context["benchmark"] != valid_benchmark(search) or not metric or not scope or pair is None:
            return None
        try:
            frame, _ = load_scores(context["benchmark"], context["etag"])
            frame = select_datasets(frame, context["selected"])
            pairs = sorted(set(zip(frame.dataset_a, frame.dataset_b)))
            frame = subset(frame, metric, scope, "all" if pair == "all" else pairs[int(pair)])
        except (ClientError, BotoCoreError, OSError, ValueError, IndexError):
            return dbc.Alert("Reopen comparison metrics to refresh the published results.", color="warning")
        if frame.empty:
            return "No published scores match these filters."
        windows = frame[["t_start_s", "t_end_s"]].dropna().drop_duplicates()
        detail = ""
        if len(windows) == 1:
            start, end = windows.iloc[0]
            detail = f"Comparison window: {start:g}–{end:g} s"
        elif len(windows) > 1:
            detail = "Comparison windows vary by row. See the table for exact times."
        return [html.P(detail, className="small text-muted") if detail else None,
                score_table(frame) if view == "Table" else heatmap(frame, metric, scope == "paper", color_max)]
