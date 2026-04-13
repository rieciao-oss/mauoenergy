"""
Mauo VPP OS v5.0 — 项目深度下钻视图 (全功能版)
"""
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import json
from datetime import datetime

from config.registry import ASSETS, AssetNode
from config.images import get_site_image, SITE_IMAGES
from engine.dispatch import dispatch_core
from engine.monte_carlo import run_monte_carlo, investment_calculator, compute_daily_revenue
from engine.mpc import MPCEngine
from engine.protocols import NetworkSimulator
from ui.chart_factory import create_figure, create_dual_axis, create_gauge, create_pie, create_bar, COLORS


def _resample(df, time_days):
    if time_days >= 90:
        return df.resample('d').mean()
    elif time_days >= 30:
        return df.resample('6h').mean()
    return df


def render_detail_view(UI, selected_name, f_params, time_days):
    asset = ASSETS[selected_name]
    display_title = asset.name_en if st.session_state.lang == "EN" else selected_name

    site_img_url = get_site_image(asset.asset_type)
    st.markdown(
        f'<div style="position:relative; border-radius:12px; overflow:hidden; '
        f'margin-bottom:16px; border:1px solid rgba(0,212,255,0.15); '
        f'box-shadow:0 8px 32px rgba(0,0,0,0.4);">'
        f'<img src="{site_img_url}" style="width:100%; height:200px; object-fit:cover; filter:brightness(0.5);">'
        f'<div style="position:absolute; bottom:16px; left:24px; color:white;">'
        f'<h2 style="margin:0; color:white !important; -webkit-text-fill-color:white;">'
        f'{UI["detail_title"]}: {display_title}</h2>'
        f'<p style="margin:4px 0 0 0; color:#aabbcc; font-size:0.9rem;">'
        f'{asset.asset_type} | {asset.cap_mwh} MWh | {UI["founded_date"]}: {asset.founded}</p>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    col_info = st.columns(6)
    col_info[0].metric(UI["col_type"], asset.asset_type)
    col_info[1].metric(UI["col_capacity"], f"{asset.cap_mwh} MWh")
    col_info[2].metric(UI["col_bess"], f"{len(asset.bess_units)}")
    col_info[3].metric(UI["col_hp"], f"{len(asset.hp_units)}")
    col_info[4].metric("V2G/DR", f"{len(asset.v2g_units)}/{len(asset.dr_resources)}")
    with col_info[5]:
        if st.button(UI["refresh_btn"], key="detail_refresh"):
            st.rerun()

    hp_target_temp = 22.0
    if asset.hp_units:
        hp_target_temp = st.slider(UI["hp_target_temp"], 16.0, 30.0, 22.0, 0.5, key="hp_target_slider",
                                   help=UI["hp_demand_curve"])

    total_hours = time_days * 24
    dates = pd.date_range(end=datetime.now(), periods=total_hours, freq='h')
    dispatch = dispatch_core(total_hours, asset, hp_target_temp)

    df_data = {}
    for k, v in dispatch.items():
        if isinstance(v, np.ndarray) and v.ndim == 1 and len(v) == total_hours:
            df_data[k] = v
    df_plot = pd.DataFrame(df_data, index=dates)
    numeric_cols = [c for c in df_plot.columns if df_plot[c].dtype in [np.float64, np.int64, np.float32, np.int32]]
    df_r = _resample(df_plot[numeric_cols], time_days)
    plot_dates = df_r.index

    mc = run_monte_carlo(asset, f_params)

    tab_labels = [UI["tab_twin"], UI["tab_dispatch"], UI["tab_finance"]]
    if asset.v2g_units:
        tab_labels.append(UI["tab_v2g"])
    if asset.dr_resources:
        tab_labels.append(UI["tab_dr"])
    tab_labels += [UI["tab_carbon"], UI["tab_market"], UI["tab_network"], UI["tab_mpc"]]

    tabs = st.tabs(tab_labels)
    idx = 0

    with tabs[idx]:
        _render_twin(UI, asset, df_r, plot_dates)
    idx += 1
    with tabs[idx]:
        _render_dispatch(UI, asset, df_r, plot_dates, display_title)
    idx += 1
    with tabs[idx]:
        _render_finance(UI, asset, mc, f_params, dispatch, dates, time_days)
    idx += 1
    if asset.v2g_units:
        with tabs[idx]:
            _render_v2g(UI, asset, dispatch, dates, time_days)
        idx += 1
    if asset.dr_resources:
        with tabs[idx]:
            _render_dr(UI, asset, dispatch, dates, time_days)
        idx += 1
    with tabs[idx]:
        _render_carbon(UI, asset, dispatch, dates, time_days)
    idx += 1
    with tabs[idx]:
        _render_market(UI, asset, dispatch, dates, time_days)
    idx += 1
    with tabs[idx]:
        _render_network(UI, asset)
    idx += 1
    with tabs[idx]:
        _render_mpc(UI, asset, dispatch)


def _render_twin(UI, asset, df, plot_dates):
    st.subheader(UI["health_monitor"])
    col_b, col_h = st.columns(2)
    with col_b:
        st.markdown(f"#### {UI['bess_soc']}")
        if asset.bess_units:
            for b in asset.bess_units:
                st.progress(b.soc, text=f"{b.id} | SoC:{int(b.soc*100)}% | SoH:{int(b.soh*100)}% | Cyc:{b.cycles}")
        else:
            st.info("N/A")
    with col_h:
        st.markdown(f"#### {UI['hp_table']}")
        if asset.hp_units:
            cr = int(df['active_hps'].iloc[-1]) if 'active_hps' in df.columns else len(asset.hp_units)//2
            st.success(UI["dispatch_cmd"].format(n=cr))
            hp_d = [{'ID': u.id, UI['hp_col_hours']: u.hours, UI['hp_col_cop']: u.cop,
                      UI['hp_col_status']: UI['status_run'] if i < cr else UI['status_idle']}
                     for i, u in enumerate(sorted(asset.hp_units, key=lambda x: x.hours))]
            st.dataframe(pd.DataFrame(hp_d), use_container_width=True, hide_index=True)
            st.info(UI["life_tip"])
        else:
            st.info("N/A")

    if asset.hp_units and 'heating_demand' in df.columns:
        st.markdown(f"#### {UI['hp_demand_curve']}")
        fig = create_dual_axis(height=250)
        fig.add_trace(go.Scatter(x=plot_dates, y=df['temp'], name="Temp",
                                  line=dict(color=COLORS['orange'], width=1.5)), secondary_y=False)
        fig.add_trace(go.Scatter(x=plot_dates, y=df['heating_demand'], name=UI["hp_demand_factor"],
                                  fill='tozeroy', line=dict(color=COLORS['accent'], width=2),
                                  fillcolor='rgba(255,107,107,0.1)'), secondary_y=True)
        fig.update_yaxes(title_text="C", secondary_y=False)
        fig.update_yaxes(title_text="Factor", secondary_y=True)
        st.plotly_chart(fig, use_container_width=True, key="twin_hd")

    if asset.v2g_units:
        st.markdown("#### V2G Fleet")
        vc = st.columns(4)
        on = sum(1 for u in asset.v2g_units if u.available)
        vc[0].metric(UI["v2g_online"], f"{on}/{len(asset.v2g_units)}")
        vc[1].metric("Avg SoC", f"{np.mean([u.soc for u in asset.v2g_units])*100:.0f}%")
        vc[2].metric(UI["v2g_agg_cap"], f"{sum(u.battery_kwh for u in asset.v2g_units if u.available):.0f} kWh")
        vc[3].metric(UI["v2g_discharge"], f"{sum(u.max_discharge_kw for u in asset.v2g_units if u.available):.0f} kW")


def _render_dispatch(UI, asset, df, plot_dates, title):
    st.subheader(f"{title} - {UI['tab_dispatch']}")
    st.markdown(f"#### {UI['weather_title']}")
    wc = st.columns(4)
    if 'temp' in df.columns:
        wc[0].metric(UI["weather_avg_temp"], f"{df['temp'].mean():.1f}C", f"{df['temp'].min():.0f}~{df['temp'].max():.0f}")
    if 'solar_irradiance' in df.columns:
        wc[1].metric(UI["weather_peak_solar"], f"{df['solar_irradiance'].max():.0f} W/m2")
    if 'wind_speed' in df.columns:
        wc[2].metric(UI["weather_avg_wind"], f"{df['wind_speed'].mean():.1f} m/s")
    if 'humidity' in df.columns:
        wc[3].metric(UI["weather_avg_humidity"], f"{df['humidity'].mean():.0f}%")
    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**{UI['weather_solar_cloud']}**")
        fig = create_dual_axis(height=280)
        if 'solar_irradiance' in df.columns:
            fig.add_trace(go.Scatter(x=plot_dates, y=df['solar_irradiance'], name="Solar",
                                      line=dict(color='#FFD700', width=2), fill='tozeroy',
                                      fillcolor='rgba(255,215,0,0.1)'), secondary_y=False)
        if 'cloud_cover' in df.columns:
            fig.add_trace(go.Scatter(x=plot_dates, y=df['cloud_cover']*100, name="Cloud",
                                      line=dict(color='#8899aa', width=1, dash='dot')), secondary_y=True)
        st.plotly_chart(fig, use_container_width=True, key="disp_solar")
    with c2:
        st.markdown(f"**{UI['weather_wind_humidity']}**")
        fig = create_dual_axis(height=280)
        if 'wind_speed' in df.columns:
            fig.add_trace(go.Scatter(x=plot_dates, y=df['wind_speed'], name="Wind",
                                      line=dict(color=COLORS['primary'], width=2), fill='tozeroy',
                                      fillcolor='rgba(0,212,255,0.08)'), secondary_y=False)
        if 'humidity' in df.columns:
            fig.add_trace(go.Scatter(x=plot_dates, y=df['humidity'], name="Humidity",
                                      line=dict(color=COLORS['secondary'], width=1, dash='dot')), secondary_y=True)
        st.plotly_chart(fig, use_container_width=True, key="disp_wind")

    st.divider()
    st.markdown(f"**{UI['env_chart']}**")
    fig = create_dual_axis(height=280)
    fig.add_trace(go.Scatter(x=plot_dates, y=df['temp'], name="Temp",
                              line=dict(color=COLORS['secondary'], width=1.5),
                              fill='tozeroy', fillcolor='rgba(0,255,136,0.05)'), secondary_y=False)
    fig.add_trace(go.Scatter(x=plot_dates, y=df['price'], name="Spot",
                              line=dict(color=COLORS['orange'], dash='dot', width=1.5)), secondary_y=True)
    st.plotly_chart(fig, use_container_width=True, key="disp_env")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**{UI['soc_trace']}**")
        fig = create_figure(height=300)
        if 'soc' in df.columns:
            fig.add_trace(go.Scatter(x=plot_dates, y=df['soc']*100, fill='tozeroy',
                                      line=dict(color=COLORS['primary'], width=2),
                                      fillcolor='rgba(0,212,255,0.1)', name="SoC"))
            fig.add_hline(y=90, line_dash="dash", line_color=COLORS['accent'], opacity=0.4)
            fig.add_hline(y=10, line_dash="dash", line_color=COLORS['accent'], opacity=0.4)
        st.plotly_chart(fig, use_container_width=True, key="disp_soc")
    with c2:
        st.markdown(f"**{UI['hp_dr_trace']}**")
        fig = create_figure(height=300)
        if 'hp_p' in df.columns:
            mp = asset.hp_units[0].p if asset.hp_units else 100
            fig.add_trace(go.Scatter(x=plot_dates, y=df['hp_p']*mp, name="HP",
                                      line=dict(color=COLORS['primary'], width=2),
                                      fill='tozeroy', fillcolor='rgba(0,212,255,0.08)'))
            if 'dr' in df.columns:
                fig.add_trace(go.Bar(x=plot_dates, y=df['dr']*mp, name="DR",
                                      marker_color=COLORS['accent'], opacity=0.6))
            fig.update_layout(barmode='overlay')
        st.plotly_chart(fig, use_container_width=True, key="disp_hp")


def _render_finance(UI, asset, mc, f_params, dispatch, dates, time_days):
    mode = st.radio("Mode", [UI["finance_mc"], UI["finance_invest"], UI["finance_daily"]],
                    horizontal=True, key="fin_mode")
    if mode == UI["finance_mc"]:
        st.subheader(UI["mc_title"])
        c1, c2 = st.columns([2, 1])
        with c1:
            fig = create_figure(height=400)
            fig.add_trace(go.Scatter(y=mc['p95'], name="P95", line=dict(width=0)))
            fig.add_trace(go.Scatter(y=mc['p5'], name="P5-P95", fill='tonexty',
                                      fillcolor='rgba(0,212,255,0.08)', line=dict(width=0)))
            fig.add_trace(go.Scatter(y=mc['p50'], name="P50", line=dict(color=COLORS['primary'], width=3)))
            fig.add_hline(y=0, line_dash="dash", line_color="white", opacity=0.3)
            fig.update_layout(xaxis_title="Year", yaxis_title="NPV")
            st.plotly_chart(fig, use_container_width=True, key="fin_mc")
        with c2:
            st.metric(UI["irr_label"], f"{mc['irr_mean']}%", f"+/-{mc['irr_std']}%")
            st.metric("Payback", f"{mc['payback_years_p50']} yrs")
            st.metric("Synergy", f"{mc['synergy_factor']:.2f}x")
            st.metric("Annual Rev.", f"{mc['annual_base']:.0f}")

    elif mode == UI["finance_invest"]:
        st.subheader("Investment Calculator")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            land = st.number_input("Land", value=round(asset.base_capex*0.15,1), min_value=0.0, step=10.0, key="il")
            equip = st.number_input("Equipment", value=round(asset.base_capex*0.55,1), min_value=0.0, step=10.0, key="ie")
            constr = st.number_input("Construction", value=round(asset.base_capex*0.2,1), min_value=0.0, step=10.0, key="ic")
            wk = st.number_input("Working Cap", value=round(asset.base_capex*0.1,1), min_value=0.0, step=5.0, key="iw")
        with c2:
            lr = st.slider("Loan %", 0, 90, 60, key="ilr")
            lrate = st.slider("Loan Rate %", 1.0, 12.0, 4.5, 0.1, key="ilt")
            lyrs = st.slider("Loan Yrs", 1, 20, 10, key="ily")
            wacc_i = st.slider("WACC %", 3.0, 15.0, 6.5, 0.1, key="iwc")
        with c3:
            maint = st.number_input("Maint/yr", value=round(asset.base_capex*0.02,1), min_value=0.0, step=1.0, key="im")
            ins = st.slider("Insurance %", 0.0, 3.0, 0.5, 0.1, key="iin")
            dep = st.slider("Deprec Yrs", 5, 25, 15, key="idp")
        with c4:
            rev = st.number_input("Revenue/yr", value=round(mc['annual_base'],1), min_value=0.0, step=5.0, key="irv")
            tax = st.slider("Tax %", 0, 40, 25, key="itx")
            pyrs = st.slider("Project Yrs", 5, 30, 20, key="ipy")

        result = investment_calculator({
            'land_cost': land, 'equipment_cost': equip, 'construction_cost': constr,
            'working_capital': wk, 'tax_rate': tax, 'annual_maintenance': maint,
            'insurance_rate': ins, 'depreciation_years': dep, 'loan_ratio': lr,
            'loan_rate': lrate, 'loan_years': lyrs, 'annual_revenue': rev,
            'project_years': pyrs, 'wacc': wacc_i,
        })
        st.divider()
        r1, r2, r3, r4, r5 = st.columns(5)
        r1.metric("Total Invest", f"{result['total_investment']:.0f}")
        r2.metric("NPV", f"{result['npv']:.0f}", "+" if result['npv'] > 0 else "-")
        r3.metric("IRR", f"{result['irr']:.1f}%" if result['irr'] else "N/A")
        r4.metric("Payback", f"{result['payback_period']} yrs")
        r5.metric("Net Income/yr", f"{result['annual_net_income']:.0f}")

        ca, cb = st.columns(2)
        with ca:
            bd = result['cost_breakdown']
            fig = create_pie(["Land","Equipment","Construction","Working Cap"],
                             [bd['land'],bd['equipment'],bd['construction'],bd['working_capital']],
                             title="Investment Breakdown", height=300)
            st.plotly_chart(fig, use_container_width=True, key="inv_pie")
        with cb:
            cf = result['cashflow']
            fig = create_figure(height=300, title="Cumulative Cash Flow")
            fig.add_trace(go.Scatter(x=[c['year'] for c in cf], y=[c['cumulative'] for c in cf],
                                      fill='tozeroy', line=dict(color=COLORS['primary'], width=2),
                                      fillcolor='rgba(0,212,255,0.1)'))
            fig.add_hline(y=0, line_dash="dash", line_color="white", opacity=0.3)
            st.plotly_chart(fig, use_container_width=True, key="inv_cf")

        st.dataframe(pd.DataFrame(result['cashflow']), use_container_width=True, hide_index=True, height=250)

    else:
        st.subheader(UI["daily_revenue_title"])
        daily_df = compute_daily_revenue(dispatch, dates, time_days)
        if len(daily_df) > 0:
            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric(UI["daily_rev_total"] + " (avg)", f"{daily_df['total'].mean():.1f}")
            mc2.metric(UI["daily_rev_spot"] + " (avg)", f"{daily_df['spot'].mean():.1f}")
            mc3.metric("Max Daily", f"{daily_df['total'].max():.1f}")
            mc4.metric("Total Period", f"{daily_df['total'].sum():.0f}")

            fig = create_figure(height=350, title=UI["daily_rev_trend"])
            colors_map = {'spot': COLORS['primary'], 'fcr': COLORS['warning'],
                          'afrr': COLORS['purple'], 'capacity': COLORS['secondary'],
                          'carbon': '#00ff88', 'peak_valley': COLORS['orange'],
                          'ancillary': '#ff69b4', 'dr': COLORS['accent'], 'v2g': '#8b5cf6'}
            for col in ['spot','fcr','afrr','capacity','carbon','peak_valley','ancillary','dr','v2g']:
                if col in daily_df.columns and daily_df[col].sum() > 0:
                    fig.add_trace(go.Bar(x=daily_df['date'], y=daily_df[col], name=col,
                                          marker_color=colors_map.get(col, COLORS['primary'])))
            fig.update_layout(barmode='stack', xaxis_title=UI["daily_rev_date"], yaxis_title="Revenue")
            st.plotly_chart(fig, use_container_width=True, key="daily_rev_chart")

            st.dataframe(daily_df, use_container_width=True, hide_index=True, height=300)
        else:
            st.info("No daily data available for this timeframe.")


def _render_v2g(UI, asset, dispatch, dates, time_days):
    st.subheader(UI["v2g_header"])
    st.markdown(f'<div class="site-image-container"><img src="{SITE_IMAGES["v2g"]}" '
                f'style="width:100%;height:160px;object-fit:cover;"></div>', unsafe_allow_html=True)

    on = sum(1 for u in asset.v2g_units if u.available)
    agg = sum(u.battery_kwh for u in asset.v2g_units if u.available)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(UI["v2g_online"], f"{on}/{len(asset.v2g_units)}")
    c2.metric(UI["v2g_agg_cap"], f"{agg:.0f} kWh")
    if 'v2g_power' in dispatch:
        c3.metric(UI["v2g_discharge"], f"{max(dispatch['v2g_power']):.0f} kW")
        c4.metric(UI["v2g_charge"], f"{abs(min(dispatch['v2g_power'])):.0f} kW")

    # V2G 充电策略说明
    st.markdown(f"#### {UI['v2g_charge_duration']}")
    strat_cols = st.columns(3)
    strat_cols[0].markdown(f"**{UI['v2g_strategy_fast']}**\n\n- 100% power\n- 1-2h to 80%\n- Higher degradation")
    strat_cols[1].markdown(f"**{UI['v2g_strategy_slow']}**\n\n- 50% power\n- 3-4h to 90%\n- Lower degradation")
    strat_cols[2].markdown(f"**{UI['v2g_strategy_timed']}**\n\n- Off-peak hours\n- Cost optimized\n- Grid friendly")

    # 放电 vs 降功率对比
    if 'v2g_power' in dispatch and 'v2g_power_reduced' in dispatch:
        st.markdown(f"#### {UI['v2g_mode_compare']}")
        step = max(1, len(dates) // 500)
        fig = create_figure(height=300)
        fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['v2g_power'][::step],
                                  name=UI["v2g_mode_full"], line=dict(color=COLORS['purple'], width=2)))
        fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['v2g_power_reduced'][::step],
                                  name=UI["v2g_mode_reduced"], line=dict(color=COLORS['warning'], width=2, dash='dash')))
        fig.add_hline(y=0, line_dash="dash", line_color="white", opacity=0.3)
        st.plotly_chart(fig, use_container_width=True, key="v2g_compare")

        # Revenue comparison
        rev_full = np.sum(np.maximum(dispatch['v2g_power'], 0) * dispatch['price'] / 1000)
        rev_reduced = np.sum(np.maximum(dispatch['v2g_power_reduced'], 0) * dispatch['price'] / 1000)
        rc1, rc2, rc3 = st.columns(3)
        rc1.metric(UI["v2g_mode_full"], f"{rev_full:.0f}")
        rc2.metric(UI["v2g_mode_reduced"], f"{rev_reduced:.0f}")
        rc3.metric("Difference", f"{rev_full - rev_reduced:.0f}")

    ca, cb = st.columns(2)
    with ca:
        st.markdown(f"**{UI['v2g_fleet_soc']}**")
        fig = create_figure(height=250)
        fig.add_trace(go.Histogram(x=[u.soc*100 for u in asset.v2g_units], nbinsx=10,
                                    marker_color=COLORS['purple'], opacity=0.8))
        fig.update_layout(xaxis_title="SoC (%)", yaxis_title="Count")
        st.plotly_chart(fig, use_container_width=True, key="v2g_hist")
    with cb:
        st.markdown("**Fleet Status**")
        vt = [{"ID": u.id, "kWh": u.battery_kwh, "SoC": f"{u.soc*100:.0f}%",
               "Max kW": u.max_discharge_kw, "Status": "Online" if u.available else "Offline"}
              for u in asset.v2g_units]
        st.dataframe(pd.DataFrame(vt), use_container_width=True, hide_index=True, height=250)


def _render_dr(UI, asset, dispatch, dates, time_days):
    st.subheader(UI["dr_header"])
    enrolled = sum(1 for r in asset.dr_resources if r.enrolled)
    total_c = sum(r.max_curtail_kw for r in asset.dr_resources if r.enrolled)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(UI["dr_enrolled"], f"{enrolled}")
    c2.metric(UI["dr_available"], f"{total_c:.0f} kW")
    if 'dr_activation' in dispatch:
        c3.metric(UI["dr_events"], f"{np.sum(dispatch['dr_activation'] > 0)}")
        c4.metric(UI["dr_revenue"], f"{np.sum(dispatch['dr_revenue']):.0f}")
        step = max(1, len(dates) // 500)
        fig = create_figure(height=300, title=UI["dr_response_curve"])
        fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['dr_activation'][::step],
                                  fill='tozeroy', line=dict(color=COLORS['warning'], width=2),
                                  fillcolor='rgba(255,190,11,0.15)'))
        st.plotly_chart(fig, use_container_width=True, key="dr_curve")

    ca, cb = st.columns(2)
    with ca:
        td = {}
        for r in asset.dr_resources:
            td[r.type] = td.get(r.type, 0) + r.max_curtail_kw
        fig = create_pie(list(td.keys()), list(td.values()), title=UI["dr_by_type"], height=250)
        st.plotly_chart(fig, use_container_width=True, key="dr_pie")
    with cb:
        st.markdown(f"**{UI['dr_resource_registry']}**")
        dt = [{"ID": r.id, "Type": r.type, "kW": r.max_curtail_kw,
               "Resp(min)": r.response_time_min, "Active": "Y" if r.enrolled else "N"}
              for r in asset.dr_resources[:20]]
        st.dataframe(pd.DataFrame(dt), use_container_width=True, hide_index=True, height=250)


def _render_carbon(UI, asset, dispatch, dates, time_days):
    st.subheader(UI["carbon_header"])

    if 'carbon_cumulative' in dispatch:
        total_c = dispatch['carbon_cumulative'][-1]
        total_rev = np.sum(dispatch['carbon_revenue_eur'])
        c1, c2, c3 = st.columns(3)
        c1.metric(UI["carbon_total_reduction"], f"{total_c:.1f} tCO2")
        c2.metric(UI["carbon_credits"], f"{total_c*0.9:.1f}")
        c3.metric(UI["carbon_revenue"], f"E{total_rev:.0f}")

        # 碳收益算法说明
        st.markdown(f"#### {UI['carbon_algorithm']}")
        st.markdown("""
**Carbon Revenue Calculation Chain:**

```
1. Energy Displaced (MWh) = |BESS Discharge| + |V2G Discharge| + |DR Curtailment|
2. Carbon Reduction (tCO2) = Energy Displaced x Grid Emission Factor
3. Carbon Credits = Carbon Reduction x Verification Rate (90%)
4. Carbon Revenue (EUR) = Carbon Reduction x Carbon Price (EUR/tCO2)
```

| Parameter | Value | Source |
|-----------|-------|--------|
| Grid Emission Factor | """ + f"{asset.carbon_factor}" + """ tCO2/MWh | Regional grid data |
| Carbon Price | """ + f"{asset.carbon_price_eur}" + """ EUR/tCO2 | EU ETS / China CEA |
| Verification Rate | 90% | Third-party audit |
""")

        ca, cb = st.columns(2)
        with ca:
            step = max(1, len(dates) // 500)
            fig = create_figure(height=300, title=UI["carbon_price_trend"])
            fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['carbon_price'][::step],
                                      line=dict(color=COLORS['secondary'], width=2),
                                      fill='tozeroy', fillcolor='rgba(0,255,136,0.08)'))
            st.plotly_chart(fig, use_container_width=True, key="carbon_price")
        with cb:
            fig = create_figure(height=300, title=UI["carbon_cumulative"])
            fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['carbon_cumulative'][::step],
                                      fill='tozeroy', line=dict(color=COLORS['secondary'], width=2),
                                      fillcolor='rgba(0,255,136,0.12)'))
            st.plotly_chart(fig, use_container_width=True, key="carbon_cum")

        # CSRD Report
        st.markdown(f"#### {UI['carbon_csrd_title']}")
        scope1 = total_c * 0.05
        scope2 = total_c * 0.85
        scope3 = total_c * 0.10
        csrd_data = {
            "report_title": "CSRD Carbon Footprint Report",
            "entity": asset.name_en,
            "reporting_period": f"{dates[0].strftime('%Y-%m-%d')} to {dates[-1].strftime('%Y-%m-%d')}",
            "scope_1_direct_tCO2": round(scope1, 3),
            "scope_2_indirect_tCO2": round(scope2, 3),
            "scope_3_value_chain_tCO2": round(scope3, 3),
            "total_reduction_tCO2": round(total_c, 3),
            "carbon_credits_issued": round(total_c * 0.9, 3),
            "carbon_revenue_EUR": round(total_rev, 2),
            "grid_emission_factor": asset.carbon_factor,
            "carbon_price_EUR_per_tCO2": asset.carbon_price_eur,
            "methodology": "GHG Protocol / ISO 14064",
            "verification": "Mauo VPP OS v5.0 Automated Verification",
            "generated_at": datetime.now().isoformat(),
        }

        sc1, sc2, sc3 = st.columns(3)
        sc1.metric(UI["carbon_scope1"], f"{scope1:.3f} tCO2")
        sc2.metric(UI["carbon_scope2"], f"{scope2:.3f} tCO2")
        sc3.metric(UI["carbon_scope3"], f"{scope3:.3f} tCO2")

        csrd_json = json.dumps(csrd_data, indent=2, ensure_ascii=False)
        st.download_button(UI["carbon_csrd_download"], csrd_json,
                           file_name=f"CSRD_Report_{asset.name_en.replace(' ','_')}.json",
                           mime="application/json", key="csrd_dl")
        with st.expander("CSRD Report Preview"):
            st.json(csrd_data)
    else:
        st.info("No carbon data available.")


def _render_market(UI, asset, dispatch, dates, time_days):
    st.subheader(UI["market_header"])

    markets = []
    if asset.spot_market: markets.append("Spot")
    if asset.fcr_eligible: markets.append("FCR")
    if asset.afrr_eligible: markets.append("aFRR")
    if asset.capacity_market: markets.append("Capacity")
    markets += [UI["market_peak_valley"], UI["market_ancillary"]]
    st.info(f"Markets: **{', '.join(markets)}**")

    rs = np.sum(dispatch.get('rev_spot', np.zeros(1)))
    rf = np.sum(dispatch.get('rev_fcr', np.zeros(1)))
    ra = np.sum(dispatch.get('rev_afrr', np.zeros(1)))
    rc = np.sum(dispatch.get('rev_capacity', np.zeros(1)))
    rpv = np.sum(dispatch.get('rev_peak_valley', np.zeros(1)))
    ran = np.sum(dispatch.get('rev_ancillary', np.zeros(1)))
    rcarb = np.sum(dispatch.get('carbon_revenue_eur', np.zeros(1)))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(UI["market_spot"], f"{rs:.0f}")
    c2.metric(UI["market_fcr"], f"{rf:.0f}")
    c3.metric(UI["market_afrr"], f"{ra:.0f}")
    c4.metric(UI["market_capacity"], f"{rc:.0f}")

    c5, c6, c7 = st.columns(3)
    c5.metric(UI["market_peak_valley"], f"{rpv:.0f}")
    c6.metric(UI["market_ancillary"], f"{ran:.0f}")
    c7.metric("Carbon", f"{rcarb:.0f}")

    # 结算价明细
    st.markdown(f"#### {UI['market_settlement']}")
    settle_data = {
        UI["market_settlement_spot"]: round(rs, 2),
        UI["market_settlement_fcr"]: round(rf, 2),
        UI["market_settlement_afrr"]: round(ra, 2),
        UI["market_settlement_peak"]: round(rpv, 2),
        UI["market_settlement_ancillary"]: round(ran, 2),
    }
    st.dataframe(pd.DataFrame([settle_data]), use_container_width=True, hide_index=True)

    ca, cb = st.columns(2)
    with ca:
        labels = ["Spot","FCR","aFRR","Capacity","Peak-Valley","Ancillary","Carbon"]
        values = [max(rs,0), max(rf,0), max(ra,0), max(rc,0), max(rpv,0), max(ran,0), max(rcarb,0)]
        fig = create_pie(labels, values, title=UI["market_revenue_split"], height=300)
        st.plotly_chart(fig, use_container_width=True, key="mkt_pie")
    with cb:
        step = max(1, len(dates) // 300)
        fig = create_figure(height=300, title=UI["market_comparison"])
        if 'price' in dispatch:
            fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['price'][::step], name="Spot",
                                      line=dict(color=COLORS['primary'], width=1.5)))
        if 'peak_valley_price' in dispatch:
            fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['peak_valley_price'][::step],
                                      name="Peak-Valley", line=dict(color=COLORS['orange'], width=1, dash='dot')))
        if 'ancillary_price' in dispatch:
            fig.add_trace(go.Scatter(x=dates[::step], y=dispatch['ancillary_price'][::step] / 100,
                                      name="Ancillary (scaled)", line=dict(color='#ff69b4', width=1, dash='dash')))
        st.plotly_chart(fig, use_container_width=True, key="mkt_prices")

    st.markdown(f"#### {UI['market_bid_strategy']}")
    strategy = asset.market_strategy_en if st.session_state.lang == "EN" else asset.market_strategy_cn
    st.write(f"**Strategy**: {strategy}")


def _render_network(UI, asset):
    st.subheader(UI["network_header"])
    net = NetworkSimulator(asset)
    devices = net.get_all_devices()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(UI["network_online"], f"{net.get_online_count()}")
    c2.metric(UI["network_offline"], f"{net.get_offline_count()}")
    c3.metric(UI["network_latency"], f"{net.get_avg_latency()} ms")
    proto = net.get_protocol_summary()
    c4.metric(UI["network_protocol"], " / ".join(f"{k}:{v}" for k, v in proto.items()))

    # Network topology visualization
    st.markdown(f"#### {UI['network_topology']}")
    fig = create_figure(height=400, title=UI["network_topology"])

    # Gateway at center
    gw = [d for d in devices if d.device_type == "gateway"]
    others = [d for d in devices if d.device_type != "gateway"]

    if gw:
        fig.add_trace(go.Scatter(x=[0], y=[0], mode='markers+text',
                                  marker=dict(size=30, color=COLORS['primary'], symbol='diamond'),
                                  text=["Gateway"], textposition="top center",
                                  textfont=dict(color=COLORS['text'], size=10), name="Gateway"))

    type_colors = {"bess": COLORS['primary'], "hp": COLORS['accent'],
                   "v2g": COLORS['purple'], "meter": COLORS['secondary']}
    type_positions = {"bess": (1, 1), "hp": (-1, 1), "v2g": (1, -1), "meter": (-1, -1)}

    for dtype, (bx, by) in type_positions.items():
        typed = [d for d in others if d.device_type == dtype]
        if not typed:
            continue
        n = len(typed)
        angles = np.linspace(0, np.pi/2, n + 2)[1:-1]
        xs = [bx * (1.5 + 0.8 * np.cos(a)) for a in angles]
        ys = [by * (1.5 + 0.8 * np.sin(a)) for a in angles]
        colors = [type_colors.get(dtype, '#888') if d.online else '#555' for d in typed]
        sizes = [15 if d.online else 10 for d in typed]
        texts = [d.device_id.split('-')[-1] for d in typed]

        fig.add_trace(go.Scatter(x=xs, y=ys, mode='markers+text',
                                  marker=dict(size=sizes, color=colors, opacity=0.8),
                                  text=texts, textposition="top center",
                                  textfont=dict(size=8, color=COLORS['text_muted']),
                                  name=dtype.upper()))
        # Lines to gateway
        for x, y, d in zip(xs, ys, typed):
            lc = 'rgba(0,212,255,0.3)' if d.online else 'rgba(255,100,100,0.2)'
            fig.add_trace(go.Scatter(x=[0, x], y=[0, y], mode='lines',
                                      line=dict(color=lc, width=1, dash='dot' if not d.online else 'solid'),
                                      showlegend=False, hoverinfo='skip'))

    fig.update_layout(xaxis=dict(visible=False), yaxis=dict(visible=False, scaleanchor="x"))
    st.plotly_chart(fig, use_container_width=True, key="net_topo")

    # Device table
    st.markdown(f"#### {UI['network_status']}")
    dt = [{
        UI["network_device"]: d.device_id,
        UI["col_type"]: d.device_type,
        UI["network_protocol"]: d.protocol,
        "IP": d.ip_address,
        UI["network_status"]: UI["network_online"] if d.online else UI["network_offline"],
        UI["network_latency"]: f"{d.latency_ms} ms",
        UI["network_packet_loss"]: f"{d.packet_loss_pct}%",
        "Firmware": d.firmware_version,
    } for d in devices]
    st.dataframe(pd.DataFrame(dt), use_container_width=True, hide_index=True, height=300)


def _render_mpc(UI, asset, dispatch):
    st.subheader(UI["mpc_header"])

    horizon = st.slider(UI["mpc_horizon"], 12, 48, 24, key="mpc_h")

    cap = asset.cap_mwh if asset.cap_mwh > 0 else 2.0
    mpc = MPCEngine(cap_mwh=cap, max_power_mw=cap * 0.5)
    result = mpc.run(dispatch, horizon)

    c1, c2, c3 = st.columns(3)
    c1.metric("MPC Cost", f"{result.mpc_cost:.0f}")
    c2.metric("Rule Cost", f"{result.rule_cost:.0f}")
    saving_delta = f"{result.cost_saving_pct:.1f}%"
    c3.metric(UI["mpc_cost_saving"], saving_delta)

    hours_ax = list(range(len(result.soc_plan)))

    ca, cb = st.columns(2)
    with ca:
        st.markdown(f"**{UI['mpc_soc_plan']}**")
        fig = create_figure(height=300)
        fig.add_trace(go.Scatter(x=hours_ax, y=result.soc_plan * 100, name=UI["mpc_optimal"],
                                  line=dict(color=COLORS['primary'], width=3)))
        fig.add_trace(go.Scatter(x=hours_ax, y=result.rule_based_soc * 100, name="Rule-based",
                                  line=dict(color=COLORS['accent'], width=2, dash='dash')))
        fig.update_layout(xaxis_title="Hour", yaxis_title="SoC %")
        st.plotly_chart(fig, use_container_width=True, key="mpc_soc")

    with cb:
        st.markdown(f"**{UI['mpc_comparison']}**")
        fig = create_dual_axis(height=300)
        fig.add_trace(go.Bar(x=hours_ax, y=result.power_plan, name="MPC Power (kW)",
                              marker_color=COLORS['primary'], opacity=0.7), secondary_y=False)
        fig.add_trace(go.Scatter(x=hours_ax, y=result.predicted_price, name="Predicted Price",
                                  line=dict(color=COLORS['orange'], width=2, dash='dot')), secondary_y=True)
        fig.update_yaxes(title_text="kW", secondary_y=False)
        fig.update_yaxes(title_text="Price", secondary_y=True)
        st.plotly_chart(fig, use_container_width=True, key="mpc_power")

    # Weather prediction
    st.markdown("**Weather Forecast (MPC Input)**")
    wc1, wc2 = st.columns(2)
    with wc1:
        fig = create_figure(height=200, title="Temperature Forecast")
        fig.add_trace(go.Scatter(x=hours_ax, y=result.predicted_temp,
                                  line=dict(color=COLORS['secondary'], width=2), fill='tozeroy',
                                  fillcolor='rgba(0,255,136,0.08)'))
        st.plotly_chart(fig, use_container_width=True, key="mpc_temp")
    with wc2:
        fig = create_figure(height=200, title="Solar Forecast")
        fig.add_trace(go.Scatter(x=hours_ax, y=result.predicted_solar,
                                  line=dict(color='#FFD700', width=2), fill='tozeroy',
                                  fillcolor='rgba(255,215,0,0.08)'))
        st.plotly_chart(fig, use_container_width=True, key="mpc_solar")

    st.markdown("""
**MPC Algorithm:**
1. **Predict**: 24h price, temperature, solar irradiance forecast
2. **Optimize**: Dynamic programming to minimize net cost (charge cost - discharge revenue)
3. **Constraints**: SoC limits (10%-90%), max power, round-trip efficiency (92%)
4. **Rolling**: Re-optimize every hour with updated forecasts
""")