"""
routes/admin.py – Blueprint Phần B: Trang quản trị (⑥–⑪)
"""
import os
import uuid
from datetime import datetime, timedelta

from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, current_app)
from sqlalchemy import func

from models import (db, Category, Book, Order, OrderItem,
                    OrderStatusLog, VALID_TRANSITIONS)
from forms import BookForm

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


# ── Helper xử lý ảnh bìa ──
def _upload_folder():
    return os.path.join(current_app.static_folder, "img", "books")


def save_image(f):
    if not f or not f.filename:
        return None
    name = f"{uuid.uuid4().hex}.{f.filename.rsplit('.', 1)[-1].lower()}"
    f.save(os.path.join(_upload_folder(), name))
    return name


def delete_image(name, exclude_book_id=None):
    """Chỉ xoá file ảnh nếu không còn sách nào khác dùng chung."""
    if not name:
        return
    stmt = db.select(func.count(Book.id)).where(Book.image == name)
    if exclude_book_id is not None:
        stmt = stmt.where(Book.id != exclude_book_id)
    in_use = db.session.scalar(stmt) or 0
    if in_use == 0:
        p = os.path.join(_upload_folder(), name)
        if os.path.exists(p):
            os.remove(p)


# ═══════════════════════════════════════════════════════
# [TỔNG QUAN (DASHBOARD)]  GET /admin/
# ═══════════════════════════════════════════════════════
@admin_bp.route("/")
def dashboard():
    now = datetime.now()
    first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first_of_next_month = (first_of_month + timedelta(days=32)).replace(day=1)
    completion_date = (
        db.select(func.min(OrderStatusLog.changed_at))
        .where(OrderStatusLog.order_id == Order.id,
               OrderStatusLog.new_status == "Hoàn tất")
        .scalar_subquery()
    )

    total_books = db.session.scalar(db.select(func.count(Book.id))) or 0

    pending_count = db.session.scalar(
        db.select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
    ) or 0

    monthly_revenue = db.session.scalar(
        db.select(func.coalesce(func.sum(OrderItem.unit_price * OrderItem.qty), 0))
        .join(Order)
        .where(Order.status == "Hoàn tất",
               func.coalesce(completion_date, Order.created_at) >= first_of_month,
               func.coalesce(completion_date, Order.created_at) < first_of_next_month)
    ) or 0

    low_stock_count = db.session.scalar(
        db.select(func.count(Book.id)).where(Book.quantity <= 5)
    ) or 0

    recent_orders = db.session.execute(
        db.select(Order).order_by(Order.id.desc()).limit(5)
    ).scalars().all()

    low_stock_books = db.session.execute(
        db.select(Book).where(Book.quantity <= 5).order_by(Book.quantity)
    ).scalars().all()

    # Ưu tiên ngày chuyển sang Hoàn tất; đơn cũ thiếu lịch sử thì dùng ngày đặt.
    labels, data = [], []
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        labels.append(day.strftime("%d/%m"))
        d0 = datetime.combine(day, datetime.min.time())
        d1 = d0 + timedelta(days=1)
        rev = db.session.scalar(
            db.select(func.coalesce(func.sum(OrderItem.unit_price * OrderItem.qty), 0))
            .join(Order)
            .where(Order.status == "Hoàn tất",
                   func.coalesce(completion_date, Order.created_at) >= d0,
                   func.coalesce(completion_date, Order.created_at) < d1)
        ) or 0
        data.append(rev)

    return render_template(
        "admin/dashboard.html", now=now,
        total_books=total_books, pending_count=pending_count,
        monthly_revenue=monthly_revenue, low_stock_count=low_stock_count,
        recent_orders=recent_orders, low_stock_books=low_stock_books,
        chart_labels=labels, chart_data=data,
    )


# ═══════════════════════════════════════════════════════
# [QUẢN LÝ SÁCH]  GET /admin/books
# ═══════════════════════════════════════════════════════
@admin_bp.route("/books")
def books():
    q = request.args.get("q", "").strip()
    cat_id = request.args.get("category", type=int)
    stock = request.args.get("stock", "").strip()
    page = request.args.get("page", 1, type=int)

    stmt = db.select(Book)
    if q:
        p = f"%{q}%"
        stmt = stmt.where(db.or_(Book.title.ilike(p), Book.author.ilike(p)))
    if cat_id:
        stmt = stmt.where(Book.category_id == cat_id)
    if stock == "available":
        stmt = stmt.where(Book.quantity > 5)
    elif stock == "low":
        stmt = stmt.where(Book.quantity.between(1, 5))
    elif stock == "out":
        stmt = stmt.where(Book.quantity == 0)

    pagination = db.paginate(stmt.order_by(Book.id.desc()),
                             page=page, per_page=5, error_out=False)
    cats = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()

    return render_template(
        "admin/books.html", pagination=pagination,
        categories=cats, q=q, selected_cat=cat_id, stock_filter=stock,
    )


# ═══════════════════════════════════════════════════════
# [THÊM SÁCH MỚI]  GET, POST /admin/books/new
# ═══════════════════════════════════════════════════════
@admin_bp.route("/books/new", methods=["GET", "POST"])
def book_new():
    form = BookForm()
    form.category_id.choices = [
        (c.id, c.name) for c in
        db.session.execute(db.select(Category).order_by(Category.name)).scalars()
    ]

    if form.validate_on_submit():
        if db.session.scalar(db.select(Book).where(
                func.lower(Book.title) == form.title.data.strip().lower())):
            flash(f"Sách «{form.title.data}» đã tồn tại.", "warning")
            return render_template("admin/book_form.html", form=form, book=None)

        if form.publish_year.data and form.publish_year.data > datetime.now().year:
            flash("Năm XB không được lớn hơn năm hiện tại.", "danger")
            return render_template("admin/book_form.html", form=form, book=None)

        book = Book(
            title=form.title.data.strip(),
            author=form.author.data.strip(),
            category_id=form.category_id.data,
            publish_year=form.publish_year.data,
            publisher=form.publisher.data or "",
            price=form.price.data,
            quantity=form.quantity.data,
            description=form.description.data or "",
            image=save_image(form.image.data) or "",
        )
        db.session.add(book)
        db.session.commit()
        flash("Thêm sách thành công!", "success")
        return redirect(url_for("admin.books"))

    return render_template("admin/book_form.html", form=form, book=None)


# ═══════════════════════════════════════════════════════
# [SỬA SÁCH]  GET, POST /admin/books/<book_id>/edit
# ═══════════════════════════════════════════════════════
@admin_bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
def book_edit(book_id):
    book = db.get_or_404(Book, book_id)
    form = BookForm(obj=book)
    form.category_id.choices = [
        (c.id, c.name) for c in
        db.session.execute(db.select(Category).order_by(Category.name)).scalars()
    ]

    if form.validate_on_submit():
        dup = db.session.scalar(db.select(Book).where(
            func.lower(Book.title) == form.title.data.strip().lower(),
            Book.id != book.id))
        if dup:
            flash(f"Sách «{form.title.data}» đã tồn tại.", "warning")
            return render_template("admin/book_form.html", form=form, book=book)

        if form.publish_year.data and form.publish_year.data > datetime.now().year:
            flash("Năm XB không được lớn hơn năm hiện tại.", "danger")
            return render_template("admin/book_form.html", form=form, book=book)

        if form.image.data and form.image.data.filename:
            delete_image(book.image, exclude_book_id=book.id)
            book.image = save_image(form.image.data)

        book.title = form.title.data.strip()
        book.author = form.author.data.strip()
        book.category_id = form.category_id.data
        book.publish_year = form.publish_year.data
        book.publisher = form.publisher.data or ""
        book.price = form.price.data
        book.quantity = form.quantity.data
        book.description = form.description.data or ""
        db.session.commit()
        flash("Cập nhật sách thành công!", "success")
        return redirect(url_for("admin.books"))

    return render_template("admin/book_form.html", form=form, book=book)


# [XOÁ SÁCH]  POST /admin/books/<book_id>/delete
@admin_bp.route("/books/<int:book_id>/delete", methods=["POST"])
def book_delete(book_id):
    book = db.get_or_404(Book, book_id)
    if book.order_items:
        flash(f"Không thể xoá «{book.title}»: đã có trong đơn hàng.", "danger")
        return redirect(url_for("admin.books"))
    delete_image(book.image, exclude_book_id=book.id)
    db.session.delete(book)
    db.session.commit()
    flash("Xoá sách thành công!", "success")
    return redirect(url_for("admin.books"))


# ═══════════════════════════════════════════════════════
# [DANH MỤC SÁCH]  GET /admin/categories
# ═══════════════════════════════════════════════════════
@admin_bp.route("/categories")
def categories():
    cats = db.session.execute(
        db.select(Category, func.count(Book.id).label("cnt"))
        .outerjoin(Book).group_by(Category.id).order_by(Category.name)
    ).all()
    edit_id = request.args.get("edit", type=int)
    editing = db.session.get(Category, edit_id) if edit_id else None
    return render_template("admin/categories.html",
                           categories=cats, editing=editing)


# [THÊM DANH MỤC]  POST /admin/categories/add
@admin_bp.route("/categories/add", methods=["POST"])
def category_add():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    if not name:
        flash("Tên danh mục không được để trống.", "danger")
        return redirect(url_for("admin.categories"))
    if db.session.scalar(db.select(Category).where(
            func.lower(Category.name) == name.lower())):
        flash("Danh mục đã tồn tại.", "warning")
        return redirect(url_for("admin.categories"))

    db.session.add(Category(name=name, description=description))
    db.session.commit()
    flash("Thêm danh mục thành công!", "success")
    return redirect(url_for("admin.categories"))


# [SỬA DANH MỤC]  POST /admin/categories/<cat_id>/edit
@admin_bp.route("/categories/<int:cat_id>/edit", methods=["POST"])
def category_edit(cat_id):
    cat = db.get_or_404(Category, cat_id)
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    if not name:
        flash("Tên không được để trống.", "danger")
        return redirect(url_for("admin.categories", edit=cat_id))
    if db.session.scalar(db.select(Category).where(
            func.lower(Category.name) == name.lower(), Category.id != cat.id)):
        flash("Tên đã được sử dụng.", "warning")
        return redirect(url_for("admin.categories", edit=cat_id))

    cat.name = name
    cat.description = description
    db.session.commit()
    flash("Cập nhật danh mục thành công!", "success")
    return redirect(url_for("admin.categories"))


# [XOÁ DANH MỤC]  POST /admin/categories/<cat_id>/delete
@admin_bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
def category_delete(cat_id):
    cat = db.get_or_404(Category, cat_id)
    cnt = db.session.scalar(
        db.select(func.count(Book.id)).where(Book.category_id == cat.id)) or 0
    if cnt > 0:
        flash(f"Không thể xoá «{cat.name}»: còn {cnt} sách.", "danger")
        return redirect(url_for("admin.categories"))
    db.session.delete(cat)
    db.session.commit()
    flash("Xoá danh mục thành công!", "success")
    return redirect(url_for("admin.categories"))


# ═══════════════════════════════════════════════════════
# [DANH SÁCH ĐƠN HÀNG]  GET /admin/orders
# ═══════════════════════════════════════════════════════
@admin_bp.route("/orders")
def orders():
    status_filter = request.args.get("status", "").strip()
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    # Đếm số đơn theo từng trạng thái (1 truy vấn group_by)
    raw = db.session.execute(
        db.select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all()
    status_counts = {r[0]: r[1] for r in raw}
    total_orders = sum(status_counts.values())

    stmt = db.select(Order)
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    if q:
        p = f"%{q}%"
        try:
            qid = int(q)
            stmt = stmt.where(db.or_(Order.id == qid,
                Order.customer_name.ilike(p), Order.phone.ilike(p)))
        except ValueError:
            stmt = stmt.where(db.or_(
                Order.customer_name.ilike(p), Order.phone.ilike(p)))

    # Tổng giá trị của toàn bộ bộ lọc hiện tại (không chỉ trang hiện tại)
    all_filtered = db.session.execute(stmt).scalars().all()
    filtered_total = sum(o.total for o in all_filtered)

    pagination = db.paginate(stmt.order_by(Order.id.desc()),
                             page=page, per_page=10, error_out=False)

    return render_template(
        "admin/orders.html", pagination=pagination,
        status_filter=status_filter, status_counts=status_counts,
        total_orders=total_orders, filtered_total=filtered_total, q=q,
    )


# ═══════════════════════════════════════════════════════
# [CHI TIẾT ĐƠN HÀNG]  GET /admin/orders/<order_id>
# ═══════════════════════════════════════════════════════
@admin_bp.route("/orders/<int:order_id>")
def order_detail(order_id):
    order = db.get_or_404(Order, order_id)
    return render_template("admin/order_detail.html", order=order,
                           transitions=VALID_TRANSITIONS.get(order.status, []))


# [CẬP NHẬT TRẠNG THÁI / HUỶ ĐƠN]  POST /admin/orders/<order_id>/status
@admin_bp.route("/orders/<int:order_id>/status", methods=["POST"])
def order_status(order_id):
    order = db.get_or_404(Order, order_id)
    new = request.form.get("new_status", "").strip()
    allowed = VALID_TRANSITIONS.get(order.status, [])

    if new not in allowed:
        flash(f"Không thể chuyển từ «{order.status}» sang «{new}».", "danger")
        return redirect(url_for("admin.order_detail", order_id=order_id))

    old = order.status

    # Huỷ đơn → hoàn tồn kho
    if new == "Đã huỷ":
        for item in order.items:
            if item.book:
                item.book.quantity += item.qty

    order.status = new
    db.session.add(OrderStatusLog(order=order, old_status=old, new_status=new))
    db.session.commit()
    flash(f"Đã chuyển đơn #{order.id} sang «{new}».", "success")
    return redirect(url_for("admin.order_detail", order_id=order_id))
