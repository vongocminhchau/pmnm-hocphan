"""
routes/__init__.py – Gom các Blueprint router của ứng dụng
"""
from routes.shop import shop_bp
from routes.admin import admin_bp

__all__ = ["shop_bp", "admin_bp"]
