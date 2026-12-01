"""
models.py – Định nghĩa các Model (bảng) cho Nhà sách Sông Hương
Gồm: Category, Book, Order, OrderItem, OrderStatusLog
"""

from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


# ==============================
# CATEGORY – Danh mục sách
# ==============================
class Category(db.Model):
    __tablename__ = "category"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text, default="")               # Mô tả danh mục

    # Quan hệ 1-N với Book
    books = db.relationship("Book", back_populates="category",
                            cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Category {self.name}>"


# ==============================
# BOOK – Sách
# ==============================
class Book(db.Model):
    __tablename__ = "book"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    publisher = db.Column(db.String(150), default="")          # NXB
    publish_year = db.Column(db.Integer)                        # Năm XB
    price = db.Column(db.Integer, nullable=False, default=0)    # Giá (đồng)
    quantity = db.Column(db.Integer, nullable=False, default=0) # Tồn kho
    image = db.Column(db.String(300), default="")               # URL ảnh bìa
    description = db.Column(db.Text, default="")                # Mô tả

    # Foreign Key → Category
    category_id = db.Column(db.Integer,
                            db.ForeignKey("category.id"),
                            nullable=False)
    category = db.relationship("Category", back_populates="books")

    # Quan hệ 1-N với OrderItem
    order_items = db.relationship("OrderItem", back_populates="book")

    @property
    def image_url(self):
        """Trả về đường dẫn ảnh hợp lệ cho cả ảnh upload và URL ngoài."""
        if not self.image:
            return ""
        if self.image.startswith(("http://", "https://", "/")):
            return self.image
        return f"/static/img/books/{self.image}"

    def __repr__(self):
        return f"<Book {self.title}>"


# ==============================
# ORDER – Đơn hàng
# ==============================
class Order(db.Model):
    __tablename__ = "order"

    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(10), nullable=False)
    email = db.Column(db.String(120), default="")
    address = db.Column(db.String(300), nullable=False)
    note = db.Column(db.Text, default="")
    payment_method = db.Column(db.String(30), default="cod")  # cod | bank
    shipping_fee = db.Column(db.Integer, default=0)
    status = db.Column(db.String(30), default="Chờ xác nhận")
    created_at = db.Column(db.DateTime, default=datetime.now)

    # Quan hệ 1-N với OrderItem
    items = db.relationship("OrderItem", back_populates="order",
                            cascade="all, delete-orphan")

    # Quan hệ 1-N với OrderStatusLog (lịch sử trạng thái)
    status_logs = db.relationship("OrderStatusLog", back_populates="order",
                                  cascade="all, delete-orphan",
                                  order_by="OrderStatusLog.changed_at")

    @property
    def subtotal(self):
        """Tạm tính = tổng thành tiền các dòng."""
        return sum(item.subtotal for item in self.items)

    @property
    def total(self):
        """Tổng thanh toán = tạm tính + phí giao hàng."""
        return self.subtotal + self.shipping_fee

    def __repr__(self):
        return f"<Order #{self.id}>"


# ==============================
# ORDER ITEM – Chi tiết đơn hàng
# ==============================
class OrderItem(db.Model):
    __tablename__ = "order_item"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False)
    book_title = db.Column(db.String(200), nullable=False)   # Lưu tên lúc đặt
    unit_price = db.Column(db.Integer, nullable=False)        # Lưu đơn giá lúc đặt
    qty = db.Column(db.Integer, nullable=False, default=1)

    order = db.relationship("Order", back_populates="items")
    book = db.relationship("Book", back_populates="order_items")

    @property
    def subtotal(self):
        return self.unit_price * self.qty

    def __repr__(self):
        return f"<OrderItem {self.book_title} x{self.qty}>"


# ==============================
# ORDER STATUS LOG – Lịch sử trạng thái đơn hàng
# ==============================
VALID_TRANSITIONS = {
    "Chờ xác nhận": ["Đang giao", "Đã huỷ"],
    "Đang giao":    ["Hoàn tất", "Đã huỷ"],
    # "Hoàn tất" và "Đã huỷ" không chuyển được nữa
}

class OrderStatusLog(db.Model):
    __tablename__ = "order_status_log"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    old_status = db.Column(db.String(30), default="")
    new_status = db.Column(db.String(30), nullable=False)
    changed_at = db.Column(db.DateTime, default=datetime.now)

    order = db.relationship("Order", back_populates="status_logs")

    def __repr__(self):
        return f"<StatusLog Order#{self.order_id}: {self.old_status}→{self.new_status}>"
