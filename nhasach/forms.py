"""
forms.py – Định nghĩa Form bằng Flask-WTF cho Nhà sách Sông Hương
"""

from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (StringField, IntegerField, TextAreaField,
                      RadioField, SelectField, SubmitField)
from wtforms.validators import (DataRequired, InputRequired, Length, Regexp,
                                 Email, Optional, NumberRange)


class CheckoutForm(FlaskForm):
    """Form thông tin khách hàng khi đặt hàng (Màn hình ④)."""

    customer_name = StringField(
        "Họ tên *",
        validators=[DataRequired("Vui lòng nhập họ tên.")]
    )

    phone = StringField(
        "Số điện thoại *",
        validators=[
            DataRequired("Vui lòng nhập số điện thoại."),
            Regexp(r"^0\d{9}$",
                   message="Số điện thoại gồm 10 chữ số, bắt đầu bằng 0.")
        ]
    )

    email = StringField(
        "Email",
        validators=[
            Optional(),
            Email("Định dạng email không hợp lệ.")
        ]
    )

    address = StringField(
        "Địa chỉ giao hàng *",
        validators=[DataRequired("Vui lòng nhập địa chỉ giao hàng.")]
    )

    note = TextAreaField("Ghi chú", validators=[Optional()])

    payment_method = RadioField(
        "Thanh toán *",
        choices=[("cod", "Tiền mặt khi nhận hàng"),
                 ("bank", "Chuyển khoản")],
        default="cod",
        validators=[DataRequired()]
    )

    submit = SubmitField("Xác nhận đặt hàng")


class BookForm(FlaskForm):
    """Form thêm/sửa sách (Màn hình ⑧)."""

    title = StringField(
        "Tên sách *",
        validators=[DataRequired("Vui lòng nhập tên sách.")]
    )

    author = StringField(
        "Tác giả *",
        validators=[DataRequired("Vui lòng nhập tác giả.")]
    )

    category_id = SelectField(
        "Danh mục *",
        coerce=int,
        validators=[DataRequired("Vui lòng chọn danh mục.")]
    )

    publish_year = IntegerField(
        "Năm xuất bản",
        validators=[Optional(), NumberRange(min=1900, message="Năm từ 1900.")]
    )

    publisher = StringField("NXB", validators=[Optional()])

    price = IntegerField(
        "Giá (đồng) *",
        validators=[
            DataRequired("Vui lòng nhập giá."),
            NumberRange(min=1000, message="Giá phải ≥ 1.000 đ.")
        ]
    )

    quantity = IntegerField(
        "Tồn kho *",
        validators=[
            InputRequired("Vui lòng nhập tồn kho."),
            NumberRange(min=0, message="Tồn kho không âm.")
        ],
        default=0
    )

    description = TextAreaField("Mô tả", validators=[Optional()])

    image = FileField(
        "Ảnh bìa",
        validators=[
            FileAllowed(["jpg", "jpeg", "png", "webp"],
                        "Chỉ chấp nhận JPG, PNG, WEBP.")
        ]
    )

    submit = SubmitField("Lưu")
