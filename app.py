from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os, json

app = Flask(__name__)
app.secret_key = 'fruitbasket_secret_key_2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///fruitbasket.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Database Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='customer', nullable=False)  # 'customer' or 'admin'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    orders = db.relationship('Order', backref='user', lazy=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    customer_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    address = db.Column(db.Text, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    total = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='placed', nullable=False)  # placed, dispatched, delivered, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')
    history = db.relationship('OrderHistory', backref='order', lazy=True, cascade='all, delete-orphan', order_by='OrderHistory.created_at')

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    item_name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

class OrderHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Initialize database
with app.app_context():
    db.create_all()
    # Create default admin user if it doesn't exist
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@fruitbasket.com',
            password_hash=generate_password_hash('admin123'),
            role='admin'
        )
        db.session.add(admin)
        db.session.commit()
        print("Default admin user created: admin / admin123")
    else:
        # Ensure admin role is set correctly
        if admin.role != 'admin':
            admin.role = 'admin'
            db.session.commit()
        print(f"Admin user exists: {admin.username} (role: {admin.role})")


@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('homepage.html')


@app.route('/aboutus')
def aboutus():
    return render_template('aboutus.html')


@app.route('/cart')
def cart():
    return render_template('cart.html')


@app.route('/contact')
def contact():
    return render_template('contact.html')


@app.route('/fruits')
def fruits():
    return render_template('fruits.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Validation
        if not username or not email or not password:
            flash('All fields are required', 'error')
            return render_template('signup.html')
        
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('signup.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'error')
            return render_template('signup.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists', 'error')
            return render_template('signup.html')
        
        # Create new user
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            role='customer'
        )
        db.session.add(user)
        db.session.commit()
        
        flash('Account created successfully! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    # If already logged in, redirect based on role
    if 'user_id' in session:
        dest = url_for('admin_orders') if session.get('role') == 'admin' else url_for('shop')
        return redirect(dest)
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        # Validate input
        if not username or not password:
            flash('Please enter both username and password', 'error')
            return render_template('login.html')
        
        try:
            user = User.query.filter_by(username=username).first()
            
            if not user:
                flash('Invalid username or password', 'error')
                return render_template('login.html')
            
            if check_password_hash(user.password_hash, password):
                session['user_id'] = user.id
                session['username'] = user.username
                session['role'] = user.role
                flash(f'Welcome back, {user.username}!', 'success')
                dest = url_for('admin_orders') if user.role == 'admin' else url_for('shop')
                return redirect(dest)
            else:
                flash('Invalid username or password', 'error')
                return render_template('login.html')
        except Exception as e:
            flash('An error occurred. Please try again.', 'error')
            return render_template('login.html')
    
    return render_template('login.html')


@app.route('/order', methods=['GET', 'POST'])
def order():
    if request.method == 'POST':
        if 'user_id' not in session or session.get('role') != 'customer':
            flash('Please login to place an order', 'error')
            return redirect(url_for('login'))
        
        cart_data = request.form.get('cart_data')
        items = json.loads(cart_data) if cart_data else []
        
        if not items:
            flash('Your cart is empty', 'error')
            return redirect(url_for('cart'))
        
        # Create order
        order = Order(
            user_id=session['user_id'],
            customer_name=request.form.get('name'),
            email=request.form.get('email'),
            address=request.form.get('address'),
            phone=request.form.get('phone'),
            payment_method=request.form.get('payment'),
            total=sum([i.get('price', 0) * i.get('quantity', 1) for i in items]),
            status='placed'
        )
        db.session.add(order)
        db.session.flush()  # Get order ID
        
        # Add order items
        for item in items:
            order_item = OrderItem(
                order_id=order.id,
                item_name=item.get('name'),
                price=item.get('price', 0),
                quantity=item.get('quantity', 1)
            )
            db.session.add(order_item)
        
        # Add order history
        history = OrderHistory(order_id=order.id, status='placed')
        db.session.add(history)
        
        db.session.commit()
        
        flash('Order placed successfully!', 'success')
        return redirect(url_for('orders'))
    
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('order.html')


@app.route('/shop')
def shop():
    return render_template('shop.html')


@app.route('/orders')
def orders():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if session.get('role') == 'admin':
        return redirect(url_for('admin_orders'))
    
    user_orders = Order.query.filter_by(user_id=session['user_id']).order_by(Order.created_at.desc()).all()
    return render_template('orders.html', orders=user_orders)


@app.route('/orders/<int:oid>')
def order_detail(oid):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(oid)
    
    # Check if user owns this order or is admin
    if session.get('role') != 'admin' and order.user_id != session['user_id']:
        flash('You do not have permission to view this order', 'error')
        return redirect(url_for('orders'))
    
    return render_template('order_detail.html', order=order)


@app.route('/orders/<int:oid>/cancel', methods=['POST'])
def cancel_order(oid):
    if 'user_id' not in session or session.get('role') != 'customer':
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(oid)
    
    if order.user_id != session['user_id']:
        flash('You do not have permission to cancel this order', 'error')
        return redirect(url_for('orders'))
    
    if order.status not in ['placed', 'dispatched']:
        flash('This order cannot be cancelled', 'error')
        return redirect(url_for('orders'))
    
    order.status = 'cancelled'
    order.updated_at = datetime.utcnow()
    history = OrderHistory(order_id=order.id, status='cancelled')
    db.session.add(history)
    db.session.commit()
    
    flash('Order cancelled successfully', 'success')
    return redirect(url_for('orders'))


@app.route('/admin/orders')
def admin_orders():
    if session.get('role') != 'admin':
        flash('Admin access required', 'error')
        return redirect(url_for('login'))
    
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('admin_orders.html', orders=orders)


@app.route('/admin/orders/<int:oid>')
def admin_order_detail(oid):
    if session.get('role') != 'admin':
        flash('Admin access required', 'error')
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(oid)
    return render_template('order_detail.html', order=order)


@app.route('/admin/orders/<int:oid>/status', methods=['POST'])
def admin_update_status(oid):
    if session.get('role') != 'admin':
        flash('Admin access required', 'error')
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(oid)
    new_status = request.form.get('status')
    
    if new_status not in ['placed', 'dispatched', 'delivered', 'cancelled']:
        flash('Invalid status', 'error')
        return redirect(url_for('admin_orders'))
    
    order.status = new_status
    order.updated_at = datetime.utcnow()
    history = OrderHistory(order_id=order.id, status=new_status)
    db.session.add(history)
    db.session.commit()
    
    flash(f'Order status updated to {new_status}', 'success')
    return redirect(url_for('admin_orders'))


@app.route('/admin/reset-password', methods=['GET', 'POST'])
def reset_admin_password():
    """Utility route to reset admin password - remove in production"""
    if request.method == 'POST':
        new_password = request.form.get('password', 'admin123')
        admin = User.query.filter_by(username='admin').first()
        if admin:
            admin.password_hash = generate_password_hash(new_password)
            admin.role = 'admin'
            db.session.commit()
            return f"Admin password reset to: {new_password}"
        return "Admin user not found"
    return '''
    <form method="post">
        <input type="password" name="password" value="admin123" placeholder="New password">
        <button type="submit">Reset Admin Password</button>
    </form>
    '''


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'success')
    return redirect(url_for('home'))


# Serve static files
@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)


if __name__ == "__main__":
    app.run(debug=True)
