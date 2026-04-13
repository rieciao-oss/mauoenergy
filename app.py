"""
Mauo VPP OS v5.0 — 虚拟电厂资产大脑
主入口文件 (美化版)
"""
import sys
import os
import base64

_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st
import warnings
warnings.filterwarnings("ignore")

from config.registry import ASSETS
from config.i18n import LANG_DICT
from ui.global_view import render_global_view
from ui.detail_view import render_detail_view


def get_logo_base64():
    logo_path = os.path.join(_PROJECT_ROOT, "assets", "logo_0.png")
    if os.path.exists(logo_path):
        with open(logo_path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    return ""


st.set_page_config(
    page_title="Mauo VPP OS v5.0",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    /* 全局背景 */
    .stApp {
        background: linear-gradient(135deg, #0a0a1a 0%, #0e1117 40%, #111827 100%);
    }

    /* 指标卡片 — 动画增强 */
    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        padding: 16px 20px;
        border-radius: 12px;
        border: 1px solid rgba(0, 212, 255, 0.15);
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255,255,255,0.05);
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        animation: fadeInUp 0.5s ease-out;
    }
    [data-testid="stMetric"]:hover {
        border-color: rgba(0, 212, 255, 0.4);
        box-shadow: 0 8px 30px rgba(0, 212, 255, 0.15), inset 0 1px 0 rgba(255,255,255,0.05);
        transform: translateY(-3px);
    }
    [data-testid="stMetricLabel"] {
        color: #8899aa !important;
        font-size: 0.85rem !important;
        font-weight: 500 !important;
        letter-spacing: 0.5px;
    }
    [data-testid="stMetricValue"] {
        color: #e0f0ff !important;
        font-size: 1.4rem !important;
        font-weight: 700 !important;
    }
    [data-testid="stMetricDelta"] {
        font-size: 0.8rem !important;
    }

    /* Tab 样式 */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: rgba(10, 10, 26, 0.5);
        padding: 4px;
        border-radius: 12px;
        flex-wrap: wrap;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: rgba(26, 26, 46, 0.6);
        border-radius: 8px;
        padding: 10px 14px;
        border: 1px solid rgba(42, 42, 62, 0.5);
        color: #8899aa;
        font-weight: 500;
        transition: all 0.3s ease;
        font-size: 0.85rem;
    }
    .stTabs [data-baseweb="tab"]:hover {
        background-color: rgba(22, 33, 62, 0.8);
        color: #e0f0ff;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #16213e 0%, #1a2744 100%) !important;
        border-bottom: 2px solid #00d4ff !important;
        color: #00d4ff !important;
        font-weight: 600;
    }

    /* 侧边栏 */
    div[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #050510 0%, #0a0a1a 30%, #1a1a2e 100%);
        border-right: 1px solid rgba(0, 212, 255, 0.1);
    }
    div[data-testid="stSidebar"] .stRadio label {
        color: #b0c0d0 !important;
        font-weight: 500;
    }

    /* 进度条 */
    .stProgress > div > div { background: linear-gradient(90deg, #00d4ff, #00ff88); }

    /* 数据表格 */
    .stDataFrame {
        border-radius: 10px;
        overflow: hidden;
    }

    /* 分隔线 */
    hr { border-color: rgba(0, 212, 255, 0.1) !important; }

    /* 标题样式 */
    h1, h2, h3 {
        background: linear-gradient(90deg, #e0f0ff, #00d4ff);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        font-weight: 700 !important;
    }

    /* 成功/信息提示框 */
    .stAlert {
        border-radius: 10px;
        border: 1px solid rgba(0, 212, 255, 0.15);
    }

    /* Logo 容器 */
    .logo-container {
        text-align: center;
        padding: 10px 0 20px 0;
    }
    .logo-container img {
        max-width: 200px;
        border-radius: 8px;
    }

    /* 版本信息 */
    .version-badge {
        background: linear-gradient(135deg, #00d4ff22, #00ff8822);
        border: 1px solid rgba(0, 212, 255, 0.2);
        border-radius: 20px;
        padding: 4px 12px;
        font-size: 0.75rem;
        color: #00d4ff;
        display: inline-block;
        margin-top: 8px;
    }

    /* 站点图片 */
    .site-image-container {
        border-radius: 12px;
        overflow: hidden;
        border: 1px solid rgba(0, 212, 255, 0.15);
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
        margin-bottom: 16px;
    }
    .site-image-container img {
        width: 100%;
        display: block;
    }

    /* 动画 */
    @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(15px); }
        to { opacity: 1; transform: translateY(0); }
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.6; }
    }

    /* 按钮样式 */
    .stButton > button {
        background: linear-gradient(135deg, #16213e, #1a2744) !important;
        border: 1px solid rgba(0, 212, 255, 0.3) !important;
        color: #00d4ff !important;
        border-radius: 8px !important;
        transition: all 0.3s ease !important;
        font-weight: 500 !important;
    }
    .stButton > button:hover {
        border-color: rgba(0, 212, 255, 0.6) !important;
        box-shadow: 0 4px 15px rgba(0, 212, 255, 0.2) !important;
        transform: translateY(-1px) !important;
    }

    /* 下载按钮 */
    .stDownloadButton > button {
        background: linear-gradient(135deg, #0a3d2e, #164e3e) !important;
        border: 1px solid rgba(0, 255, 136, 0.3) !important;
        color: #00ff88 !important;
    }

    /* 滑块样式 */
    .stSlider [data-baseweb="slider"] [role="slider"] {
        background-color: #00d4ff !important;
    }

    /* 移动端适配 */
    @media (max-width: 768px) {
        [data-testid="stMetric"] {
            padding: 10px 12px;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.1rem !important;
        }
        .stTabs [data-baseweb="tab"] {
            padding: 8px 10px;
            font-size: 0.75rem;
        }
    }

    /* 隐藏 Streamlit 默认元素 */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# 状态初始化
if 'view' not in st.session_state:
    st.session_state.view = "Global"
if 'lang' not in st.session_state:
    st.session_state.lang = "CN"

logo_b64 = get_logo_base64()

with st.sidebar:
    if logo_b64:
        st.markdown(
            f'<div class="logo-container">'
            f'<img src="data:image/png;base64,{logo_b64}" alt="Mauo Logo">'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown("### Mauo VPP OS")

    lang_mode = st.radio("Language", ["CN", "EN"], horizontal=True,
                         index=0 if st.session_state.lang == "CN" else 1,
                         key="sidebar_lang")
    st.session_state.lang = lang_mode
    UI = LANG_DICT[st.session_state.lang]

    st.markdown(
        f'<p style="color:#8899aa; font-size:0.9rem; margin:0;">{UI["title"]}</p>',
        unsafe_allow_html=True,
    )
    st.divider()

    view_options = [UI["view_global"], UI["view_detail"]]
    selected_view = st.radio("Navigation", view_options, label_visibility="collapsed",
                             key="sidebar_nav")
    if selected_view == UI["view_global"]:
        st.session_state.view = "Global"
    else:
        st.session_state.view = "Detail"

    st.divider()

    selected_name = list(ASSETS.keys())[0]
    f_params = {'capex': 150.0, 'wacc': 6.5, 'price': 0.75}
    time_days = 7

    if st.session_state.view == "Detail":
        asset_options = list(ASSETS.keys())
        display_options = [
            ASSETS[k].name_en if st.session_state.lang == "EN" else k
            for k in asset_options
        ]
        selected_display = st.selectbox(UI["select_asset"], display_options,
                                        key="sidebar_asset")
        selected_name = asset_options[display_options.index(selected_display)]
        asset_data = ASSETS[selected_name]

        time_days = st.select_slider(
            UI["dim_days"],
            options=[3, 7, 14, 30, 90, 365],
            value=7,
            key="sidebar_time"
        )

        st.markdown(f"**{UI['fin_params']}**")
        c_capex = st.number_input(UI["capex_label"], value=float(asset_data.base_capex),
                                  key="sidebar_capex")
        c_wacc = st.slider(UI["wacc_label"], 3.0, 15.0, 6.5, key="sidebar_wacc")
        c_price = st.number_input(UI["price_label"], value=0.75, key="sidebar_price")
        f_params = {'capex': c_capex, 'wacc': c_wacc, 'price': c_price}

    st.divider()
    st.markdown(
        '<div style="text-align:center;">'
        '<span class="version-badge">v5.0</span>'
        '<p style="color:#556677; font-size:0.75rem; margin-top:8px;">'
        'Mauo Energy Intelligence 2026</p>'
        '</div>',
        unsafe_allow_html=True,
    )

# 主内容区
if logo_b64:
    hc1, hc2 = st.columns([1, 11])
    with hc1:
        st.markdown(
            f'<img src="data:image/png;base64,{logo_b64}" '
            f'style="max-height:48px; border-radius:6px; margin-top:8px;">',
            unsafe_allow_html=True,
        )
    with hc2:
        st.markdown(
            f'<h2 style="margin:0; padding:0;">{UI["title"]}</h2>',
            unsafe_allow_html=True,
        )
    st.markdown("")

if st.session_state.view == "Global":
    render_global_view(UI)
else:
    render_detail_view(UI, selected_name, f_params, time_days)