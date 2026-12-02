InventoryShop feature set
- Public electronics storefront with product photos and order request form
- Staff login and dashboard
- Product create, edit, delete (blocked when transaction history exists), photo upload, price/cost/stock editing
- Sales records with stock deduction and printable invoice
- Purchase / stock-in records with supplier and invoice reference; stock increases automatically
- Customer and supplier directories
- Sales history and inventory/purchase reports
- Low-stock alerts and /health endpoint

Important: payment gateway is not integrated. Use SECRET_KEY and INITIAL_ADMIN_PASSWORD environment variables before production. DATABASE_URL can point to PostgreSQL/RDS; default database is SQLite.
