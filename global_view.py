"""
Mauo VPP OS v5.0 — 全球资产概览视图 (美化版)
"""
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from config.registry import ASSETS, BASELINE_DATE, get_aggregate_metrics
from ui.chart_factory import create_figure, create_pie, COLORS


def render_global_view(UI: dict):
    """渲染全球资产概览"""
    col_title, col_refresh = st.columns([8, 2])
    with col_title:
        st.header(UI["global_header"])
    with col_refresh:
        st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
        if st.button(UI["refresh_btn"], key="global_refresh", use_container_width=True):
            st.rerun()

    # 地图
    m_df = pd.DataFrame([
        {"lat": a.lat, "lon": a.lon, "size": max(a.cap_mwh * 50, 20)}
        for a in ASSETS.values()
    ])
    st.map(m_df, size="size")
    st.caption(f"📅 {UI['baseline']}: {BASELINE_DATE}")

    # 动态聚合指标
    metrics = get_aggregate_metrics()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(UI["agg_cap"], f"{metrics['total_cap_mwh']} MWh", f"{metrics['asset_count']} nodes")
    c2.metric(UI["realtime_p"], f"{metrics['realtime_p_mw']} MW", "Active")
    c3.metric(UI["carbon"], f"{int(metrics['annual_carbon_t']):,} t")
    c4.metric(UI["avg_soh"], f"{metrics['avg_soh']}%")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric(UI["dr_cap"], f"{metrics['dr_total_mw']} MW")
    c6.metric(UI["v2g_cap"], f"{metrics['v2g_cap_mwh']} MWh")
    c7.metric(UI["asset_count"], f"{metrics['asset_count']}")
    c8.metric(UI["markets_label"], "Spot+FCR+aFRR+Cap")

    st.divider()

    # 资产类型分布饼图
    col1, col2 = st.columns(2)
    with col1:
        type_counts = {}
        for a in ASSETS.values():
            t = a.asset_type
            type_counts[t] = type_counts.get(t, 0) + 1
        fig_type = create_pie(
            list(type_counts.keys()), list(type_counts.values()),
            title=UI["asset_type_dist"], height=300,
        )
        st.plotly_chart(fig_type, use_container_width=True, key="global_pie_type")

    with col2:
        names = [a.name_en for a in ASSETS.values()]
        caps = [a.cap_mwh for a in ASSETS.values()]
        fig_cap = create_figure(height=300, title=UI["cap_by_asset"])
        fig_cap.add_trace(go.Bar(
            x=names, y=caps,
            marker_color=[COLORS['primary'], COLORS['secondary'],
                          COLORS['accent'], COLORS['warning'],
                          COLORS['purple'], COLORS['orange']][:len(names)],
            marker=dict(line=dict(width=0), opacity=0.9),
        ))
        fig_cap.update_layout(xaxis=dict(tickangle=-15, tickfont=dict(size=10)))
        st.plotly_chart(fig_cap, use_container_width=True, key="global_bar_cap")

    st.divider()

    # 资产详情表
    st.subheader(UI["asset_registry"])
    table_data = []
    for k, a in ASSETS.items():
        table_data.append({
            UI["col_name"]: a.name_en,
            UI["col_type"]: a.asset_type,
            UI["col_location"]: f"{a.lat:.2f}, {a.lon:.2f}",
            UI["col_capacity"]: a.cap_mwh,
            UI["col_bess"]: len(a.bess_units),
            UI["col_hp"]: len(a.hp_units),
            UI["col_v2g"]: len(a.v2g_units),
            UI["col_dr"]: len(a.dr_resources),
            UI["col_markets"]: ", ".join(filter(None, [
                "Spot" if a.spot_market else None,
                "FCR" if a.fcr_eligible else None,
                "aFRR" if a.afrr_eligible else None,
                "Cap" if a.capacity_market else None,
            ])),
            UI["col_founded"]: a.founded,
        })
    st.dataframe(pd.DataFrame(table_data), use_container_width=True, hide_index=True)