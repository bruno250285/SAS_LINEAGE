from __future__ import annotations

import pandas as pd
import streamlit as st
import networkx as nx


def compute_dag_layout(
    g: nx.DiGraph,
    node_width: float = 220,
    node_height: float = 70,
    min_spacing: bool = True,
) -> dict:
    positions = {}
    try:
        layers = list(nx.topological_generations(g))
        for layer_idx, layer_nodes in enumerate(layers):
            for rank, node in enumerate(sorted(layer_nodes, key=str)):
                positions[node] = {
                    "x": layer_idx * node_width,
                    "y": rank * node_height,
                }
    except Exception:
        raw_pos = nx.spring_layout(g, seed=42, k=2.0)
        for node, (x, y) in raw_pos.items():
            positions[node] = {
                "x": x * node_width * 4,
                "y": y * node_height * 4,
            }
    return positions


def _fetch_df(conn, sql: str, params=None) -> pd.DataFrame:
    return pd.read_sql(sql, conn, params=params)


def _exec_sql(conn, sql: str, params=None) -> None:
    cur = conn.cursor()
    try:
        if params is None:
            cur.execute(sql)
        else:
            cur.execute(sql, params)
        conn.commit()
    finally:
        try:
            cur.close()
        except Exception:
            pass


def _fq_table(client: str, schema: str, table: str) -> str:
    return f"[{client}].[{schema}].[{table}]"


@st.cache_data(ttl=300)
def _cached_fetch_graph(_conn, client: str) -> pd.DataFrame:
    sql = f"SELECT * FROM {_fq_table(client, 'lineage', 'graph')}"
    return _fetch_df(_conn, sql)


def _build_edge_data(edges: list, load_time: str) -> pd.DataFrame:
    df = pd.DataFrame(
        [
            {
                "SOURCE_SCHEMA": u.split("##")[0],
                "SOURCE_TABLE": u.split("##")[1],
                "DESTINATION_SCHEMA": v.split("##")[0],
                "DESTINATION_TABLE": v.split("##")[1],
                "LOAD_TIME": load_time,
            }
            for u, v in edges
        ]
    )
    df["source"] = df["SOURCE_SCHEMA"] + "##" + df["SOURCE_TABLE"]
    df["destination"] = df["DESTINATION_SCHEMA"] + "##" + df["DESTINATION_TABLE"]
    return df


def _build_large_demo_edges() -> list:
    edges = []
    raw = [f"RAW##src_{i}" for i in range(5)]
    stg = [f"STG##stg_{i}" for i in range(10)]

    for i, r in enumerate(raw):
        edges.append((r, stg[i * 2]))
        edges.append((r, stg[min(i * 2 + 1, 9)]))

    mart1 = [f"MART##mart1_{i}" for i in range(15)]
    for i, s in enumerate(stg):
        edges.append((s, mart1[i % 15]))
        if i + 5 < 15:
            edges.append((s, mart1[(i + 5) % 15]))

    mart2 = [f"MART##mart2_{i}" for i in range(15)]
    for i, m in enumerate(mart1):
        edges.append((m, mart2[i % 15]))
        edges.append((m, mart2[(i + 3) % 15]))

    sinks = [f"MART##sink_{i}" for i in range(5)]
    for i, m in enumerate(mart2):
        edges.append((m, sinks[i % 5]))

    return edges


def load_demo_graph():
    load_time_small = "2025-01-15 10:00:00"
    load_time_large = "2025-02-01 12:00:00"

    edges_small = [
        ("RAW##customers", "STG##stg_customers"),
        ("RAW##orders", "STG##stg_orders"),
        ("RAW##products", "STG##stg_products"),
        ("STG##stg_customers", "MART##customers"),
        ("STG##stg_orders", "MART##orders"),
        ("STG##stg_products", "MART##products"),
        ("MART##customers", "MART##customers_enriched"),
        ("MART##orders", "MART##customers_enriched"),
    ]

    df_small = _build_edge_data(edges_small, load_time_small)
    df_large = _build_edge_data(_build_large_demo_edges(), load_time_large)
    edge_data = pd.concat([df_small, df_large], ignore_index=True)

    st.session_state.edge_data = edge_data
    st.session_state.unique_dates = sorted(edge_data["LOAD_TIME"].unique())[::-1]

    if "selected_date" not in st.session_state:
        st.session_state.selected_date = st.session_state.unique_dates[0]

    filtered = edge_data[edge_data["LOAD_TIME"] == st.session_state.selected_date]
    st.session_state.main_graph = nx.from_pandas_edgelist(
        filtered,
        source="source",
        target="destination",
        create_using=nx.DiGraph(),
    )

    empty_status = pd.DataFrame(
        columns=[
            "FILE_NAME",
            "SCHEMANAME",
            "TABLENAME",
            "STATUS",
            "UPDATED_BY",
            "UPDATE_TIME",
            "LINEAGE_TIMESTAMP",
        ]
    )
    st.session_state.status = empty_status
    st.session_state.target = empty_status.copy()
    st.session_state.wave = pd.DataFrame(
        columns=[
            "FILE_NAME",
            "SCHEMANAME",
            "TABLENAME",
            "WAVE",
            "UPDATED_BY",
            "UPDATE_TIME",
            "LINEAGE_TIMESTAMP",
        ]
    )


def init_colors():
    if "col_sand" not in st.session_state:
        st.session_state.col_not_started = "#D6DBDF"
        st.session_state.col_in_progress = "#3498DB"
        st.session_state.col_cr = "#F39C12"
        st.session_state.col_uat = "#F1C40F"
        st.session_state.col_sign_off = "#2ECC71"


def load_graph(conn, client):
    if st.session_state.get("demo_mode") or conn is None:
        load_demo_graph()
        return

    if "edge_data" not in st.session_state:
        with st.spinner("Loading graph from SQL Server..."):
            st.session_state.edge_data = _cached_fetch_graph(conn, client)

    st.session_state.edge_data["source"] = (
        st.session_state.edge_data["SOURCE_SCHEMA"]
        + "##"
        + st.session_state.edge_data["SOURCE_TABLE"]
    )
    st.session_state.edge_data["destination"] = (
        st.session_state.edge_data["DESTINATION_SCHEMA"]
        + "##"
        + st.session_state.edge_data["DESTINATION_TABLE"]
    )

    if "unique_dates" not in st.session_state:
        st.session_state.unique_dates = sorted(
            st.session_state.edge_data["LOAD_TIME"].unique()
        )[::-1]

    if "selected_date" not in st.session_state:
        st.session_state.selected_date = st.session_state.unique_dates[0]

    edge_data = st.session_state.edge_data[
        st.session_state.edge_data["LOAD_TIME"] == st.session_state.selected_date
    ]

    st.session_state.main_graph = nx.from_pandas_edgelist(
        edge_data,
        source="source",
        target="destination",
        create_using=nx.DiGraph(),
    )

    if "status" not in st.session_state:
        st.session_state.status = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'status')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )

    if "target" not in st.session_state:
        st.session_state.target = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'target')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )

    if "wave" not in st.session_state:
        st.session_state.wave = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'wave')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )


def change_layout():
    create_flow()


def change_status(file_path, schema, table, status, conn, client):
    query = f"""
    INSERT INTO {_fq_table(client, 'lineage', 'status')}
        (FILE_NAME, SCHEMANAME, TABLENAME, STATUS, UPDATED_BY, UPDATE_TIME, LINEAGE_TIMESTAMP)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
    """

    with st.spinner("Updating status in SQL Server..."):
        if (
            st.session_state.selected_id == f"{schema}.{table}"
            and status == st.session_state.node_status
        ):
            st.error("Status is already set to the selected value")
            st.stop()

        selected_date_str = str(st.session_state.selected_date)
        updated_by = st.session_state.get("user", "")

        _exec_sql(
            conn,
            query,
            (file_path, schema, table, status, updated_by, selected_date_str),
        )

        st.session_state.status = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'status')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )

    create_flow()
    st.session_state.key += 1
    st.write(f"Status of {schema}.{table} changed to {status}")


def show_status(node):
    try:
        st.session_state.node_status = (
            st.session_state.status[
                (st.session_state.status["SCHEMANAME"] == node.split("##")[0])
                & (st.session_state.status["TABLENAME"] == node.split("##")[1])
            ]
            .sort_values("UPDATE_TIME", ascending=False)
            .iloc[0]["STATUS"]
        )
    except IndexError:
        st.session_state.node_status = "Not started"


def set_target_status(file_path, schema, table, status, conn, client):
    query = f"""
    INSERT INTO {_fq_table(client, 'lineage', 'target')}
        (FILE_NAME, SCHEMANAME, TABLENAME, STATUS, UPDATED_BY, UPDATE_TIME, LINEAGE_TIMESTAMP)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
    """

    with st.spinner("Updating target in SQL Server..."):
        if (
            st.session_state.selected_id == f"{schema}.{table}"
            and status == st.session_state.node_target
        ):
            st.error("Target is already set to the selected value")
            st.stop()

        selected_date_str = str(st.session_state.selected_date)
        updated_by = st.session_state.get("user", "")

        _exec_sql(
            conn,
            query,
            (file_path, schema, table, status, updated_by, selected_date_str),
        )

        st.session_state.target = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'target')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )

    create_flow()
    st.session_state.key += 1
    st.write(f"Target status of {schema}.{table} changed to {status}")


def show_target_status(node):
    try:
        st.session_state.node_target = (
            st.session_state.target[
                (st.session_state.target["SCHEMANAME"] == node.split("##")[0])
                & (st.session_state.target["TABLENAME"] == node.split("##")[1])
            ]
            .sort_values("UPDATE_TIME", ascending=False)
            .iloc[0]["STATUS"]
        )
        st.code(f"Target status: {st.session_state.node_target}", language="python")
    except IndexError:
        st.session_state.node_target = "Not a target"
        st.code("Not a target", language="python")


def set_wave(file_path, schema, table, wave, conn, client):
    query = f"""
    INSERT INTO {_fq_table(client, 'lineage', 'wave')}
        (FILE_NAME, SCHEMANAME, TABLENAME, WAVE, UPDATED_BY, UPDATE_TIME, LINEAGE_TIMESTAMP)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
    """

    with st.spinner("Updating wave in SQL Server..."):
        selected_date_str = str(st.session_state.selected_date)
        updated_by = st.session_state.get("user", "")

        _exec_sql(
            conn,
            query,
            (file_path, schema, table, wave, updated_by, selected_date_str),
        )

        st.session_state.wave = _fetch_df(
            conn,
            f"""
            SELECT *
            FROM {_fq_table(client, 'lineage', 'wave')}
            ORDER BY SCHEMANAME, TABLENAME, UPDATE_TIME DESC
            """,
        )

    create_flow()
    st.session_state.key += 1
    st.write(f"Wave of {schema}.{table} changed to {wave}")


def show_wave(node):
    try:
        st.session_state.node_wave = (
            st.session_state.wave[
                (st.session_state.wave["SCHEMANAME"] == node.split("##")[0])
                & (st.session_state.wave["TABLENAME"] == node.split("##")[1])
            ]
            .sort_values("UPDATE_TIME", ascending=False)
            .iloc[0]["WAVE"]
        )
        st.code(f"Current wave: {st.session_state.node_wave}", language="python")
    except IndexError:
        st.session_state.node_wave = "No wave"
        st.code("No wave set", language="python")


def ancestors_within_generations(g: nx.DiGraph, node, generations: int | None) -> set:
    if node not in g:
        return set()
    if generations is None:
        return set(nx.ancestors(g, node))
    if generations == 0:
        return set()
    rev = g.reverse(copy=False)
    lengths = nx.single_source_shortest_path_length(rev, node)
    return {v for v, d in lengths.items() if 1 <= d <= generations}


def descendants_within_generations(g: nx.DiGraph, node, generations: int | None) -> set:
    if node not in g:
        return set()
    if generations is None:
        return set(nx.descendants(g, node))
    if generations == 0:
        return set()
    lengths = nx.single_source_shortest_path_length(g, node)
    return {v for v, d in lengths.items() if 1 <= d <= generations}


def get_subgraph():
    selected_nodes = st.session_state.get("node", [])
    graph = st.session_state.main_graph

    selected_nodes = [n for n in selected_nodes if n in graph.nodes]

    if not selected_nodes:
        selected_nodes = [next(iter(graph.nodes))] if len(graph.nodes) > 0 else []
        st.session_state.node = selected_nodes

    gen_up = st.session_state.get("lineage_generations_upstream", 2)
    gen_down = st.session_state.get("lineage_generations_downstream", 2)
    gen_up = None if gen_up == -1 else gen_up
    gen_down = None if gen_down == -1 else gen_down

    ancestors = []
    successors = []
    for n in selected_nodes:
        if n not in graph:
            continue
        ancestors.append(ancestors_within_generations(graph, n, gen_up))
        successors.append(descendants_within_generations(graph, n, gen_down))

    ancestors_flat = [item for sublist in ancestors for item in sublist]
    successors_flat = [item for sublist in successors for item in sublist]

    related_nodes = set(ancestors_flat + successors_flat + selected_nodes)

    if related_nodes:
        st.session_state.graph = nx.subgraph(graph, related_nodes)
    else:
        st.session_state.graph = graph.copy()


def overview_nodes_and_status():
    status_counts = {
        "Not started": 0,
        "In progress": 0,
        "Ready for code review": 0,
        "UAT": 0,
        "Completed - Signed off": 0,
        "Completed - No UAT": 0,
        "Completed - No effort": 0,
        "Other": 0,
    }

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
            if s in status_counts:
                return s
            if "no uat" in s_lower:
                return "Completed - No UAT"
            if "no effort" in s_lower:
                return "Completed - No effort"
            return "Completed - Signed off"

        return s if s in status_counts else "Other"

    for node in st.session_state.graph.nodes:
        schema, table = node.split("##")
        filtered_status = st.session_state.status[
            (st.session_state.status["SCHEMANAME"] == schema)
            & (st.session_state.status["TABLENAME"] == table)
        ]
        try:
            raw_status = filtered_status.sort_values("UPDATE_TIME", ascending=False).iloc[0]["STATUS"]
            node_status = _normalize_status(raw_status)
            status_counts[node_status] += 1
        except IndexError:
            status_counts["Not started"] += 1

    total_nodes = sum(status_counts.values())
    completed_statuses = [status for status in status_counts if status.startswith("Completed")]
    total_completed = sum(status_counts[status] for status in completed_statuses)

    non_completed_counts = {
        status: count for status, count in status_counts.items()
        if not status.startswith("Completed")
    }

    st.markdown("### Status Overview")

    st.markdown(
        """
        <style>
        .status-box {
            background-color: #F8F9F9;
            border: 1px solid #E5E8E8;
            border-radius: 5px;
            padding: 15px;
            text-align: center;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
            height: 100%;
            min-height: 150px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
        }
        .status-label {
            color: #34495E;
            font-size: 14px;
            font-weight: 600;
            margin-bottom: 5px;
            font-family: "Andale Mono", AndaleMono, monospace;
        }
        .status-value {
            color: #1E88E5;
            font-size: 24px;
            font-weight: bold;
            margin-bottom: 5px;
            font-family: "Andale Mono", AndaleMono, monospace;
        }
        .status-delta {
            color: #43A047;
            font-size: 12px;
            font-weight: 500;
            font-family: "Andale Mono", AndaleMono, monospace;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    def render_box(label, value, percentage):
        return f"""
        <div class="status-box">
            <div class="status-label">{label}</div>
            <div class="status-value">{value}</div>
            <div class="status-delta">{percentage}</div>
        </div>
        """

    cols = st.columns(len(non_completed_counts) + 1)

    with cols[0]:
        percentage = f"{total_completed/total_nodes:.1%}" if total_nodes > 0 else "0%"
        st.markdown(render_box("Completed", total_completed, percentage), unsafe_allow_html=True)

    for i, (status, count) in enumerate(non_completed_counts.items()):
        with cols[i + 1]:
            percentage = f"{count/total_nodes:.1%}" if total_nodes > 0 else "0%"
            st.markdown(render_box(status, count, percentage), unsafe_allow_html=True)

    if total_completed > 0:
        st.markdown("#### Completed Breakdown")
        completed_cols = st.columns(len(completed_statuses))

        for i, status in enumerate(completed_statuses):
            with completed_cols[i]:
                count = status_counts[status]
                percentage = f"{count/total_completed:.1%}" if total_completed > 0 else "0%"
                label = status.replace("Completed - ", "")
                st.markdown(render_box(label, count, percentage), unsafe_allow_html=True)

    return total_nodes


def create_flow():
    get_subgraph()
    st.session_state.key = st.session_state.get("key", 0) + 1


def update_key():
    st.session_state.key += 1