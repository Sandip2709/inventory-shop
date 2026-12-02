import os
from datetime import datetime
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'change-this-secret-before-production')
# Use DATABASE_URL when configured; otherwise SQLite is used for local/demo deployment.
database_url = os.environ.get('DATABASE_URL', 'sqlite:///inventory.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'static', 'uploads')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='staff')
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(60), nullable=False, default='Other')
    price = db.Column(db.Float, nullable=False, default=0)
    cost_price = db.Column(db.Float, nullable=False, default=0)
    stock = db.Column(db.Integer, nullable=False, default=0)
    image = db.Column(db.String(500), nullable=True, default='default.svg')
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=True)
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.String(250), nullable=True)
    sales = db.relationship('Sale', backref='customer', lazy=True)

class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(250), nullable=True)

class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False, default=0)
    total_price = db.Column(db.Float, nullable=False)
    date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    source = db.Column(db.String(30), nullable=False, default='Admin')
    product = db.relationship('Product', backref='sales')

class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'), nullable=True)
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, nullable=False)
    invoice_no = db.Column(db.String(80), nullable=True)
    date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    product = db.relationship('Product', backref='purchases')
    supplier = db.relationship('Supplier', backref='purchases')

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session: return redirect(url_for('login', next=request.path))
        return view(*args, **kwargs)
    return wrapped

def allowed_file(filename):
    return bool(filename and '.' in filename and filename.rsplit('.',1)[1].lower() in app.config['ALLOWED_EXTENSIONS'])

def image_value(file_field, existing=None):
    if file_field and file_field.filename and allowed_file(file_field.filename):
        filename = secure_filename(file_field.filename)
        # unique-ish filename avoids collisions
        stem, ext = os.path.splitext(filename)
        filename = f'{stem}_{int(datetime.utcnow().timestamp())}{ext}'
        file_field.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        return filename
    return existing or 'default.svg'

def init_db():
    with app.app_context():
        db.create_all()
        # Lightweight SQLite migration for the earlier InventoryShop schema.
        # create_all() does not add columns to tables that already exist.
        if db.engine.dialect.name == 'sqlite':
            from sqlalchemy import text
            columns = {row[1] for row in db.session.execute(text('PRAGMA table_info(product)')).fetchall()}
            migrations = {
                'cost_price': 'ALTER TABLE product ADD COLUMN cost_price FLOAT NOT NULL DEFAULT 0',
                'description': 'ALTER TABLE product ADD COLUMN description TEXT',
                'created_at': 'ALTER TABLE product ADD COLUMN created_at DATETIME',
            }
            for column, statement in migrations.items():
                if column not in columns:
                    db.session.execute(text(statement))
            db.session.commit()
        if User.query.count() == 0:
            user = User(username=os.environ.get('INITIAL_ADMIN_USERNAME','admin'), role='admin')
            user.set_password(os.environ.get('INITIAL_ADMIN_PASSWORD','Admin@12345'))
            db.session.add(user)
        if Product.query.count() == 0:
            samples = [
              Product(name='Dell XPS 15 Laptop', category='Laptops', price=120000, cost_price=100000, stock=15, image='https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85', description='Premium performance laptop for work and creativity.'),
              Product(name='HP Pavilion Desktop PC', category='Computers', price=55000, cost_price=45000, stock=8, image='https://images.unsplash.com/photo-1587831990711-23ca6441447b?auto=format&fit=crop&w=900&q=85', description='Reliable desktop setup for home and office.'),
              Product(name='LG 27-inch 4K Monitor', category='Monitors', price=28000, cost_price=22000, stock=12, image='https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=900&q=85', description='Crisp 4K display for productivity and entertainment.'),
              Product(name='Logitech Wireless Mouse', category='Peripherals', price=2500, cost_price=1600, stock=30, image='https://images.unsplash.com/photo-1527814050087-3793815479db?auto=format&fit=crop&w=900&q=85', description='Comfortable precision wireless mouse.'),
              Product(name='Mechanical RGB Keyboard', category='Accessories', price=4500, cost_price=2900, stock=25, image='https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=900&q=85', description='Tactile mechanical keyboard for everyday use.'),
              Product(name='Canon Wireless Printer', category='Printers', price=12500, cost_price=9500, stock=10, image='https://images.unsplash.com/photo-1612815154858-60aa4c59eaa6?auto=format&fit=crop&w=900&q=85', description='Wireless printing for a small office.'),
              Product(name='TP-Link Wi-Fi Router', category='Networking', price=2800, cost_price=1800, stock=40, image='https://images.unsplash.com/photo-1606904825846-647eb07f5be2?auto=format&fit=crop&w=900&q=85', description='Fast and stable wireless networking.')]
            db.session.add_all(samples)
        if Customer.query.count() == 0:
            db.session.add(Customer(name='Walk-in Customer', phone='0000000000', email='', address=''))
        # Upgrade legacy SVG placeholder images to real product photography.
        photo_map = {
            'laptop': 'https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85',
            'desktop': 'https://images.unsplash.com/photo-1587831990711-23ca6441447b?auto=format&fit=crop&w=900&q=85',
            'computer': 'https://images.unsplash.com/photo-1587831990711-23ca6441447b?auto=format&fit=crop&w=900&q=85',
            'monitor': 'https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=900&q=85',
            'mouse': 'https://images.unsplash.com/photo-1527814050087-3793815479db?auto=format&fit=crop&w=900&q=85',
            'keyboard': 'https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=900&q=85',
            'printer': 'https://images.unsplash.com/photo-1612815154858-60aa4c59eaa6?auto=format&fit=crop&w=900&q=85',
            'router': 'https://images.unsplash.com/photo-1606904825846-647eb07f5be2?auto=format&fit=crop&w=900&q=85',
        }
        for product in Product.query.all():
            if product.image and (product.image.endswith('.svg') or product.image == 'default.png'):
                key = (product.category + ' ' + product.name).lower()
                for term, photo in photo_map.items():
                    if term in key:
                        product.image = photo
                        break
        db.session.commit()

@app.context_processor
def inject_globals(): return {'now_year': datetime.utcnow().year}

@app.route('/health')
def health(): return {'status':'ok'}, 200

@app.route('/')
def storefront():
    products = Product.query.order_by(Product.created_at.desc()).all()
    categories = [row[0] for row in db.session.query(Product.category).distinct().order_by(Product.category).all()]
    return render_template('storefront.html', products=products, categories=categories)

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username','').strip()).first()
        if user and user.check_password(request.form.get('password','')):
            session.clear(); session['user_id']=user.id; session['username']=user.username; session['role']=user.role
            dest=request.args.get('next','')
            return redirect(dest if dest.startswith('/') and not dest.startswith('//') else url_for('dashboard'))
        flash('Username or password is incorrect.','danger')
    return render_template('login.html')

@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('storefront'))

@app.route('/dashboard')
@login_required
def dashboard():
    products=Product.query.order_by(Product.name).all(); sales=Sale.query.order_by(Sale.date.desc()).limit(8).all()
    purchases=Purchase.query.order_by(Purchase.date.desc()).limit(5).all()
    return render_template('dashboard.html', total_products=Product.query.count(), total_customers=Customer.query.count(), total_sales_count=Sale.query.count(), total_purchases_count=Purchase.query.count(), total_revenue=sum(s.total_price for s in Sale.query.all()), total_purchase_cost=sum(p.total_cost for p in Purchase.query.all()), recent_sales=sales, recent_purchases=purchases, low_stock_products=Product.query.filter(Product.stock<=5).all())

@app.route('/products')
@login_required
def products():
    q=request.args.get('q','').strip(); query=Product.query
    if q: query=query.filter(Product.name.ilike(f'%{q}%') | Product.category.ilike(f'%{q}%'))
    return render_template('products.html', products=query.order_by(Product.name).all(), q=q)

@app.route('/add_product', methods=['GET','POST'])
@login_required
def add_product():
    if request.method=='POST':
        try:
            name=request.form.get('name','').strip(); price=float(request.form.get('price',0)); cost=float(request.form.get('cost_price',0)); stock=int(request.form.get('stock',0))
            if not name or price<0 or cost<0 or stock<0: raise ValueError()
        except ValueError:
            flash('Please enter valid product details and non-negative values.','danger'); return redirect(url_for('add_product'))
        product=Product(name=name,category=request.form.get('category','Other').strip() or 'Other',price=price,cost_price=cost,stock=stock,image=image_value(request.files.get('image')),description=request.form.get('description','').strip())
        db.session.add(product); db.session.commit(); flash('Product added successfully.','success'); return redirect(url_for('products'))
    return render_template('product_form.html', product=None, page_title='Add Product')

@app.route('/edit_product/<int:product_id>', methods=['GET','POST'])
@login_required
def edit_product(product_id):
    product=Product.query.get_or_404(product_id)
    if request.method=='POST':
        try:
            price=float(request.form.get('price',0)); cost=float(request.form.get('cost_price',0)); stock=int(request.form.get('stock',0)); name=request.form.get('name','').strip()
            if not name or min(price,cost,stock)<0: raise ValueError()
        except ValueError:
            flash('Please enter valid product details.','danger'); return redirect(url_for('edit_product',product_id=product.id))
        product.name=name; product.category=request.form.get('category','Other').strip() or 'Other'; product.price=price; product.cost_price=cost; product.stock=stock; product.description=request.form.get('description','').strip()
        product.image=image_value(request.files.get('image'), product.image)
        db.session.commit(); flash('Product updated successfully.','success'); return redirect(url_for('products'))
    return render_template('product_form.html', product=product, page_title='Edit Product')

@app.route('/delete_product/<int:product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    product=Product.query.get_or_404(product_id)
    if product.sales or product.purchases:
        flash('This product has transaction history and cannot be deleted. You can set stock to 0 instead.','warning')
    else:
        db.session.delete(product); db.session.commit(); flash('Product deleted.','success')
    return redirect(url_for('products'))

@app.route('/update_stock/<int:product_id>', methods=['POST'])
@login_required
def update_stock(product_id):
    product=Product.query.get_or_404(product_id)
    try:
        stock=int(request.form.get('stock',''))
        if stock<0: raise ValueError()
        product.stock=stock; db.session.commit(); flash('Stock updated.','success')
    except ValueError: flash('Stock must be zero or more.','danger')
    return redirect(url_for('products'))

@app.route('/new_sale', methods=['GET','POST'])
@login_required
def new_sale():
    products=Product.query.filter(Product.stock>0).order_by(Product.name).all(); customers=Customer.query.order_by(Customer.name).all()
    if request.method=='POST':
        try: product_id=int(request.form['product_id']); customer_id=int(request.form['customer_id']); quantity=int(request.form['quantity'])
        except (ValueError,KeyError): flash('Please enter valid sale details.','danger'); return redirect(url_for('new_sale'))
        product=Product.query.get_or_404(product_id); customer=Customer.query.get_or_404(customer_id)
        if quantity<1: flash('Quantity must be at least 1.','danger'); return redirect(url_for('new_sale'))
        if product.stock<quantity: flash(f'Insufficient stock: only {product.stock} available.','danger'); return redirect(url_for('new_sale'))
        sale=Sale(product=product,customer=customer,quantity=quantity,unit_price=product.price,total_price=product.price*quantity,source='Admin')
        product.stock-=quantity; db.session.add(sale); db.session.commit(); flash('Sale recorded and stock deducted.','success'); return redirect(url_for('invoice',sale_id=sale.id))
    return render_template('new_sale.html',products=products,customers=customers)

@app.route('/checkout', methods=['POST'])
def checkout():
    try: product_id=int(request.form['product_id']); quantity=int(request.form['quantity'])
    except (ValueError,KeyError): flash('Please select a valid product and quantity.','danger'); return redirect(url_for('storefront'))
    name=request.form.get('name','').strip(); phone=request.form.get('phone','').strip(); email=request.form.get('email','').strip()
    product=Product.query.get_or_404(product_id)
    if not name or not phone or quantity<1 or product.stock<quantity:
        flash('Please enter your name and phone, and choose a quantity currently in stock.','danger'); return redirect(url_for('storefront'))
    customer=Customer.query.filter_by(phone=phone).first()
    if customer is None:
        customer=Customer(name=name,phone=phone,email=email); db.session.add(customer); db.session.flush()
    else:
        customer.name=name; customer.email=email or customer.email
    sale=Sale(product=product,customer=customer,quantity=quantity,unit_price=product.price,total_price=product.price*quantity,source='Online Store')
    product.stock-=quantity; db.session.add(sale); db.session.commit(); return render_template('order_success.html',sale=sale)

@app.route('/purchases', methods=['GET','POST'])
@login_required
def purchases():
    products=Product.query.order_by(Product.name).all(); suppliers=Supplier.query.order_by(Supplier.name).all()
    if request.method=='POST':
        try: product=Product.query.get_or_404(int(request.form['product_id'])); qty=int(request.form['quantity']); unit=float(request.form['unit_cost']); supplier_id=request.form.get('supplier_id') or None
        except (ValueError,KeyError): flash('Enter valid purchase details.','danger'); return redirect(url_for('purchases'))
        if qty<1 or unit<0: flash('Quantity must be at least 1 and cost cannot be negative.','danger'); return redirect(url_for('purchases'))
        supplier=Supplier.query.get(int(supplier_id)) if supplier_id else None
        purchase=Purchase(product=product,supplier=supplier,quantity=qty,unit_cost=unit,total_cost=qty*unit,invoice_no=request.form.get('invoice_no','').strip())
        product.stock+=qty; product.cost_price=unit; db.session.add(purchase); db.session.commit(); flash('Purchase saved and stock increased.','success'); return redirect(url_for('purchases'))
    rows=Purchase.query.order_by(Purchase.date.desc()).all()
    return render_template('purchases.html',products=products,suppliers=suppliers,purchases=rows)

@app.route('/suppliers', methods=['GET','POST'])
@login_required
def suppliers():
    if request.method=='POST':
        name=request.form.get('name','').strip()
        if not name: flash('Supplier name is required.','danger')
        else: db.session.add(Supplier(name=name,phone=request.form.get('phone','').strip(),email=request.form.get('email','').strip(),address=request.form.get('address','').strip())); db.session.commit(); flash('Supplier added.','success')
        return redirect(url_for('suppliers'))
    return render_template('suppliers.html',suppliers=Supplier.query.order_by(Supplier.name).all())

@app.route('/customers', methods=['GET','POST'])
@login_required
def customers():
    if request.method=='POST':
        name=request.form.get('name','').strip(); phone=request.form.get('phone','').strip()
        if not name or not phone: flash('Customer name and phone are required.','danger')
        else: db.session.add(Customer(name=name,email=request.form.get('email','').strip(),phone=phone,address=request.form.get('address','').strip())); db.session.commit(); flash('Customer added.','success')
        return redirect(url_for('customers'))
    return render_template('customers.html',customers=Customer.query.order_by(Customer.name).all())

@app.route('/history')
@login_required
def history(): return render_template('history.html', sales=Sale.query.order_by(Sale.date.desc()).all())

@app.route('/reports')
@login_required
def reports():
    sales=Sale.query.all(); purchases=Purchase.query.all(); products=Product.query.order_by(Product.name).all()
    return render_template('reports.html', total_revenue=sum(s.total_price for s in sales), total_items_sold=sum(s.quantity for s in sales), total_purchase_cost=sum(p.total_cost for p in purchases), total_items_purchased=sum(p.quantity for p in purchases), products=products)

@app.route('/invoice/<int:sale_id>')
@login_required
def invoice(sale_id): return render_template('invoice.html', sale=Sale.query.get_or_404(sale_id))

with app.app_context():
    init_db()
