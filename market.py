"""
Mauo VPP OS v5.0 — 多市场价格引擎 (气象驱动 + 结算价细化版)
支持: 现货市场、FCR、aFRR、容量市场、碳市场、削峰填谷、辅助服务
"""
import numpy as np
from dataclasses import dataclass
from typing import Dict


@dataclass
class WeatherData:
    """气象数据"""
    temperature: np.ndarray
    solar_irradiance: np.ndarray
    wind_speed: np.ndarray
    humidity: np.ndarray
    cloud_cover: np.ndarray


@dataclass
class MarketPrices:
    spot: np.ndarray
    fcr: np.ndarray
    afrr: np.ndarray
    capacity: np.ndarray
    carbon: np.ndarray
    peak_valley: np.ndarray      # 削峰填谷结算价
    ancillary: np.ndarray        # 辅助服务综合结算价


@dataclass
class SettlementBreakdown:
    """结算价细化分解"""
    spot_settlement: np.ndarray
    fcr_settlement: np.ndarray
    afrr_settlement: np.ndarray
    peak_valley_settlement: np.ndarray
    ancillary_settlement: np.ndarray
    total_settlement: np.ndarray


class WeatherEngine:
    """气象模拟引擎"""

    @staticmethod
    def generate(hours: int, base_temp: float = 15.0, lat: float = 35.0) -> WeatherData:
        t = np.arange(hours)
        hour_of_day = t % 24
        day_of_year = (t // 24) % 365

        seasonal = 14 * np.sin((day_of_year - 80) * 2 * np.pi / 365)
        diurnal = 6 * np.sin((hour_of_day - 6) * 2 * np.pi / 24)
        weather_system = 4 * np.sin(t * 2 * np.pi / (24 * np.random.uniform(3, 7)))
        noise = np.random.normal(0, 1.5, hours)
        temperature = base_temp + seasonal + diurnal + weather_system + noise

        day_length = 12 + 2.5 * np.sin((day_of_year - 81) * 2 * np.pi / 365) * (lat / 45)
        sunrise = 12 - day_length / 2
        sunset = 12 + day_length / 2

        solar_raw = np.zeros(hours)
        for i in range(hours):
            h = hour_of_day[i]
            sr, ss = sunrise[i], sunset[i]
            if sr < h < ss:
                solar_raw[i] = np.sin((h - sr) / (ss - sr) * np.pi)

        peak_irradiance = 800 + 200 * np.sin((day_of_year - 81) * 2 * np.pi / 365) * (1 - abs(lat) / 90)
        solar_irradiance = solar_raw * peak_irradiance

        cloud_base = 0.3 + 0.2 * np.sin(day_of_year * 2 * np.pi / 365)
        cloud_weather = 0.3 * np.sin(t * 2 * np.pi / (24 * np.random.uniform(2, 5)))
        cloud_noise = np.random.normal(0, 0.1, hours)
        cloud_cover = np.clip(cloud_base + cloud_weather + cloud_noise, 0, 1)
        solar_irradiance *= (1 - 0.7 * cloud_cover)
        solar_irradiance = np.maximum(solar_irradiance, 0)

        base_wind = np.random.weibull(2.0, hours) * 5
        wind_diurnal = 1.5 * np.sin((hour_of_day - 14) * 2 * np.pi / 24)
        wind_weather = 3 * np.sin(t * 2 * np.pi / (24 * np.random.uniform(3, 6)))
        wind_speed = np.clip(base_wind + wind_diurnal + wind_weather, 0, 25)

        humidity_base = 65 - 0.5 * (temperature - base_temp)
        humidity_noise = np.random.normal(0, 5, hours)
        humidity = np.clip(humidity_base + humidity_noise, 20, 100)

        return WeatherData(
            temperature=np.round(temperature, 1),
            solar_irradiance=np.round(solar_irradiance, 1),
            wind_speed=np.round(wind_speed, 1),
            humidity=np.round(humidity, 1),
            cloud_cover=np.round(cloud_cover, 2),
        )


class MultiMarketEngine:
    """多市场价格模拟引擎 — 气象驱动 + 结算价细化"""

    @staticmethod
    def get_spot_pricing(hours: int, region: str = "CN",
                         weather: WeatherData = None) -> np.ndarray:
        t = np.arange(hours) % 24
        if region == "EU":
            base = np.full(hours, 0.08)
            base[(t >= 6) & (t <= 9)] = 0.12
            base[(t >= 11) & (t <= 14)] = 0.05
            base[(t >= 17) & (t <= 21)] = 0.18
            base[(t >= 1) & (t <= 4)] = 0.02
            noise = np.random.normal(0, 0.015, hours)
            neg_mask = np.random.random(hours) < 0.02
            base[neg_mask] = -0.01
        else:
            base = np.full(hours, 0.45)
            base[(t >= 10) & (t <= 14)] = 0.15
            base[(t >= 18) & (t <= 21)] = 0.95
            base[(t >= 0) & (t <= 5)] = 0.25
            noise = np.random.normal(0, 0.03, hours)

        prices = base + noise
        if weather is not None:
            solar_effect = -weather.solar_irradiance / 5000
            wind_effect = -weather.wind_speed / 80
            temp_deviation = np.abs(weather.temperature - 22)
            temp_effect = np.where(temp_deviation > 10, temp_deviation * 0.01, 0)
            humidity_effect = np.where(weather.humidity > 80, 0.03, 0)
            prices += solar_effect + wind_effect + temp_effect + humidity_effect

        return np.clip(prices, -0.05 if region == "EU" else 0.05, 2.0)

    @staticmethod
    def get_fcr_pricing(hours: int, weather: WeatherData = None) -> np.ndarray:
        blocks = hours // 4 + 1
        block_prices = np.random.lognormal(2.5, 0.4, blocks)
        fcr = np.repeat(block_prices, 4)[:hours]
        if weather is not None:
            wind_var = np.convolve(np.abs(np.diff(weather.wind_speed, prepend=0)), np.ones(4) / 4, mode='same')
            solar_var = np.convolve(np.abs(np.diff(weather.solar_irradiance, prepend=0)), np.ones(4) / 4, mode='same')
            volatility_premium = (wind_var / 5 + solar_var / 200) * 2
            fcr += volatility_premium
        return np.maximum(fcr, 0)

    @staticmethod
    def get_afrr_pricing(hours: int, weather: WeatherData = None) -> np.ndarray:
        t = np.arange(hours) % 24
        base = np.full(hours, 8.0)
        base[(t >= 7) & (t <= 10)] = 15.0
        base[(t >= 17) & (t <= 20)] = 20.0
        afrr = base + np.random.normal(0, 2.0, hours)
        if weather is not None:
            temp_change = np.abs(np.diff(weather.temperature, prepend=weather.temperature[0]))
            afrr += temp_change * 0.5
        return np.maximum(afrr, 0)

    @staticmethod
    def get_capacity_pricing(hours: int) -> np.ndarray:
        annual_rate = 50.0
        hourly = annual_rate / 8760
        return np.full(hours, hourly) * (1 + np.random.normal(0, 0.05, hours))

    @staticmethod
    def get_carbon_pricing(hours: int, base_price: float = 65.0) -> np.ndarray:
        days = hours // 24 + 1
        daily_prices = base_price + np.cumsum(np.random.normal(0.1, 0.5, days))
        daily_prices = np.clip(daily_prices, 30, 120)
        return np.repeat(daily_prices, 24)[:hours]

    @staticmethod
    def get_peak_valley_pricing(hours: int, region: str = "CN") -> np.ndarray:
        """削峰填谷结算价 — 峰谷价差"""
        t = np.arange(hours) % 24
        if region == "EU":
            pv = np.full(hours, 0.0)
            pv[(t >= 7) & (t <= 10)] = 0.06   # 早高峰
            pv[(t >= 17) & (t <= 21)] = 0.10   # 晚高峰
            pv[(t >= 1) & (t <= 5)] = -0.04    # 低谷充电补贴
        else:
            pv = np.full(hours, 0.0)
            pv[(t >= 8) & (t <= 11)] = 0.15    # 早高峰
            pv[(t >= 18) & (t <= 21)] = 0.30   # 晚高峰 (尖峰)
            pv[(t >= 0) & (t <= 6)] = -0.10    # 低谷
            pv[(t >= 12) & (t <= 14)] = 0.05   # 午间平段
        return pv + np.random.normal(0, 0.01, hours)

    @staticmethod
    def get_ancillary_pricing(hours: int, weather: WeatherData = None) -> np.ndarray:
        """辅助服务综合结算价 (调峰+调频+备用)"""
        t = np.arange(hours) % 24
        base = np.full(hours, 5.0)  # 基础辅助服务费 EUR/MWh
        # 调峰补偿: 高峰时段
        base[(t >= 8) & (t <= 11)] += 8.0
        base[(t >= 17) & (t <= 21)] += 12.0
        # 备用容量费
        base += 2.0
        noise = np.random.normal(0, 1.0, hours)
        if weather is not None:
            # 极端天气增加辅助服务需求
            temp_extreme = np.where(np.abs(weather.temperature - 20) > 15, 5.0, 0)
            wind_extreme = np.where(weather.wind_speed > 15, 3.0, 0)
            base += temp_extreme + wind_extreme
        return np.maximum(base + noise, 0)

    @classmethod
    def get_all_prices(cls, hours: int, region: str = "CN",
                       carbon_base: float = 65.0,
                       weather: WeatherData = None) -> MarketPrices:
        return MarketPrices(
            spot=cls.get_spot_pricing(hours, region, weather),
            fcr=cls.get_fcr_pricing(hours, weather),
            afrr=cls.get_afrr_pricing(hours, weather),
            capacity=cls.get_capacity_pricing(hours),
            carbon=cls.get_carbon_pricing(hours, carbon_base),
            peak_valley=cls.get_peak_valley_pricing(hours, region),
            ancillary=cls.get_ancillary_pricing(hours, weather),
        )

    @staticmethod
    def compute_settlement(dispatch: Dict, prices: MarketPrices,
                           asset) -> SettlementBreakdown:
        """计算分项结算价"""
        hours = len(prices.spot)
        spot_settle = np.zeros(hours)
        fcr_settle = np.zeros(hours)
        afrr_settle = np.zeros(hours)
        pv_settle = np.zeros(hours)
        anc_settle = np.zeros(hours)

        # 现货结算 = 放电量 × 现货价
        if 'soc' in dispatch:
            soc_diff = np.diff(dispatch['soc'], prepend=dispatch['soc'][0])
            discharge_mask = soc_diff < 0
            spot_settle[discharge_mask] = np.abs(soc_diff[discharge_mask]) * asset.cap_mwh * 1000 * prices.spot[discharge_mask]

        # FCR 结算 = 容量 × FCR价 × 参与比例
        if asset.fcr_eligible:
            fcr_settle = asset.cap_mwh * prices.fcr * 0.3

        # aFRR 结算
        if asset.afrr_eligible:
            afrr_settle = asset.cap_mwh * prices.afrr * 0.2

        # 削峰填谷结算 = 充放电量 × 峰谷价差
        if 'soc' in dispatch:
            soc_diff = np.diff(dispatch['soc'], prepend=dispatch['soc'][0])
            pv_settle = np.abs(soc_diff) * asset.cap_mwh * 1000 * np.abs(prices.peak_valley)

        # 辅助服务结算
        if asset.fcr_eligible or asset.afrr_eligible:
            anc_settle = asset.cap_mwh * prices.ancillary * 0.15

        total = spot_settle + fcr_settle + afrr_settle + pv_settle + anc_settle

        return SettlementBreakdown(
            spot_settlement=spot_settle,
            fcr_settlement=fcr_settle,
            afrr_settlement=afrr_settle,
            peak_valley_settlement=pv_settle,
            ancillary_settlement=anc_settle,
            total_settlement=total,
        )