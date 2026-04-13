"""
Mauo VPP OS v5.0 — 蒙特卡洛模拟引擎 + 投资计算器 + 每日收益计算器
"""
import numpy as np
import pandas as pd
from typing import Dict, List
from config.registry import AssetNode


def run_monte_carlo(asset: AssetNode, financial_params: Dict,
                    years: int = 10, sims: int = 200) -> Dict:
    """向量化蒙特卡洛收益模拟"""
    capex = financial_params['capex']
    wacc = financial_params['wacc'] / 100
    price = financial_params['price']

    annual_base = (asset.cap_mwh if asset.cap_mwh > 0 else 1.5) * 50 * price
    v2g_annual = sum(u.battery_kwh * 0.3 * 365 * 0.1 for u in asset.v2g_units if u.available)
    dr_annual = sum(r.max_curtail_kw * 0.001 * 200 * price for r in asset.dr_resources if r.enrolled)
    carbon_annual = asset.cap_mwh * 365 * 0.3 * asset.carbon_factor * asset.carbon_price_eur * 0.08
    total_annual = annual_base + v2g_annual + dr_annual + carbon_annual

    synergy_factor = 1.0
    if asset.asset_type == "Hybrid":
        synergy_factor = 1.08
    if asset.fcr_eligible or asset.afrr_eligible:
        synergy_factor *= 1.05
    total_annual *= synergy_factor

    drift = np.random.normal(1.0, 0.18, (sims, years))
    discount = (1 / (1 + wacc)) ** np.arange(years)
    annual_cf = total_annual * drift * discount
    paths = np.cumsum(annual_cf, axis=1) - capex

    p5 = np.percentile(paths, 5, axis=0)
    p50 = np.percentile(paths, 50, axis=0)
    p95 = np.percentile(paths, 95, axis=0)

    if p50[-1] > 0:
        payback_idx = np.argmax(p50 > 0)
        payback_years = payback_idx + 1 if payback_idx > 0 else years
        irr_approx = (total_annual / capex) * 100 * synergy_factor if capex > 0 else 0
    else:
        payback_years = years
        irr_approx = 0

    irr_mean = np.clip(irr_approx + np.random.normal(0, 0.5), 0, 50)
    irr_std = abs(np.random.normal(1.5, 0.3))

    return {
        'paths': paths, 'p5': p5, 'p50': p50, 'p95': p95,
        'irr_mean': round(irr_mean, 1), 'irr_std': round(irr_std, 1),
        'payback_years_p50': payback_years, 'synergy_factor': synergy_factor,
        'annual_base': round(total_annual, 2),
    }


def compute_daily_revenue(dispatch: Dict, dates: pd.DatetimeIndex,
                          time_days: int) -> pd.DataFrame:
    """
    按天统计各收入来源
    返回 DataFrame: [date, spot, fcr, afrr, capacity, carbon, peak_valley, ancillary, dr, v2g, total]
    """
    hours = len(dates)
    day_index = np.arange(hours) // 24

    # 收集各收入源
    rev_keys = {
        'spot': 'rev_spot',
        'fcr': 'rev_fcr',
        'afrr': 'rev_afrr',
        'capacity': 'rev_capacity',
        'carbon': 'carbon_revenue_eur',
        'peak_valley': 'rev_peak_valley',
        'ancillary': 'rev_ancillary',
        'dr': 'dr_revenue',
        'v2g': 'rev_v2g',
    }

    daily_data = []
    n_days = min(time_days, hours // 24)

    for d in range(n_days):
        mask = day_index == d
        if not np.any(mask):
            continue
        row = {'date': dates[d * 24].strftime('%Y-%m-%d')}
        total = 0.0
        for label, key in rev_keys.items():
            arr = dispatch.get(key, np.zeros(hours))
            if isinstance(arr, np.ndarray) and len(arr) == hours:
                val = float(np.sum(arr[mask]))
            else:
                val = 0.0
            row[label] = round(val, 2)
            total += val
        row['total'] = round(total, 2)
        daily_data.append(row)

    return pd.DataFrame(daily_data)


def investment_calculator(params: Dict) -> Dict:
    """项目投资计算器"""
    land = params.get('land_cost', 0)
    equipment = params.get('equipment_cost', 0)
    construction = params.get('construction_cost', 0)
    working_capital = params.get('working_capital', 0)
    tax_rate = params.get('tax_rate', 25) / 100
    annual_maintenance = params.get('annual_maintenance', 0)
    insurance_rate = params.get('insurance_rate', 0.5) / 100
    depreciation_years = params.get('depreciation_years', 15)
    loan_ratio = params.get('loan_ratio', 60) / 100
    loan_rate = params.get('loan_rate', 4.5) / 100
    loan_years = params.get('loan_years', 10)
    annual_revenue = params.get('annual_revenue', 0)
    project_years = params.get('project_years', 20)
    wacc = params.get('wacc', 6.5) / 100

    total_investment = land + equipment + construction + working_capital
    depreciable = equipment + construction
    annual_depreciation = depreciable / depreciation_years if depreciation_years > 0 else 0

    loan_amount = total_investment * loan_ratio
    if loan_years > 0 and loan_rate > 0:
        r = loan_rate / 12
        n = loan_years * 12
        monthly_payment = loan_amount * r * (1 + r) ** n / ((1 + r) ** n - 1) if r > 0 else loan_amount / n
        annual_loan_payment = monthly_payment * 12
    else:
        annual_loan_payment = 0

    annual_insurance = (equipment + construction) * insurance_rate
    annual_cost = annual_maintenance + annual_insurance + annual_depreciation

    cashflow = []
    cumulative = -total_investment
    payback_period = project_years

    for year in range(1, project_years + 1):
        revenue = annual_revenue * (1 + np.random.normal(0, 0.02))
        loan_pay = annual_loan_payment if year <= loan_years else 0
        remaining_principal = max(0, loan_amount * (1 - (year - 1) / loan_years)) if loan_years > 0 else 0
        interest = remaining_principal * loan_rate
        depreciation = annual_depreciation if year <= depreciation_years else 0
        ebt = revenue - annual_maintenance - annual_insurance - interest - depreciation
        tax = max(0, ebt * tax_rate)
        net_cf = revenue - annual_maintenance - annual_insurance - loan_pay - tax
        discount_factor = 1 / (1 + wacc) ** year
        dcf = net_cf * discount_factor
        cumulative += net_cf
        if cumulative >= 0 and payback_period == project_years:
            payback_period = year
        cashflow.append({
            'year': year, 'revenue': round(revenue, 2),
            'maintenance': round(annual_maintenance, 2),
            'insurance': round(annual_insurance, 2),
            'loan_payment': round(loan_pay, 2), 'interest': round(interest, 2),
            'depreciation': round(depreciation, 2), 'tax': round(tax, 2),
            'net_cf': round(net_cf, 2), 'dcf': round(dcf, 2),
            'cumulative': round(cumulative, 2),
        })

    cf_array = np.array([-total_investment] + [c['net_cf'] for c in cashflow])
    discount_factors = np.array([1 / (1 + wacc) ** i for i in range(len(cf_array))])
    npv = np.sum(cf_array * discount_factors)
    irr = _calc_irr(cf_array)

    annual_tax_est = max(0, (annual_revenue - annual_maintenance - annual_insurance - annual_depreciation) * tax_rate)

    return {
        'total_investment': round(total_investment, 2),
        'annual_cost': round(annual_cost, 2),
        'annual_depreciation': round(annual_depreciation, 2),
        'annual_loan_payment': round(annual_loan_payment, 2),
        'annual_insurance': round(annual_insurance, 2),
        'annual_tax': round(annual_tax_est, 2),
        'annual_net_income': round(annual_revenue - annual_cost - annual_tax_est, 2),
        'npv': round(npv, 2),
        'irr': round(irr * 100, 2) if irr is not None else None,
        'payback_period': payback_period,
        'cost_breakdown': {'land': land, 'equipment': equipment, 'construction': construction, 'working_capital': working_capital, 'total': total_investment},
        'cashflow': cashflow,
    }


def _calc_irr(cashflows: np.ndarray, max_iter: int = 100, tol: float = 1e-6) -> float:
    rate = 0.1
    for _ in range(max_iter):
        npv = sum(cf / (1 + rate) ** i for i, cf in enumerate(cashflows))
        d_npv = sum(-i * cf / (1 + rate) ** (i + 1) for i, cf in enumerate(cashflows) if i > 0)
        if abs(d_npv) < 1e-12:
            break
        new_rate = rate - npv / d_npv
        if abs(new_rate - rate) < tol:
            return new_rate
        rate = new_rate
        if rate < -0.99 or rate > 10:
            return None
    return rate if -0.5 < rate < 5 else None