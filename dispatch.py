"""
Mauo VPP OS v5.0 — 调度算法引擎 (气象驱动 + HAL + 结算细化版)
包含: 基础调度、V2G调度(多策略)、DR聚合响应、碳追踪(明确算法)、多市场联合优化
"""
import numpy as np
from typing import Dict, Any
from config.registry import AssetNode
from engine.market import MultiMarketEngine, WeatherEngine
from engine.hal import HALFactory


def dispatch_core(hours: int, asset: AssetNode,
                  hp_target_temp: float = 22.0) -> Dict[str, Any]:
    """核心调度算法 v5 — 气象驱动多目标优化 + 结算细化"""
    is_bess = asset.asset_type not in ("HP-Only", "DR-Aggregator")
    is_hp = asset.asset_type not in ("BESS-Only", "V2G-Hub", "DR-Aggregator")
    is_hybrid = asset.asset_type == "Hybrid"
    is_v2g = len(asset.v2g_units) > 0
    is_dr = len(asset.dr_resources) > 0

    region = "EU" if asset.lat > 40 and asset.lon < 30 else "CN"

    # 气象模拟
    weather = WeatherEngine.generate(hours, asset.base_temp, asset.lat)
    # 气象驱动市场价格
    prices = MultiMarketEngine.get_all_prices(hours, region, asset.carbon_price_eur, weather)
    # HAL 初始化
    hal = HALFactory.create_all(asset)

    t = np.arange(hours)

    results: Dict[str, Any] = {
        'temp': weather.temperature,
        'solar_irradiance': weather.solar_irradiance,
        'wind_speed': weather.wind_speed,
        'humidity': weather.humidity,
        'cloud_cover': weather.cloud_cover,
        'price': prices.spot,
        'fcr_price': prices.fcr,
        'afrr_price': prices.afrr,
        'capacity_price': prices.capacity,
        'carbon_price': prices.carbon,
        'peak_valley_price': prices.peak_valley,
        'ancillary_price': prices.ancillary,
    }

    # ---- 热泵调度 (制热需求随温度波动, 受目标温度影响) ----
    if is_hp and asset.hp_units:
        # 制热需求 = f(环境温度, 目标温度)
        # 当环境 < 目标: 需要制热, gap越大需求越高
        # 当环境 > 目标: 需要制冷(低需求), 或无需求
        gap = hp_target_temp - weather.temperature  # 正=需制热, 负=需制冷
        # 制热需求: gap/20 归一化, 目标越高需求越大
        heating_need = np.clip(gap / 20.0, 0, 1.0)
        # 制冷需求 (夏季): 反向gap
        cooling_need = np.clip(-gap / 25.0, 0, 0.5)
        # 综合热需求
        base_demand = heating_need + cooling_need
        # 湿度修正
        humidity_factor = np.where(weather.humidity > 75, 0.08, 0)
        # 日间波动
        hour_factor = 0.1 * np.sin((t % 24 - 6) * 2 * np.pi / 24)
        thermal_demand = np.clip(base_demand + humidity_factor + hour_factor + np.random.normal(0.02, 0.02, hours), 0.05, 1.0)

        # 制热需求曲线 (供UI展示)
        results['heating_demand'] = thermal_demand
        results['hp_target_temp'] = hp_target_temp

        hours_of_day = t % 24
        dr_signal = np.where(np.isin(hours_of_day, [11, 18, 19]), -0.3, 0.0)
        results['hp_p'] = np.clip(thermal_demand + dr_signal, 0.05, 1.2)
        results['dr'] = dr_signal
        results['active_hps'] = (results['hp_p'] * len(asset.hp_units)).astype(int)

    # ---- 储能调度 ----
    if is_bess and asset.bess_units:
        soc = np.full(hours, 0.5)
        for i in range(1, hours):
            spot = prices.spot[i]
            solar = weather.solar_irradiance[i]
            if solar > 400 and spot < 0.4:
                soc[i] = min(0.9, soc[i - 1] + 0.18)
            elif spot < 0.3:
                soc[i] = min(0.9, soc[i - 1] + 0.15)
            elif spot > 0.7:
                soc[i] = max(0.1, soc[i - 1] - 0.2)
            else:
                soc[i] = soc[i - 1] + np.random.normal(0, 0.005)
            if asset.fcr_eligible and prices.fcr[i] > 15:
                soc[i] = np.clip(soc[i], 0.4, 0.6)
        if is_hybrid and 'hp_p' in results:
            synergy = np.where(results['hp_p'] > 0.8, -0.1, 0)
            soc = np.clip(soc + synergy, 0.05, 0.95)
        results['soc'] = np.clip(soc, 0.05, 0.95)

    # ---- V2G 调度 (多策略: 快充/慢充/定时 + 放电/降功率) ----
    if is_v2g and asset.v2g_units:
        n_ev = len(asset.v2g_units)
        online_mask = np.array([u.available for u in asset.v2g_units])
        fleet_soc = np.array([u.soc for u in asset.v2g_units])

        # 全功率放电模式
        v2g_power_full = np.zeros(hours)
        fleet_soc_full = np.zeros((hours, n_ev))
        fleet_soc_full[0] = fleet_soc

        # 降功率放电模式
        v2g_power_reduced = np.zeros(hours)
        fleet_soc_reduced = np.zeros((hours, n_ev))
        fleet_soc_reduced[0] = fleet_soc

        for i in range(1, hours):
            hour_of_day = i % 24
            spot = prices.spot[i]
            solar = weather.solar_irradiance[i]

            for j in range(n_ev):
                if not online_mask[j]:
                    fleet_soc_full[i, j] = fleet_soc_full[i - 1, j]
                    fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j]
                    continue

                max_kw = asset.v2g_units[j].max_discharge_kw

                # 放电条件
                if spot > 0.7 and hour_of_day in range(17, 22):
                    # 全功率放电
                    if fleet_soc_full[i - 1, j] > 0.3:
                        fleet_soc_full[i, j] = fleet_soc_full[i - 1, j] - 0.05
                        v2g_power_full[i] += max_kw
                    else:
                        fleet_soc_full[i, j] = fleet_soc_full[i - 1, j]

                    # 降功率放电 (50% 功率, 更长时间)
                    if fleet_soc_reduced[i - 1, j] > 0.25:
                        fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j] - 0.025
                        v2g_power_reduced[i] += max_kw * 0.5
                    else:
                        fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j]

                # 充电条件 (多策略)
                elif (spot < 0.3 and hour_of_day in range(1, 6)) or (solar > 500 and spot < 0.4):
                    # 快充 (全功率)
                    charge_rate = 0.08
                    if fleet_soc_full[i - 1, j] < 0.85:
                        fleet_soc_full[i, j] = fleet_soc_full[i - 1, j] + charge_rate
                        v2g_power_full[i] -= max_kw * 0.8
                    else:
                        fleet_soc_full[i, j] = fleet_soc_full[i - 1, j]

                    # 慢充 (50% 功率)
                    if fleet_soc_reduced[i - 1, j] < 0.9:
                        fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j] + 0.04
                        v2g_power_reduced[i] -= max_kw * 0.4
                    else:
                        fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j]
                else:
                    fleet_soc_full[i, j] = fleet_soc_full[i - 1, j]
                    fleet_soc_reduced[i, j] = fleet_soc_reduced[i - 1, j]

        fleet_soc_full = np.clip(fleet_soc_full, 0.1, 0.95)
        fleet_soc_reduced = np.clip(fleet_soc_reduced, 0.1, 0.95)

        results['v2g_power'] = v2g_power_full
        results['v2g_power_reduced'] = v2g_power_reduced
        results['v2g_fleet_soc'] = fleet_soc_full
        results['v2g_fleet_soc_reduced'] = fleet_soc_reduced
        results['v2g_online'] = int(online_mask.sum())
        results['v2g_total'] = n_ev
        results['v2g_agg_cap_kwh'] = sum(u.battery_kwh for u in asset.v2g_units if u.available)

    # ---- DR 聚合响应 ----
    if is_dr and asset.dr_resources:
        total_curtail = sum(r.max_curtail_kw for r in asset.dr_resources if r.enrolled)
        dr_activation = np.zeros(hours)
        dr_revenue = np.zeros(hours)
        for i in range(hours):
            spot = prices.spot[i]
            temp = weather.temperature[i]
            trigger = (spot > 0.8 or abs(temp - 22) > 15 or
                       (asset.afrr_eligible and prices.afrr[i] > 18))
            if trigger:
                activation_ratio = min(1.0, max(0.1, (spot - 0.4) / 0.6))
                dr_activation[i] = total_curtail * activation_ratio
                dr_revenue[i] = dr_activation[i] * spot / 1000
        results['dr_activation'] = dr_activation
        results['dr_revenue'] = dr_revenue
        results['dr_total_curtail_kw'] = total_curtail
        results['dr_enrolled_count'] = sum(1 for r in asset.dr_resources if r.enrolled)

    # ---- 碳减排追踪 (明确算法链路) ----
    # 算法: carbon_reduction = energy_displaced × grid_emission_factor
    # energy_displaced = |BESS放电| + |V2G放电| + |DR削减|
    # grid_emission_factor = asset.carbon_factor (tCO2/MWh)
    energy_mwh = np.zeros(hours)
    carbon_sources = {}

    if 'soc' in results:
        soc_diff = np.diff(results['soc'], prepend=results['soc'][0])
        bess_energy = np.abs(soc_diff) * asset.cap_mwh
        energy_mwh += bess_energy
        carbon_sources['bess'] = bess_energy

    if 'v2g_power' in results:
        v2g_energy = np.abs(results['v2g_power']) / 1000
        energy_mwh += v2g_energy
        carbon_sources['v2g'] = v2g_energy

    if 'dr_activation' in results:
        dr_energy = results['dr_activation'] / 1000
        energy_mwh += dr_energy
        carbon_sources['dr'] = dr_energy

    carbon_reduction = energy_mwh * asset.carbon_factor  # tCO2
    carbon_revenue = carbon_reduction * prices.carbon     # EUR
    results['carbon_reduction'] = carbon_reduction
    results['carbon_revenue_eur'] = carbon_revenue
    results['carbon_cumulative'] = np.cumsum(carbon_reduction)
    results['carbon_sources'] = carbon_sources
    results['carbon_energy_mwh'] = energy_mwh

    # ---- 多市场收益分解 (含削峰填谷 + 辅助服务) ----
    rev_spot = np.zeros(hours)
    rev_fcr = np.zeros(hours)
    rev_afrr = np.zeros(hours)
    rev_capacity = np.zeros(hours)
    rev_peak_valley = np.zeros(hours)
    rev_ancillary = np.zeros(hours)

    if 'soc' in results:
        soc_diff = np.diff(results['soc'], prepend=results['soc'][0])
        discharge_mask = soc_diff < 0
        rev_spot[discharge_mask] = np.abs(soc_diff[discharge_mask]) * asset.cap_mwh * 1000 * prices.spot[discharge_mask]
        # 削峰填谷收益
        rev_peak_valley = np.abs(soc_diff) * asset.cap_mwh * 1000 * np.abs(prices.peak_valley)
        if asset.fcr_eligible:
            rev_fcr = asset.cap_mwh * prices.fcr * 0.3
        if asset.afrr_eligible:
            rev_afrr = asset.cap_mwh * prices.afrr * 0.2
    if asset.capacity_market:
        rev_capacity = asset.cap_mwh * 1000 * prices.capacity
    # 辅助服务综合收益
    if asset.fcr_eligible or asset.afrr_eligible:
        rev_ancillary = asset.cap_mwh * prices.ancillary * 0.15

    results['rev_spot'] = rev_spot
    results['rev_fcr'] = rev_fcr
    results['rev_afrr'] = rev_afrr
    results['rev_capacity'] = rev_capacity
    results['rev_peak_valley'] = rev_peak_valley
    results['rev_ancillary'] = rev_ancillary

    # V2G 收益
    if 'v2g_power' in results:
        v2g_discharge = np.maximum(results['v2g_power'], 0)
        results['rev_v2g'] = v2g_discharge * prices.spot / 1000
    else:
        results['rev_v2g'] = np.zeros(hours)

    # DR 收益
    if 'dr_revenue' not in results:
        results['dr_revenue'] = np.zeros(hours)

    # 电表读数
    if hal['meter']:
        results['meter_total_kw'] = hal['meter'].get_total_power()

    return results