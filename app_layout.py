import dash_bootstrap_components as dbc
from dash import dcc, html

from callbacks.metrics import metrics_modal


def plot_loading(children):
    """Observe server responses as well as the client-rendered graph figures."""
    return dcc.Loading(
        id="ls-loading-1",
        children=[*children, dcc.Store(id="plot-load-response"),
                  dcc.Store(id="plot-viewport-response")],
        type="default",
        color="var(--bs-primary)",
        target_components={
            "plot-load-response": "data", "plot-viewport-response": "data",
            "main-graph": "figure", "sub-graph": "figure",
        },
        overlay_style={"visibility": "visible"},
        delay_show=250,
    )


def get_main_page():
    init_datasets = []
    return html.Div(
        id="root",
        style={'width': '100%', 'overflowX': 'hidden'},  # Ensures no horizontal scroll
        children=[
            dcc.Location(id='url', refresh=False),
            dcc.Location(id='redirect', refresh=True),
            dbc.Navbar(
                html.Div(
                    [
                        html.Div(
                            [
                                html.A(
                                    href="https://cascadiaquakes.org/",
                                    children=[
                                        html.Img(
                                            src='assets/Crescent_Logo.png', style={'height': '50px'}
                                        ),
                                    ]
                                ),
                                html.A(
                                    href="https://www.nsf.gov",
                                    children=[
                                        html.Img(
                                            src='assets/USNSF_Logo.png',
                                            style={'height': '70px'}
                                        ),
                                    ]
                                ),
                            ],
                            style={
                                'display': 'flex',
                                'alignItems': 'center',
                                'gap': '1.5rem'
                            }
                        ),
                        html.H1(
                            "Code Verification Platform",
                            style={
                                'position': 'absolute',
                                'left': '50%',
                                'transform': 'translateX(-50%)',
                                'textAlign': 'center',
                                'color': 'white',
                                'fontSize': '1.8rem',
                                'margin': '0',
                                'whiteSpace': 'nowrap'
                            }
                        ),
                        html.Div(
                            [
                                dbc.Button(
                                    [
                                        "Benchmarks & Info",
                                    ],
                                    id="home-button",
                                    color="light",
                                    size="sm",
                                    title="Choose a benchmark or view project information",
                                    style={
                                        "whiteSpace": "nowrap",
                                    },
                                ),
                                dbc.Button(
                                    "Uploader",
                                    href="https://det-uploader.cascadiaquakes.org/",
                                    target="_blank",
                                    color="light",
                                    size="sm",
                                    style={'whiteSpace': 'nowrap'}
                                ),
                            ],
                            style={
                                'display': 'flex',
                                'alignItems': 'center',
                                'gap': '0.5rem',
                            },
                        ),
                    ],
                    style={
                        'position': 'relative',
                        'display': 'flex',
                        'alignItems': 'center',
                        'justifyContent': 'space-between',
                        'width': '100%',
                        'height': '100%',
                        'padding': '0 1rem'
                    }
                ),
                color="#26505A",
                dark=True,
                style={
                    'marginBottom': '1rem',
                    'height': '80px',
                    'width': '100%',  # Ensures full-width navbar
                    'padding': '0'  # Remove padding to prevent overflow
                }
            ),
            dbc.Container(
                id="app-container",
                fluid=True,
                children=[
                    dbc.Row(
                        children=[
                            dbc.Col(
                                [
                                    html.H3("Control panel", style={
                                        'textAlign': 'center',
                                        'color': 'black'
                                    }),
                                    dcc.Tabs(
                                        id="tabs-example-graph",
                                        value='tab-dataset',
                                        colors={
                                            "border": "#dee2e6",
                                            "primary": "#2FA4E7",
                                            "background": "#ffffff",
                                        },
                                        children=[
                                        dcc.Tab(label='Dataset selection', value='tab-dataset', children=[
                                            dbc.Row(
                                                children=[
                                                    dbc.Col(
                                                        children=[
                                                            dbc.Label("Dataset choice"),
                                                            dbc.Checklist(
                                                                id='dataset-choice',
                                                                options=init_datasets,
                                                                value=[],
                                                            ),
                                                        ],
                                                    ),
                                                    dbc.Col(
                                                        children=[
                                                            dbc.Label("Choose the file type"),
                                                            dbc.Select(
                                                                id='file-type-selector',
                                                                options=[],
                                                                value=''
                                                            ),
                                                            dbc.Label("Choose the receiver"),
                                                            dbc.Select(
                                                                id='receiver-selector',
                                                                options=[],
                                                                value=''
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div([
                                                        dbc.Button("Show graphs", id="show-graphs", color="primary"),
                                                        dcc.Store(id="metrics-publication"),
                                                        html.Span(
                                                            html.Button("View comparison metrics", id="open-metrics",
                                                                        className="btn btn-outline-primary",
                                                                        disabled=True, type="button",
                                                                        **{"aria-describedby": "metrics-button-hint"}),
                                                            id="metrics-button-container", hidden=True, tabIndex=0,
                                                            role="group", **{"aria-label": "View comparison metrics",
                                                                             "aria-describedby": "metrics-button-hint"}),
                                                        dbc.Tooltip(id="metrics-button-hint",
                                                                    target="metrics-button-container",
                                                                    trigger="hover focus", placement="bottom"),
                                                    ], className="d-flex align-items-center gap-2 mt-3"),
                                                ]
                                            ),
                                            html.Hr(),
                                            dbc.Row(
                                                children=[
                                                    dbc.Col(children=[
                                                        dcc.Upload(id='upload-data',
                                                                   children=[
                                                                       dbc.Button('Upload File', color="secondary"),
                                                                   ],
                                                                   multiple=False,
                                                                   style={'margin': '10px'}
                                                                   ),
                                                        dbc.Alert(
                                                            [
                                                                "Uploads are for temporary time-series comparisons only. ",
                                                                dbc.Button(
                                                                    "More info",
                                                                    id="upload-info-open",
                                                                    color="link",
                                                                    size="sm",
                                                                    className="p-0 align-baseline",
                                                                    n_clicks=0,
                                                                ),
                                                            ],
                                                            color="warning",
                                                            style={'margin': '10px'}
                                                        ),
                                                        dbc.Modal(
                                                            [
                                                                dbc.ModalHeader(
                                                                    dbc.ModalTitle("About temporary file uploads")
                                                                ),
                                                                dbc.ModalBody([
                                                                    html.P(
                                                                        "Use this feature to quickly plot one local "
                                                                        "time-series file alongside selected published "
                                                                        "datasets."
                                                                    ),
                                                                    html.Ul([
                                                                        html.Li(
                                                                            "The file is temporary and is not saved as "
                                                                            "a persistent platform dataset. It remains "
                                                                            "available only in the current page session."
                                                                        ),
                                                                        html.Li(
                                                                            "Uploading a file does not select or match "
                                                                            "the benchmark, file type, receiver, or "
                                                                            "datasets. Configure those controls before "
                                                                            "showing the graphs."
                                                                        ),
                                                                        html.Li(
                                                                            "Only one time-series text file is supported. "
                                                                            "Surface files are not supported."
                                                                        ),
                                                                        html.Li(
                                                                            "Validation is limited to checking that column "
                                                                            "names and order exactly match the selected file "
                                                                            "type. Units, values, correctness, and scientific "
                                                                            "validity are not verified."
                                                                        ),
                                                                        html.Li(
                                                                            "An invalid or incompatible file may not appear "
                                                                            "on the graph."
                                                                        ),
                                                                    ]),
                                                                    dbc.Alert([
                                                                        "For persistent dataset submission and processing, ",
                                                                        html.A(
                                                                            "use the production uploader",
                                                                            href=(
                                                                                "https://det-uploader."
                                                                                "cascadiaquakes.org/"
                                                                            ),
                                                                            target="_blank",
                                                                            rel="noopener noreferrer",
                                                                            className="alert-link",
                                                                        ),
                                                                        ".",
                                                                    ], color="info"),
                                                                ]),
                                                                dbc.ModalFooter(
                                                                    dbc.Button(
                                                                        "Close",
                                                                        id="upload-info-close",
                                                                        color="secondary",
                                                                        n_clicks=0,
                                                                    )
                                                                ),
                                                            ],
                                                            id="upload-info-modal",
                                                            is_open=False,
                                                            centered=True,
                                                        ),
                                                        html.Div([html.H5("Uploaded file:", style={'color': '#000000'}),
                                                                  html.P(id="upload-filename")])
                                                    ]
                                                    )
                                                ]
                                            ),
                                            html.Hr(),
                                            dbc.Row(
                                                children=[
                                                    dbc.Col(children=[
                                                        html.Div([html.H5(
                                                            "List selected datasets, click for information:",
                                                            style={'color': '#000000'}),
                                                            html.Div(id='links-container'),  # Container for links
                                                            # Bootstrap modal
                                                            dbc.Modal(
                                                                [
                                                                    dbc.ModalHeader(
                                                                        dbc.ModalTitle("File Metadata")),
                                                                    dbc.ModalBody(
                                                                        dcc.Loading(
                                                                            html.Pre(
                                                                                id='popup-content',
                                                                                style={
                                                                                    "maxHeight": "70vh",
                                                                                    "overflowY": "auto",
                                                                                },
                                                                            ),
                                                                            type="circle",
                                                                        )
                                                                    ),
                                                                    dbc.ModalFooter(
                                                                        dbc.Button("Close", id="close-popup",
                                                                                   className="ms-auto",
                                                                                   n_clicks=0)
                                                                    ),
                                                                ],
                                                                id="popup-modal",
                                                                is_open=False,
                                                                size="xl",
                                                            ), ])
                                                    ]
                                                    )
                                                ]
                                            ),
                                        ]),
                                        dcc.Tab(label='Graph control', value='tab-graphcontrol',
                                                children=[
                                                    dbc.Row(
                                                        children=[
                                                            dbc.Col([
                                                                dbc.Label("Time axis unit"),
                                                                dbc.Select(
                                                                    id="time-axis-unit",
                                                                    options=[
                                                                        {"label": "Seconds", "value": "s"},
                                                                        {"label": "Minutes", "value": "min"},
                                                                        {"label": "Hours", "value": "h"},
                                                                        {"label": "Days", "value": "d"},
                                                                        {"label": "Years", "value": "yr"},
                                                                    ],
                                                                    value="s"
                                                                )
                                                            ])
                                                        ]
                                                    ),
                                                    dbc.Row(
                                                        id='graph-control-surface',
                                                        children=[
                                                            dbc.Col(children=[
                                                                dbc.Label("surface plot type"),
                                                                dbc.Select(
                                                                    id="surface-plot-type",
                                                                    options=[
                                                                        {"label": "3D surface", "value": "3d_surface"},
                                                                        {"label": "Heatmap", "value": "heatmap"},
                                                                    ],
                                                                    value="heatmap"
                                                                ),
                                                                dbc.Label("Variable selection"),
                                                                dbc.Select(
                                                                    id="surface-plot-var",
                                                                    options=[],
                                                                    value=""
                                                                ),
                                                                dbc.Label("Colorbar custom range"),
                                                                html.Div([
                                                                    dbc.Row([
                                                                        dbc.Col(
                                                                            dbc.Input(id="colorbar-min", type="number",
                                                                                      placeholder="Min", step=0.1),
                                                                            width=6),
                                                                        dbc.Col(
                                                                            dbc.Input(id="colorbar-max", type="number",
                                                                                      placeholder="Max", step=0.1),
                                                                            width=6)
                                                                    ])
                                                                ]),
                                                                dbc.Label("Cross section axis (hold constant)"),
                                                                dbc.Select(
                                                                    id="surface-cross-axis",
                                                                    options=[],
                                                                    # filled dynamically from template grid keys
                                                                    value=""
                                                                ),

                                                                dbc.Checklist(
                                                                    id="surface-switch-axis",
                                                                    options=[
                                                                        {"label": "Switch axis", "value": "switch"}],
                                                                    value=[],
                                                                    switch=True,
                                                                ),
                                                                dbc.Label(id="surface-slider-label"),
                                                                dcc.Slider(id='slider-gc-surface',
                                                                           min=-100,
                                                                           max=100,
                                                                           step=5000,
                                                                           value=0,
                                                                           marks={}
                                                                           ),  # For cross-section update
                                                            ]
                                                            )
                                                        ],
                                                        style={"display": "none"}
                                                    ),
                                                    dbc.Row(
                                                        id='graph-control-time',
                                                        children=[
                                                            dbc.Col([
                                                                dbc.Label("Choose x axis variable"),
                                                                dbc.Select(
                                                                    id="time-xaxis-var",
                                                                    options=[
                                                                        {"label": "Time", "value": "t"},
                                                                    ],
                                                                    value="t"
                                                                )]
                                                            )
                                                        ],
                                                        style={"display": "none"}
                                                    ),
                                                    dbc.Button('Update graphs', id="update-graphs",
                                                               color="primary", style={'margin': '10px'}),
                                                ])
                                    ]
                                             ),
                                ],
                                align="start",
                                width=3,
                            ),
                            dbc.Col([
                                plot_loading([
                                    dcc.Graph(
                                        id='main-graph',
                                        style={'responsive': True,
                                               'width': '100%',
                                               'height': '85vh'},
                                        animate=False,
                                        config={'displayModeBar': True,
                                                'displaylogo': False,
                                                'scrollZoom': True,
                                                'toImageButtonOptions': {
                                                    'format': 'png',  # one of png, svg, jpeg, webp
                                                    'filename': 'export_plots',
                                                    'scale': 3
                                                    # Multiply title/legend/axis/canvas sizes by this factor
                                                }
                                                }
                                    ),
                                    html.Div(id="main-line-status", role="status", className="text-muted small"),
                                    dcc.Graph(
                                        id='sub-graph',
                                        style={'responsive': True,
                                               'width': '100%',
                                               'height': '50vh'},
                                        animate=False,
                                        config={'displayModeBar': True,
                                                'displaylogo': False,
                                                'scrollZoom': True,
                                                'toImageButtonOptions': {
                                                    'format': 'png',  # one of png, svg, jpeg, webp
                                                    'filename': 'export_plots',
                                                    'scale': 3
                                                }
                                                }
                                    ),
                                    html.Div(id="sub-line-status", role="status", className="text-muted small"),
                                ]),
                            ],
                                align="start",
                                width=9)
                        ])
                ]),
            dbc.Modal(
                id="welcome-modal",
                is_open=False,
                centered=True,
                size="xl",
                scrollable=True,
                children=[
                    dbc.ModalHeader(dbc.ModalTitle("Benchmarks & Info")),
                    dbc.ModalBody([
                        html.H5("Choose a benchmark"),
                        html.P("Select a benchmark to get started.", className="text-muted small"),
                        html.Div(id="benchmarks-list-ui"),
                        html.Hr(className="my-4"),
                        dbc.Row([
                        dbc.Col([
                        html.H5("Project & Support"),
                        html.P([
                            html.A(
                                [
                                    html.Img(src="assets/favicon.ico", alt="",
                                             style={"height": "24px", "width": "24px", "flexShrink": 0}),
                                    html.Span("DET working group"),
                                ],
                                href="https://cascadiaquakes.org/det/",
                                target="_blank",
                                rel="noopener noreferrer",
                                style={"display": "inline-flex", "alignItems": "center", "gap": "8px"},
                            ),
                            html.Br(),
                            html.A(
                                [
                                    html.Img(src="assets/github.svg", alt="",
                                             style={"height": "24px", "width": "auto", "flexShrink": 0}),
                                    html.Span("Report a problem / View issues"),
                                ],
                                href="https://github.com/cascadiaquakes/v-v_dashboard/issues",
                                target="_blank",
                                rel="noopener noreferrer",
                                style={"display": "inline-flex", "alignItems": "center", "gap": "8px"},
                            ),
                        ], className="mb-3"),
                        ], xs=12, lg=3),
                        dbc.Col([
                        html.H5("Project Contacts"),
                        dbc.Row([
                            dbc.Col(html.P([
                                html.Strong("Amanda M. Thomas"), html.Br(),
                                html.Small([
                                "Department of Earth and Planetary Sciences", html.Br(),
                                "University of California, Davis", html.Br(),
                                ], className="text-muted"),
                                html.A("amthom@ucdavis.edu", href="mailto:amthom@ucdavis.edu"),
                            ], className="mb-0"), xs=12, lg=4),
                            dbc.Col(html.P([
                                html.Strong("William Marfo"), html.Br(),
                                html.Small([
                                "Cascadia Region Earthquake Science Center", html.Br(),
                                "Department of Earth and Planetary Sciences", html.Br(),
                                "University of California, Davis", html.Br(),
                                ], className="text-muted"),
                                html.A("wmarfo@ucdavis.edu", href="mailto:wmarfo@ucdavis.edu"),
                            ], className="mb-0"), xs=12, lg=4),
                            dbc.Col(html.P([
                                html.Strong("Loïc Bachelot"), html.Br(),
                                html.Small([
                                "Cascadia Region Earthquake Science Center", html.Br(),
                                "Department of Earth Sciences", html.Br(),
                                "University of Oregon", html.Br(),
                                ], className="text-muted"),
                                html.A("lbachelo@uoregon.edu", href="mailto:lbachelo@uoregon.edu"),
                            ], className="mb-0"), xs=12, lg=4),
                        ], className="g-4"),
                        ], xs=12, lg=9),
                        ], className="g-4", style={"overflowWrap": "anywhere"}),
                    ]),
                    dbc.ModalFooter(
                        dbc.Button("Close", id="welcome-close", color="secondary")
                    ),
                ],
            ),
            metrics_modal(),
            # store user's dataset
            dcc.Store(id='benchmark-params'),
            dcc.Store(id="benchmarks-list-store"),
            dcc.Store(id="metadata-request"),
            dcc.Store(id="metadata-handled-clicks", data={}),
            dcc.Store(id="camera-sync-state"),
            dcc.Store(id="plot-load-request"),
            dcc.Store(id="plot-viewport-request"),
            dcc.Store(id="plot-state"),
            dcc.Store(id="plot-recover"),
        ])
