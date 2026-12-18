"""Initial normalized retail schema (auth is introduced by 0002)."""
from alembic import op
import sqlalchemy as sa
revision='0001_initial'; down_revision=None; branch_labels=None; depends_on=None
def upgrade():
    # Frozen snapshot: later columns and tables belong to their own revisions,
    # so this must not be derived from the current models.
    op.create_table('suppliers',sa.Column('supplier_id',sa.String(20),primary_key=True),sa.Column('supplier_name',sa.String(150),nullable=False),sa.Column('lead_time_days',sa.Integer(),nullable=False),sa.Column('reliability',sa.Float(),nullable=False))
    op.create_table('products',sa.Column('product_id',sa.String(20),primary_key=True),sa.Column('product_name',sa.String(200),nullable=False),sa.Column('category',sa.String(80),nullable=False),sa.Column('unit_price',sa.Float(),nullable=False),sa.Column('supplier_id',sa.String(20),sa.ForeignKey('suppliers.supplier_id'),nullable=False),sa.Column('lead_time_days',sa.Integer(),nullable=False),sa.Column('reorder_threshold',sa.Integer(),nullable=False),sa.Column('status',sa.String(20),nullable=False))
    op.create_index('ix_products_category','products',['category']);op.create_index('ix_products_supplier_id','products',['supplier_id'])
    op.create_table('sales',sa.Column('transaction_id',sa.String(40),primary_key=True),sa.Column('product_id',sa.String(20),sa.ForeignKey('products.product_id'),nullable=False),sa.Column('quantity_sold',sa.Integer(),nullable=False),sa.Column('transaction_date',sa.Date(),nullable=False),sa.Column('revenue',sa.Float(),nullable=False))
    op.create_index('ix_sales_product_id','sales',['product_id']);op.create_index('ix_sales_transaction_date','sales',['transaction_date']);op.create_index('ix_sales_product_date','sales',['product_id','transaction_date'])
    op.create_table('inventory',sa.Column('product_id',sa.String(20),sa.ForeignKey('products.product_id'),primary_key=True),sa.Column('available_stock',sa.Integer(),nullable=False),sa.Column('reserved_stock',sa.Integer(),nullable=False),sa.Column('updated_at',sa.DateTime(),nullable=False,server_default=sa.func.now()))
    op.create_table('pipeline_runs',sa.Column('run_id',sa.Integer(),primary_key=True,autoincrement=True),sa.Column('status',sa.String(20),nullable=False),sa.Column('records_processed',sa.Integer(),nullable=False),sa.Column('rejected',sa.Integer(),nullable=False),sa.Column('duration_ms',sa.Float(),nullable=False),sa.Column('started_at',sa.DateTime(),nullable=False,server_default=sa.func.now()))
    op.create_table('ingestion_history',sa.Column('ingestion_id',sa.Integer(),primary_key=True,autoincrement=True),sa.Column('dataset',sa.String(30),nullable=False),sa.Column('filename',sa.String(255),nullable=False),sa.Column('accepted',sa.Integer(),nullable=False),sa.Column('rejected',sa.Integer(),nullable=False),sa.Column('duplicates',sa.Integer(),nullable=False),sa.Column('details',sa.Text(),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False,server_default=sa.func.now()))
    op.create_table('replenishment_recommendations',sa.Column('recommendation_id',sa.Integer(),primary_key=True,autoincrement=True),sa.Column('product_id',sa.String(20),sa.ForeignKey('products.product_id'),nullable=False),sa.Column('recommended_quantity',sa.Integer(),nullable=False),sa.Column('risk_level',sa.String(30),nullable=False),sa.Column('status',sa.String(20),nullable=False),sa.Column('reason',sa.Text(),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False,server_default=sa.func.now()))
    op.create_index('ix_replenishment_recommendations_product_id','replenishment_recommendations',['product_id'])
def downgrade():
    raise RuntimeError('The initial retail schema is a protected baseline; restore from a verified backup instead of dropping data.')
