INSERT INTO users(email,password,name,role) VALUES
('alex@example.com','student','Alex Customer','customer'),
('jamie@example.com','student','Jamie Customer','customer'),
('fulfill@example.com','staff','Finley Fulfillment','fulfillment'),
('inventory@example.com','inventory','Indigo Inventory','inventory'),
('support@example.com','support','Sam Support','support'),
('admin@example.com','admin','Avery Admin','admin');
INSERT INTO addresses(user_id,label,line1,city,state,zip,tax_rate) VALUES
(1,'Home','12 Campus Way','Statesboro','GA','30458',.07),(2,'Home','88 River Rd','Savannah','GA','31419',.07);
INSERT INTO products(sku,name,category,description,price,active,final_sale) VALUES
('EL-100','Wireless Keyboard','electronics','Compact wireless keyboard',49.99,1,0),
('EL-200','USB-C Dock','electronics','Multiport dock',89.50,1,0),
('AP-100','Campus Hoodie','apparel','Unisex campus hoodie',42.00,1,0),
('AP-200','Clearance Tee','apparel','Final-sale tee',12.00,1,1),
('SU-100','Notebook Pack','supplies','Five ruled notebooks',8.75,1,0);
INSERT INTO warehouses(code,name,region,priority) VALUES('STB','Statesboro DC','SOUTHEAST',2),('SAV','Savannah DC','COASTAL',1);
INSERT INTO inventory(warehouse_id,product_id,on_hand,reserved) VALUES
(1,1,3,0),(2,1,9,0),(1,2,2,0),(2,2,3,0),(1,3,8,0),(2,3,12,0),(1,4,20,0),(2,4,5,0),(1,5,50,0),(2,5,50,0);
INSERT INTO promotions(code,kind,value,min_subtotal,category,stackable,start_at,end_at,active) VALUES
('SAVE10','percent',10,25,NULL,0,'2026-01-01','2027-01-01',1),
('APPAREL5','percent',5,20,'apparel',1,'2026-01-01','2027-01-01',1),
('TAKE5','fixed',5,0,NULL,0,'2026-01-01','2027-01-01',1),
('FREESHIP','shipping',100,40,NULL,0,'2026-01-01','2027-01-01',1);
