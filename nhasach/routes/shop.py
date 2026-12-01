"""
routes/shop.py – Blueprint Phần A: Trang bán hàng (①–⑤) + Dữ liệu mẫu
"""
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, session)
from sqlalchemy import func

from models import db, Category, Book, Order, OrderItem, OrderStatusLog
from forms import CheckoutForm

shop_bp = Blueprint("shop", __name__)


# ── Helper giỏ hàng (Session) ──
def get_cart():
    return session.get("cart", {})


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


# ═══════════════════════════════════════════════════════
# NOTE: [① DANH SÁCH SÁCH]  GET / hoặc /books
# ═══════════════════════════════════════════════════════
@shop_bp.route("/")
@shop_bp.route("/books")
def book_list():
    q = request.args.get("q", "").strip()
    cat_id = request.args.get("category", type=int)

    stmt = db.select(Book)
    if q:
        p = f"%{q}%"
        stmt = stmt.where(db.or_(Book.title.ilike(p), Book.author.ilike(p)))
    if cat_id:
        stmt = stmt.where(Book.category_id == cat_id)

    books = db.session.execute(stmt.order_by(Book.id.desc())).scalars().all()
    cats = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    return render_template("shop/book_list.html", books=books,
                           categories=cats, q=q, selected_cat=cat_id)


# NOTE: [① THÊM NHANH VÀO GIỎ]  POST /cart/quick-add/<book_id>
@shop_bp.route("/cart/quick-add/<int:book_id>", methods=["POST"])
def quick_add(book_id):
    book = db.get_or_404(Book, book_id)
    cart, key = get_cart(), str(book_id)
    cur = cart.get(key, 0)

    if book.quantity <= 0:
        flash("Sách đã hết hàng.", "danger")
    elif cur >= book.quantity:
        flash("Số lượng trong giỏ đã bằng tồn kho.", "warning")
    else:
        cart[key] = cur + 1
        save_cart(cart)
        flash(f"Đã thêm «{book.title}» vào giỏ hàng.", "success")
    return redirect(request.referrer or url_for("shop.book_list"))


# ═══════════════════════════════════════════════════════
# NOTE: [② CHỌN SÁCH / CHI TIẾT SÁCH]  GET /books/<book_id>
# ═══════════════════════════════════════════════════════
@shop_bp.route("/books/<int:book_id>")
def book_detail(book_id):
    book = db.get_or_404(Book, book_id)
    in_cart = get_cart().get(str(book_id), 0)
    return render_template("shop/book_detail.html", book=book,
                           in_cart=in_cart, max_add=book.quantity - in_cart)


# NOTE: [② THÊM VÀO GIỎ TỪ CHI TIẾT]  POST /cart/add/<book_id>
@shop_bp.route("/cart/add/<int:book_id>", methods=["POST"])
def add_to_cart(book_id):
    book = db.get_or_404(Book, book_id)
    try:
        qty = int(request.form.get("qty", 1))
    except (ValueError, TypeError):
        flash("Số lượng không hợp lệ.", "danger")
        return redirect(url_for("shop.book_detail", book_id=book_id))

    cart, key = get_cart(), str(book_id)
    cur = cart.get(key, 0)
    max_add = book.quantity - cur
    if qty < 1 or qty > max_add:
        flash(f"Số lượng phải từ 1 đến {max_add}.", "danger")
        return redirect(url_for("shop.book_detail", book_id=book_id))

    cart[key] = cur + qty
    save_cart(cart)
    flash(f"Đã thêm {qty} × {book.title} vào giỏ hàng.", "success")
    return redirect(url_for("shop.book_detail", book_id=book_id))


# ═══════════════════════════════════════════════════════
# NOTE: [③ XEM GIỎ HÀNG]  GET /cart
# ═══════════════════════════════════════════════════════
@shop_bp.route("/cart")
def cart_view():
    cart = get_cart()
    items, total = [], 0
    for key, qty in list(cart.items()):
        book = db.session.get(Book, int(key))
        if not book:
            del cart[key]
            continue
        sub = book.price * qty
        items.append({"book": book, "qty": qty, "subtotal": sub})
        total += sub
    save_cart(cart)
    return render_template("shop/cart.html", items=items, grand_total=total)


# NOTE: [③ CẬP NHẬT SỐ LƯỢNG / XOÁ 1 SÁCH]  POST /cart/update/<book_id>
@shop_bp.route("/cart/update/<int:book_id>", methods=["POST"])
def cart_update(book_id):
    action = request.form.get("action", "")
    cart, key = get_cart(), str(book_id)
    cur = cart.get(key, 0)
    book = db.session.get(Book, book_id)

    if action == "inc" and book and cur < book.quantity:
        cart[key] = cur + 1
    elif action == "dec":
        if cur <= 1:
            cart.pop(key, None)
        else:
            cart[key] = cur - 1
    elif action == "remove":
        cart.pop(key, None)

    save_cart(cart)
    return redirect(url_for("shop.cart_view"))


# NOTE: [③ XOÁ TOÀN BỘ GIỎ HÀNG]  POST /cart/clear
@shop_bp.route("/cart/clear", methods=["POST"])
def cart_clear():
    session.pop("cart", None)
    flash("Đã xoá toàn bộ giỏ hàng.", "info")
    return redirect(url_for("shop.cart_view"))


# ═══════════════════════════════════════════════════════
# NOTE: [④ THANH TOÁN / ĐẶT HÀNG]  GET, POST /checkout
# ═══════════════════════════════════════════════════════
@shop_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart = get_cart()
    if not cart:
        flash("Giỏ hàng trống, vui lòng chọn sách trước.", "warning")
        return redirect(url_for("shop.cart_view"))

    items, subtotal = [], 0
    for key, qty in cart.items():
        book = db.session.get(Book, int(key))
        if book:
            sub = book.price * qty
            items.append({"book": book, "qty": qty, "subtotal": sub})
            subtotal += sub

    if not items:
        session.pop("cart", None)
        flash("Giỏ hàng trống hoặc sách không còn tồn tại.", "warning")
        return redirect(url_for("shop.cart_view"))

    shipping = 0 if subtotal >= 200_000 else 20_000
    form = CheckoutForm()

    if form.validate_on_submit():
        errors = [
            f"«{it['book'].title}» chỉ còn {it['book'].quantity} cuốn."
            for it in items if it["qty"] > it["book"].quantity
        ]
        if errors:
            for e in errors:
                flash(e, "danger")
            return redirect(url_for("shop.cart_view"))

        order = Order(
            customer_name=form.customer_name.data.strip(),
            phone=form.phone.data.strip(),
            email=(form.email.data or "").strip(),
            address=form.address.data.strip(),
            note=(form.note.data or "").strip(),
            payment_method=form.payment_method.data,
            shipping_fee=shipping,
            status="Chờ xác nhận",
        )
        db.session.add(order)
        for it in items:
            bk = it["book"]
            db.session.add(OrderItem(
                order=order, book=bk,
                book_title=bk.title, unit_price=bk.price, qty=it["qty"],
            ))
            bk.quantity -= it["qty"]

        db.session.add(OrderStatusLog(order=order, old_status="", new_status="Chờ xác nhận"))
        db.session.commit()
        session.pop("cart", None)
        flash("Đặt hàng thành công!", "success")
        return redirect(url_for("shop.order_success", order_id=order.id))

    return render_template("shop/checkout.html", form=form, items=items,
                           subtotal=subtotal, shipping_fee=shipping,
                           total=subtotal + shipping)


# ═══════════════════════════════════════════════════════
# NOTE: [⑤ ĐẶT HÀNG THÀNH CÔNG]  GET /orders/<order_id>
# ═══════════════════════════════════════════════════════
@shop_bp.route("/orders/<int:order_id>")
def order_success(order_id):
    return render_template("shop/order_success.html",
                           order=db.get_or_404(Order, order_id))


# ═══════════════════════════════════════════════════════
# NOTE: [DỮ LIỆU MẪU]  GET /seed
# ═══════════════════════════════════════════════════════
@shop_bp.route("/seed")
def seed():
    count = db.session.scalar(db.select(func.count(Book.id))) or 0
    if count > 0:
        return f"Dữ liệu đã có ({count} sách)."

    c1 = Category(name="Lập trình", description="Sách lập trình và công nghệ phần mềm.")
    c2 = Category(name="Cơ sở dữ liệu", description="Giáo trình và tài liệu CSDL, mạng.")
    c3 = Category(name="Trí tuệ nhân tạo", description="Tài liệu AI và học máy.")
    db.session.add_all([c1, c2, c3])
    db.session.flush()

    db.session.add_all([
        Book(title="Python cơ bản", author="Nguyễn Văn An", publisher="NXB Đại học Huế",
             publish_year=2024, price=95000, quantity=10, category=c1,
             image="python.jpg", description="Giáo trình Python cơ bản."),
        Book(title="Flask nhập môn", author="Trần Thị Bình", publisher="NXB Đại học Huế",
             publish_year=2023, price=120000, quantity=8, category=c1,
             image="python.jpg", description="Xây dựng ứng dụng web với Flask."),
        Book(title="Cơ sở dữ liệu", author="Lê Hoàng Cường", publisher="NXB Giáo dục",
             publish_year=2022, price=85000, quantity=4, category=c2,
             image="csdl.jpg", description="Giáo trình CSDL quan hệ."),
        Book(title="Nhập môn trí tuệ nhân tạo", author="Phạm Minh Dũng",
             publisher="NXB Khoa học", publish_year=2025, price=150000, quantity=12,
             category=c3, image="tritue.jpg", description="Giới thiệu AI cơ bản."),
        Book(title="Pro Git", author="Scott Chacon", publisher="Apress",
             publish_year=2020, price=150000, quantity=15, category=c1,
             image="python.jpg", description="Sách tham khảo về Git."),
        Book(title="Mạng máy tính", author="Phạm Minh Dũng", publisher="NXB Khoa học",
             publish_year=2021, price=110000, quantity=12, category=c2,
             image="sach.jpg", description="Giáo trình mạng máy tính."),
        Book(title="Clean Code", author="Robert C. Martin", publisher="Prentice Hall",
             publish_year=2008, price=180000, quantity=5, category=c1,
             image="sach.jpg", description="Nghệ thuật viết mã nguồn sạch."),
        Book(title="Lập trình Java", author="Hoàng Thu Hà", publisher="NXB Đại học Huế",
             publish_year=2023, price=130000, quantity=0, category=c1,
             image="sach.jpg", description="Giáo trình Java OOP."),
        Book(title="Toán rời rạc", author="Lê Văn Toàn", publisher="NXB Giáo dục",
             publish_year=2022, price=75000, quantity=20, category=c2,
             image="sach.jpg", description="Giáo trình toán rời rạc."),
        Book(title="Kỹ thuật lập trình", author="Nguyễn Thanh Sơn",
             publisher="NXB Đại học Huế", publish_year=2024, price=98000, quantity=18,
             category=c1, image="sach.jpg", description="Giáo trình kỹ thuật lập trình C/C++."),
    ])
    db.session.commit()
    return "Đã thêm dữ liệu mẫu!"
