# Mauo VPP OS v5.0 — 用户手册

## 📋 版本信息

| 项目 | 内容 |
|------|------|
| 版本 | v5.0 (11项全面升级) |
| 更新日期 | 2026-04-13 |
| 开发团队 | Mauo Energy Intelligence |
| 技术栈 | Python 3.10+ / Streamlit / Plotly / NumPy / Pandas |

---

## 🚀 快速启动

```bash
cd mauo_vpp_v5
pip install -r requirements.txt
streamlit run app.py
```

---

## 🏗️ 系统架构

```
mauo_vpp_v5/
├── app.py                  # 主入口 (美化CSS+动画+移动端适配)
├── requirements.txt
├── assets/                 # Logo
├── config/
│   ├── registry.py         # 资产数据库 (动态数据)
│   ├── i18n.py             # 国际化 (170个CN/EN词条, 统一管理)
│   └── images.py           # CDN写实照片
├── engine/
│   ├── market.py           # 多市场价格 (气象驱动+结算细化)
│   ├── dispatch.py         # 调度引擎 (V2G多策略+碳算法)
│   ├── monte_carlo.py      # MC + 投资计算器 + 每日收益
│   ├── mpc.py              # MPC模型预测控制
│   ├── hal.py              # 硬件抽象层
│   └── protocols.py        # Modbus-TCP / MQTT 协议
├── ui/
│   ├── chart_factory.py    # 图表工厂
│   ├── global_view.py      # 全球概览 (刷新按钮)
│   └── detail_view.py      # 项目下钻 (9个Tab)
└── docs/
    └── manual.md
```

---

## 📊 11项升级详情

### 1. 结算价细化
- `engine/market.py` 新增 `peak_valley` 削峰填谷结算价和 `ancillary` 辅助服务综合结算价
- 削峰填谷: 早高峰/晚高峰/低谷分时段定价
- 辅助服务: 调峰补偿 + 备用容量费 + 极端天气溢价
- 多市场Tab展示7项收益分解: Spot/FCR/aFRR/Capacity/Peak-Valley/Ancillary/Carbon
- 结算价明细表格

### 2. 语言统一
- `config/i18n.py` 扩展至 **170个** CN/EN 词条
- 所有UI文本通过 `LANG_DICT` 管理, 消除硬编码混杂
- 新增: 气象、制热需求、每日收益、设备网络、MPC、协议、CSRD等全部词条

### 3. 热泵制热需求滑块
- 详情页顶部新增 **目标室温滑块** (16°C ~ 30°C)
- 制热需求公式: `gap = target - ambient`, 制热/制冷双向需求
- 湿度修正 + 日间波动 + 随机扰动
- 物理孪生Tab展示制热需求曲线 (温度 vs 需求因子双轴图)

### 4. 每日收益计算器
- 财务Tab新增 **每日收益** 子页面
- 按天统计9项收入: Spot/FCR/aFRR/Capacity/Carbon/Peak-Valley/Ancillary/DR/V2G
- 堆叠柱状图展示每日收益趋势
- 汇总指标: 日均/最大/周期总收益

### 5. 模拟设备网络状态
- `engine/protocols.py` 新增 `NetworkSimulator` 类
- 模拟: 网关/BESS/HP/V2G/电表 的IP、端口、延迟、丢包率、在线状态、固件版本
- 新增 **设备网络Tab**: 网络拓扑可视化 (Plotly散点图) + 设备状态表格
- 指标: 在线/离线数、平均延迟、协议分布

### 6. V2G充电策略
- 三种充电策略: ⚡快充 / 🔋慢充 / ⏰定时
- 两种放电模式: 全功率放电 vs 降功率放电 (50%)
- V2G Tab展示: 放电模式对比图 + 收益差异
- 充电时长策略说明卡片

### 7. 碳收益算法
- 碳Tab新增 **算法说明** 板块
- 完整计算链路:
  ```
  Energy Displaced = |BESS| + |V2G| + |DR|
  Carbon Reduction = Energy × Grid Emission Factor
  Carbon Revenue = Reduction × Carbon Price
  ```
- 参数表: 电网排放因子、碳价、核证率
- `dispatch` 返回 `carbon_sources` 分项数据

### 8. CSRD碳足迹报告
- 碳Tab新增 **CSRD报告** 生成
- Scope 1/2/3 分项展示
- JSON格式可下载报告 (含方法论、核证信息)
- 符合 GHG Protocol / ISO 14064 框架

### 9. Modbus-TCP / MQTT 协议模块
- `engine/protocols.py` 包含:
  - **Modbus-TCP**: 帧编解码 (`ModbusTCPFrame`)、客户端 (`ModbusTCPClient`)、模拟服务器 (`ModbusTCPSimServer`)
  - **MQTT**: 模拟代理 (`MQTTSimBroker`)、客户端 (`MQTTSimClient`)、主题定义 (`MQTTTopics`)
- 标准寄存器映射: BESS(11个)、HP(8个)、V2G(7个)、Meter(8个)
- 生产环境可替换为 `pymodbus` / `paho-mqtt` 实现

### 10. MPC模型预测控制
- `engine/mpc.py` 实现 24h 预测时域 MPC
- 流程: 价格预测 → 气象预测 → 动态规划优化 → 成本对比
- 约束: SoC 10%-90%, 最大功率, 92%往返效率
- 新增 **MPC Tab**: SoC优化计划 vs 规则调度对比、功率计划 vs 预测电价、气象预测
- 成本节省百分比指标

### 11. 美化动态UI
- CSS动画: `fadeInUp` 入场动画, `cubic-bezier` 过渡
- 指标卡片: 悬停上浮+发光效果
- 按钮: 渐变背景 + 悬停发光
- 下载按钮: 绿色主题
- 滑块: 品牌色
- Tab: 自动换行适配
- 移动端: `@media (max-width: 768px)` 响应式
- 刷新按钮: 全局概览 + 详情页

---

## 📄 许可证

© 2026 Mauo Energy Intelligence. All rights reserved.