import os, uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, jsonify
from db import get_db, close_db, init_db
from auth import login_required, roles_required
from domain import product_orderable, price_cart, allocate_inventory, valid_next
from integrations import PaymentGateway, CarrierGateway

app=Flask(__name__)
app.secret_key='qa-course-secret'
app.config['APP_NAME']='ShopRight 2.0 - Retail & Fulfillment'
app.teardown_appcontext(close_db)
payments=PaymentGateway(); carrier=CarrierGateway()


def now(): return datetime.utcnow().isoformat(timespec='seconds')
def audit(db, action, obj_type, obj_id, details=''):
    db.execute('INSERT INTO audit_log(actor_user_id,action,object_type,object_id,details,created_at,correlation_id) VALUES(?,?,?,?,?,?,?)',
               (session.get('user_id'),action,obj_type,str(obj_id),details,now(),request.headers.get('X-Correlation-ID','web')))

def ensure_cart(db, uid):
    row=db.execute('SELECT * FROM carts WHERE user_id=?',(uid,)).fetchone()
    if not row:
        db.execute('INSERT INTO carts(user_id,updated_at) VALUES(?,?)',(uid,now())); db.commit()
        row=db.execute('SELECT * FROM carts WHERE user_id=?',(uid,)).fetchone()
    return row

@app.before_request
def bootstrap():
    if not os.path.exists(os.path.join(os.path.dirname(__file__), 'app.db')):
        init_db()

@app.context_processor
def inject(): return {'app_name':app.config['APP_NAME'],'session':session}

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        u=get_db().execute('SELECT * FROM users WHERE lower(email)=lower(?) AND password=? AND active=1',(request.form.get('email',''),request.form.get('password',''))).fetchone()
        if u:
            session.update(user_id=u['id'],name=u['name'],role=u['role']); return redirect(url_for('catalog'))
        flash('Invalid credentials','error')
    return render_template('login.html',title='Login')

@app.get('/logout')
def logout(): session.clear(); return redirect(url_for('login'))

@app.get('/')
def catalog():
    db=get_db(); q=request.args.get('q',''); category=request.args.get('category','')
    sql='SELECT p.*,COALESCE(SUM(i.on_hand-i.reserved),0) available FROM products p LEFT JOIN inventory i ON i.product_id=p.id WHERE p.active=1 AND (p.name LIKE ? OR p.sku LIKE ?)'
    params=[f'%{q}%',f'%{q}%']
    if category: sql+=' AND p.category=?'; params.append(category)
    sql+=' GROUP BY p.id ORDER BY p.name LIMIT 100'
    rows=db.execute(sql,params).fetchall()
    cats=db.execute('SELECT DISTINCT category FROM products WHERE active=1 ORDER BY category').fetchall()
    return render_template('catalog.html',products=rows,categories=cats,q=q,category=category,title='Catalog')

@app.get('/product/<int:pid>')
def product(pid):
    db=get_db(); p=db.execute('SELECT * FROM products WHERE id=? AND active=1',(pid,)).fetchone()
    if not p: abort(404)
    inv=db.execute('SELECT w.code,w.region,i.on_hand,i.reserved FROM inventory i JOIN warehouses w ON w.id=i.warehouse_id WHERE i.product_id=?',(pid,)).fetchall()
    return render_template('product.html',p=p,inv=inv,available=product_orderable(db,pid),title=p['name'])

@app.route('/cart',methods=['GET'])
@login_required
def cart():
    db=get_db(); c=ensure_cart(db,session['user_id'])
    rows=db.execute('SELECT ci.*,p.name,p.sku,p.price,p.category FROM cart_items ci JOIN products p ON p.id=ci.product_id WHERE ci.cart_id=?',(c['id'],)).fetchall()
    addresses=db.execute('SELECT * FROM addresses WHERE user_id=? ORDER BY id',(session['user_id'],)).fetchall()
    subtotal=sum(r['price']*r['qty'] for r in rows)
    return render_template('cart.html',rows=rows,addresses=addresses,subtotal=subtotal,title='Cart')

@app.post('/cart/add/<int:pid>')
@login_required
def cart_add(pid):
    qty=int(request.form.get('qty','1')); db=get_db(); c=ensure_cart(db,session['user_id'])
    row=db.execute('SELECT * FROM cart_items WHERE cart_id=? AND product_id=?',(c['id'],pid)).fetchone()
    if row: db.execute('UPDATE cart_items SET qty=qty+? WHERE id=?',(qty,row['id']))
    else: db.execute('INSERT INTO cart_items(cart_id,product_id,qty) VALUES(?,?,?)',(c['id'],pid,qty))
    db.execute('UPDATE carts SET updated_at=? WHERE id=?',(now(),c['id'])); db.commit()
    return redirect(url_for('cart'))

@app.post('/cart/item/<int:item_id>')
@login_required
def cart_update(item_id):
    db=get_db(); qty=int(request.form.get('qty','1'))
    db.execute('UPDATE cart_items SET qty=? WHERE id=?',(qty,item_id)); db.commit(); return redirect(url_for('cart'))

@app.post('/checkout')
@login_required
def checkout():
    db=get_db(); uid=session['user_id']; address_id=int(request.form['address_id']); shipping=request.form.get('shipping','STANDARD')
    addr=db.execute('SELECT * FROM addresses WHERE id=? AND user_id=?',(address_id,uid)).fetchone()
    if not addr: abort(400)
    quote=price_cart(db,uid,request.form.get('promos',''),shipping,addr['tax_rate'])
    if not quote['rows']: flash('Cart is empty','error'); return redirect(url_for('cart'))
    key=request.form.get('idempotency_key') or str(uuid.uuid4())
    existing=db.execute('SELECT order_id FROM idempotency_keys WHERE user_id=? AND key=?',(uid,key)).fetchone()
    if existing: return redirect(url_for('order_detail',oid=existing['order_id']))
    auth=payments.authorize(quote['total'],request.form.get('payment_token','ok'))
    if auth['status']=='DECLINED': flash('Payment declined','error'); return redirect(url_for('cart'))
    order_no='SR-'+datetime.utcnow().strftime('%Y%m%d%H%M%S')+'-'+str(uid)
    cur=db.execute('INSERT INTO orders(order_number,user_id,address_id,status,shipping_method,subtotal,discount,tax,shipping,total,created_at,version) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)',
                   (order_no,uid,address_id,'PAID',shipping,quote['subtotal'],quote['discount'],quote['tax'],quote['shipping'],quote['total'],now()))
    oid=cur.lastrowid
    db.execute('INSERT INTO payments(order_id,gateway_ref,status,amount,created_at) VALUES(?,?,?,?,?)',(oid,auth.get('reference'),auth['status'],quote['total'],now()))
    created=[]
    for r in quote['rows']:
        c=db.execute('INSERT INTO order_items(order_id,product_id,sku,name,unit_price,qty) VALUES(?,?,?,?,?,?)',(oid,r['id'],r['sku'],r['name'],r['price'],r['qty']))
        created.append({'id':c.lastrowid,'product_id':r['id'],'qty':r['qty']})
    try:
        alloc=allocate_inventory(db,created)
        db.executemany('INSERT INTO allocations(order_item_id,warehouse_id,qty,status,updated_at) VALUES(?,?,?,?,?)',alloc)
    except ValueError:
        db.rollback(); flash('Insufficient inventory','error'); return redirect(url_for('cart'))
    db.execute('INSERT INTO idempotency_keys(user_id,key,order_id,created_at) VALUES(?,?,?,?)',(uid,key,oid,now()))
    c=ensure_cart(db,uid); db.execute('DELETE FROM cart_items WHERE cart_id=?',(c['id'],)); audit(db,'CREATE_ORDER','order',oid); db.commit()
    return redirect(url_for('order_detail',oid=oid))

@app.get('/orders')
@login_required
def orders():
    rows=get_db().execute('SELECT * FROM orders WHERE user_id=? ORDER BY id DESC',(session['user_id'],)).fetchall()
    return render_template('orders.html',orders=rows,title='Orders')

@app.get('/orders/<int:oid>')
@login_required
def order_detail(oid):
    db=get_db(); o=db.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
    if not o: abort(404)
    items=db.execute('SELECT * FROM order_items WHERE order_id=?',(oid,)).fetchall()
    shipments=db.execute('SELECT s.*,w.code FROM shipments s JOIN warehouses w ON w.id=s.warehouse_id WHERE s.order_id=?',(oid,)).fetchall()
    returns=db.execute('SELECT * FROM returns WHERE order_id=? ORDER BY id DESC',(oid,)).fetchall()
    return render_template('order_detail.html',o=o,items=items,shipments=shipments,returns=returns,title=o['order_number'])

@app.post('/orders/<int:oid>/cancel')
@login_required
def cancel_order(oid):
    db=get_db(); o=db.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
    if not o: abort(404)
    db.execute("UPDATE orders SET status='CANCELLED',version=version+1 WHERE id=?",(oid,))
    db.execute("UPDATE inventory SET on_hand=on_hand+(SELECT COALESCE(SUM(a.qty),0) FROM allocations a JOIN order_items oi ON oi.id=a.order_item_id WHERE oi.order_id=? AND a.warehouse_id=inventory.warehouse_id AND oi.product_id=inventory.product_id)",(oid,))
    audit(db,'CANCEL_ORDER','order',oid); db.commit(); return redirect(url_for('order_detail',oid=oid))

@app.post('/orders/<int:oid>/returns')
@login_required
def create_return(oid):
    db=get_db(); cur=db.execute('INSERT INTO returns(order_id,user_id,status,reason,requested_at) VALUES(?,?,?,?,?)',(oid,session['user_id'],'REQUESTED',request.form.get('reason',''),now()))
    rid=cur.lastrowid
    for item_id in request.form.getlist('item_id'):
        qty=int(request.form.get(f'qty_{item_id}','1')); db.execute('INSERT INTO return_items(return_id,order_item_id,qty,disposition) VALUES(?,?,?,?)',(rid,int(item_id),qty,'PENDING'))
    audit(db,'REQUEST_RETURN','return',rid); db.commit(); return redirect(url_for('order_detail',oid=oid))

@app.get('/ops/orders')
@roles_required('fulfillment','support','admin')
def ops_orders():
    db=get_db(); rows=db.execute('SELECT o.*,u.email FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC LIMIT 200').fetchall()
    return render_template('ops_orders.html',orders=rows,title='Operations')

@app.post('/ops/allocation/<int:aid>/status')
@roles_required('fulfillment','admin')
def allocation_status(aid):
    db=get_db(); a=db.execute('SELECT * FROM allocations WHERE id=?',(aid,)).fetchone()
    if not a: abort(404)
    new=request.form['status']
    if valid_next(a['status'],new): db.execute('UPDATE allocations SET status=?,updated_at=? WHERE id=?',(new,now(),aid))
    db.commit(); return redirect(request.referrer or url_for('ops_orders'))

@app.post('/ops/orders/<int:oid>/ship')
@roles_required('fulfillment','admin')
def ship_order(oid):
    db=get_db(); w=int(request.form.get('warehouse_id','1')); result=carrier.create_shipment(oid,w)
    db.execute('INSERT INTO shipments(order_id,warehouse_id,carrier,tracking_number,status,created_at) VALUES(?,?,?,?,?,?)',(oid,w,result['carrier'],result['tracking'],'SHIPPED',now()))
    db.execute("UPDATE orders SET status='SHIPPED',version=version+1 WHERE id=?",(oid,)); audit(db,'SHIP_ORDER','order',oid,result['tracking']); db.commit(); return redirect(url_for('ops_orders'))

@app.post('/ops/shipments/<int:sid>/deliver')
@roles_required('fulfillment','admin')
def deliver_shipment(sid):
    db=get_db(); s=db.execute('SELECT * FROM shipments WHERE id=?',(sid,)).fetchone()
    db.execute("UPDATE shipments SET status='DELIVERED',delivered_at=? WHERE id=?",(now(),sid))
    db.execute("UPDATE orders SET status='DELIVERED',delivered_at=? WHERE id=?",(now(),s['order_id']))
    db.commit(); return redirect(url_for('ops_orders'))

@app.get('/inventory')
@roles_required('inventory','admin')
def inventory():
    rows=get_db().execute('SELECT i.*,p.sku,p.name,w.code FROM inventory i JOIN products p ON p.id=i.product_id JOIN warehouses w ON w.id=i.warehouse_id ORDER BY w.code,p.sku').fetchall()
    return render_template('inventory.html',rows=rows,title='Inventory')

@app.post('/inventory/<int:iid>/adjust')
@roles_required('inventory','admin')
def inventory_adjust(iid):
    db=get_db(); delta=int(request.form.get('delta','0')); reason=request.form.get('reason','')
    row=db.execute('SELECT * FROM inventory WHERE id=?',(iid,)).fetchone(); db.execute('UPDATE inventory SET on_hand=on_hand+? WHERE id=?',(delta,iid))
    db.execute('INSERT INTO inventory_transactions(product_id,warehouse_id,delta,reason,actor_user_id,created_at) VALUES(?,?,?,?,?,?)',(row['product_id'],row['warehouse_id'],delta,reason,session['user_id'],now())); db.commit(); return redirect(url_for('inventory'))

@app.get('/support/returns')
@roles_required('support','admin')
def support_returns():
    rows=get_db().execute('SELECT r.*,o.order_number,u.email FROM returns r JOIN orders o ON o.id=r.order_id JOIN users u ON u.id=r.user_id ORDER BY r.id DESC').fetchall()
    return render_template('returns.html',rows=rows,title='Returns')

@app.post('/support/returns/<int:rid>/decision')
@roles_required('support','admin')
def return_decision(rid):
    db=get_db(); status=request.form.get('status','APPROVED'); db.execute('UPDATE returns SET status=?,decided_at=? WHERE id=?',(status,now(),rid))
    if status=='RECEIVED':
        r=db.execute('SELECT r.*,o.total FROM returns r JOIN orders o ON o.id=r.order_id WHERE r.id=?',(rid,)).fetchone()
        amount=float(request.form.get('refund',r['total'])); db.execute('INSERT INTO refunds(order_id,return_id,amount,status,created_at) VALUES(?,?,?,?,?)',(r['order_id'],rid,amount,'REFUNDED',now()))
    db.commit(); return redirect(url_for('support_returns'))

@app.get('/admin/dashboard')
@roles_required('admin')
def admin_dashboard():
    db=get_db(); metrics={
      'orders':db.execute('SELECT COUNT(*) c FROM orders').fetchone()['c'],
      'revenue':db.execute("SELECT COALESCE(SUM(total),0) s FROM orders WHERE status!='CANCELLED'").fetchone()['s'],
      'refunds':db.execute('SELECT COALESCE(SUM(amount),0) s FROM refunds').fetchone()['s'],
      'negative_inventory':db.execute('SELECT COUNT(*) c FROM inventory WHERE on_hand-reserved<0').fetchone()['c']}
    audits=db.execute('SELECT a.*,u.email FROM audit_log a LEFT JOIN users u ON u.id=a.actor_user_id ORDER BY a.id DESC LIMIT 50').fetchall()
    return render_template('admin.html',metrics=metrics,audits=audits,title='Admin')

@app.get('/api/products/<int:pid>/availability')
def api_availability(pid):
    db=get_db(); p=db.execute('SELECT id,sku,name FROM products WHERE id=?',(pid,)).fetchone()
    if not p: return jsonify(error='not found'),404
    rows=db.execute('SELECT w.code,i.on_hand,i.reserved FROM inventory i JOIN warehouses w ON w.id=i.warehouse_id WHERE i.product_id=?',(pid,)).fetchall()
    return jsonify(product=dict(p),available=product_orderable(db,pid),warehouses=[dict(r) for r in rows])

@app.get('/api/orders/<int:oid>')
@login_required
def api_order(oid):
    db=get_db(); o=db.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
    if not o: return jsonify(error='not found'),404
    items=db.execute('SELECT sku,name,unit_price,qty FROM order_items WHERE order_id=?',(oid,)).fetchall()
    return jsonify(order=dict(o),items=[dict(x) for x in items])

@app.get('/api/admin/reconciliation')
@roles_required('admin')
def reconciliation():
    db=get_db(); issues=[]
    for o in db.execute('SELECT * FROM orders').fetchall():
        captured=db.execute("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE order_id=? AND status='APPROVED'",(o['id'],)).fetchone()['s']
        if round(captured,2)!=round(o['total'],2): issues.append({'order_id':o['id'],'type':'PAYMENT_TOTAL','expected':o['total'],'actual':captured})
    for i in db.execute('SELECT * FROM inventory').fetchall():
        if i['on_hand']-i['reserved']<0: issues.append({'inventory_id':i['id'],'type':'NEGATIVE_AVAILABLE'})
    return jsonify(issues=issues,count=len(issues))

if __name__=='__main__':
    with app.app_context(): init_db()
    app.run(debug=True)
