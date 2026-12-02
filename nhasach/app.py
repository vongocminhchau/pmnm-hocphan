"""
app.py – Nhà sách Sông Hương
Khởi tạo Flask app, DB, CSRF, context processor và đăng ký các Blueprint router.
"""
import os
from flask import Flask, session
from flask_migrate import Migrate
from flask_wtf import CSRFProtect
from sqlalchemy import func

from models import db, Order
from routes import shop_bp, admin_bp

migrate = Migrate()


# NOTE: [KHỞI TẠO ỨNG DỤNG (Application Factory)]
def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "nha-sach-song-huong-secret"
    basedir = os.path.abspath(os.path.dirname(__file__))
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or (
        "sqlite:///" + os.path.join(basedir, "instance", "nhasach.db")
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # Tối đa 2 MB khi upload ảnh

    CSRFProtect(app)
    db.init_app(app)
    migrate.init_app(app, db)

    os.makedirs(os.path.join(app.static_folder, "img", "books"), exist_ok=True)

    # NOTE: [ĐĂNG KÝ ROUTER (Blueprints)]
    app.register_blueprint(shop_bp)   # Phần A: Trang bán hàng
    app.register_blueprint(admin_bp)  # Phần B: Trang quản trị (/admin)

    # NOTE: [BIẾN DÙNG CHUNG CHO MỌI TEMPLATE (Badge giỏ hàng & đơn mới)]
    @app.context_processor
    def inject_global():
        cart = session.get("cart", {})
        pending = db.session.scalar(
            db.select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
        ) or 0
        return dict(cart_count=sum(cart.values()), pending_orders=pending)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
