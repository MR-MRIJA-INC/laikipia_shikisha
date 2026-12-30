from sqlalchemy import inspect
import os

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    jsonify,
    flash
)

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from models import db, Product, User, Cart, Wishlist, Order
import models

print("MODELS FILE:", models.__file__)
print("CART COLUMNS:", Cart.__table__.columns.keys())


app = Flask(__name__)

app.config['SECRET_KEY'] = "supersecret123"
app.config['SQLALCHEMY_DATABASE_URI'] = "sqlite:///laikipia.db"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')

db.init_app(app)

with app.app_context():
    db.create_all()
with app.app_context():
    inspector = inspect(db.engine)
    print("DATABASE CART COLUMNS:",
          [column["name"] for column in inspector.get_columns("cart")])


# -------------------------
# HELPER FUNCTIONS
# -------------------------

def get_current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.session.get(User, user_id)


def get_product_price(product):
    discount = product.discount or 0

    if not 0 <= discount <= 100:
        discount = 0

    return round(product.price * (1 - discount / 100), 2)


# -------------------------
# LANDING PAGE
# -------------------------

@app.route("/")
def landing():
    return render_template("landing.html")


# -------------------------
# REGISTRATION
# -------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form["username"].strip()
        email = request.form["email"].strip().lower()

        password = generate_password_hash(
            request.form["password"]
        )

        existing_user = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing_user:
            flash("Username or email already exists.", "error")
            return redirect(url_for("register"))

        new_user = User(
            username=username,
            email=email,
            password=password
        )

        db.session.add(new_user)
        db.session.commit()

        flash("Account created successfully. Please log in.", "success")

        return redirect(url_for("login"))

    return render_template("register.html")


# -------------------------
# LOGIN
# -------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):

            session["user_id"] = user.id

            return redirect(url_for("home"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


# -------------------------
# HOME
# -------------------------

@app.route("/home")
def home():

    products = Product.query.all()

    logged_in = "user_id" in session

    return render_template(
        "home.html",
        products=products,
        logged_in=logged_in
    )


# -------------------------
# BUY SINGLE PRODUCT
# -------------------------

@app.route("/buy/<int:product_id>", methods=["GET", "POST"])
def buy(product_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    product = Product.query.get_or_404(product_id)
    user = get_current_user()

    unit_price = get_product_price(product)

    if request.method == "POST":

        try:

            quantity = int(request.form.get("quantity", 1))

            buyer_name = request.form.get(
                "buyer_name", ""
            ).strip()

            phone = request.form.get(
                "phone", ""
            ).strip()

            delivery_info = request.form.get(
                "delivery_info", ""
            ).strip()

            payment_method = request.form.get("payment_method")

            color = request.form.get("color", "").strip()
            size = request.form.get("size", "").strip()

            if quantity < 1 or quantity > 20:
                raise ValueError("Quantity must be between 1 and 20.")

            if not buyer_name:
                raise ValueError("Please enter your name.")

            if len(phone) < 9 or len(phone) > 15:
                raise ValueError("Enter a valid phone number.")

            if not delivery_info:
                raise ValueError("Enter your pickup or delivery details.")

            if payment_method not in ["mpesa", "cash"]:
                raise ValueError("Select a valid payment method.")

            total_price = round(unit_price * quantity, 2)

            order = Order(
                user_id=user.id,
                product_id=product.id,
                buyer_name=buyer_name,
                phone=phone,
                delivery_info=delivery_info,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                payment_method=payment_method,
                color=color,
                size=size,
                status="Pending"
            )

            db.session.add(order)
            db.session.commit()

            return render_template(
                "buy.html",
                product=product,
                user=user,
                order=order,
                unit_price=unit_price
            )

        except ValueError as e:

            flash(str(e), "error")

        except Exception:

            db.session.rollback()

            flash("Unable to place your order. Please try again.", "error")

    return render_template(
        "buy.html",
        product=product,
        user=user,
        unit_price=unit_price
    )


# -------------------------
# SELL PRODUCT
# -------------------------

@app.route("/sell", methods=["GET", "POST"])
def sell():

    if request.method == "POST":

        try:

            name = request.form["productName"].strip()
            desc = request.form["productDesc"].strip()

            price = float(request.form["productPrice"])

            image_file = request.files.get("productImage")

            if not name or not desc:
                return jsonify({"error": "Complete all product details."}), 400

            if price <= 0:
                return jsonify({"error": "Invalid price."}), 400

            if not image_file or not image_file.filename:
                return jsonify({"error": "Product image required."}), 400

            filename = secure_filename(image_file.filename)

            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

            save_path = os.path.join(
                app.config["UPLOAD_FOLDER"],
                filename
            )

            image_file.save(save_path)

            product = Product(
                name=name,
                description=desc,
                price=price,
                image=f"uploads/{filename}"
            )

            db.session.add(product)
            db.session.commit()

            return jsonify({
                "message": "Product listed successfully"
            }), 200

        except Exception:

            db.session.rollback()

            return jsonify({
                "error": "Unable to list product. Please try again."
            }), 400

    return render_template("sell.html")


# -------------------------
# CART PAGE
# -------------------------

@app.route("/cart")
def cart():

    if "user_id" not in session:
        return redirect(url_for("login"))

    items = Cart.query.filter_by(
        user_id=session["user_id"]
    ).all()

    subtotal = 0

    for item in items:

        if item.product:

            unit_price = get_product_price(item.product)

            item.unit_price = unit_price
            item.total = round(unit_price * item.quantity, 2)

            subtotal += item.total

        else:

            item.unit_price = item.price or 0
            item.total = round(item.unit_price * item.quantity, 2)

    return render_template(
        "cart.html",
        items=items,
        subtotal=round(subtotal, 2)
    )


# -------------------------
# ADD PRODUCT TO CART
# -------------------------

# -------------------------
# ADD PRODUCT TO CART
# -------------------------

@app.route("/add_to_cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    product = Product.query.get_or_404(product_id)

    # Calculate the actual selling price after discount
    unit_price = get_product_price(product)

    # Check whether this product is already in the user's cart
    cart_item = Cart.query.filter_by(
        user_id=session["user_id"],
        product_id=product.id
    ).first()

    if cart_item:

        if cart_item.quantity < 20:
            cart_item.quantity += 1

        # Keep the saved product details updated
        cart_item.item_name = product.name
        cart_item.price = unit_price

    else:

        # Create a new cart item
        cart_item = Cart(
            user_id=session["user_id"],
            product_id=product.id,
            item_name=product.name,
            price=unit_price,
            quantity=1
        )

        db.session.add(cart_item)

    try:
        db.session.commit()

        flash(f"{product.name} added to your cart.", "success")

    except Exception as e:

        db.session.rollback()

        print("CART ERROR:", e)

        flash("Unable to add product to cart. Please try again.", "error")

    return redirect(url_for("cart"))


# -------------------------
# UPDATE CART QUANTITY
# -------------------------

@app.route("/update_cart/<int:cart_id>", methods=["POST"])
def update_cart(cart_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    item = Cart.query.filter_by(
        id=cart_id,
        user_id=session["user_id"]
    ).first_or_404()

    try:

        quantity = int(request.form.get("quantity", 1))

        if quantity < 1 or quantity > 20:
            raise ValueError

        item.quantity = quantity

        db.session.commit()

        flash("Cart updated successfully.", "success")

    except ValueError:

        flash("Quantity must be between 1 and 20.", "error")

    return redirect(url_for("cart"))


# -------------------------
# REMOVE FROM CART
# -------------------------

@app.route("/remove_from_cart/<int:cart_id>", methods=["POST"])
def remove_from_cart(cart_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    item = Cart.query.filter_by(
        id=cart_id,
        user_id=session["user_id"]
    ).first_or_404()

    db.session.delete(item)
    db.session.commit()

    flash("Product removed from your cart.", "success")

    return redirect(url_for("cart"))


# -------------------------
# CHECKOUT
# -------------------------

@app.route("/checkout", methods=["GET", "POST"])
def checkout():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user = get_current_user()

    if not user:
        session.clear()
        return redirect(url_for("login"))

    items = Cart.query.filter_by(
        user_id=user.id
    ).all()

    # Only include cart items linked to existing products
    valid_items = [
        item for item in items
        if item.product is not None
    ]

    if not valid_items:
        flash("Your cart is empty. Add some products first.", "error")
        return redirect(url_for("cart"))

    # Calculate individual prices and subtotal
    subtotal = 0

    for item in valid_items:

        item.unit_price = get_product_price(item.product)

        item.total = round(
            item.unit_price * item.quantity, 2
        )

        subtotal += item.total

    subtotal = round(subtotal, 2)

    # Process checkout form
    if request.method == "POST":

        buyer_name = request.form.get(
            "buyer_name", ""
        ).strip()

        phone = request.form.get(
            "phone", ""
        ).strip()

        delivery_info = request.form.get(
            "delivery_info", ""
        ).strip()

        payment_method = request.form.get(
            "payment_method"
        )

        if not buyer_name:
            flash("Enter your name.", "error")
            return redirect(url_for("checkout"))

        if len(phone) < 9 or len(phone) > 15:
            flash("Enter a valid phone number.", "error")
            return redirect(url_for("checkout"))

        if not delivery_info:
            flash("Enter your pickup or delivery details.", "error")
            return redirect(url_for("checkout"))

        if payment_method not in ["mpesa", "cash"]:
            flash("Select a valid payment method.", "error")
            return redirect(url_for("checkout"))

        try:

            # Create an order for each product
            for item in valid_items:

                product = item.product

                unit_price = get_product_price(product)

                order = Order(
                    user_id=user.id,
                    product_id=product.id,
                    buyer_name=buyer_name,
                    phone=phone,
                    delivery_info=delivery_info,
                    quantity=item.quantity,
                    unit_price=unit_price,
                    total_price=round(
                        unit_price * item.quantity, 2
                    ),
                    payment_method=payment_method,
                    color="",
                    size="",
                    status="Pending"
                )

                db.session.add(order)

            # Remove purchased products from cart
            for item in valid_items:
                db.session.delete(item)

            db.session.commit()

            flash(
                "Your order has been placed successfully!",
                "success"
            )

            return redirect(url_for("home"))

        except Exception as e:

            db.session.rollback()

            print("CHECKOUT ERROR:", e)

            flash(
                "Something went wrong during checkout. Please try again.",
                "error"
            )

            return redirect(url_for("checkout"))

    return render_template(
        "checkout.html",
        items=valid_items,
        subtotal=subtotal,
        user=user
    )


# -------------------------
# WISHLIST
# -------------------------

@app.route("/wishlist")
def wishlist():

    if "user_id" not in session:
        return redirect(url_for("login"))

    items = Wishlist.query.filter_by(
        user_id=session["user_id"]
    ).all()

    return render_template("wishlist.html", items=items)


@app.route("/add_to_wishlist/<item>")
def add_to_wishlist(item):

    if "user_id" not in session:
        return redirect(url_for("login"))

    wish_item = Wishlist(
        user_id=session["user_id"],
        item_name=item
    )

    db.session.add(wish_item)
    db.session.commit()

    return redirect(url_for("wishlist"))

@app.route("/remove_from_wishlist/<int:wishlist_id>", methods=["POST"])
def remove_from_wishlist(wishlist_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    item = Wishlist.query.filter_by(
        id=wishlist_id,
        user_id=session["user_id"]
    ).first_or_404()

    try:
        db.session.delete(item)
        db.session.commit()

        flash(f"{item.item_name} removed from your wishlist.", "success")

    except Exception as e:
        db.session.rollback()
        print("WISHLIST ERROR:", e)

        flash("Unable to remove this item. Please try again.", "error")

    return redirect(url_for("wishlist"))


# -------------------------
# ACCOUNT
# -------------------------

@app.route("/account")
def account():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user = get_current_user()

    return render_template(
        "account.html",
        username=user.username,
        email=user.email
    )


# -------------------------
# LOGOUT
# -------------------------

@app.route("/logout")
def logout():

    session.pop("user_id", None)

    return redirect(url_for("landing"))


# -------------------------
# CATEGORIES
# -------------------------

@app.route("/categories")
def categories():

    return render_template("categories.html")


if __name__ == "__main__":
    app.run(debug=True)