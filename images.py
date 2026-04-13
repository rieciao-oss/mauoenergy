"""
Mauo VPP OS v5.0 — 图片资源配置 (写实照片风格)
"""

# 现场照片 CDN URLs (写实风格)
SITE_IMAGES = {
    "bess": "https://mgx-backend-cdn.metadl.com/generate/images/1107343/2026-04-13/eb7a80f9-aaee-430c-b827-81f2cfe823e6.png",
    "v2g": "https://mgx-backend-cdn.metadl.com/generate/images/1107343/2026-04-13/a259ca36-4820-4826-ba5d-ea891220036c.png",
    "heat_pump": "https://mgx-backend-cdn.metadl.com/generate/images/1107343/2026-04-13/5c3a768b-9bd8-4fe9-8740-e867b0d589bb.png",
    "control_center": "https://mgx-backend-cdn.metadl.com/generate/images/1107343/2026-04-13/ae3bcb24-3e22-44b3-a9df-b57d42f1c480.png",
}

# 资产类型 -> 现场照片映射
ASSET_TYPE_IMAGE = {
    "Hybrid": "control_center",
    "BESS-Only": "bess",
    "HP-Only": "heat_pump",
    "V2G-Hub": "v2g",
    "DR-Aggregator": "control_center",
}


def get_site_image(asset_type: str) -> str:
    """根据资产类型获取现场照片URL"""
    key = ASSET_TYPE_IMAGE.get(asset_type, "control_center")
    return SITE_IMAGES[key]