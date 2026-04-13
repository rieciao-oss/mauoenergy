"""
Mauo VPP OS v5.0 — 核心资产数据库 (动态数据版)
移除固定随机种子，每次刷新产生动态数据
新增: V2G车队、DR聚合资源、碳信用追踪、多市场参数
"""
from dataclasses import dataclass, field
from typing import List, Optional
import numpy as np
import time

# 动态种子: 基于当前秒级时间戳，每次页面刷新数据变化
np.random.seed(int(time.time()) % 100000)


@dataclass
class BESSUnit:
    id: str
    cap: int          # 容量 kWh
    soh: float        # 健康度
    soc: float        # 当前荷电状态
    cycles: int = 0   # 累计循环次数


@dataclass
class HPUnit:
    id: str
    p: int            # 额定功率 kW
    hours: int        # 累计运行小时
    cop: float = 3.5  # 能效比


@dataclass
class V2GUnit:
    id: str
    battery_kwh: float   # 车载电池容量
    soc: float           # 当前SOC
    available: bool       # 是否在线/可调度
    max_discharge_kw: float = 7.0  # 最大放电功率


@dataclass
class DRResource:
    id: str
    type: str             # 'industrial' | 'commercial' | 'residential'
    max_curtail_kw: float # 最大可削减功率
    response_time_min: int  # 响应时间(分钟)
    enrolled: bool = True


@dataclass
class AssetNode:
    name_cn: str
    name_en: str
    lat: float
    lon: float
    founded: str
    asset_type: str  # 'Hybrid' | 'BESS-Only' | 'HP-Only' | 'V2G-Hub' | 'DR-Aggregator'
    base_capex: float
    cap_mwh: float
    market_strategy_cn: str
    market_strategy_en: str
    base_temp: float
    bess_units: List[BESSUnit] = field(default_factory=list)
    hp_units: List[HPUnit] = field(default_factory=list)
    v2g_units: List[V2GUnit] = field(default_factory=list)
    dr_resources: List[DRResource] = field(default_factory=list)
    # 多市场参数
    spot_market: bool = True
    fcr_eligible: bool = False
    afrr_eligible: bool = False
    capacity_market: bool = False
    carbon_factor: float = 0.5  # tCO2/MWh 减排因子
    carbon_price_eur: float = 65.0  # 碳价 EUR/tCO2


BASELINE_DATE = "2026-01-01"

ASSETS = {
    "山东理工大学 (综合示范)": AssetNode(
        name_cn="山东理工大学 (综合示范)", name_en="SDUT (Hybrid Demo)",
        lat=36.81, lon=118.00, founded="2023-05-12", asset_type="Hybrid",
        base_capex=150.0, cap_mwh=4.0,
        market_strategy_cn="多能协同 + 轮值优化 + V2G试点",
        market_strategy_en="Synergy Control + Duty Rotation + V2G Pilot",
        base_temp=12,
        bess_units=[BESSUnit(id=f"SD-B{i}", cap=2000, soh=round(0.95 + np.random.random() * 0.05, 3), soc=round(0.2 + np.random.random() * 0.6, 2), cycles=np.random.randint(100, 800)) for i in range(2)],
        hp_units=[HPUnit(id=f"SD-HP-{i:02d}", p=250, hours=int(np.random.randint(1000, 5000)), cop=round(3.2 + np.random.random() * 0.8, 2)) for i in range(10)],
        v2g_units=[V2GUnit(id=f"SD-EV-{i:02d}", battery_kwh=60.0, soc=round(0.3 + np.random.random() * 0.5, 2), available=np.random.random() > 0.3) for i in range(8)],
        dr_resources=[DRResource(id=f"SD-DR-{i}", type="commercial", max_curtail_kw=50.0, response_time_min=15) for i in range(3)],
        fcr_eligible=False, afrr_eligible=False, capacity_market=False,
        carbon_factor=0.6, carbon_price_eur=55.0,
    ),
    "新疆哈密 (独立储能站)": AssetNode(
        name_cn="新疆哈密 (独立储能站)", name_en="Hami (Standalone BESS)",
        lat=42.82, lon=93.51, founded="2024-08-20", asset_type="BESS-Only",
        base_capex=3500.0, cap_mwh=100.0,
        market_strategy_cn="深度调峰 + 现货套利 + 容量市场",
        market_strategy_en="Peak Shaving + Spot Arbitrage + Capacity Market",
        base_temp=8,
        bess_units=[BESSUnit(id=f"XJ-B{i:02d}", cap=5000, soh=round(0.96 + np.random.random() * 0.04, 3), soc=round(0.5 + np.random.random() * 0.4, 2), cycles=np.random.randint(50, 400)) for i in range(20)],
        hp_units=[], v2g_units=[], dr_resources=[],
        spot_market=True, capacity_market=True,
        carbon_factor=0.8, carbon_price_eur=55.0,
    ),
    "香港葵涌 (商业热泵群)": AssetNode(
        name_cn="香港葵涌 (商业热泵群)", name_en="HK Kwai Chung (Comm. HP Cluster)",
        lat=22.36, lon=114.13, founded="2025-02-15", asset_type="HP-Only",
        base_capex=120.0, cap_mwh=0,
        market_strategy_cn="削峰填谷 + 寿命均衡 + DR聚合",
        market_strategy_en="Load Shifting + Life Balancer + DR Aggregation",
        base_temp=23,
        hp_units=[HPUnit(id=f"HK-HP-{i:02d}", p=120, hours=int(np.random.randint(500, 3000)), cop=round(3.5 + np.random.random() * 1.0, 2)) for i in range(15)],
        bess_units=[], v2g_units=[],
        dr_resources=[DRResource(id=f"HK-DR-{i}", type="commercial", max_curtail_kw=80.0, response_time_min=10) for i in range(5)],
        carbon_factor=0.4, carbon_price_eur=45.0,
    ),
    "匈牙利 Debrecen (海外储能)": AssetNode(
        name_cn="匈牙利 Debrecen (海外储能)", name_en="Debrecen (Overseas BESS)",
        lat=47.53, lon=21.62, founded="2025-11-01", asset_type="BESS-Only",
        base_capex=480.0, cap_mwh=10.0,
        market_strategy_cn="FCR/aFRR 辅助服务 + 碳交易",
        market_strategy_en="FCR/aFRR Ancillary Service + Carbon Trading",
        base_temp=10,
        bess_units=[BESSUnit(id=f"EU-B{i}", cap=2000, soh=round(0.97 + np.random.random() * 0.03, 3), soc=round(0.1 + np.random.random() * 0.3, 2), cycles=np.random.randint(10, 100)) for i in range(5)],
        hp_units=[], v2g_units=[], dr_resources=[],
        fcr_eligible=True, afrr_eligible=True, capacity_market=True,
        carbon_factor=0.35, carbon_price_eur=65.0,
    ),
    "深圳前海 (V2G枢纽)": AssetNode(
        name_cn="深圳前海 (V2G枢纽)", name_en="Shenzhen Qianhai (V2G Hub)",
        lat=22.53, lon=113.90, founded="2026-01-10", asset_type="V2G-Hub",
        base_capex=280.0, cap_mwh=3.6,
        market_strategy_cn="V2G双向充放 + 现货套利 + 碳积分",
        market_strategy_en="V2G Bi-directional + Spot Arbitrage + Carbon Credits",
        base_temp=22,
        bess_units=[BESSUnit(id="SZ-B0", cap=1000, soh=round(0.95 + np.random.random() * 0.04, 3), soc=round(0.3 + np.random.random() * 0.5, 2), cycles=np.random.randint(100, 300))],
        hp_units=[],
        v2g_units=[V2GUnit(id=f"SZ-EV-{i:02d}", battery_kwh=round(40 + np.random.random() * 60, 1),
                           soc=round(0.2 + np.random.random() * 0.6, 2),
                           available=np.random.random() > 0.2,
                           max_discharge_kw=round(5 + np.random.random() * 10, 1))
                   for i in range(25)],
        dr_resources=[],
        carbon_factor=0.5, carbon_price_eur=50.0,
    ),
    "柏林 Adlershof (DR聚合商)": AssetNode(
        name_cn="柏林 Adlershof (DR聚合商)", name_en="Berlin Adlershof (DR Aggregator)",
        lat=52.43, lon=13.53, founded="2025-09-01", asset_type="DR-Aggregator",
        base_capex=60.0, cap_mwh=0,
        market_strategy_cn="需求响应聚合 + aFRR竞标 + 碳交易",
        market_strategy_en="DR Aggregation + aFRR Bidding + Carbon Trading",
        base_temp=9,
        bess_units=[], hp_units=[], v2g_units=[],
        dr_resources=[
            DRResource(id=f"DE-DR-IND-{i}", type="industrial", max_curtail_kw=500.0, response_time_min=5) for i in range(4)
        ] + [
            DRResource(id=f"DE-DR-COM-{i}", type="commercial", max_curtail_kw=100.0, response_time_min=15) for i in range(10)
        ] + [
            DRResource(id=f"DE-DR-RES-{i}", type="residential", max_curtail_kw=5.0, response_time_min=30) for i in range(50)
        ],
        fcr_eligible=True, afrr_eligible=True,
        carbon_factor=0.3, carbon_price_eur=68.0,
    ),
}


def get_aggregate_metrics():
    """动态聚合全局指标"""
    total_cap = sum(a.cap_mwh for a in ASSETS.values())
    # V2G 聚合容量
    v2g_cap = sum(u.battery_kwh / 1000 for a in ASSETS.values() for u in a.v2g_units if u.available)
    total_cap += v2g_cap

    all_bess = [b for a in ASSETS.values() for b in a.bess_units]
    avg_soh = np.mean([b.soh for b in all_bess]) if all_bess else 0.0

    # 估算实时功率 (MW) — 动态波动
    jitter = 1.0 + np.random.normal(0, 0.05)
    realtime_p = sum(a.cap_mwh * 0.3 for a in ASSETS.values() if a.cap_mwh > 0) * jitter
    realtime_p += sum(u.max_discharge_kw / 1000 for a in ASSETS.values() for u in a.v2g_units if u.available) * 0.5

    # 年度减碳估算 (tCO2)
    annual_carbon = sum(a.cap_mwh * 365 * 0.3 * a.carbon_factor for a in ASSETS.values())

    # DR 聚合容量
    dr_total_mw = sum(r.max_curtail_kw / 1000 for a in ASSETS.values() for r in a.dr_resources if r.enrolled)

    return {
        "total_cap_mwh": round(total_cap, 1),
        "avg_soh": round(avg_soh * 100, 1),
        "realtime_p_mw": round(realtime_p, 1),
        "annual_carbon_t": round(annual_carbon, 0),
        "dr_total_mw": round(dr_total_mw, 2),
        "v2g_cap_mwh": round(v2g_cap, 1),
        "asset_count": len(ASSETS),
    }