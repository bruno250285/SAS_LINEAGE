import os
from dotenv import load_dotenv
import streamlit as st
import networkx as nx
import pyodbc

from streamlit_flow import streamlit_flow
from streamlit_flow.elements import StreamlitFlowNode, StreamlitFlowEdge
from streamlit_flow.state import StreamlitFlowState
from streamlit_flow.layouts import LayeredLayout, ManualLayout

from src.functions import (
    load_demo_graph,
    create_flow,
    change_status,
    load_graph,
    show_status,
    init_colors,
    set_target_status,
    show_target_status,
    set_wave,
    show_wave,
    overview_nodes_and_status,
    compute_dag_layout,
    ancestors_within_generations,
    descendants_within_generations,
)

load_dotenv()
st.set_page_config(layout="wide")


def _get_sql_server_connection():
    host = os.getenv("SQL_SERVER_HOST", "localhost")
    database = st.session_state.get(
        "selected_database",
        os.getenv("SQL_SERVER_DATABASE", "lineage"),
    )
    driver = os.getenv("SQL_SERVER_DRIVER", "ODBC Driver 18 for SQL Server")
    trusted_connection = os.getenv("SQL_SERVER_TRUSTED_CONNECTION", "yes").lower()

    user = os.getenv("SQL_SERVER_USER")
    password = os.getenv("SQL_SERVER_PASSWORD")

    try:
        if trusted_connection in ("yes", "true", "1"):
            conn_str = (
                f"DRIVER={{{driver}}};"
                f"SERVER={host};"
                f"DATABASE={database};"
                f"Trusted_Connection=yes;"
                f"TrustServerCertificate=yes;"
            )
        else:
            conn_str = (
                f"DRIVER={{{driver}}};"
                f"SERVER={host};"
                f"DATABASE={database};"
                f"UID={user};"
                f"PWD={password};"
                f"TrustServerCertificate=yes;"
            )

        return pyodbc.connect(conn_str)
    except Exception as e:
        st.error(f"SQL Server connection failed: {e}")
        print(f"Local SQL Server connection failed: {e}")
        return None


custom_css = """
    <style>
    body {
        margin: 0px;
        font-family: "Andale Mono", AndaleMono, monospace;
        font-weight: 400;
        line-height: 1.6;
        color: #333333;
        -webkit-font-smoothing: auto;
    }

    [data-testid="stApp"] {
        font-family: "Andale Mono", AndaleMono, monospace;
        color: #333333;
    }

    [data-testid="stAppViewContainer"] {
        background-color: #FFFFFF !important;
    }

    [data-testid="stDataFrame"] {
        background-color: #FFFFFF !important;
    }

    [data-testid="stHeader"] {
        background-color: rgba(0,0,0,0) !important;
    }

    [data-testid="stSidebar"] {
        background-color: #2F4F4F !important;
        color: #FFFFFF !important;
    }

    [data-testid="stSidebarCollapseButton"] {
        color: #FFFFFF;
    }

    [data-testid="stSidebar"] [data-testid="stMarkdown"] {
        color: #FFFFFF;
    }

    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] {
        color: #FFFFFF;
    }

    [data-testid="stSidebar"] .st-bq {
        color: #FFFFFF;
    }

    h1 {
        color: #17202A;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    h2 {
        color: #2C3E50;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    h3 {
        color: #34495E;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    button, .stButton > button, [data-testid="baseButton-primary"] {
        background-color: #1E88E5 !important;
        color: #FFFFFF !important;
        border-color: #1E88E5 !important;
    }

    button:hover, .stButton > button:hover, [data-testid="baseButton-primary"]:hover {
        background-color: #1565C0 !important;
        color: #FFFFFF !important;
        border-color: #1565C0 !important;
    }

    [data-testid="baseButton-secondary"] {
        background-color: #FFFFFF !important;
        color: #2C3E50 !important;
        border-color: #2C3E50 !important;
    }

    [data-testid="baseButton-secondary"]:hover {
        border-color: #34495E !important;
        color: #2C3E50 !important;
        background-color: #F5F5F5 !important;
    }

    [data-testid="stDownloadButton"] button {
        color: #FFFFFF !important;
        text-decoration: none !important;
    }

    [data-testid="stMarkdown"] {
        color: #333333;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    [data-testid="stMetricLabel"] {
        color: #34495E;
        font-size: 16px;
        font-weight: 600;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    [data-testid="stMetricValue"] {
        color: #1E88E5;
        font-size: 28px;
        font-weight: bold;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    [data-testid="stMetricDelta"] {
        color: #43A047;
        font-size: 14px;
        font-weight: 500;
        font-family: "Andale Mono", AndaleMono, monospace;
    }

    [data-testid="stDateInput"] {
        background-color: rgba(255, 255, 255, 0);
        color: #2C3E50;
    }

    .st-ct { border-bottom-color: #2C3E50; }
    .st-cs { border-top-color: #2C3E50; }
    .st-cq { border-left-color: #2C3E50; }
    .st-cr { border-right-color: #2C3E50; }

    [data-testid="stWidgetLabel"] {
        font-size: 14px;
        color: #333333;
        background-color: rgba(255, 255, 255, 0);
    }

    .st-cn { color: #2C3E50; }
    .st-fa::after { background-color: #34495E; }

    .st-g2 { color: #2C3E50; }
    .st-g3:hover { color: #34495E; }
    .st-g5 { background-color: #2C3E50; }
    .st-fy { color: #34495E; }

    iframe {
        border: 10px solid #E5E8E8;
        border-radius: 5px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        background-color: #FFFFFF !important;
    }
    </style>
"""

st.markdown(custom_css, unsafe_allow_html=True)

default_client = os.getenv("SQL_SERVER_DATABASE", "lineage")
available_databases_raw = os.getenv("SQL_SERVER_AVAILABLE_DATABASES", default_client)
available_databases = [db.strip() for db in available_databases_raw.split(",") if db.strip()]

if "selected_database" not in st.session_state:
    st.session_state.selected_database = (
        default_client if default_client in available_databases else available_databases[0]
    )

client = st.session_state.selected_database


def _reset_database_state():
    for key in [
        "edge_data",
        "unique_dates",
        "selected_date",
        "main_graph",
        "graph",
        "status",
        "target",
        "wave",
        "flow_state",
        "flow_state_key",
        "flow_state_highlight_target",
        "flow_state_gen_up",
        "flow_state_gen_down",
        "flow_clicked_id",
        "flow_highlighted_id",
        "ignore_component_selection",
        "selected_id",
    ]:
        if key in st.session_state:
            del st.session_state[key]


def _on_database_change():
    _reset_database_state()
    st.session_state.session = _get_sql_server_connection()

    if st.session_state.session is None:
        st.session_state.demo_mode = True
        load_demo_graph()
    else:
        st.session_state.demo_mode = False
        load_graph(st.session_state.session, st.session_state.selected_database)

    all_nodes = list(st.session_state.main_graph.nodes)
    st.session_state.node = [all_nodes[0]] if all_nodes else []
    st.session_state.selected_id = st.session_state.node[0] if st.session_state.node else None

    create_flow()
    st.rerun()


if "session" not in st.session_state:
    session = _get_sql_server_connection()

    if session is not None:
        st.success("Connected to local SQL Server!")

    if session is None:
        st.session_state.demo_mode = True
        st.session_state.session = None
        load_demo_graph()
        st.info("**Demo mode** — Using sample data. Set SQL Server env vars for real data.")
    else:
        st.session_state.demo_mode = False

    st.session_state.session = session

init_colors()

if "key" not in st.session_state:
    st.session_state.key = 0

if "lineage_generations_upstream" not in st.session_state:
    st.session_state.lineage_generations_upstream = 2

if "lineage_generations_downstream" not in st.session_state:
    st.session_state.lineage_generations_downstream = 2

if "main_graph" not in st.session_state:
    load_graph(st.session_state.session, client)

all_nodes = list(st.session_state.main_graph.nodes)

with st.sidebar:
    st.selectbox(
        "Select database",
        available_databases,
        key="selected_database",
        on_change=_on_database_change,
    )

    st.selectbox(
        "Select date of lineage ingestion:",
        st.session_state.unique_dates,
        key="selected_date",
        on_change=lambda: load_graph(st.session_state.session, st.session_state.selected_database),
    )

    def _on_node_change():
        st.session_state.flow_clicked_id = None
        st.session_state.flow_highlighted_id = None
        st.session_state.ignore_component_selection = True
        for k in ("flow_state", "flow_state_key"):
            if k in st.session_state:
                del st.session_state[k]
        create_flow()

    default_selection = [all_nodes[0]] if all_nodes else []
    st.multiselect(
        "Select node to view lineage for",
        all_nodes,
        default=default_selection,
        on_change=_on_node_change,
        key="node",
    )

    def _on_generations_change():
        for k in (
            "flow_state",
            "flow_state_key",
            "flow_state_highlight_target",
            "flow_state_gen_up",
            "flow_state_gen_down",
        ):
            if k in st.session_state:
                del st.session_state[k]
        create_flow()
        st.rerun()

    with st.expander("Lineage depth", expanded=True):
        st.caption(
            "How many generations (steps) to show from the selected node. "
            "**0** = show none, **-1** = show all, **1+** = that many levels."
        )
        st.number_input(
            "Upstream generations (-1 = all, 0 = none)",
            min_value=-1,
            max_value=20,
            value=st.session_state.get("lineage_generations_upstream", 2),
            key="lineage_generations_upstream",
            on_change=_on_generations_change,
        )
        st.number_input(
            "Downstream generations (-1 = all, 0 = none)",
            min_value=-1,
            max_value=20,
            value=st.session_state.get("lineage_generations_downstream", 2),
            key="lineage_generations_downstream",
            on_change=_on_generations_change,
        )

if "node" not in st.session_state:
    st.session_state.node = [all_nodes[0]] if all_nodes else []

if "graph" not in st.session_state:
    create_flow()

overview_nodes_and_status()

col_title, col_clear = st.columns([3, 1])
with col_title:
    st.markdown("### Lineage graph")
with col_clear:
    if st.session_state.get("flow_clicked_id") and st.button("Clear lineage highlight", use_container_width=True):
        st.session_state.flow_clicked_id = None
        st.session_state.ignore_component_selection = True
        st.rerun()

selected_nodes = st.session_state.get("node", [])
st.session_state.selected_id = selected_nodes[0] if selected_nodes else None

g: nx.DiGraph = st.session_state.graph
if g is not None and len(g.nodes) > 0:
    def _normalize_status(value) -> str:
        if value is None:
            return "Not started"
        s = str(value).strip()
        s_lower = s.lower()

        if s_lower in {"not started", "not_started", "notstarted"}:
            return "Not started"
        if s_lower in {"in progress", "in_progress", "inprogress"}:
            return "In progress"
        if s_lower in {"ready for code review", "ready for review", "code review", "cr"}:
            return "Ready for code review"
        if s_lower == "uat":
            return "UAT"
        if s_lower.startswith("completed"):
            return "Completed"
        return s

    def _node_status(schema: str, table: str) -> str:
        status_df = st.session_state.get("status")
        if status_df is None or len(status_df) == 0:
            return "Not started"
        filtered = status_df[
            (status_df["SCHEMANAME"] == schema) & (status_df["TABLENAME"] == table)
        ]
        if len(filtered) == 0:
            return "Not started"
        try:
            raw = filtered.sort_values("UPDATE_TIME", ascending=False).iloc[0]["STATUS"]
        except Exception:
            raw = None
        return _normalize_status(raw)

    status_to_color = {
        "Not started": st.session_state.get("col_not_started", "#D6DBDF"),
        "In progress": st.session_state.get("col_in_progress", "#3498DB"),
        "Ready for code review": st.session_state.get("col_cr", "#F39C12"),
        "UAT": st.session_state.get("col_uat", "#F1C40F"),
        "Completed": st.session_state.get("col_sign_off", "#2ECC71"),
    }

    COLOR_UPSTREAM = "#9CAF88"
    COLOR_DOWNSTREAM = "#D4A5A5"
    COLOR_CLICKED = "#3498DB"
    COLOR_UNRELATED = "#BDC3C7"

    current_key = st.session_state.get("key", 0)

    highlight_target = st.session_state.get("flow_clicked_id")
    if highlight_target and highlight_target not in g.nodes:
        highlight_target = None

    _raw_up = st.session_state.get("lineage_generations_upstream", 2)
    _raw_down = st.session_state.get("lineage_generations_downstream", 2)
    gen_up = None if _raw_up == -1 else _raw_up
    gen_down = None if _raw_down == -1 else _raw_down

    if highlight_target and highlight_target in g:
        up_nodes = ancestors_within_generations(g, highlight_target, gen_up)
        down_nodes = descendants_within_generations(g, highlight_target, gen_down)
        display_nodes = {highlight_target} | up_nodes | down_nodes
        g_display = g.subgraph(display_nodes).copy()
    else:
        g_display = g

    graph_changed = (
        "flow_state" not in st.session_state
        or st.session_state.get("flow_state_key") != current_key
        or st.session_state.get("flow_state_highlight_target") != highlight_target
        or st.session_state.get("flow_state_gen_up") != gen_up
        or st.session_state.get("flow_state_gen_down") != gen_down
    )
    highlight_changed = (highlight_target != st.session_state.get("flow_highlighted_id"))

    def _get_node_color(n, ancestors=frozenset(), descendants=frozenset()):
        if highlight_target:
            if n == highlight_target:
                return COLOR_CLICKED
            if n in ancestors:
                return COLOR_UPSTREAM
            if n in descendants:
                return COLOR_DOWNSTREAM
            return COLOR_UNRELATED

        schema, table = n.split("##", 1) if "##" in n else ("", str(n))
        status = _node_status(schema, table)
        color = status_to_color.get(status, "#1E88E5")
        if selected_nodes and n in selected_nodes:
            color = "#E53935"
        return color

    def _get_edge_style(u, v, ancestors, descendants):
        marker_end = {"type": "arrow"}
        if highlight_target:
            is_upstream = (v == highlight_target or v in ancestors) and u in ancestors
            is_downstream = (u == highlight_target or u in descendants) and v in descendants
            if is_upstream:
                return {"stroke": COLOR_UPSTREAM, "strokeWidth": 3}, {**marker_end, "color": COLOR_UPSTREAM}
            if is_downstream:
                return {"stroke": COLOR_DOWNSTREAM, "strokeWidth": 3}, {**marker_end, "color": COLOR_DOWNSTREAM}
            return {"stroke": COLOR_UNRELATED, "strokeWidth": 1, "opacity": 0.4}, {**marker_end, "color": COLOR_UNRELATED}
        return {}, {**marker_end, "color": "#64748B"}

    if graph_changed:
        positions = compute_dag_layout(g_display, node_width=260, node_height=100)
        ancestors = set()
        descendants = set()
        if highlight_target and highlight_target in g_display.nodes:
            ancestors = nx.ancestors(g_display, highlight_target)
            descendants = nx.descendants(g_display, highlight_target)

        nodes = []
        for n in g_display.nodes():
            schema, table = n.split("##", 1) if "##" in n else ("", str(n))
            color = _get_node_color(n, ancestors, descendants)
            node_type = "input" if g_display.in_degree(n) == 0 else ("output" if g_display.out_degree(n) == 0 else "default")
            pos = positions.get(n, {"x": 0, "y": 0})
            nodes.append(
                StreamlitFlowNode(
                    id=n,
                    pos=(pos["x"], pos["y"]),
                    data={"content": table},
                    node_type=node_type,
                    source_position="right",
                    target_position="left",
                    style={"background": color, "borderRadius": "4px"},
                )
            )

        edges = []
        for i, (u, v) in enumerate(g_display.edges()):
            edge_style, marker_end = _get_edge_style(u, v, ancestors, descendants)
            edges.append(
                StreamlitFlowEdge(f"e_{u}_{v}_{i}", u, v, marker_end=marker_end, style=edge_style)
            )

        st.session_state.flow_state = StreamlitFlowState(nodes=nodes, edges=edges, selected_id=highlight_target)
        st.session_state.flow_state_key = current_key
        st.session_state.flow_state_highlight_target = highlight_target
        st.session_state.flow_state_gen_up = gen_up
        st.session_state.flow_state_gen_down = gen_down
        st.session_state.flow_highlighted_id = highlight_target

    elif highlight_changed:
        existing = st.session_state.flow_state
        ancestors = set()
        descendants = set()
        if highlight_target and highlight_target in g_display.nodes:
            ancestors = nx.ancestors(g_display, highlight_target)
            descendants = nx.descendants(g_display, highlight_target)

        for nd in existing.nodes:
            nd.style = {"background": _get_node_color(nd.id, ancestors, descendants), "borderRadius": "4px"}

        for ed in existing.edges:
            edge_style, marker_end = _get_edge_style(ed.source, ed.target, ancestors, descendants)
            ed.style = edge_style
            ed.marker_end = marker_end

        existing.selected_id = highlight_target
        st.session_state.flow_highlighted_id = highlight_target

    layout = (
        ManualLayout() if not graph_changed
        else LayeredLayout(direction="right", node_node_spacing=80, node_layer_spacing=120)
    )

    returned_state = streamlit_flow(
        "lineage_flow",
        st.session_state.flow_state,
        layout=layout,
        fit_view=graph_changed,
        height=600,
        show_minimap=True,
        hide_watermark=True,
        get_node_on_click=True,
    )
    st.session_state.flow_state = returned_state

    new_clicked = (
        returned_state.selected_id
        if returned_state.selected_id and returned_state.selected_id in g_display.nodes
        else None
    )

    if st.session_state.pop("ignore_component_selection", False):
        pass
    else:
        if new_clicked is not None and new_clicked != st.session_state.get("flow_clicked_id"):
            st.session_state.flow_clicked_id = new_clicked
            st.rerun()

else:
    st.info("No lineage graph to display for the selected node/date.")

demo_mode = st.session_state.get("demo_mode", False)
file_path = ""

with st.sidebar:
    with st.expander("Operations", expanded=True):
        if st.session_state.selected_id is not None:
            show_status(st.session_state.selected_id)
            if demo_mode:
                st.caption("Read-only in demo mode")
            else:
                status_df = st.session_state.status
                try:
                    file_path = status_df[
                        status_df["TABLENAME"] == st.session_state.selected_id.split("##")[1]
                    ]["FILE_NAME"].values[0]
                except Exception:
                    file_path = ""

                status = st.selectbox(
                    "Change migration status:",
                    [
                        "Not started",
                        "In progress",
                        "Ready for code review",
                        "UAT",
                        "Completed - Signed off",
                        "Completed - No UAT",
                        "Completed - No effort",
                    ],
                )
                if st.button("Update status"):
                    change_status(
                        file_path,
                        st.session_state.selected_id.split("##")[0],
                        st.session_state.selected_id.split("##")[1],
                        status,
                        st.session_state.session,
                        st.session_state.selected_database,
                    )

with st.sidebar:
    with st.expander("Project Management", expanded=False):
        if st.session_state.selected_id is not None:
            show_target_status(st.session_state.selected_id)
            if not demo_mode:
                target_status = st.selectbox(
                    "Change target status:",
                    ["Not a target", "Target", "A&A target", "D&A target"],
                )
                if st.button("Set as Target Table"):
                    set_target_status(
                        file_path,
                        st.session_state.selected_id.split("##")[0],
                        st.session_state.selected_id.split("##")[1],
                        target_status,
                        st.session_state.session,
                        st.session_state.selected_database,
                    )

                show_wave(st.session_state.selected_id)
                wave = st.selectbox(
                    "Change wave",
                    ["", "Wave 1", "Wave 2", "Wave 3", "Wave 4", "Wave 5", "Wave 6", "Wave 7", "Wave 8", "Wave 9", "Wave 10"],
                )
                if st.button("Set wave"):
                    set_wave(
                        file_path,
                        st.session_state.selected_id.split("##")[0],
                        st.session_state.selected_id.split("##")[1],
                        wave,
                        st.session_state.session,
                        st.session_state.selected_database,
                    )

if "node_status" not in st.session_state:
    st.session_state.node_status = ""

if st.session_state.get("flow_clicked_id"):
    st.caption("**Lineage highlight** — Green = upstream · Blue = selected · Red = downstream · Gray = unrelated")

st.write("Legend:")
legend_columns = st.columns(5)
with legend_columns[0]:
    st.color_picker("Not started:", "#D6DBDF", key="col_not_started", on_change=create_flow)
with legend_columns[1]:
    st.color_picker("In progress:", "#3498DB", key="col_in_progress", on_change=create_flow)
with legend_columns[2]:
    st.color_picker("Code review:", "#F39C12", key="col_cr", on_change=create_flow)
with legend_columns[3]:
    st.color_picker("UAT:", "#F1C40F", key="col_uat", on_change=create_flow)
with legend_columns[4]:
    st.color_picker("Completed:", "#2ECC71", key="col_sign_off", on_change=create_flow)

if st.session_state.selected_id is not None:
    with st.expander(f"Status history of: {st.session_state.selected_id}", expanded=True):
        schema = st.session_state.selected_id.split("##")[0]
        table = st.session_state.selected_id.split("##")[1]
        status_df = st.session_state.status[
            (st.session_state.status["SCHEMANAME"] == schema)
            & (st.session_state.status["TABLENAME"] == table)
        ]
        st.dataframe(status_df, use_container_width=True)