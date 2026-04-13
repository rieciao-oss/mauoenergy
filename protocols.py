"""
Mauo VPP OS v5.0 — 通信协议模块
包含: Modbus-TCP 客户端/模拟服务器, MQTT 客户端/模拟代理

注意: 本模块提供真实协议框架代码。
      生产环境需安装 pymodbus 和 paho-mqtt:
        pip install pymodbus paho-mqtt
      当前版本使用内置模拟实现，无需额外依赖。
"""
import struct
import socket
import threading
import time
import json
import numpy as np
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from abc import ABC, abstractmethod


# ============================================================
# Modbus-TCP 协议
# ============================================================

@dataclass
class ModbusRegister:
    """Modbus 寄存器定义"""
    address: int
    name: str
    data_type: str = "uint16"  # uint16, int16, float32, uint32
    scale: float = 1.0
    unit: str = ""
    writable: bool = False


# 标准寄存器映射表
BESS_REGISTERS = [
    ModbusRegister(0, "system_status", "uint16", unit=""),
    ModbusRegister(1, "soc", "uint16", scale=0.1, unit="%"),
    ModbusRegister(2, "soh", "uint16", scale=0.1, unit="%"),
    ModbusRegister(3, "voltage", "uint16", scale=0.1, unit="V"),
    ModbusRegister(4, "current", "int16", scale=0.1, unit="A"),
    ModbusRegister(5, "active_power", "int16", scale=0.1, unit="kW"),
    ModbusRegister(6, "temperature", "int16", scale=0.1, unit="°C"),
    ModbusRegister(7, "cycles", "uint16", unit=""),
    ModbusRegister(100, "power_setpoint", "int16", scale=0.1, unit="kW", writable=True),
    ModbusRegister(101, "soc_target", "uint16", scale=0.1, unit="%", writable=True),
    ModbusRegister(102, "emergency_stop", "uint16", unit="", writable=True),
]

HP_REGISTERS = [
    ModbusRegister(0, "running_status", "uint16"),
    ModbusRegister(1, "power", "uint16", scale=0.1, unit="kW"),
    ModbusRegister(2, "cop", "uint16", scale=0.01),
    ModbusRegister(3, "supply_temp", "int16", scale=0.1, unit="°C"),
    ModbusRegister(4, "return_temp", "int16", scale=0.1, unit="°C"),
    ModbusRegister(5, "total_hours", "uint32", unit="h"),
    ModbusRegister(100, "start_stop", "uint16", writable=True),
    ModbusRegister(101, "power_setpoint", "uint16", scale=0.1, unit="kW", writable=True),
]

V2G_REGISTERS = [
    ModbusRegister(0, "connection_status", "uint16"),
    ModbusRegister(1, "soc", "uint16", scale=0.1, unit="%"),
    ModbusRegister(2, "power", "int16", scale=0.1, unit="kW"),
    ModbusRegister(3, "battery_capacity", "uint16", scale=0.1, unit="kWh"),
    ModbusRegister(4, "max_discharge", "uint16", scale=0.1, unit="kW"),
    ModbusRegister(100, "charge_setpoint", "int16", scale=0.1, unit="kW", writable=True),
    ModbusRegister(101, "mode", "uint16", writable=True),  # 0=idle, 1=charge, 2=discharge
]

METER_REGISTERS = [
    ModbusRegister(0, "active_power", "int16", scale=0.1, unit="kW"),
    ModbusRegister(1, "reactive_power", "int16", scale=0.1, unit="kvar"),
    ModbusRegister(2, "voltage", "uint16", scale=0.1, unit="V"),
    ModbusRegister(3, "current", "uint16", scale=0.1, unit="A"),
    ModbusRegister(4, "frequency", "uint16", scale=0.01, unit="Hz"),
    ModbusRegister(5, "energy_total", "uint32", scale=0.1, unit="kWh"),
    ModbusRegister(7, "power_factor", "uint16", scale=0.001),
]


class ModbusTCPFrame:
    """Modbus-TCP 帧编解码"""

    @staticmethod
    def build_read_request(unit_id: int, start_addr: int,
                           count: int, transaction_id: int = 1) -> bytes:
        """构建 FC03 读保持寄存器请求"""
        # MBAP Header (7 bytes) + PDU (5 bytes)
        pdu = struct.pack('>BHH', 0x03, start_addr, count)
        mbap = struct.pack('>HHHB', transaction_id, 0, len(pdu) + 1, unit_id)
        return mbap + pdu

    @staticmethod
    def build_write_request(unit_id: int, address: int,
                            value: int, transaction_id: int = 1) -> bytes:
        """构建 FC06 写单个寄存器请求"""
        pdu = struct.pack('>BHH', 0x06, address, value)
        mbap = struct.pack('>HHHB', transaction_id, 0, len(pdu) + 1, unit_id)
        return mbap + pdu

    @staticmethod
    def parse_read_response(data: bytes) -> List[int]:
        """解析 FC03 读响应"""
        if len(data) < 9:
            return []
        # MBAP(7) + FC(1) + byte_count(1) + data
        byte_count = data[8]
        values = []
        for i in range(byte_count // 2):
            val = struct.unpack('>H', data[9 + i * 2: 11 + i * 2])[0]
            values.append(val)
        return values

    @staticmethod
    def parse_write_response(data: bytes) -> bool:
        """解析 FC06 写响应"""
        return len(data) >= 12


class ModbusTCPSimServer:
    """Modbus-TCP 模拟服务器 (用于测试)"""

    def __init__(self, host: str = "127.0.0.1", port: int = 502):
        self.host = host
        self.port = port
        self.registers: Dict[int, Dict[int, int]] = {}  # unit_id -> {addr: value}
        self._running = False
        self._thread = None

    def set_register(self, unit_id: int, address: int, value: int):
        if unit_id not in self.registers:
            self.registers[unit_id] = {}
        self.registers[unit_id][address] = value & 0xFFFF

    def get_register(self, unit_id: int, address: int) -> int:
        return self.registers.get(unit_id, {}).get(address, 0)

    def _handle_client(self, conn: socket.socket):
        try:
            while self._running:
                data = conn.recv(1024)
                if not data:
                    break
                if len(data) < 8:
                    continue

                trans_id = struct.unpack('>H', data[0:2])[0]
                unit_id = data[6]
                fc = data[7]

                if fc == 0x03:  # Read Holding Registers
                    start_addr = struct.unpack('>H', data[8:10])[0]
                    count = struct.unpack('>H', data[10:12])[0]
                    values = []
                    for i in range(count):
                        values.append(self.get_register(unit_id, start_addr + i))
                    byte_count = count * 2
                    pdu = struct.pack('>BB', 0x03, byte_count)
                    for v in values:
                        pdu += struct.pack('>H', v)
                    mbap = struct.pack('>HHHB', trans_id, 0, len(pdu) + 1, unit_id)
                    conn.send(mbap + pdu)

                elif fc == 0x06:  # Write Single Register
                    addr = struct.unpack('>H', data[8:10])[0]
                    value = struct.unpack('>H', data[10:12])[0]
                    self.set_register(unit_id, addr, value)
                    conn.send(data[:12])  # Echo back
        except Exception:
            pass
        finally:
            conn.close()

    def start(self):
        self._running = True

    def stop(self):
        self._running = False


class ModbusTCPClient:
    """Modbus-TCP 客户端"""

    def __init__(self, host: str = "127.0.0.1", port: int = 502,
                 timeout: float = 3.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._connected = False
        self._transaction_id = 0

    def connect(self) -> bool:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(self.timeout)
            self._sock.connect((self.host, self.port))
            self._connected = True
            return True
        except Exception:
            self._connected = False
            return False

    def disconnect(self):
        if self._connected:
            try:
                self._sock.close()
            except Exception:
                pass
            self._connected = False

    def read_registers(self, unit_id: int, start_addr: int,
                       count: int) -> Optional[List[int]]:
        if not self._connected:
            return None
        self._transaction_id += 1
        req = ModbusTCPFrame.build_read_request(
            unit_id, start_addr, count, self._transaction_id)
        try:
            self._sock.send(req)
            resp = self._sock.recv(1024)
            return ModbusTCPFrame.parse_read_response(resp)
        except Exception:
            return None

    def write_register(self, unit_id: int, address: int,
                       value: int) -> bool:
        if not self._connected:
            return False
        self._transaction_id += 1
        req = ModbusTCPFrame.build_write_request(
            unit_id, address, value, self._transaction_id)
        try:
            self._sock.send(req)
            resp = self._sock.recv(1024)
            return ModbusTCPFrame.parse_write_response(resp)
        except Exception:
            return False

    @property
    def is_connected(self) -> bool:
        return self._connected


# ============================================================
# MQTT 协议
# ============================================================

@dataclass
class MQTTMessage:
    """MQTT 消息"""
    topic: str
    payload: str
    qos: int = 0
    retain: bool = False
    timestamp: float = 0.0

    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()


class MQTTTopics:
    """标准 MQTT 主题定义"""
    # 遥测上报 (设备 → 云端)
    BESS_TELEMETRY = "vpp/{site_id}/bess/{device_id}/telemetry"
    HP_TELEMETRY = "vpp/{site_id}/hp/{device_id}/telemetry"
    V2G_TELEMETRY = "vpp/{site_id}/v2g/{device_id}/telemetry"
    METER_TELEMETRY = "vpp/{site_id}/meter/{device_id}/telemetry"

    # 控制指令 (云端 → 设备)
    BESS_COMMAND = "vpp/{site_id}/bess/{device_id}/command"
    HP_COMMAND = "vpp/{site_id}/hp/{device_id}/command"
    V2G_COMMAND = "vpp/{site_id}/v2g/{device_id}/command"

    # 告警
    ALARM = "vpp/{site_id}/alarm/{device_id}"

    # 系统状态
    HEARTBEAT = "vpp/{site_id}/heartbeat"


class MQTTSimBroker:
    """MQTT 模拟代理 (内存版, 用于测试)"""

    def __init__(self):
        self._subscriptions: Dict[str, List[Callable]] = {}
        self._retained: Dict[str, MQTTMessage] = {}
        self._message_log: List[MQTTMessage] = []

    def publish(self, topic: str, payload: Any, qos: int = 0,
                retain: bool = False):
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        msg = MQTTMessage(topic=topic, payload=str(payload),
                          qos=qos, retain=retain)
        self._message_log.append(msg)
        if retain:
            self._retained[topic] = msg
        # 分发给订阅者
        for pattern, callbacks in self._subscriptions.items():
            if self._topic_matches(pattern, topic):
                for cb in callbacks:
                    try:
                        cb(msg)
                    except Exception:
                        pass

    def subscribe(self, topic_pattern: str, callback: Callable):
        if topic_pattern not in self._subscriptions:
            self._subscriptions[topic_pattern] = []
        self._subscriptions[topic_pattern].append(callback)

    def get_retained(self, topic: str) -> Optional[MQTTMessage]:
        return self._retained.get(topic)

    def get_message_log(self, limit: int = 50) -> List[MQTTMessage]:
        return self._message_log[-limit:]

    @staticmethod
    def _topic_matches(pattern: str, topic: str) -> bool:
        p_parts = pattern.split('/')
        t_parts = topic.split('/')
        for i, p in enumerate(p_parts):
            if p == '#':
                return True
            if i >= len(t_parts):
                return False
            if p != '+' and p != t_parts[i]:
                return False
        return len(p_parts) == len(t_parts)


class MQTTSimClient:
    """MQTT 模拟客户端"""

    def __init__(self, client_id: str, broker: MQTTSimBroker):
        self.client_id = client_id
        self.broker = broker
        self._connected = False
        self._callbacks: Dict[str, Callable] = {}

    def connect(self) -> bool:
        self._connected = True
        return True

    def disconnect(self):
        self._connected = False

    def publish(self, topic: str, payload: Any, qos: int = 0,
                retain: bool = False) -> bool:
        if not self._connected:
            return False
        self.broker.publish(topic, payload, qos, retain)
        return True

    def subscribe(self, topic: str, callback: Callable = None):
        if callback:
            self._callbacks[topic] = callback
            self.broker.subscribe(topic, callback)

    @property
    def is_connected(self) -> bool:
        return self._connected


# ============================================================
# 设备网络模拟器
# ============================================================

@dataclass
class NetworkDevice:
    """网络设备状态"""
    device_id: str
    device_type: str  # bess, hp, v2g, meter, gateway
    protocol: str     # modbus-tcp, mqtt, both
    ip_address: str
    port: int
    online: bool = True
    latency_ms: float = 0.0
    packet_loss_pct: float = 0.0
    last_seen: float = 0.0
    uptime_hours: float = 0.0
    firmware_version: str = "1.0.0"
    error_count: int = 0


class NetworkSimulator:
    """设备网络模拟器"""

    def __init__(self, asset):
        self.asset = asset
        self.devices: List[NetworkDevice] = []
        self._init_devices()

    def _init_devices(self):
        """根据资产配置初始化网络设备"""
        base_ip = "192.168.1"
        ip_counter = 10

        # 网关
        self.devices.append(NetworkDevice(
            device_id=f"{self.asset.name_en}-GW",
            device_type="gateway",
            protocol="both",
            ip_address=f"{base_ip}.1",
            port=502,
            online=True,
            latency_ms=round(np.random.uniform(1, 5), 1),
            last_seen=time.time(),
            uptime_hours=round(np.random.uniform(100, 5000), 0),
            firmware_version="2.3.1",
        ))

        # BESS
        for u in self.asset.bess_units:
            self.devices.append(NetworkDevice(
                device_id=u.id,
                device_type="bess",
                protocol="modbus-tcp",
                ip_address=f"{base_ip}.{ip_counter}",
                port=502,
                online=np.random.random() > 0.05,
                latency_ms=round(np.random.uniform(2, 30), 1),
                packet_loss_pct=round(np.random.uniform(0, 2), 2),
                last_seen=time.time() - np.random.uniform(0, 60),
                uptime_hours=round(np.random.uniform(500, 8000), 0),
                firmware_version=f"1.{np.random.randint(0, 5)}.{np.random.randint(0, 10)}",
            ))
            ip_counter += 1

        # HP
        for u in self.asset.hp_units:
            self.devices.append(NetworkDevice(
                device_id=u.id,
                device_type="hp",
                protocol="modbus-tcp",
                ip_address=f"{base_ip}.{ip_counter}",
                port=502,
                online=np.random.random() > 0.08,
                latency_ms=round(np.random.uniform(3, 50), 1),
                packet_loss_pct=round(np.random.uniform(0, 3), 2),
                last_seen=time.time() - np.random.uniform(0, 120),
                uptime_hours=round(np.random.uniform(100, 5000), 0),
            ))
            ip_counter += 1

        # V2G
        for u in self.asset.v2g_units:
            self.devices.append(NetworkDevice(
                device_id=u.id,
                device_type="v2g",
                protocol="mqtt",
                ip_address=f"{base_ip}.{ip_counter}",
                port=1883,
                online=u.available and np.random.random() > 0.1,
                latency_ms=round(np.random.uniform(5, 100), 1),
                packet_loss_pct=round(np.random.uniform(0, 5), 2),
                last_seen=time.time() - np.random.uniform(0, 300),
                uptime_hours=round(np.random.uniform(10, 2000), 0),
            ))
            ip_counter += 1

        # Meters
        for i in range(min(3, max(1, len(self.asset.bess_units)))):
            self.devices.append(NetworkDevice(
                device_id=f"{self.asset.name_en}-METER-{i}",
                device_type="meter",
                protocol="modbus-tcp",
                ip_address=f"{base_ip}.{ip_counter}",
                port=502,
                online=True,
                latency_ms=round(np.random.uniform(1, 10), 1),
                packet_loss_pct=round(np.random.uniform(0, 0.5), 2),
                last_seen=time.time() - np.random.uniform(0, 10),
                uptime_hours=round(np.random.uniform(1000, 10000), 0),
            ))
            ip_counter += 1

    def get_all_devices(self) -> List[NetworkDevice]:
        return self.devices

    def get_online_count(self) -> int:
        return sum(1 for d in self.devices if d.online)

    def get_offline_count(self) -> int:
        return sum(1 for d in self.devices if not d.online)

    def get_avg_latency(self) -> float:
        online = [d.latency_ms for d in self.devices if d.online]
        return round(np.mean(online), 1) if online else 0.0

    def get_protocol_summary(self) -> Dict[str, int]:
        summary = {}
        for d in self.devices:
            summary[d.protocol] = summary.get(d.protocol, 0) + 1
        return summary