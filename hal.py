"""
Mauo VPP OS v5.0 — 硬件抽象层 (Hardware Abstraction Layer)

定义标准化设备控制接口，解耦调度算法与底层硬件通信。
提供模拟实现 (SimulatedXxx) 用于开发和测试。
生产环境可替换为 Modbus/OCPP/MQTT 等真实协议实现。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
import numpy as np
import time


# ============================================================
# 通用数据结构
# ============================================================

@dataclass
class DeviceStatus:
    """设备通用状态"""
    device_id: str
    online: bool
    timestamp: float  # Unix timestamp
    error_code: int = 0
    error_msg: str = ""


@dataclass
class BESSStatus(DeviceStatus):
    """储能单体状态"""
    soc: float = 0.0          # 0~1
    soh: float = 1.0          # 0~1
    power_kw: float = 0.0     # 正=放电, 负=充电
    voltage_v: float = 0.0
    current_a: float = 0.0
    temperature_c: float = 25.0
    cycles: int = 0


@dataclass
class HPStatus(DeviceStatus):
    """热泵状态"""
    running: bool = False
    power_kw: float = 0.0
    cop: float = 3.5
    supply_temp_c: float = 45.0
    return_temp_c: float = 35.0
    total_hours: int = 0


@dataclass
class V2GStatus(DeviceStatus):
    """V2G 充电桩/车辆状态"""
    connected: bool = False
    soc: float = 0.0
    power_kw: float = 0.0     # 正=放电(V2G), 负=充电
    battery_kwh: float = 60.0
    max_discharge_kw: float = 7.0
    vehicle_id: str = ""


@dataclass
class MeterReading:
    """电表读数"""
    meter_id: str
    timestamp: float
    active_power_kw: float = 0.0
    reactive_power_kvar: float = 0.0
    voltage_v: float = 220.0
    current_a: float = 0.0
    frequency_hz: float = 50.0
    energy_kwh: float = 0.0
    power_factor: float = 0.95


# ============================================================
# 抽象接口
# ============================================================

class BESSController(ABC):
    """储能系统控制器接口"""

    @abstractmethod
    def get_status(self, unit_id: str) -> BESSStatus:
        """获取储能单体状态"""

    @abstractmethod
    def get_all_status(self) -> List[BESSStatus]:
        """获取所有储能单体状态"""

    @abstractmethod
    def set_power(self, unit_id: str, power_kw: float) -> bool:
        """设置充放电功率 (正=放电, 负=充电)"""

    @abstractmethod
    def set_soc_target(self, unit_id: str, target_soc: float) -> bool:
        """设置目标 SoC"""

    @abstractmethod
    def emergency_stop(self, unit_id: str) -> bool:
        """紧急停机"""


class HPController(ABC):
    """热泵控制器接口"""

    @abstractmethod
    def get_status(self, unit_id: str) -> HPStatus:
        """获取热泵状态"""

    @abstractmethod
    def get_all_status(self) -> List[HPStatus]:
        """获取所有热泵状态"""

    @abstractmethod
    def start(self, unit_id: str, target_power_kw: float) -> bool:
        """启动热泵"""

    @abstractmethod
    def stop(self, unit_id: str) -> bool:
        """停止热泵"""

    @abstractmethod
    def set_power(self, unit_id: str, power_kw: float) -> bool:
        """调节功率"""


class V2GController(ABC):
    """V2G 充电桩控制器接口"""

    @abstractmethod
    def get_status(self, unit_id: str) -> V2GStatus:
        """获取 V2G 桩/车辆状态"""

    @abstractmethod
    def get_all_status(self) -> List[V2GStatus]:
        """获取所有 V2G 状态"""

    @abstractmethod
    def set_charge_power(self, unit_id: str, power_kw: float) -> bool:
        """设置充电功率 (负值)"""

    @abstractmethod
    def set_discharge_power(self, unit_id: str, power_kw: float) -> bool:
        """设置放电功率 (正值, V2G模式)"""

    @abstractmethod
    def disconnect(self, unit_id: str) -> bool:
        """断开连接"""


class MeterInterface(ABC):
    """电表/计量接口"""

    @abstractmethod
    def read_meter(self, meter_id: str) -> MeterReading:
        """读取单个电表"""

    @abstractmethod
    def read_all_meters(self) -> List[MeterReading]:
        """读取所有电表"""

    @abstractmethod
    def get_total_power(self) -> float:
        """获取总有功功率 (kW)"""


# ============================================================
# 模拟实现 (Simulated)
# ============================================================

class SimulatedBESSController(BESSController):
    """储能系统模拟控制器"""

    def __init__(self, bess_units):
        self._units = {u.id: u for u in bess_units}
        self._power = {u.id: 0.0 for u in bess_units}

    def get_status(self, unit_id: str) -> BESSStatus:
        u = self._units.get(unit_id)
        if not u:
            return BESSStatus(device_id=unit_id, online=False, timestamp=time.time(), error_code=404, error_msg="Unit not found")
        jitter = np.random.normal(0, 0.005)
        return BESSStatus(
            device_id=u.id, online=True, timestamp=time.time(),
            soc=np.clip(u.soc + jitter, 0, 1),
            soh=u.soh,
            power_kw=self._power.get(u.id, 0.0),
            voltage_v=round(380 + np.random.normal(0, 2), 1),
            current_a=round(abs(self._power.get(u.id, 0.0)) / 380 * 1000, 1),
            temperature_c=round(25 + np.random.normal(0, 2), 1),
            cycles=u.cycles,
        )

    def get_all_status(self) -> List[BESSStatus]:
        return [self.get_status(uid) for uid in self._units]

    def set_power(self, unit_id: str, power_kw: float) -> bool:
        if unit_id in self._units:
            self._power[unit_id] = power_kw
            return True
        return False

    def set_soc_target(self, unit_id: str, target_soc: float) -> bool:
        if unit_id in self._units:
            u = self._units[unit_id]
            if target_soc > u.soc:
                self._power[unit_id] = -u.cap * 0.5 / 1000  # 充电
            else:
                self._power[unit_id] = u.cap * 0.5 / 1000   # 放电
            return True
        return False

    def emergency_stop(self, unit_id: str) -> bool:
        if unit_id in self._units:
            self._power[unit_id] = 0.0
            return True
        return False


class SimulatedHPController(HPController):
    """热泵模拟控制器"""

    def __init__(self, hp_units):
        self._units = {u.id: u for u in hp_units}
        self._running = {u.id: False for u in hp_units}
        self._power = {u.id: 0.0 for u in hp_units}

    def get_status(self, unit_id: str) -> HPStatus:
        u = self._units.get(unit_id)
        if not u:
            return HPStatus(device_id=unit_id, online=False, timestamp=time.time(), error_code=404)
        return HPStatus(
            device_id=u.id, online=True, timestamp=time.time(),
            running=self._running.get(u.id, False),
            power_kw=self._power.get(u.id, 0.0),
            cop=u.cop + np.random.normal(0, 0.1),
            supply_temp_c=round(45 + np.random.normal(0, 1), 1),
            return_temp_c=round(35 + np.random.normal(0, 1), 1),
            total_hours=u.hours,
        )

    def get_all_status(self) -> List[HPStatus]:
        return [self.get_status(uid) for uid in self._units]

    def start(self, unit_id: str, target_power_kw: float) -> bool:
        if unit_id in self._units:
            self._running[unit_id] = True
            self._power[unit_id] = target_power_kw
            return True
        return False

    def stop(self, unit_id: str) -> bool:
        if unit_id in self._units:
            self._running[unit_id] = False
            self._power[unit_id] = 0.0
            return True
        return False

    def set_power(self, unit_id: str, power_kw: float) -> bool:
        if unit_id in self._units and self._running.get(unit_id):
            self._power[unit_id] = power_kw
            return True
        return False


class SimulatedV2GController(V2GController):
    """V2G 模拟控制器"""

    def __init__(self, v2g_units):
        self._units = {u.id: u for u in v2g_units}
        self._power = {u.id: 0.0 for u in v2g_units}

    def get_status(self, unit_id: str) -> V2GStatus:
        u = self._units.get(unit_id)
        if not u:
            return V2GStatus(device_id=unit_id, online=False, timestamp=time.time(), error_code=404)
        jitter = np.random.normal(0, 0.01)
        return V2GStatus(
            device_id=u.id, online=u.available, timestamp=time.time(),
            connected=u.available,
            soc=np.clip(u.soc + jitter, 0, 1),
            power_kw=self._power.get(u.id, 0.0),
            battery_kwh=u.battery_kwh,
            max_discharge_kw=u.max_discharge_kw,
            vehicle_id=u.id,
        )

    def get_all_status(self) -> List[V2GStatus]:
        return [self.get_status(uid) for uid in self._units]

    def set_charge_power(self, unit_id: str, power_kw: float) -> bool:
        if unit_id in self._units and self._units[unit_id].available:
            self._power[unit_id] = -abs(power_kw)
            return True
        return False

    def set_discharge_power(self, unit_id: str, power_kw: float) -> bool:
        if unit_id in self._units and self._units[unit_id].available:
            self._power[unit_id] = abs(power_kw)
            return True
        return False

    def disconnect(self, unit_id: str) -> bool:
        if unit_id in self._units:
            self._power[unit_id] = 0.0
            return True
        return False


class SimulatedMeterInterface(MeterInterface):
    """电表模拟接口"""

    def __init__(self, meter_ids: List[str]):
        self._meter_ids = meter_ids

    def read_meter(self, meter_id: str) -> MeterReading:
        return MeterReading(
            meter_id=meter_id,
            timestamp=time.time(),
            active_power_kw=round(np.random.uniform(50, 500), 1),
            reactive_power_kvar=round(np.random.uniform(10, 100), 1),
            voltage_v=round(220 + np.random.normal(0, 3), 1),
            current_a=round(np.random.uniform(5, 50), 1),
            frequency_hz=round(50 + np.random.normal(0, 0.02), 3),
            energy_kwh=round(np.random.uniform(1000, 50000), 1),
            power_factor=round(np.clip(0.95 + np.random.normal(0, 0.02), 0.8, 1.0), 3),
        )

    def read_all_meters(self) -> List[MeterReading]:
        return [self.read_meter(mid) for mid in self._meter_ids]

    def get_total_power(self) -> float:
        readings = self.read_all_meters()
        return sum(r.active_power_kw for r in readings)


# ============================================================
# HAL 工厂
# ============================================================

class HALFactory:
    """硬件抽象层工厂 — 根据资产配置创建控制器实例"""

    @staticmethod
    def create_bess_controller(asset) -> Optional[BESSController]:
        if asset.bess_units:
            return SimulatedBESSController(asset.bess_units)
        return None

    @staticmethod
    def create_hp_controller(asset) -> Optional[HPController]:
        if asset.hp_units:
            return SimulatedHPController(asset.hp_units)
        return None

    @staticmethod
    def create_v2g_controller(asset) -> Optional[V2GController]:
        if asset.v2g_units:
            return SimulatedV2GController(asset.v2g_units)
        return None

    @staticmethod
    def create_meter_interface(asset) -> MeterInterface:
        meter_ids = [f"{asset.name_en}-METER-{i}" for i in range(3)]
        return SimulatedMeterInterface(meter_ids)

    @classmethod
    def create_all(cls, asset) -> Dict[str, Any]:
        """创建资产的全部 HAL 控制器"""
        return {
            "bess": cls.create_bess_controller(asset),
            "hp": cls.create_hp_controller(asset),
            "v2g": cls.create_v2g_controller(asset),
            "meter": cls.create_meter_interface(asset),
        }