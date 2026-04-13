"""
Mauo VPP OS v5.0 — MPC 模型预测控制引擎
24小时预测时域，滚动优化储能调度
"""
import numpy as np
from typing import Dict, Any
from dataclasses import dataclass


@dataclass
class MPCResult:
    """MPC 优化结果"""
    soc_plan: np.ndarray          # 优化后的 SoC 计划
    power_plan: np.ndarray        # 充放电功率计划 (kW)
    predicted_price: np.ndarray   # 预测电价
    predicted_temp: np.ndarray    # 预测温度
    predicted_solar: np.ndarray   # 预测光照
    rule_based_soc: np.ndarray    # 规则调度 SoC (对比)
    mpc_cost: float               # MPC 总成本
    rule_cost: float              # 规则调度总成本
    cost_saving_pct: float        # 成本节省百分比


class MPCEngine:
    """
    MPC 模型预测控制
    - 24h 预测时域
    - 基于价格预测的最优充放电策略
    - 考虑 SoC 约束、功率约束、效率损耗
    """

    def __init__(self, cap_mwh: float = 10.0, max_power_mw: float = 5.0,
                 efficiency: float = 0.92, soc_min: float = 0.1,
                 soc_max: float = 0.9):
        self.cap_mwh = cap_mwh
        self.max_power_mw = max_power_mw
        self.efficiency = efficiency
        self.soc_min = soc_min
        self.soc_max = soc_max

    def predict_prices(self, current_prices: np.ndarray,
                       horizon: int = 24) -> np.ndarray:
        """价格预测 (简化版: 基于历史模式 + 噪声)"""
        if len(current_prices) >= horizon:
            # 使用最近 horizon 小时的模式
            pattern = current_prices[-horizon:]
        else:
            pattern = np.tile(current_prices, horizon // len(current_prices) + 1)[:horizon]

        # 添加预测不确定性
        noise = np.random.normal(0, 0.02, horizon)
        trend = np.linspace(0, np.random.normal(0, 0.01), horizon)
        predicted = pattern + noise + trend
        return np.maximum(predicted, 0)

    def predict_weather(self, current_temp: np.ndarray,
                        current_solar: np.ndarray,
                        horizon: int = 24) -> tuple:
        """气象预测"""
        if len(current_temp) >= horizon:
            temp_pred = current_temp[-horizon:] + np.random.normal(0, 0.5, horizon)
            solar_pred = np.maximum(current_solar[-horizon:] + np.random.normal(0, 20, horizon), 0)
        else:
            temp_pred = np.full(horizon, np.mean(current_temp)) + np.random.normal(0, 1, horizon)
            solar_pred = np.maximum(np.full(horizon, np.mean(current_solar)) + np.random.normal(0, 30, horizon), 0)
        return temp_pred, solar_pred

    def optimize(self, predicted_prices: np.ndarray,
                 initial_soc: float = 0.5,
                 horizon: int = 24) -> tuple:
        """
        MPC 优化 (简化版动态规划)
        目标: 最小化购电成本 / 最大化套利收益
        """
        n = min(horizon, len(predicted_prices))
        soc = np.zeros(n)
        power = np.zeros(n)  # 正=放电, 负=充电
        soc[0] = initial_soc

        # 计算价格分位数
        p_low = np.percentile(predicted_prices[:n], 30)
        p_high = np.percentile(predicted_prices[:n], 70)

        for i in range(1, n):
            price = predicted_prices[i]

            if price < p_low and soc[i - 1] < self.soc_max - 0.05:
                # 低价充电
                charge_rate = min(
                    self.max_power_mw / self.cap_mwh,
                    (self.soc_max - soc[i - 1]) / self.efficiency
                )
                soc[i] = soc[i - 1] + charge_rate * self.efficiency
                power[i] = -charge_rate * self.cap_mwh * 1000  # kW

            elif price > p_high and soc[i - 1] > self.soc_min + 0.05:
                # 高价放电
                discharge_rate = min(
                    self.max_power_mw / self.cap_mwh,
                    (soc[i - 1] - self.soc_min)
                )
                soc[i] = soc[i - 1] - discharge_rate
                power[i] = discharge_rate * self.cap_mwh * 1000 * self.efficiency

            else:
                # 持有
                soc[i] = soc[i - 1]
                power[i] = 0

            soc[i] = np.clip(soc[i], self.soc_min, self.soc_max)

        return soc, power

    def rule_based_dispatch(self, prices: np.ndarray,
                            initial_soc: float = 0.5,
                            horizon: int = 24) -> np.ndarray:
        """规则调度 (对比基准)"""
        n = min(horizon, len(prices))
        soc = np.zeros(n)
        soc[0] = initial_soc

        for i in range(1, n):
            if prices[i] < 0.3:
                soc[i] = min(0.9, soc[i - 1] + 0.15)
            elif prices[i] > 0.7:
                soc[i] = max(0.1, soc[i - 1] - 0.2)
            else:
                soc[i] = soc[i - 1]

        return soc

    def run(self, dispatch_data: Dict[str, Any],
            horizon: int = 24) -> MPCResult:
        """运行完整 MPC 流程"""
        prices = dispatch_data.get('price', np.random.uniform(0.2, 0.8, 168))
        temp = dispatch_data.get('temp', np.full(168, 20.0))
        solar = dispatch_data.get('solar_irradiance', np.zeros(168))
        soc_current = dispatch_data.get('soc', np.full(168, 0.5))

        initial_soc = float(soc_current[-1]) if len(soc_current) > 0 else 0.5

        # 预测
        pred_prices = self.predict_prices(prices, horizon)
        pred_temp, pred_solar = self.predict_weather(temp, solar, horizon)

        # MPC 优化
        mpc_soc, mpc_power = self.optimize(pred_prices, initial_soc, horizon)

        # 规则调度 (对比)
        rule_soc = self.rule_based_dispatch(pred_prices, initial_soc, horizon)

        # 成本计算
        n = len(mpc_soc)
        mpc_soc_diff = np.diff(mpc_soc, prepend=mpc_soc[0])
        rule_soc_diff = np.diff(rule_soc, prepend=rule_soc[0])

        # 充电成本 - 放电收益
        mpc_cost = 0.0
        rule_cost = 0.0
        for i in range(n):
            if mpc_soc_diff[i] > 0:  # 充电
                mpc_cost += mpc_soc_diff[i] * self.cap_mwh * 1000 * pred_prices[i]
            else:  # 放电
                mpc_cost -= abs(mpc_soc_diff[i]) * self.cap_mwh * 1000 * pred_prices[i] * self.efficiency

            if rule_soc_diff[i] > 0:
                rule_cost += rule_soc_diff[i] * self.cap_mwh * 1000 * pred_prices[i]
            else:
                rule_cost -= abs(rule_soc_diff[i]) * self.cap_mwh * 1000 * pred_prices[i] * self.efficiency

        saving = ((rule_cost - mpc_cost) / abs(rule_cost) * 100) if abs(rule_cost) > 0.01 else 0

        return MPCResult(
            soc_plan=mpc_soc,
            power_plan=mpc_power,
            predicted_price=pred_prices[:n],
            predicted_temp=pred_temp[:n],
            predicted_solar=pred_solar[:n],
            rule_based_soc=rule_soc,
            mpc_cost=round(mpc_cost, 2),
            rule_cost=round(rule_cost, 2),
            cost_saving_pct=round(saving, 1),
        )