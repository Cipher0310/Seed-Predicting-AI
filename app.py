from flask import Flask, render_template, request, redirect, url_for, jsonify
import sqlite3
# Import SeedAI class and the datetime module
from ai_engine import SeedAI, predict_next_12_months
from datetime import datetime

app = Flask(__name__)
DB_PATH = "database.db"

# Initialize AI bot once at startup
ai_bot = SeedAI()

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def dashboard():
    conn = get_db_connection()
    
    # 1. Standard Stats
    revenue = conn.execute('SELECT SUM(sh.quantity * p.price) FROM sales_history sh JOIN products p ON sh.product_id = p.id').fetchone()[0] or 0
    orders = conn.execute('SELECT SUM(quantity) FROM sales_history').fetchone()[0] or 0
    inventory = conn.execute('SELECT SUM(stock) FROM products').fetchone()[0] or 0
    
    # 2. --- NEW: Intelligent Low Stock Alerts ---
    current_month = datetime.now().month
    all_products_full = conn.execute('SELECT id, name, stock FROM products').fetchall()
    
    low_stock_alerts = []
    for prod in all_products_full:
        # Ask AI for prediction for the CURRENT month only
        prediction_data = ai_bot.predict_with_reasoning(prod['name'], current_month)
        predicted_demand = prediction_data['Predicted_Sales']
        
        # THE CORE LOGIC: Is current stock less than predicted demand?
        if prod['stock'] < predicted_demand:
            low_stock_alerts.append({
                'name': prod['name'],
                'stock': prod['stock'],
                'predicted': predicted_demand,
                'shortfall': predicted_demand - prod['stock']
            })
            
    # Count total alerts
    low_stock_count = len(low_stock_alerts)
    # Sort alerts by biggest shortfall first so the most critical ones are on top
    low_stock_alerts.sort(key=lambda x: x['shortfall'], reverse=True)


    # 3. History Data & Dropdown List
    recent_data = conn.execute('SELECT date_sold, SUM(quantity) as qty FROM sales_history GROUP BY date_sold ORDER BY date_sold DESC LIMIT 30').fetchall()
    recent_data.reverse()
    history_labels = [row['date_sold'] for row in recent_data]
    history_values = [row['qty'] for row in recent_data]
    all_products_dropdown = conn.execute('SELECT id, name FROM products').fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                           revenue=revenue, 
                           orders=orders, 
                           inventory=inventory, 
                           low_stock_count=low_stock_count, # Updated count
                           history_labels=history_labels, 
                           history_values=history_values, 
                           low_stock_alerts=low_stock_alerts, # Pass the new alert list
                           all_products=all_products_dropdown)

# ... (Keep all other routes for inventory, api, etc. exactly the same) ...
@app.route('/inventory')
# ...

@app.route('/inventory')
def inventory():
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products').fetchall()
    conn.close()
    return render_template('inventory.html', products=products)

# --- ACTION ROUTES ---

@app.route('/add_product', methods=['POST'])
def add_product():
    name = request.form['name']
    category = request.form['category']
    price = request.form['price']
    stock = request.form['stock']
    
    conn = get_db_connection()
    conn.execute('INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)',
                 (name, category, price, stock))
    conn.commit()
    conn.close()
    return redirect(url_for('inventory'))

@app.route('/edit_product/<int:id>', methods=['POST'])
def edit_product(id):
    name = request.form['name']
    category = request.form['category']
    price = request.form['price']
    stock = request.form['stock']
    
    conn = get_db_connection()
    conn.execute('UPDATE products SET name = ?, category = ?, price = ?, stock = ? WHERE id = ?',
                 (name, category, price, stock, id))
    conn.commit()
    conn.close()
    return redirect(url_for('inventory'))

@app.route('/delete_product/<int:id>')
def delete_product(id):
    conn = get_db_connection()
    conn.execute('DELETE FROM products WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('inventory'))

@app.route('/api/predict/<int:product_id>')
def get_prediction(product_id):
    try:
        conn = get_db_connection()
        product = conn.execute('SELECT name, stock FROM products WHERE id = ?', (product_id,)).fetchone()
        conn.close()
        
        if not product:
            return jsonify({'error': 'Product not found'}), 404
            
        # Use the global ai_bot initialized above
        monthly_data = [ai_bot.predict_with_reasoning(product['name'], m) for m in range(1, 13)]
        
        return jsonify({
            'predictions': [d['Predicted_Sales'] for d in monthly_data],
            'reasoning': [d['Reasoning'] for d in monthly_data],
            'current_stock': product['stock']
        })
    except Exception as e:
        print(f"API Error: {e}") # This will show you errors in the terminal
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True)