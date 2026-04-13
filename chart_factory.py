"""
Mauo VPP OS v5.0 — 图表工厂 (统一样式 · 增强版)
"""
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np

# 全局配色方案
COLORS = {
    'primary': '#00d4ff',
    'secondary': '#00ff88',
    'accent': '#ff6b6b',
    'warning': '#ffbe0b',
    'purple': '#a855f7',
    'orange': '#f97316',
    'bg_dark': '#0e1117',
    'card_dark': '#1a1a2e',
    'text': '#d0dde8',
    'grid': '#1e2a3a',
    'text_muted': '#6b7f94',
}

DARK_LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor='rgba(0,0,0,0)',
    plot_bgcolor='rgba(0,0,0,0)',
    font=dict(color=COLORS['text'], size=11, family="Inter, -apple-system, sans-serif"),
    margin=dict(l=10, r=10, t=35, b=10),
    xaxis=dict(
        gridcolor=COLORS['grid'],
        gridwidth=1,
        zeroline=False,
    ),
    yaxis=dict(
        gridcolor=COLORS['grid'],
        gridwidth=1,
        zeroline=False,
    ),
    legend=dict(
        bgcolor='rgba(0,0,0,0)',
        bordercolor='rgba(0,0,0,0)',
        font=dict(size=10),
    ),
    hoverlabel=dict(
        bgcolor='#1a1a2e',
        bordercolor='#00d4ff',
        font_size=12,
    ),
)


def create_figure(height: int = 300, title: str = "") -> go.Figure:
    """创建统一风格的暗色图表"""
    fig = go.Figure()
    layout = {**DARK_LAYOUT, 'height': height}
    if title:
        layout['title'] = dict(
            text=title,
            font=dict(size=14, color=COLORS['text']),
            x=0.02,
            xanchor='left',
        )
    fig.update_layout(**layout)
    return fig


def create_dual_axis(height: int = 250, title: str = "") -> go.Figure:
    """创建双Y轴图表"""
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    layout = {**DARK_LAYOUT, 'height': height}
    if title:
        layout['title'] = dict(
            text=title,
            font=dict(size=14, color=COLORS['text']),
            x=0.02,
            xanchor='left',
        )
    fig.update_layout(**layout)
    return fig


def create_gauge(value: float, title: str, max_val: float = 100,
                 suffix: str = "%") -> go.Figure:
    """创建仪表盘"""
    color = COLORS['secondary'] if value > 70 else COLORS['warning'] if value > 40 else COLORS['accent']
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={'suffix': suffix, 'font': {'size': 28, 'color': COLORS['text']}},
        title={'text': title, 'font': {'size': 12, 'color': COLORS['text']}},
        gauge={
            'axis': {'range': [0, max_val], 'tickcolor': COLORS['text']},
            'bar': {'color': color},
            'bgcolor': COLORS['card_dark'],
            'bordercolor': COLORS['grid'],
            'steps': [
                {'range': [0, max_val * 0.4], 'color': 'rgba(255,107,107,0.12)'},
                {'range': [max_val * 0.4, max_val * 0.7], 'color': 'rgba(255,190,11,0.12)'},
                {'range': [max_val * 0.7, max_val], 'color': 'rgba(0,255,136,0.12)'},
            ],
        }
    ))
    fig.update_layout(
        height=200,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(color=COLORS['text']),
        margin=dict(l=20, r=20, t=40, b=10),
    )
    return fig


def create_pie(labels: list, values: list, title: str = "",
               height: int = 300) -> go.Figure:
    """创建饼图"""
    colors = [COLORS['primary'], COLORS['secondary'], COLORS['accent'],
              COLORS['warning'], COLORS['purple'], COLORS['orange']]
    fig = go.Figure(go.Pie(
        labels=labels, values=values,
        marker=dict(
            colors=colors[:len(labels)],
            line=dict(color='#0e1117', width=2),
        ),
        textinfo='label+percent',
        textfont=dict(size=11),
        hole=0.45,
        hoverinfo='label+value+percent',
    ))
    layout = {**DARK_LAYOUT, 'height': height}
    if title:
        layout['title'] = dict(
            text=title,
            font=dict(size=14, color=COLORS['text']),
            x=0.02,
            xanchor='left',
        )
    fig.update_layout(**layout)
    return fig


def create_bar(x, y, name: str = "", color: str = None,
               height: int = 300, title: str = "") -> go.Figure:
    """创建柱状图"""
    fig = go.Figure(go.Bar(
        x=x, y=y, name=name,
        marker_color=color or COLORS['primary'],
        opacity=0.85,
        marker=dict(line=dict(width=0)),
    ))
    layout = {**DARK_LAYOUT, 'height': height}
    if title:
        layout['title'] = dict(
            text=title,
            font=dict(size=14, color=COLORS['text']),
            x=0.02,
            xanchor='left',
        )
    fig.update_layout(**layout)
    return fig


def create_heatmap(z, x_labels, y_labels, title: str = "",
                   height: int = 300) -> go.Figure:
    """创建热力图"""
    fig = go.Figure(go.Heatmap(
        z=z, x=x_labels, y=y_labels,
        colorscale='Viridis',
        showscale=True,
    ))
    layout = {**DARK_LAYOUT, 'height': height}
    if title:
        layout['title'] = dict(
            text=title,
            font=dict(size=14, color=COLORS['text']),
            x=0.02,
            xanchor='left',
        )
    fig.update_layout(**layout)
    return fig