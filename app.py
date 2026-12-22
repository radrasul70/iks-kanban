import os
from typing import Optional
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import uuid
from sqlalchemy import create_engine, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, Date, UniqueConstraint, or_
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker, scoped_session

APP_SECRET = os.environ.get('APP_SECRET_KEY', 'CHANGE-THIS-SECRET-BEFORE-DEPLOYMENT')
METAL_STAGES = ['برشکاری','سختکاری','شات بلاست','آبکاری','رنگ','تنش گیری','مونتاژ']
PLASTIC_STAGES = ['تزریق پلاستیک','پلیسه گیری','تزریق و پلیسه گیری']
ALL_STAGES = METAL_STAGES + PLASTIC_STAGES
PART_UNITS = ['عدد','کیلوگرم','گرم','تن','متر','سانتی‌متر','میلی‌متر','مترمربع','مترمکعب','لیتر','میلی‌لیتر','بسته','کارتن','رول','شاخه','حلقه','جفت','دست','ست']
DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///seatbelt_demo_v0_7.db')
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)
app = Flask(__name__)
app.secret_key = APP_SECRET
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # maximum request size for contractor image attachments


def _format_fa_number(value):
    """Format numeric display values with thousands separators and no trailing .0."""
    if value is None:
        return '—'
    try:
        if isinstance(value, bool):
            return str(value)
        number = float(str(value).replace(',', '').strip())
        if not (number == number and abs(number) != float('inf')):
            return str(value)
        if abs(number - round(number)) < 1e-9:
            rendered = f'{int(round(number)):,}'
        else:
            rendered = f'{number:,.3f}'.rstrip('0').rstrip('.')
        return rendered
    except (ValueError, TypeError):
        return str(value)

app.jinja_env.filters['fa_number'] = _format_fa_number

class Base(DeclarativeBase): pass
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}, pool_pre_ping=True)
DB = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False))

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(40), default='commerce', nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    first_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    personnel_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    job_title: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

class Part(Base):
    __tablename__ = 'parts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default='پیمانکاری فلزی', nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default='عدد', nullable=False)
    stage1_cutting: Mapped[bool] = mapped_column(Boolean, default=False)
    stage_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    stage_sequence: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class PersonalCategory(Base):
    __tablename__ = 'personal_categories'
    __table_args__ = (UniqueConstraint('user_id', 'name', name='uq_personal_category_user_name'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)

class PersonalPart(Base):
    __tablename__ = 'personal_parts'
    __table_args__ = (UniqueConstraint('user_id', 'part_id', name='uq_personal_part_user_part'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey('personal_categories.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    part = relationship('Part')
    category = relationship('PersonalCategory')

class Contractor(Base):
    __tablename__ = 'contractors'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), default='')
    phone: Mapped[str] = mapped_column(String(80), default='')
    fixed_phone: Mapped[str] = mapped_column(String(80), default='')
    address: Mapped[str] = mapped_column(Text, default='')
    activities: Mapped[str] = mapped_column(Text, default='')
    national_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    contractor_code: Mapped[Optional[str]] = mapped_column(String(40), unique=True, nullable=True)
    supplier_type: Mapped[str] = mapped_column(String(60), default='پیمانکاری', nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class ContractorAttachment(Base):
    __tablename__ = 'contractor_attachments'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    contractor_id: Mapped[int] = mapped_column(ForeignKey('contractors.id'), nullable=False)
    attachment_name: Mapped[str] = mapped_column(String(160), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Stage(Base):
    __tablename__ = 'stages'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, default=1)
    group_name: Mapped[str] = mapped_column(String(40), default='فلزی')
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class RouteStep(Base):
    __tablename__ = 'route_steps'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    final_part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    stage_id: Mapped[int] = mapped_column(ForeignKey('stages.id'), nullable=False)
    input_part_id: Mapped[Optional[int]] = mapped_column(ForeignKey('parts.id'), nullable=True)
    sequence: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    route_name: Mapped[str] = mapped_column(String(120), default='مسیر اصلی', nullable=False)
    quantity_per_output: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    net_weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gross_weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    final_part = relationship('Part', foreign_keys=[final_part_id])
    stage = relationship('Stage', foreign_keys=[stage_id])
    input_part = relationship('Part', foreign_keys=[input_part_id])

class AuditLog(Base):
    __tablename__ = 'audit_logs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), default='system')
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AppSetting(Base):
    __tablename__ = 'app_settings'
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default='')


class FiscalYear(Base):
    __tablename__ = 'fiscal_years'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    start_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    end_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)

class Contract(Base):
    __tablename__ = 'contracts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    contract_no: Mapped[Optional[str]] = mapped_column(String(100), unique=True, nullable=True)
    contractor_id: Mapped[int] = mapped_column(ForeignKey('contractors.id'), nullable=False)
    start_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    end_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    contractor = relationship('Contractor')
    lines = relationship('ContractLine', back_populates='contract', cascade='all, delete-orphan')

class ContractLine(Base):
    __tablename__ = 'contract_lines'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey('contracts.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    share_percent: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    unit_price: Mapped[Optional[float]] = mapped_column(Float)
    contract = relationship('Contract', back_populates='lines')
    part = relationship('Part')

class Supplier(Base):
    __tablename__ = 'suppliers'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), default='')
    phone: Mapped[str] = mapped_column(String(80), default='')
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text)

class PurchaseOrder(Base):
    __tablename__ = 'purchase_orders'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_no: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey('suppliers.id'), nullable=False)
    order_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    due_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default='ثبت‌شده')
    notes: Mapped[Optional[str]] = mapped_column(Text)
    supplier = relationship('Supplier')

class ProductionOrder(Base):
    __tablename__ = 'production_orders'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_no: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    due_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default='پیش‌نویس')
    approved_by: Mapped[Optional[str]] = mapped_column(String(80))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    part = relationship('Part')

class ProductionPlan(Base):
    __tablename__ = 'production_plans'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default='پیش‌نویس')
    created_by: Mapped[str] = mapped_column(String(80), default='')
    part = relationship('Part')
    weeks = relationship('PlanWeek', back_populates='plan', cascade='all, delete-orphan')

class PlanWeek(Base):
    __tablename__ = 'plan_weeks'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey('production_plans.id'), nullable=False)
    week_no: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    due_date: Mapped[Optional[datetime]] = mapped_column(Date, nullable=True)
    plan = relationship('ProductionPlan', back_populates='weeks')

class MRPProgram(Base):
    __tablename__ = 'mrp_programs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    start_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    end_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    program_type: Mapped[str] = mapped_column(String(40), default='قطعی', nullable=False)
    horizon_weeks: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(80), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    items = relationship('MRPProgramItem', back_populates='program', cascade='all, delete-orphan')

class MRPProgramItem(Base):
    __tablename__ = 'mrp_program_items'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey('mrp_programs.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    weekly: Mapped[bool] = mapped_column(Boolean, default=False)
    program = relationship('MRPProgram', back_populates='items')
    part = relationship('Part')
    weeks = relationship('MRPProgramWeek', back_populates='item', cascade='all, delete-orphan')

class MRPProgramWeek(Base):
    __tablename__ = 'mrp_program_weeks'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey('mrp_program_items.id'), nullable=False)
    week_no: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    item = relationship('MRPProgramItem', back_populates='weeks')

class MRPProgramRevision(Base):
    __tablename__ = 'mrp_program_revisions'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey('mrp_programs.id'), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[str] = mapped_column(String(80), default='')
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class InventoryTransaction(Base):
    __tablename__ = 'inventory_transactions'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    txn_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'))
    location: Mapped[str] = mapped_column(String(100), nullable=False)
    txn_type: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    reference: Mapped[Optional[str]] = mapped_column(String(120))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    part = relationship('Part')
    contractor = relationship('Contractor')

class Receipt(Base):
    __tablename__ = 'receipts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    receipt_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'), nullable=True)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    document_no: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    counterparty_type: Mapped[str] = mapped_column(String(40), default='پیمانکار', nullable=False)
    counterparty_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    warehouse: Mapped[str] = mapped_column(String(100), default='انبار قطعات', nullable=False)
    destination_contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'), nullable=True)
    unit: Mapped[str] = mapped_column(String(30), default='عدد', nullable=False)
    document_type: Mapped[str] = mapped_column(String(80), default='خرید داخلی', nullable=False)
    contractor = relationship('Contractor', foreign_keys=[contractor_id])
    destination_contractor = relationship('Contractor', foreign_keys=[destination_contractor_id])
    part = relationship('Part')

class TransferDocument(Base):
    __tablename__ = 'transfer_documents'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    transfer_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    source_name: Mapped[str] = mapped_column(String(180), nullable=False)
    source_contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'))
    destination_name: Mapped[str] = mapped_column(String(180), nullable=False)
    destination_contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'))
    notes: Mapped[Optional[str]] = mapped_column(Text)

class TransferLine(Base):
    __tablename__ = 'transfer_lines'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('transfer_documents.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default='عدد', nullable=False)
    document_type: Mapped[str] = mapped_column(String(80), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    part = relationship('Part')

class InitialBalanceDocument(Base):
    __tablename__ = 'initial_balance_documents'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    document_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    location_name: Mapped[str] = mapped_column(String(180), nullable=False)
    contractor_id: Mapped[Optional[int]] = mapped_column(ForeignKey('contractors.id'))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    contractor = relationship('Contractor')

class InitialBalanceLine(Base):
    __tablename__ = 'initial_balance_lines'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('initial_balance_documents.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default='عدد', nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    part = relationship('Part')

class WeightHistory(Base):
    __tablename__ = 'weight_history'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    old_net: Mapped[Optional[float]] = mapped_column(Float)
    new_net: Mapped[Optional[float]] = mapped_column(Float)
    old_gross: Mapped[Optional[float]] = mapped_column(Float)
    new_gross: Mapped[Optional[float]] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(240), default='')
    part = relationship('Part')


class CompanyProduct(Base):
    __tablename__ = 'company_products'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default='محصول نهایی', nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    items = relationship('CompanyProductItem', back_populates='product', cascade='all, delete-orphan')

class CompanyProductItem(Base):
    __tablename__ = 'company_product_items'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('company_products.id'), nullable=False)
    part_id: Mapped[int] = mapped_column(ForeignKey('parts.id'), nullable=False)
    qty_per_product: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    product = relationship('CompanyProduct', back_populates='items')
    part = relationship('Part')

Base.metadata.create_all(engine)

# Small, safe schema migration for databases created by earlier demo versions.
if DATABASE_URL.startswith('sqlite'):
    from sqlalchemy import text, inspect
    _inspector = inspect(engine)
    _part_columns = {c['name'] for c in _inspector.get_columns('parts')}
    with engine.begin() as _conn:
        if 'category' not in _part_columns:
            _conn.execute(text("ALTER TABLE parts ADD COLUMN category VARCHAR(80) NOT NULL DEFAULT 'پیمانکاری فلزی'"))
        try:
            _mrp_cols = {r[1] for r in _conn.execute(text("PRAGMA table_info(mrp_programs)")).fetchall()}
            if 'program_type' not in _mrp_cols:
                _conn.execute(text("ALTER TABLE mrp_programs ADD COLUMN program_type VARCHAR(40) NOT NULL DEFAULT 'قطعی'"))
            if 'horizon_weeks' not in _mrp_cols:
                _conn.execute(text("ALTER TABLE mrp_programs ADD COLUMN horizon_weeks INTEGER NOT NULL DEFAULT 4"))
            _conn.execute(text("""CREATE TABLE IF NOT EXISTS company_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code VARCHAR(80) NOT NULL UNIQUE,
                name VARCHAR(180) NOT NULL,
                category VARCHAR(80) NOT NULL DEFAULT 'محصول نهایی',
                notes TEXT,
                created_at DATETIME
            )"""))
            _conn.execute(text("""CREATE TABLE IF NOT EXISTS company_product_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                part_id INTEGER NOT NULL,
                qty_per_product FLOAT NOT NULL DEFAULT 1.0,
                FOREIGN KEY(product_id) REFERENCES company_products(id),
                FOREIGN KEY(part_id) REFERENCES parts(id)
            )"""))
        except Exception:
            pass
        if 'stage_name' not in _part_columns:
            _conn.execute(text('ALTER TABLE parts ADD COLUMN stage_name VARCHAR(120)'))
        if 'unit' not in _part_columns:
            _conn.execute(text("ALTER TABLE parts ADD COLUMN unit VARCHAR(30) NOT NULL DEFAULT 'عدد'"))
            _conn.execute(text("UPDATE parts SET unit='کیلوگرم' WHERE category IN ('مواد اولیه فلزی','مواد اولیه پلیمری')"))
        _contractor_columns = {c['name'] for c in inspect(engine).get_columns('contractors')}
        if 'fixed_phone' not in _contractor_columns:
            _conn.execute(text("ALTER TABLE contractors ADD COLUMN fixed_phone VARCHAR(80) NOT NULL DEFAULT ''"))
        if 'stage_sequence' not in _part_columns:
            _conn.execute(text('ALTER TABLE parts ADD COLUMN stage_sequence INTEGER'))
        _route_columns = {c['name'] for c in _inspector.get_columns('route_steps')}
        if 'net_weight_g' not in _route_columns:
            _conn.execute(text('ALTER TABLE route_steps ADD COLUMN net_weight_g FLOAT'))
        if 'gross_weight_g' not in _route_columns:
            _conn.execute(text('ALTER TABLE route_steps ADD COLUMN gross_weight_g FLOAT'))
        _contractor_columns = {c['name'] for c in _inspector.get_columns('contractors')}
        if 'national_id' not in _contractor_columns:
            _conn.execute(text('ALTER TABLE contractors ADD COLUMN national_id VARCHAR(40)'))
        if 'contractor_code' not in _contractor_columns:
            _conn.execute(text('ALTER TABLE contractors ADD COLUMN contractor_code VARCHAR(40)'))
        if 'supplier_type' not in _contractor_columns:
            _conn.execute(text("ALTER TABLE contractors ADD COLUMN supplier_type VARCHAR(60) NOT NULL DEFAULT 'پیمانکاری'"))
        _conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_contractors_contractor_code ON contractors(contractor_code)'))
        _user_columns = {c['name'] for c in _inspector.get_columns('users')}
        for col, ddl in [('first_name','VARCHAR(80)'),('last_name','VARCHAR(100)'),('personnel_code','VARCHAR(80)'),('job_title','VARCHAR(120)'),('department','VARCHAR(120)'),('phone','VARCHAR(50)'),('email','VARCHAR(160)'),('notes','TEXT')]:
            if col not in _user_columns: _conn.execute(text('ALTER TABLE users ADD COLUMN '+col+' '+ddl))
        _contract_columns = {c['name'] for c in _inspector.get_columns('contracts')}
        if 'contract_no' not in _contract_columns: _conn.execute(text('ALTER TABLE contracts ADD COLUMN contract_no VARCHAR(100)'))
        if 'created_at' not in _contract_columns: _conn.execute(text('ALTER TABLE contracts ADD COLUMN created_at DATETIME'))
        if 'updated_at' not in _contract_columns: _conn.execute(text('ALTER TABLE contracts ADD COLUMN updated_at DATETIME'))
        _conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_contracts_contract_no ON contracts(contract_no)'))
        _receipt_columns = {c['name'] for c in _inspector.get_columns('receipts')}
        for col, ddl in [('document_no','VARCHAR(40)'),('counterparty_type',"VARCHAR(40) NOT NULL DEFAULT 'پیمانکار'"),('counterparty_name','VARCHAR(180)'),('warehouse',"VARCHAR(100) NOT NULL DEFAULT 'انبار قطعات'"),('destination_contractor_id','INTEGER'),('unit',"VARCHAR(30) NOT NULL DEFAULT 'عدد'")]:
            if col not in _receipt_columns: _conn.execute(text('ALTER TABLE receipts ADD COLUMN '+col+' '+ddl))
        _stage_columns = {c['name'] for c in _inspector.get_columns('stages')}
        if 'group_name' not in _stage_columns:
            _conn.execute(text("ALTER TABLE stages ADD COLUMN group_name VARCHAR(40) NOT NULL DEFAULT 'فلزی'"))
        # The part-description field is intentionally kept empty; imported Excel annotations belong nowhere in it.
        _conn.execute(text('UPDATE parts SET notes = NULL'))

# Import initial item master and stage-1 weights from the supplied workbook once.
def import_initial_workbook():
    workbook_path = os.path.join(os.path.dirname(__file__), 'data', 'nahaee pro(1).xlsx')
    if not os.path.exists(workbook_path):
        return
    try:
        db = DB()
        if db.query(AuditLog).filter(AuditLog.action == 'ورود اولیه اطلاعات اکسل').first():
            return
        from openpyxl import load_workbook
        wb = load_workbook(workbook_path, data_only=True, read_only=True)
        ws = wb['Sheet1']
        stage_names = {}
        added = 0
        seen_codes = set()  # Prevent duplicate codes repeated within the source workbook.
        for r in ws.iter_rows(min_row=2, values_only=True):
            code = str(r[0]).strip() if r[0] is not None else ''
            name = str(r[1]).strip() if r[1] is not None else ''
            stage = str(r[3]).strip() if r[3] is not None else ''
            stage = {'شات':'شات بلاست','تنش‌گیری':'تنش گیری','تنش‌زدایی':'تنش گیری','پلیسه‌گیری':'پلیسه گیری'}.get(stage,stage)
            if stage not in ALL_STAGES: stage = ''
            seq = r[4] if isinstance(r[4], (int, float)) else 1
            active_text = str(r[5]).strip() if r[5] is not None else 'بله'
            contractor = str(r[6]).strip() if r[6] is not None else ''
            if not code or not name or code == '*':
                continue
            # Sheet1 can contain multiple rows for the same item code (one per stage).
            # The item master has one row per code, so only the first occurrence is inserted.
            if code in seen_codes:
                continue
            seen_codes.add(code)
            is_cut = ('برش' in stage) or int(seq or 1) == 1
            existing_part = db.query(Part).filter_by(code=code).first()
            part_notes = ''
            if existing_part:
                # Refresh descriptive stage data only; material weights belong to BOM links.
                existing_part.stage_name = stage or existing_part.stage_name
                existing_part.stage_sequence = int(seq or 1)
                existing_part.stage1_cutting = is_cut
                existing_part.notes = None
            else:
                p = Part(code=code, name=name, category='پیمانکاری فلزی', stage1_cutting=is_cut,
                         stage_name=stage or None, stage_sequence=int(seq or 1),
                         active=active_text not in ('خیر', 'غیرفعال', 'غیر فعال'), notes=None)
                db.add(p); added += 1
            if stage:
                stage_names[stage] = int(seq or 1)
        for name, seq in stage_names.items():
            if name in ALL_STAGES and not db.query(Stage).filter_by(name=name).first():
                db.add(Stage(name=name, sequence=seq, group_name='پلیمری' if name in PLASTIC_STAGES else 'فلزی', active=True))
        db.commit()
        if not db.query(AuditLog).filter(AuditLog.action == 'ورود اولیه اطلاعات اکسل').first():
            db.add(AuditLog(username='system', action='ورود اولیه اطلاعات اکسل', details=f'{added} کد مرحله از Sheet1 وارد شد؛ اوزان در BOM تعریف می‌شوند.'))
            db.commit()
        wb.close()
    except Exception as exc:
        # Roll back failed seed transaction so later database operations remain usable.
        try:
            DB().rollback()
        except Exception:
            pass
        # Keep the demo usable even if the workbook import needs manual review.
        print('Workbook seed import skipped:', exc)


def log(action, details=''):
    db = DB()
    db.add(AuditLog(username=session.get('username', 'system'), action=action, details=details))
    db.commit()

def current_user():
    if 'user_id' not in session: return None
    return DB().get(User, session['user_id'])

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user(): return redirect(url_for('login'))
        if current_user().must_change_password and request.endpoint != 'change_password':
            return redirect(url_for('change_password'))
        return fn(*args, **kwargs)
    return wrapper

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user.role not in roles: abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco


# Jalali date helpers; database continues storing Gregorian dates for reliable sorting and compatibility.
def jalali_to_gregorian_text(value):
    value=(value or '').strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).replace('/', '-')
    if not value: raise ValueError('تاریخ الزامی است')
    from jdatetime import date as jdate
    parts=[int(x) for x in value.split('-')]
    if len(parts)!=3: raise ValueError('قالب تاریخ شمسی باید YYYY-MM-DD باشد')
    return jdate(parts[0],parts[1],parts[2]).togregorian()

def gregorian_to_jalali_text(value):
    if not value: return ''
    from jdatetime import date as jdate
    return jdate.fromgregorian(date=value).strftime('%Y/%m/%d')

def parse_system_date(value):
    value=(value or '').strip()
    if '-' in value and len(value.split('-')[0])==4 and int(value.split('-')[0])>1700:
        return datetime.strptime(value,'%Y-%m-%d').date()
    return jalali_to_gregorian_text(value)

def iran_today():
    try:
        import pytz
        return datetime.now(pytz.timezone('Asia/Tehran')).date()
    except Exception:
        return datetime.now().date()

def iran_now_text():
    try:
        import pytz
        now=datetime.now(pytz.timezone('Asia/Tehran'))
    except Exception:
        now=datetime.now()
    try:
        from jdatetime import datetime as jdatetime
        return jdatetime.fromgregorian(datetime=now).strftime('%Y/%m/%d %H:%M')
    except Exception:
        return now.strftime('%Y/%m/%d %H:%M')

@app.template_filter('jalali')
def jalali_filter(value):
    return gregorian_to_jalali_text(value)

@app.context_processor
def inject_user():
    u=current_user(); contractor_identity=DB().query(Contractor).filter_by(contractor_code=u.username).first() if u and u.role=='contractor_view' else None
    _pf_enabled = bool(session.get('my_parts_filter_enabled'))
    _pf_cat = (session.get('my_parts_filter_category') or '').strip()
    _my_cats = []
    _pf_count = 0
    _pf_cat_label = 'همه قطعات انتخاب‌شده من'
    if u and u.role != 'contractor_view':
        _db_ctx = DB()
        _pf_count = _db_ctx.query(PersonalPart.part_id).filter_by(user_id=u.id).count()
        _my_cats = _db_ctx.query(PersonalCategory).filter_by(user_id=u.id).order_by(PersonalCategory.name).all()
        if _pf_cat.isdigit():
            _matched_c = next((c for c in _my_cats if c.id == int(_pf_cat)), None)
            if _matched_c:
                _pf_cat_label = f'دسته: {_matched_c.name}'
    _yw52 = 1
    try:
        _yw52 = _year_week_52_for_date(iran_today())[0]
    except Exception:
        _yw52 = 1
    _active_fy = None
    try:
        _active_fy = DB().query(FiscalYear).filter_by(active=True).first()
    except Exception:
        _active_fy = None
    return {'current_user': u, 'contractor_identity': contractor_identity, 'active_fiscal_year': _active_fy, 'now_date': iran_now_text(), 'role_labels': {'admin':'مدیر سیستم','planning':'برنامه‌ریزی','commerce':'بازرگانی','contractor_view':'پیمانکار (فقط مشاهده)'}, 'my_parts_filter_enabled': _pf_enabled, 'my_parts_filter_category': _pf_cat, 'my_parts_cat_label': _pf_cat_label, 'my_parts_categories': _my_cats, 'my_parts_count': _pf_count, 'current_year_week_52': _yw52}

@app.route('/')
def index():
    if not current_user(): return redirect(url_for('login'))
    return redirect(url_for('dashboard'))

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        db = DB(); u = db.query(User).filter_by(username=request.form.get('username','').strip()).first()
        if u and u.active and check_password_hash(u.password_hash, request.form.get('password','')):
            session.clear(); session['user_id'] = u.id; session['username'] = u.username
            log('ورود', 'ورود موفق کاربر')
            return redirect(url_for('dashboard'))
        flash('نام کاربری یا رمز عبور صحیح نیست.', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    log('خروج', 'خروج کاربر')
    session.clear()
    return redirect(url_for('login'))

@app.route('/change-password', methods=['GET','POST'])
@login_required
def change_password():
    if request.method == 'POST':
        p1, p2 = request.form.get('password',''), request.form.get('confirm','')
        if len(p1) < 10: flash('رمز عبور باید حداقل ۱۰ کاراکتر داشته باشد.', 'error')
        elif p1 != p2: flash('تکرار رمز عبور یکسان نیست.', 'error')
        else:
            u = current_user(); u.password_hash = generate_password_hash(p1); u.must_change_password = False; DB().commit()
            log('تغییر رمز عبور', 'کاربر رمز عبور خود را تغییر داد')
            flash('رمز عبور تغییر کرد.', 'success'); return redirect(url_for('dashboard'))
    return render_template('change_password.html')

@app.route('/dashboard')
@login_required
def dashboard():
    db = DB()
    if current_user().role == 'contractor_view':
        contractor = db.query(Contractor).filter_by(contractor_code=current_user().username).first()
        if not contractor:
            return render_template('message.html', title='حساب پیمانکار', message='برای این حساب هنوز پیمانکار متناظر با کد یکتا تعریف نشده است.'), 403
        own_receipts = db.query(Receipt).filter_by(contractor_id=contractor.id).order_by(Receipt.receipt_date.desc()).limit(200).all()
        own_contracts = db.query(Contract).filter_by(contractor_id=contractor.id).order_by(Contract.start_date.desc()).all()

        # Build contractor-specific order rows from MRP programs and this contractor's
        # contract lines. The percentage is used internally for quantity allocation only;
        # it is never passed to or rendered in the contractor portal.
        contractor_orders = []
        for contract in own_contracts:
            for line in contract.lines:
                programs = (db.query(MRPProgram)
                    .join(MRPProgramItem, MRPProgramItem.program_id == MRPProgram.id)
                    .filter(MRPProgramItem.part_id == line.part_id,
                            MRPProgram.start_date <= contract.end_date,
                            MRPProgram.end_date >= contract.start_date)
                    .order_by(MRPProgram.start_date.asc()).all())
                for program in programs:
                    program_item = next((x for x in program.items if x.part_id == line.part_id), None)
                    if not program_item:
                        continue
                    allocated = float(program_item.total_quantity or 0) * float(line.share_percent or 0) / 100.0
                    received_query = db.query(Receipt).filter(
                        Receipt.contractor_id == contractor.id,
                        Receipt.part_id == line.part_id,
                        Receipt.receipt_date >= program.start_date,
                        Receipt.receipt_date <= program.end_date)
                    received = float(sum((r.quantity or 0) for r in received_query.all()))
                    weekly_rows = []
                    for week in sorted(program_item.weeks, key=lambda x: x.week_no):
                        week_qty = float(week.quantity or 0) * float(line.share_percent or 0) / 100.0
                        week_start = program.start_date + __import__('datetime').timedelta(days=max(0, (week.week_no-1)*7))
                        week_due = min(week_start + __import__('datetime').timedelta(days=6), program.end_date)
                        weekly_rows.append({'week_no': week.week_no, 'quantity': week_qty, 'due_date': week_due})
                    contractor_orders.append({
                        'contract': contract, 'program': program, 'part': line.part,
                        'order_no': f'MRP-{program.id}', 'quantity': allocated,
                        'received': received, 'remaining': max(0.0, allocated-received),
                        'due_date': program.end_date,
                        'status': ('تکمیل‌شده' if received >= allocated and allocated > 0 else ('در حال انجام' if received > 0 else 'در انتظار تحویل')),
                        'weekly_rows': weekly_rows
                    })

        weekly_schedule = _compute_contractor_weekly_obligations(db, contractor_id=str(contractor.id))
        return render_template('contractor_dashboard.html', contractor=contractor,
                               receipts=own_receipts, contracts=own_contracts,
                               contractor_orders=contractor_orders,
                               weekly_schedule=weekly_schedule)
    return render_template('dashboard.html', part_count=db.query(Part).filter_by(active=True).count(), active_parts=db.query(Part).filter_by(active=True).count(), contractor_count=db.query(Contractor).filter_by(active=True).count(), active_contractors=db.query(Contractor).filter_by(active=True).count(), stage_count=db.query(Stage).filter_by(active=True).count(), pending_orders=db.query(ProductionOrder).filter(ProductionOrder.status!='تکمیل‌شده').count(), delayed_orders=db.query(ProductionOrder).filter(ProductionOrder.due_date < datetime.utcnow().date(), ProductionOrder.status!='تکمیل‌شده').count(), open_contracts=db.query(Contract).filter_by(active=True).count(), recent=db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(8).all())

@app.route('/parts', methods=['GET'])
@roles_required('admin','commerce','planning')
def parts():
    db = DB()
    categories = ['پیمانکاری فلزی','پیمانکاری پلیمری','مواد اولیه فلزی','مواد اولیه پلیمری','قطعات استاندارد/خریدنی','قطعات استاندارد']
    q = request.args.get('q','').strip(); query = db.query(Part)
    q_code=request.args.get('code','').strip(); q_name=request.args.get('name','').strip(); q_category=request.args.get('category_filter','').strip(); q_stage=request.args.get('stage_filter','').strip()
    if q: query = query.filter((Part.code.contains(q))|(Part.name.contains(q))|(Part.category.contains(q)))
    if q_code: query=query.filter(Part.code.contains(q_code))
    if q_name: query=query.filter(Part.name.contains(q_name))
    if q_category: query=query.filter(Part.category==q_category)
    if q_stage: query=query.filter(Part.stage_name==q_stage)
    return render_template('parts.html', parts=query.order_by(Part.code).all(), q=q, q_code=q_code,q_name=q_name,q_category=q_category,q_stage=q_stage,categories=categories, stages=db.query(Stage).filter_by(active=True).order_by(Stage.sequence).all())

@app.route('/parts/new', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def new_part():
    db = DB()
    categories = ['پیمانکاری فلزی','پیمانکاری پلیمری','مواد اولیه فلزی','مواد اولیه پلیمری','قطعات استاندارد/خریدنی','قطعات استاندارد']
    stage_map = {'پیمانکاری فلزی':[x.name for x in db.query(Stage).filter_by(active=True,group_name='فلزی').order_by(Stage.sequence).all()], 'پیمانکاری پلیمری':[x.name for x in db.query(Stage).filter_by(active=True,group_name='پلیمری').order_by(Stage.sequence).all()]}
    if request.method == 'POST':
        code, base_name = request.form.get('code','').strip(), request.form.get('name','').strip()
        category = request.form.get('category','')
        stage_name = request.form.get('stage_name','').strip()
        if not code or not base_name: flash('کد و نام قطعه الزامی است.', 'error')
        elif category not in categories: flash('نوع کالا معتبر نیست.', 'error')
        elif db.query(Part).filter_by(code=code).first(): flash('این کد کالا قبلاً ثبت شده است.', 'error')
        elif category in stage_map and stage_name not in stage_map[category]: flash('برای این نوع کالا یک مرحله معتبر انتخاب کنید.', 'error')
        elif category not in stage_map and stage_name: flash('مواد اولیه و قطعات استاندارد مرحله کاری ندارند.', 'error')
        else:
            st = db.query(Stage).filter_by(name=stage_name).first() if stage_name else None
            if stage_name and not st:
                st=Stage(name=stage_name, sequence=1, active=True, group_name='پلیمری' if category=='پیمانکاری پلیمری' else 'فلزی'); db.add(st); db.flush()
            is_cut = stage_name == 'برشکاری'
            display_name = base_name + (f' ({stage_name})' if stage_name else '')
            unit = request.form.get('unit','عدد').strip()
            if unit not in PART_UNITS: raise ValueError('واحد انتخاب‌شده معتبر نیست.')
            part = Part(code=code, name=display_name, category=category, unit=unit, stage1_cutting=is_cut,
                        stage_name=stage_name or None, stage_sequence=(stage_map[category].index(stage_name) + 1) if stage_name else None,
                        notes=None)
            db.add(part); db.commit(); log('ثبت قطعه', f'{code} - {display_name} - نوع: {category}'); flash('قطعه ثبت شد.', 'success'); return redirect(url_for('parts'))
    return render_template('part_new.html', categories=categories, stage_map=stage_map, part_units=PART_UNITS)

@app.route('/parts/<int:item_id>/edit', methods=['GET','POST'])
@roles_required('admin','commerce')
def edit_part(item_id):
    db=DB(); p=db.get(Part,item_id)
    if not p: abort(404)
    categories=['پیمانکاری فلزی','پیمانکاری پلیمری','مواد اولیه فلزی','مواد اولیه پلیمری','قطعات استاندارد/خریدنی','قطعات استاندارد']
    stage_map={'پیمانکاری فلزی':[x.name for x in db.query(Stage).filter_by(active=True,group_name='فلزی').order_by(Stage.sequence).all()],'پیمانکاری پلیمری':[x.name for x in db.query(Stage).filter_by(active=True,group_name='پلیمری').order_by(Stage.sequence).all()]}
    if p.stage_name and p.category in stage_map and p.stage_name not in stage_map[p.category]: stage_map[p.category].append(p.stage_name)
    if request.method=='POST':
        code=request.form.get('code','').strip(); name=request.form.get('name','').strip(); cat=request.form.get('category',''); stage=request.form.get('stage_name','').strip()
        duplicate=db.query(Part).filter(Part.code==code,Part.id!=p.id).first()
        valid_stage=(cat in stage_map and stage in stage_map[cat]) or (cat not in stage_map and not stage)
        if not code or not name or cat not in categories or duplicate or not valid_stage:
            flash('اطلاعات قطعه معتبر نیست یا کد تکراری است.','error')
        else:
            unit=request.form.get('unit','عدد').strip()
            if unit not in PART_UNITS:
                flash('واحد انتخاب‌شده معتبر نیست.','error')
                return render_template('edit_part.html',part=p,categories=categories,stage_map=stage_map,part_units=PART_UNITS)
            old_code=p.code
            p.code=code; p.name=name; p.category=cat; p.unit=unit; p.stage_name=stage or None
            p.stage1_cutting=(stage=='برشکاری'); p.stage_sequence=(stage_map[cat].index(stage)+1) if stage in stage_map and stage in stage_map[cat] else None
            p.notes=None
            db.commit(); log('ویرایش قطعه', '%s -> %s' % (old_code,code)); flash('اطلاعات قطعه ویرایش شد.','success'); return redirect(url_for('parts'))
    p.notes=None
    db.commit()
    return render_template('edit_part.html',part=p,categories=categories,stage_map=stage_map,part_units=PART_UNITS)

@app.route('/parts/<int:item_id>/toggle', methods=['POST'])
@roles_required('admin','commerce')
def toggle_part(item_id):
    db=DB(); p=db.get(Part,item_id)
    if not p: abort(404)
    p.active=not p.active; db.commit(); log('تغییر وضعیت قطعه', f'{p.code}: فعال={p.active}'); flash('وضعیت قطعه تغییر کرد.', 'success'); return redirect(url_for('parts'))

@app.route('/contractors', methods=['GET'])
@roles_required('admin','commerce','planning')
def contractors():
    db=DB(); q=request.args.get('q','').strip(); query=db.query(Contractor)
    if q: query=query.filter((Contractor.name.contains(q))|(Contractor.activities.contains(q))|(Contractor.contractor_code.contains(q))|(Contractor.phone.contains(q)))
    return render_template('contractors.html', contractors=query.order_by(Contractor.name).all(), q=q)

@app.route('/contractors/new', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def contractor_new():
    db=DB()
    if request.method=='POST':
        name=request.form.get('name','').strip()
        initial_password=request.form.get('initial_password','')
        if not name: flash('نام پیمانکار الزامی است.','error')
        elif len(initial_password)<10: flash('رمز اولیه پنل پیمانکار باید حداقل ۱۰ کاراکتر باشد.','error')
        elif db.query(Contractor).filter_by(name=name).first(): flash('این نام پیمانکار قبلاً ثبت شده است.','error')
        else:
            supplier_type=request.form.get('supplier_type','پیمانکاری').strip()
            if supplier_type not in ['پیمانکاری','خریدنی / قطعات استاندارد']:
                supplier_type='پیمانکاری'
            if supplier_type=='خریدنی / قطعات استاندارد':
                acts=request.form.get('custom_activity','').strip()
            else:
                acts='، '.join([x.strip() for x in request.form.getlist('activities') if x.strip()])
            used=[int(x.contractor_code) for x in db.query(Contractor).filter(Contractor.contractor_code.isnot(None)).all() if str(x.contractor_code).isdigit() and len(str(x.contractor_code))==5]
            next_code=max([10000]+used)+1
            if next_code>99999: flash('ظرفیت کد پنج‌رقمی تکمیل شده است.','error')
            else:
                c=Contractor(name=name,contact_name=request.form.get('contact_name','').strip(),phone=request.form.get('phone','').strip(),fixed_phone=request.form.get('fixed_phone','').strip(),address=request.form.get('address','').strip(),activities=acts,national_id=request.form.get('national_id','').strip() or None,contractor_code=str(next_code),supplier_type=supplier_type)
                db.add(c); db.flush()
                try:
                    account=User(username=str(next_code),personnel_code=str(next_code),display_name=name,role='contractor_view',password_hash=generate_password_hash(initial_password),must_change_password=True,active=True)
                    db.add(account)
                    save_contractor_attachments(c.id, request.files.getlist('attachment_file[]'), request.form.getlist('attachment_name[]'), db)
                    db.commit(); log('ثبت پیمانکار و حساب پنل',name+' / '+str(next_code)); flash('پیمانکار و پنل کاربری او با نام کاربری '+str(next_code)+' ایجاد شد؛ تغییر رمز در اولین ورود اجباری است.','success'); return redirect(url_for('contractors'))
                except Exception as exc:
                    db.rollback(); flash(str(exc),'error')
    return render_template('contractor_new.html')

def save_contractor_attachments(contractor_id, files, names, db):
    existing=db.query(ContractorAttachment).filter_by(contractor_id=contractor_id).count()
    pending=[(f,(names[i] if i<len(names) else '').strip()) for i,f in enumerate(files) if f and f.filename]
    if existing+len(pending)>5: raise ValueError('برای هر پیمانکار حداکثر پنج پیوست تصویری مجاز است.')
    allowed={'png','jpg','jpeg','webp','gif'}
    folder=os.path.join(app.root_path,'static','uploads','contractors'); os.makedirs(folder,exist_ok=True)
    for file_obj,label in pending:
        ext=file_obj.filename.rsplit('.',1)[-1].lower() if '.' in file_obj.filename else ''
        if ext not in allowed: raise ValueError('فقط فایل‌های تصویری JPG، PNG، WEBP یا GIF قابل بارگذاری هستند.')
        if not label: raise ValueError('نام هر پیوست را وارد کنید؛ مانند تصویر کارت ملی.')
        filename=uuid.uuid4().hex+'.'+ext
        file_obj.save(os.path.join(folder,filename))
        db.add(ContractorAttachment(contractor_id=contractor_id,attachment_name=label,filename=filename))

@app.route('/contractors/<int:item_id>/attachments/<int:attachment_id>')
@roles_required('admin','commerce','planning')
def contractor_attachment_view(item_id, attachment_id):
    db=DB(); att=db.query(ContractorAttachment).filter_by(id=attachment_id,contractor_id=item_id).first_or_404()
    return send_from_directory(os.path.join(app.root_path,'static','uploads','contractors'),att.filename)

@app.route('/contractors/<int:item_id>/edit', methods=['GET','POST'])
@roles_required('admin','commerce')
def edit_contractor(item_id):
    db=DB(); c=db.get(Contractor,item_id)
    if not c: abort(404)
    if request.method=='POST':
        name=request.form.get('name','').strip(); dup=db.query(Contractor).filter(Contractor.name==name,Contractor.id!=c.id).first()
        if not name or dup or (request.form.get('contractor_code','').strip() and db.query(Contractor).filter(Contractor.contractor_code==request.form.get('contractor_code','').strip(),Contractor.id!=c.id).first()): flash('نام شرکت/کارگاه و کد یکتا باید غیرتکراری باشند.','error')
        else:
            supplier_type=request.form.get('supplier_type','پیمانکاری').strip()
            if supplier_type not in ['پیمانکاری','خریدنی / قطعات استاندارد']:
                supplier_type='پیمانکاری'
            c.supplier_type=supplier_type
            c.name=name; c.contact_name=request.form.get('contact_name','').strip(); c.phone=request.form.get('phone','').strip(); c.fixed_phone=request.form.get('fixed_phone','').strip(); c.address=request.form.get('address','').strip(); c.activities=(request.form.get('activities_text','').strip() if supplier_type=='خریدنی / قطعات استاندارد' else '، '.join(request.form.getlist('activities'))); c.national_id=request.form.get('national_id','').strip() or None
            try:
                save_contractor_attachments(c.id,request.files.getlist('attachment_file[]'),request.form.getlist('attachment_name[]'),db)
                db.commit(); log('ویرایش پیمانکار',name); flash('اطلاعات پیمانکار ویرایش شد.','success'); return redirect(url_for('contractors'))
            except Exception as exc: db.rollback(); flash(str(exc),'error')
    return render_template('edit_contractor.html',c=c,attachments=db.query(ContractorAttachment).filter_by(contractor_id=c.id).all())

@app.route('/contractors/<int:item_id>/toggle', methods=['POST'])
@roles_required('admin','commerce')
def toggle_contractor(item_id):
    db=DB(); c=db.get(Contractor,item_id)
    if not c: abort(404)
    c.active=not c.active
    linked_user=db.query(User).filter_by(username=c.contractor_code,role='contractor_view').first()
    if linked_user: linked_user.active=c.active
    db.commit(); log('تغییر وضعیت پیمانکار', f'{c.name}: فعال={c.active}'); flash('وضعیت پیمانکار تغییر کرد.', 'success'); return redirect(url_for('contractors'))

@app.route('/stages', methods=['GET','POST'])
@roles_required('admin')
def stages():
    db=DB()
    if request.method == 'POST':
        name=request.form.get('name','').strip(); group=request.form.get('group','فلزی')
        if name and group in ['فلزی','پلیمری'] and not db.query(Stage).filter_by(name=name).first():
            db.add(Stage(name=name, sequence=999, group_name=group, active=True)); db.commit(); log('افزودن مرحله',name); flash('مرحله اضافه شد.','success')
        else: flash('نام مرحله خالی یا تکراری است.','error')
        return redirect(url_for('stages'))
    return render_template('stages.html', stages=db.query(Stage).order_by(Stage.sequence,Stage.name).all())

@app.route('/stages/<int:stage_id>/edit', methods=['POST'])
@roles_required('admin')
def edit_stage(stage_id):
    db=DB(); st=db.get(Stage,stage_id)
    if not st: abort(404)
    new_name=request.form.get('name','').strip()
    duplicate=db.query(Stage).filter(Stage.name==new_name,Stage.id!=st.id).first()
    if not new_name or duplicate: flash('نام مرحله خالی یا تکراری است.','error')
    else:
        old_name=st.name; st.name=new_name
        for part in db.query(Part).filter_by(stage_name=old_name).all(): part.stage_name=new_name
        db.commit(); log('ویرایش نام مرحله',old_name+' -> '+new_name); flash('نام مرحله اصلاح شد.','success')
    return redirect(url_for('stages'))

@app.route('/stages/<int:stage_id>/toggle', methods=['POST'])
@roles_required('admin')
def toggle_stage(stage_id):
    db=DB(); st=db.get(Stage,stage_id)
    if not st: abort(404)
    st.active=not st.active; db.commit(); log('تغییر وضعیت مرحله', '%s فعال=%s'%(st.name,st.active)); flash('وضعیت مرحله تغییر کرد.','success'); return redirect(url_for('stages'))

@app.route('/api/parts/search')
@login_required
def search_parts_for_contract():
    db = DB()
    q = request.args.get('q', '').strip()
    if not q:
        return {'items': []}
    # Normalize Persian and Arabic digits so users can search with either keyboard.
    digit_map = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
    q_normalized = q.translate(digit_map)
    matches = db.query(Part).filter(Part.active == True).filter(
        (Part.code.contains(q_normalized)) | (Part.name.contains(q))
    ).order_by(Part.code).limit(12).all()
    return {'items': [
        {'id': p.id, 'code': p.code, 'name': p.name,
         'stage': p.stage_name or '',
         'display': p.name + (f' ـ {p.stage_name}' if p.stage_name and p.stage_name not in p.name else '')}
        for p in matches
    ]}

@app.route('/api/parts/by-code/<path:code>')
@login_required
def part_by_code(code):
    db = DB()
    p = db.query(Part).filter_by(code=code.strip(), active=True).first()
    if not p:
        return {'found': False, 'message': 'این کد کالا ثبت نشده یا غیرفعال است.'}, 404
    return {'found': True, 'id': p.id, 'code': p.code, 'name': p.name + (f' ({p.stage_name})' if p.stage_name and p.stage_name not in p.name else ''), 'category': p.category, 'stage': p.stage_name or ''}

@app.route('/routes/new', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def bom_new():
    db = DB()
    selected_final = request.args.get('final_part_id', '').strip()
    if request.method == 'POST':
        try:
            final_raw = request.form.get('final_part_id', '').strip()
            final_code = request.form.get('final_part_code', '').strip()
            final_id = int(final_raw) if final_raw.isdigit() else 0
            if not final_id and final_code:
                found_final = db.query(Part).filter_by(code=final_code, active=True).first()
                final_id = found_final.id if found_final else 0
            final_part = db.get(Part, final_id)
            input_ids = request.form.getlist('input_part_id')
            input_codes = request.form.getlist('input_part_code')
            qty_values = request.form.getlist('quantity_per_output')
            net_values = request.form.getlist('net_weight_g')
            gross_values = request.form.getlist('gross_weight_g')
            notes_values = request.form.getlist('notes')
            route_values = request.form.getlist('route_name')
            if not final_part:
                flash('کد خروجی معتبر را از فهرست انتخاب کنید.', 'error')
            else:
                pending = []
                seen = set()
                error = None
                for idx, raw in enumerate(input_ids):
                    raw = raw.strip()
                    code_raw = input_codes[idx].strip() if idx < len(input_codes) else ''
                    if not raw and not code_raw:
                        continue
                    if raw.isdigit():
                        input_id = int(raw)
                        input_part = db.get(Part, input_id)
                    else:
                        input_part = db.query(Part).filter_by(code=code_raw, active=True).first() if code_raw else None
                        input_id = input_part.id if input_part else 0
                    qty = float(qty_values[idx]) if idx < len(qty_values) and qty_values[idx].strip() else 0
                    net_s = net_values[idx].strip() if idx < len(net_values) else ''
                    gross_s = gross_values[idx].strip() if idx < len(gross_values) else ''
                    net = float(net_s) if net_s else None
                    gross = float(gross_s) if gross_s else None
                    notes = notes_values[idx].strip() if idx < len(notes_values) else ''
                    route_name = route_values[idx].strip() if idx < len(route_values) and route_values[idx].strip() else 'مسیر اصلی'
                    if not input_part:
                        error = 'یکی از کدهای ورودی معتبر نیست.'; break
                    if input_id == final_id:
                        error = 'کد خروجی نمی‌تواند پیش‌نیاز خودش باشد.'; break
                    if input_id in seen:
                        error = 'یک کد ورودی را دوبار انتخاب کرده‌اید؛ هر کد را فقط یک بار اضافه کنید.'; break
                    seen.add(input_id)
                    if qty <= 0:
                        error = 'ضریب مصرف همه پیش‌نیازها باید بیشتر از صفر باشد.'; break
                    weight_mode = ((final_part.category == 'پیمانکاری فلزی' and final_part.stage_name == 'برشکاری' and input_part.category == 'مواد اولیه فلزی') or (final_part.category == 'پیمانکاری پلیمری' and final_part.stage_name in ('تزریق پلاستیک', 'تزریق و پلیسه گیری') and input_part.category == 'مواد اولیه پلیمری'))
                    # BOM links are intentionally flexible: stages describe activity, not a mandatory route.
                    if (net is not None and net <= 0) or (gross is not None and gross <= 0) or (net is not None and gross is not None and gross < net):
                        error = 'اوزان باید مثبت باشند و وزن ناخالص کمتر از وزن خالص نباشد.'; break
                    if not weight_mode and (net is not None or gross is not None):
                        error = 'وزن فقط برای ارتباط برشکاری/مواد فلزی یا تزریق/مواد پلیمری قابل ثبت است.'; break
                    pending.append((input_part, qty, net if weight_mode else None, gross if weight_mode else None, notes, route_name))
                if not error and not pending:
                    error = 'حداقل یک پیش‌نیاز اضافه کنید.'
                if error:
                    flash(error, 'error')
                else:
                    stage_name = final_part.stage_name or 'BOM'
                    stage = db.query(Stage).filter_by(name=stage_name).first()
                    if not stage:
                        stage = Stage(name=stage_name, sequence=1, active=True); db.add(stage); db.flush()
                    for input_part, qty, net, gross, notes, route_name in pending:
                        row = RouteStep(final_part_id=final_id, stage_id=stage.id, input_part_id=input_part.id, sequence=1, route_name=route_name, quantity_per_output=qty, notes=notes, net_weight_g=net, gross_weight_g=gross)
                        db.add(row)
                    db.commit()
                    log('ثبت گروهی ردیف‌های BOM', f'{final_part.code}: ' + '، '.join(x[0].code for x in pending))
                    flash(f'{len(pending)} پیش‌نیاز برای کد خروجی {final_part.code} با موفقیت ثبت نهایی شد.', 'success')
                    return redirect(url_for('routes', final_part_id=final_id))
        except (ValueError, TypeError, IndexError):
            flash('اطلاعات واردشده معتبر نیست؛ کدها، ضرایب و وزن‌ها را بررسی کنید.', 'error')
    parts_list = db.query(Part).filter_by(active=True).order_by(Part.code).all()
    selected_id = int(selected_final) if selected_final.isdigit() else 0
    selected_part = db.get(Part, selected_id) if selected_id else None
    rows = []
    if selected_part:
        rows = db.query(RouteStep).filter_by(final_part_id=selected_part.id).order_by(RouteStep.id).all()
    return render_template('routes.html', rows=[], parts=parts_list, stages=[], selected_final_id=selected_part.id if selected_part else None, selected_part=selected_part, show_form=True)

@app.route('/routes', methods=['GET'])
@roles_required('admin','commerce','planning')
def routes():
    db = DB()
    selected_final = request.args.get('final_part_id', '').strip()
    selected_id = int(selected_final) if selected_final.isdigit() else 0
    selected_part = db.get(Part, selected_id) if selected_id else None
    rows = db.query(RouteStep).filter_by(final_part_id=selected_part.id).order_by(RouteStep.id).all() if selected_part else []
    return render_template('routes.html', rows=rows, parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(), stages=[], selected_final_id=selected_part.id if selected_part else None, selected_part=selected_part, show_form=False)

@app.route('/routes/<int:row_id>/edit', methods=['POST'])
@roles_required('admin','commerce')
def edit_route_step(row_id):
    db = DB(); row = db.get(RouteStep, row_id)
    if not row: abort(404)
    try:
        qty = float(request.form.get('quantity_per_output', '').strip())
        if qty <= 0: raise ValueError()
        route_name = request.form.get('route_name', '').strip() or row.route_name
        net_s = request.form.get('net_weight_g', '').strip()
        gross_s = request.form.get('gross_weight_g', '').strip()
        net = float(net_s) if net_s else None
        gross = float(gross_s) if gross_s else None
        weight_mode = row.input_part is not None and ((row.final_part.category == 'پیمانکاری فلزی' and row.final_part.stage_name == 'برشکاری' and row.input_part.category == 'مواد اولیه فلزی') or (row.final_part.category == 'پیمانکاری پلیمری' and row.final_part.stage_name in ('تزریق پلاستیک', 'تزریق و پلیسه گیری') and row.input_part.category == 'مواد اولیه پلیمری'))
        if (net is not None and net <= 0) or (gross is not None and gross <= 0) or (net is not None and gross is not None and gross < net):
            raise ValueError()
        if not weight_mode and (net is not None or gross is not None): raise ValueError()
        input_code=request.form.get('input_part_code','').strip()
        if input_code:
            replacement=db.query(Part).filter_by(code=input_code,active=True).first()
            if not replacement: raise ValueError('کد پیش‌نیاز معتبر نیست.')
            if replacement.id==row.final_part_id: raise ValueError('قطعه نمی‌تواند پیش‌نیاز خودش باشد.')
            row.input_part_id=replacement.id
        row.quantity_per_output = qty
        row.route_name = route_name
        row.notes = request.form.get('notes', '').strip()
        row.net_weight_g = net if weight_mode else None
        row.gross_weight_g = gross if weight_mode else None
        db.commit()
        log('ویرایش ارتباط BOM', f'{row.final_part.code} / {row.input_part.code if row.input_part else "—"} / ضریب {qty} / {route_name}')
        flash('ضریب مصرف و مشخصات ارتباط ذخیره شد.', 'success')
    except (ValueError, TypeError):
        db.rollback(); flash('ضریب مصرف باید عددی بزرگ‌تر از صفر باشد.', 'error')
    return redirect(url_for('routes', final_part_id=row.final_part_id))

@app.route('/routes/<int:row_id>/delete', methods=['POST'])
@roles_required('admin','commerce')
def delete_route_step(row_id):
    db = DB(); row = db.get(RouteStep, row_id)
    if not row: abort(404)
    final_id = row.final_part_id
    detail = f'{row.final_part.code} / {row.route_name} / {row.stage.name}'
    db.delete(row); db.commit(); log('حذف ارتباط مسیر تولید', detail)
    flash('ارتباط مسیر حذف شد.', 'success')
    return redirect(url_for('routes', final_part_id=final_id))

@app.route('/users', methods=['GET'])
@roles_required('admin')
def users():
    db=DB()
    return render_template('users.html', users=db.query(User).order_by(User.username).all())

@app.route('/users/new', methods=['GET','POST'])
@roles_required('admin')
def user_new():
    db=DB()
    if request.method=='POST':
        username=request.form.get('personnel_code',request.form.get('username','')).strip(); first=request.form.get('first_name','').strip(); last=request.form.get('last_name','').strip(); display=(first+' '+last).strip(); role=request.form.get('role','commerce'); password=request.form.get('password','')
        valid_roles={'admin','planning','commerce'}
        if not username or not display or len(password)<10: flash('نام کاربری، نام و نام خانوادگی و رمز حداقل ۱۰ کاراکتری لازم است.','error')
        elif role not in valid_roles: flash('برای حساب پیمانکار از فرم ثبت پیمانکار استفاده کنید؛ حساب او خودکار ساخته می‌شود.','error')
        elif db.query(User).filter_by(username=username).first(): flash('این نام کاربری قبلاً ثبت شده است.','error')
        else:
            u=User(username=username,personnel_code=username,first_name=first,last_name=last,display_name=display,job_title=request.form.get('job_title','').strip() or None,department=request.form.get('department','').strip() or None,phone=request.form.get('phone','').strip() or None,email=request.form.get('email','').strip() or None,notes=request.form.get('notes','').strip() or None,role=role,password_hash=generate_password_hash(password),must_change_password=True)
            db.add(u); db.commit(); log('ایجاد کاربر', f'{username} / {role}'); flash('کاربر ساخته شد؛ در اولین ورود باید رمز را تغییر دهد.','success'); return redirect(url_for('users'))
    return render_template('user_new.html')

@app.route('/users/<int:user_id>/edit', methods=['GET','POST'])
@roles_required('admin')
def edit_user(user_id):
    db=DB(); u=db.get(User,user_id)
    if not u: abort(404)
    if request.method=='POST':
        username=u.username; first=request.form.get('first_name','').strip(); last=request.form.get('last_name','').strip(); display=(first+' '+last).strip() or request.form.get('display_name','').strip() or u.display_name; role=request.form.get('role','commerce'); password=request.form.get('password','')
        dup=db.query(User).filter(User.username==username,User.id!=u.id).first()
        if not username or not display or dup or role not in {'admin','planning','commerce'} or (password and len(password)<10): flash('اطلاعات کاربر معتبر نیست.','error')
        else:
            u.display_name=display; u.first_name=first or None; u.last_name=last or None; u.personnel_code=u.username; u.job_title=request.form.get('job_title','').strip() or None; u.department=request.form.get('department','').strip() or None; u.phone=request.form.get('phone','').strip() or None; u.email=request.form.get('email','').strip() or None; u.notes=request.form.get('notes','').strip() or None; u.role=role
            if password: u.password_hash=generate_password_hash(password); u.must_change_password=True
            db.commit(); log('ویرایش کاربر',username); flash('اطلاعات کاربر ذخیره شد.','success'); return redirect(url_for('users'))
    return render_template('edit_user.html',u=u)

@app.route('/users/<int:user_id>/toggle', methods=['POST'])
@roles_required('admin')
def toggle_user(user_id):
    db=DB(); u=db.get(User,user_id)
    if not u: abort(404)
    if u.id==session.get('user_id'): flash('امکان غیرفعال‌کردن حساب خودتان وجود ندارد.', 'error')
    else: u.active=not u.active; db.commit(); log('تغییر وضعیت کاربر', f'{u.username}: فعال={u.active}'); flash('وضعیت کاربر تغییر کرد.','success')
    return redirect(url_for('users'))

@app.route('/api/contractors/search')
@login_required
def contractor_search():
    q=request.args.get('q','').strip()
    db=DB()
    # Search by both contractor name and unique contractor code.
    # Normalize Persian/Arabic numerals so codes work regardless of keyboard layout.
    digit_map = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
    q_normalized = q.translate(digit_map)
    items=db.query(Contractor).filter(
        Contractor.active==True,
        or_(Contractor.name.contains(q), Contractor.contractor_code.contains(q_normalized))
    ).order_by(Contractor.name).limit(20).all()
    return {'items':[{'id':x.id,'name':x.name,'code':x.contractor_code or ''} for x in items]}

@app.route('/api/jalali/duration')
@login_required
def jalali_duration():
    try:
        start=jalali_to_gregorian_text(request.args.get('start'))
        end=jalali_to_gregorian_text(request.args.get('end'))
        if end < start: return {'valid':False,'days':None}
        return {'valid':True,'days':(end-start).days+1}
    except Exception:
        return {'valid':False,'days':None},400

@app.route('/contracts', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def contracts():
    db=DB()
    if request.method=='POST':
        try:
            no=request.form.get('contract_no','').strip()
            if not no or db.query(Contract).filter_by(contract_no=no).first(): raise ValueError('شماره قرارداد خالی یا تکراری است.')
            cid_raw=request.form.get('contractor_id','').strip()
            if not cid_raw.isdigit(): raise ValueError('لطفاً پیمانکار را از فهرست انتخاب کنید.')
            contractor_id=int(cid_raw)
            start=jalali_to_gregorian_text(request.form.get('start_date'))
            end=jalali_to_gregorian_text(request.form.get('end_date'))
            if end<start: raise ValueError('تاریخ پایان قبل از شروع است.')
            part_ids=request.form.getlist('part_id'); shares=request.form.getlist('share_percent')
            parsed=[]
            for idx,(pid,share) in enumerate(zip(part_ids,shares), start=1):
                if not pid and not (share or '').strip(): continue
                if not pid or not str(pid).isdigit(): raise ValueError(f'در ردیف {idx}، کالا به درستی از فهرست انتخاب نشده است.')
                val=float(share or 0); part=db.get(Part,int(pid))
                if not part or val<=0 or val>100: raise ValueError(f'در ردیف {idx} ({part.code if part else "نامشخص"})، درصد سهم باید بین ۰٫۰۱ تا ۱۰۰ باشد.')
                parsed.append((part.id,val))
            if not parsed: raise ValueError('حداقل یک قلم کالا لازم است.')
            for pid,val in parsed:
                other=db.query(ContractLine).join(Contract).filter(ContractLine.part_id==pid,Contract.active==True,Contract.start_date<=end,Contract.end_date>=start).all()
                total=sum(x.share_percent for x in other)+sum(v for p,v in parsed if p==pid)
                if total>100.000001:
                    p_err=db.get(Part,pid)
                    raise ValueError(f'مجموع سهم فعال کد کالا «{p_err.code if p_err else pid}» با احتساب این قرارداد ({round(total,2)}٪) از ۱۰۰ درصد بیشتر می‌شود.')
            c=Contract(name=no,contract_no=no,contractor_id=contractor_id,start_date=start,end_date=end,notes=request.form.get('notes','').strip())
            db.add(c); db.flush()
            for pid,val in parsed: db.add(ContractLine(contract_id=c.id,part_id=pid,share_percent=val))
            db.commit(); log('ثبت قرارداد',no); flash('قرارداد ثبت شد.','success'); return redirect(url_for('contracts'))
        except Exception as exc:
            db.rollback()
            err_msg = str(exc) if str(exc) else 'اطلاعات قرارداد معتبر نیست.'
            p_ids = request.form.getlist('part_id')
            p_codes = request.form.getlist('part_code_text')
            p_disps = request.form.getlist('part_display_text')
            p_shares = request.form.getlist('share_percent')
            preserved_lines = []
            for i in range(max(len(p_ids), len(p_codes), len(p_shares))):
                pid_s = p_ids[i] if i < len(p_ids) else ''
                code_s = p_codes[i] if i < len(p_codes) else ''
                disp_s = p_disps[i] if i < len(p_disps) else ''
                sh_s = p_shares[i] if i < len(p_shares) else ''
                if pid_s.isdigit() and (not code_s or not disp_s):
                    p_obj = db.get(Part, int(pid_s))
                    if p_obj:
                        code_s = code_s or p_obj.code
                        disp_s = disp_s or (p_obj.name + (f' ـ {p_obj.stage_name}' if p_obj.stage_name and p_obj.stage_name not in p_obj.name else ''))
                preserved_lines.append({'part_id': pid_s, 'code': code_s, 'display': disp_s, 'share': sh_s})
            return render_template('contract_new.html', parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(), form_data=request.form, preserved_lines=preserved_lines, form_error=err_msg)
    q=request.args.get('q','').strip(); query=db.query(Contract).join(Contractor)
    if q: query=query.filter((Contract.contract_no.contains(q))|(Contractor.name.contains(q)))
    all_contracts=query.order_by(Contract.id.desc()).all()
    rows=[]
    for c in all_contracts:
        for line in c.lines:
            rows.append({'contract':c,'line':line,'start_j':gregorian_to_jalali_text(c.start_date),'end_j':gregorian_to_jalali_text(c.end_date),'status':('خاتمه‌یافته' if not c.active else ('منقضی' if c.end_date<datetime.now().date() else 'فعال'))})
    coverage=[]
    for part in db.query(Part).filter_by(active=True).order_by(Part.code).all():
        total=sum(x.share_percent for x in db.query(ContractLine).join(Contract).filter(ContractLine.part_id==part.id,Contract.active==True,Contract.start_date<=datetime.now().date(),Contract.end_date>=datetime.now().date()).all())
        coverage.append({'part':part,'total':round(total,2),'status':'کامل' if abs(total-100)<0.000001 else ('ناقص' if total>0 else 'بدون قرارداد')})
    return render_template('contracts.html',rows=rows)

@app.route('/contracts/coverage')
@roles_required('admin','commerce','planning')
def contract_coverage():
    db=DB(); coverage=[]
    for part in db.query(Part).filter_by(active=True).order_by(Part.code).all():
        active_lines=db.query(ContractLine).join(Contract).filter(ContractLine.part_id==part.id,Contract.active==True,Contract.start_date<=datetime.now().date(),Contract.end_date>=datetime.now().date()).all()
        total=sum(x.share_percent for x in active_lines)
        coverage.append({'part':part,'total':round(total,2),'status':'کامل' if abs(total-100)<0.000001 else ('ناقص' if total>0 else 'بدون قرارداد')})
    return render_template('contract_coverage.html',coverage=coverage)

@app.route('/contracts/new', methods=['GET'])
@roles_required('admin','commerce','planning')
def new_contract():
    db=DB()
    return render_template('contract_new.html',parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),form_data=None,preserved_lines=None,form_error=None)

@app.route('/contracts/<int:contract_id>', methods=['GET','POST'])
@roles_required('admin','commerce')
def contract_detail(contract_id):
    db=DB(); c=db.get(Contract,contract_id)
    if not c: abort(404)
    if request.method=='POST':
        try:
            start=jalali_to_gregorian_text(request.form.get('start_date')); end=jalali_to_gregorian_text(request.form.get('end_date'))
            if end<start: raise ValueError('تاریخ پایان قبل از شروع است.')
            ids=request.form.getlist('line_id'); pids=request.form.getlist('part_id'); shares=request.form.getlist('share_percent')
            proposed=[]
            for pid,share in zip(pids,shares):
                if pid and share: proposed.append((int(pid),float(share)))
            if not proposed or any(v<=0 or v>100 for _,v in proposed): raise ValueError('اقلام و درصدها معتبر نیستند.')
            for pid,val in proposed:
                other=db.query(ContractLine).join(Contract).filter(ContractLine.part_id==pid,ContractLine.contract_id!=c.id,Contract.active==True,Contract.start_date<=end,Contract.end_date>=start).all()
                if sum(x.share_percent for x in other)+sum(v for p,v in proposed if p==pid)>100.000001: raise ValueError('مجموع سهم این کد کالا از ۱۰۰ درصد بیشتر می‌شود.')
            old_snapshot='؛ '.join([f'{x.part.code}:{x.share_percent}٪' for x in c.lines])
            new_snapshot='؛ '.join([f'{db.get(Part,pid).code}:{val}٪' for pid,val in proposed])
            c.start_date=start; c.end_date=end; c.notes=request.form.get('notes','').strip(); c.updated_at=datetime.utcnow()
            for line in list(c.lines): db.delete(line)
            db.flush()
            for pid,val in proposed: db.add(ContractLine(contract_id=c.id,part_id=pid,share_percent=val))
            db.commit(); log('ویرایش قرارداد',c.contract_no+' | قبل: '+old_snapshot+' | بعد: '+new_snapshot); flash('قرارداد و اقلام آن ویرایش شد؛ تغییرات در سوابق فعالیت ثبت شد.','success'); return redirect(url_for('contract_detail',contract_id=c.id))
        except Exception as exc: db.rollback(); flash(str(exc),'error')
    return render_template('contract_detail.html',c=c,parts=db.query(Part).filter_by(active=True).all(),start_j=gregorian_to_jalali_text(c.start_date),end_j=gregorian_to_jalali_text(c.end_date))

@app.route('/contracts/<int:contract_id>/close',methods=['POST'])
@roles_required('admin','commerce')
def close_contract(contract_id):
    c=DB().get(Contract,contract_id)
    if not c: abort(404)
    c.active=False; DB().commit(); log('خاتمه قرارداد',c.contract_no); flash('قرارداد خاتمه یافت.','success'); return redirect(url_for('contracts'))

@app.route('/purchase-orders', methods=['GET','POST'])
@roles_required('admin','commerce')
def purchase_orders():
    db=DB()
    if request.method=='POST':
        try:
            supplier_name=request.form.get('supplier_name','').strip()
            supplier=db.query(Supplier).filter_by(name=supplier_name).first()
            if not supplier:
                supplier=Supplier(name=supplier_name,contact_name=request.form.get('contact_name','').strip(),phone=request.form.get('phone','').strip()); db.add(supplier); db.flush()
            po=PurchaseOrder(order_no=request.form.get('order_no','').strip(),supplier_id=supplier.id,order_date=parse_system_date(request.form.get('order_date')),due_date=parse_system_date(request.form.get('due_date')),notes=request.form.get('notes','').strip())
            if po.due_date<po.order_date: raise ValueError()
            db.add(po); db.commit(); log('ثبت سفارش خرید',po.order_no); flash('سفارش خرید ثبت شد.','success'); return redirect(url_for('purchase_orders'))
        except Exception: db.rollback(); flash('اطلاعات سفارش خرید معتبر نیست یا شماره سفارش تکراری است.','error')
    return render_template('purchase_orders.html',orders=db.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all())

@app.route('/orders', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def orders():
    db=DB()
    if request.method=='POST':
        try:
            row=ProductionOrder(order_no=request.form.get('order_no','').strip(),part_id=int(request.form.get('part_id')),quantity=float(request.form.get('quantity')),due_date=parse_system_date(request.form.get('due_date')),notes=request.form.get('notes','').strip())
            if row.quantity<=0: raise ValueError()
            db.add(row); db.commit(); log('ثبت درخواست تولید',row.order_no); flash('درخواست تولید ثبت شد.','success'); return redirect(url_for('orders'))
        except Exception: db.rollback(); flash('اطلاعات سفارش معتبر نیست یا شماره سفارش تکراری است.','error')
    return render_template('orders.html',orders=db.query(ProductionOrder).order_by(ProductionOrder.id.desc()).all(),parts=db.query(Part).filter_by(active=True).all())

@app.route('/orders/<int:order_id>/approve', methods=['POST'])
@roles_required('admin','commerce')
def approve_order(order_id):
    db=DB(); row=db.get(ProductionOrder,order_id)
    if not row: abort(404)
    row.status='تأییدشده'; row.approved_by=session.get('username'); db.commit(); log('تأیید درخواست تولید',row.order_no); return redirect(url_for('orders'))


def _parse_mrp_excel_stream(file_storage):
    import openpyxl, re
    wb = openpyxl.load_workbook(file_storage, data_only=True)
    ws = None
    fmt = None
    header_row = None
    for sname in wb.sheetnames:
        candidate = wb[sname]
        for r in range(1, min(15, candidate.max_row + 1)):
            row_texts = [str(candidate.cell(r, c).value or '').strip() for c in range(1, min(20, candidate.max_column + 1))]
            joined = ' | '.join(row_texts)
            if ('كد كالا' in joined or 'کد کالا' in joined) and 'نام سیستمی' in joined:
                ws = candidate
                fmt = 'airbag'
                header_row = r
                break
            if ('كد قطعه' in joined or 'کد قطعه' in joined) and 'نام قطعه' in joined:
                ws = candidate
                fmt = 'seatbelt'
                header_row = r
                break
        if ws is not None:
            break

    if ws is None:
        return {'ok': False, 'error': 'ساختار فایل اکسل شناسایی نشد. فایل باید از قالب برنامه‌ریزی ایربگ یا کمربند ایمنی باشد.'}

    jalali_months = [
        'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
        'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'
    ]
    persian_digits = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')

    def normalize_code(val):
        if val is None:
            return ''
        if isinstance(val, (int, float)):
            if float(val).is_integer():
                return str(int(val)).strip()
            return str(val).strip()
        return str(val).translate(persian_digits).strip()

    def num_val(v):
        if v is None or isinstance(v, bool):
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).translate(persian_digits).strip().replace(',', '')
        try:
            return float(s)
        except Exception:
            return 0.0

    doc_date = ''
    for r in range(1, min(6, header_row)):
        for c in range(1, min(10, ws.max_column + 1)):
            val = str(ws.cell(r, c).value or '').translate(persian_digits).strip()
            m = re.search(r'(14\d{2}/\d{1,2}/\d{1,2})', val)
            if m:
                doc_date = m.group(1)
                break

    detected_year = doc_date.split('/')[0] if doc_date else '1405'
    periods = []
    items_raw = []

    if fmt == 'airbag':
        code_col = name_col = None
        for c in range(1, ws.max_column + 1):
            h = str(ws.cell(header_row, c).value or '').strip()
            if 'كد كالا' in h or 'کد کالا' in h:
                code_col = c
            elif 'نام سیستمی' in h:
                name_col = c

        date_row = header_row + 1
        week_cols = []
        month_cols = {}
        for c in range(1, ws.max_column + 1):
            v = str(ws.cell(date_row, c).value or '').translate(persian_digits).strip()
            m_date = re.match(r'^(14\d{2})/(\d{1,2})/(\d{1,2})$', v)
            if m_date:
                detected_year = m_date.group(1)
                m_idx = int(m_date.group(2))
                week_cols.append((c, v, m_idx))
            else:
                for idx, mname in enumerate(jalali_months, 1):
                    if mname in v and 'مانده' not in v:
                        month_cols[idx] = (c, mname)
                        break

        all_m_indices = sorted(set(list(month_cols.keys()) + [w[2] for w in week_cols]))
        for m_idx in all_m_indices:
            mname = jalali_months[m_idx - 1]
            m_weeks = [w for w in week_cols if w[2] == m_idx]
            start_d = m_weeks[0][1] if m_weeks else f"{detected_year}/{m_idx:02d}/01"
            end_d = f"{detected_year}/{m_idx:02d}/{'31' if m_idx <= 6 else ('30' if m_idx <= 11 else '29')}"
            periods.append({
                'key': f"m_{m_idx:02d}",
                'label': f"{mname} {detected_year}",
                'start_date': start_d,
                'end_date': end_d,
            })
        if len(periods) > 1:
            periods.insert(0, {
                'key': 'all',
                'label': f"کل بازه فایل ({periods[0]['label']} تا {periods[-1]['label']})",
                'start_date': periods[0]['start_date'],
                'end_date': periods[-1]['end_date'],
            })

        data_start = header_row + 3 if (week_cols and 'هفته' in str(ws.cell(header_row + 2, week_cols[0][0]).value or '')) else header_row + 2
        for r in range(data_start, ws.max_row + 1):
            code = normalize_code(ws.cell(r, code_col).value if code_col else None)
            name = str(ws.cell(r, name_col).value or '').strip() if name_col else ''
            if not code or 'تهیه کننده' in code or 'توضیحات' in code:
                continue
            p_weeks = {}
            p_totals = {}
            for m_idx in all_m_indices:
                pkey = f"m_{m_idx:02d}"
                m_weeks = [w for w in week_cols if w[2] == m_idx]
                w_vals = [int(round(num_val(ws.cell(r, w[0]).value))) for w in m_weeks]
                b4 = [0, 0, 0, 0]
                for idx_w, qv in enumerate(w_vals):
                    b4[min(idx_w, 3)] += qv
                m_col_info = month_cols.get(m_idx)
                m_tot = int(round(num_val(ws.cell(r, m_col_info[0]).value))) if m_col_info else sum(b4)
                if m_tot <= 0 and sum(b4) > 0:
                    m_tot = sum(b4)
                if m_tot > 0:
                    if sum(b4) == 0:
                        base_q = m_tot // 4
                        b4 = [base_q, base_q, base_q, m_tot - 3 * base_q]
                    elif sum(b4) != m_tot:
                        diff = m_tot - sum(b4)
                        b4[3] = max(0, b4[3] + diff)
                        if sum(b4) != m_tot:
                            base_q = m_tot // 4
                            b4 = [base_q, base_q, base_q, m_tot - 3 * base_q]
                p_weeks[pkey] = b4
                p_totals[pkey] = m_tot

            if len(periods) > 1:
                all_tot = sum(p_totals.values())
                all_b4 = [0, 0, 0, 0]
                if all_tot > 0:
                    m_list = [p_totals[f"m_{m_idx:02d}"] for m_idx in all_m_indices]
                    if len(m_list) <= 4:
                        for idx_m, mv in enumerate(m_list):
                            all_b4[idx_m] = mv
                    else:
                        for idx_m, mv in enumerate(m_list):
                            bucket = min(3, (idx_m * 4) // len(m_list))
                            all_b4[bucket] += mv
                p_weeks['all'] = all_b4
                p_totals['all'] = all_tot

            items_raw.append({'code': code, 'name': name, 'stage': '', 'period_weeks': p_weeks, 'period_totals': p_totals})

    elif fmt == 'seatbelt':
        code_col = name_col = stage_col = None
        for c in range(1, ws.max_column + 1):
            h = str(ws.cell(header_row, c).value or '').strip()
            if 'كد قطعه' in h or 'کد قطعه' in h:
                code_col = c
            elif 'نام قطعه' in h:
                name_col = c
            elif 'مرحله' in h:
                stage_col = c

        daily_cols = []
        month_cols = {}
        for c in range(1, ws.max_column + 1):
            h = str(ws.cell(header_row, c).value or '').translate(persian_digits).strip()
            m_md = re.match(r'^(\d{1,2})/(\d{1,2})$', h)
            if m_md:
                daily_cols.append((c, int(m_md.group(1)), int(m_md.group(2))))
            else:
                for idx, mname in enumerate(jalali_months, 1):
                    if mname in h and 'مانده' not in h:
                        month_cols[idx] = (c, mname)
                        break

        all_m_indices = sorted(set(list(month_cols.keys()) + [d[1] for d in daily_cols]))
        for m_idx in all_m_indices:
            mname = jalali_months[m_idx - 1]
            m_days = [d for d in daily_cols if d[1] == m_idx]
            start_d = f"{detected_year}/{m_idx:02d}/{m_days[0][2]:02d}" if m_days else f"{detected_year}/{m_idx:02d}/01"
            end_d = f"{detected_year}/{m_idx:02d}/{'31' if m_idx <= 6 else ('30' if m_idx <= 11 else '29')}"
            periods.append({
                'key': f"m_{m_idx:02d}",
                'label': f"{mname} {detected_year}",
                'start_date': start_d,
                'end_date': end_d,
            })
        if len(periods) > 1:
            periods.insert(0, {
                'key': 'all',
                'label': f"کل بازه فایل ({periods[0]['label']} تا {periods[-1]['label']})",
                'start_date': periods[0]['start_date'],
                'end_date': periods[-1]['end_date'],
            })

        for r in range(header_row + 1, ws.max_row + 1):
            code = normalize_code(ws.cell(r, code_col).value if code_col else None)
            name = str(ws.cell(r, name_col).value or '').strip() if name_col else ''
            stage = str(ws.cell(r, stage_col).value or '').strip() if stage_col else ''
            if not code or not any(ch.isdigit() for ch in code):
                continue
            p_weeks = {}
            p_totals = {}
            for m_idx in all_m_indices:
                pkey = f"m_{m_idx:02d}"
                m_days = [d for d in daily_cols if d[1] == m_idx]
                b4 = [0, 0, 0, 0]
                for col_i, _, d_int in m_days:
                    qv = int(round(num_val(ws.cell(r, col_i).value)))
                    if qv <= 0:
                        continue
                    b4[min(3, (d_int - 1) // 8)] += qv
                m_col_info = month_cols.get(m_idx)
                m_tot = int(round(num_val(ws.cell(r, m_col_info[0]).value))) if m_col_info else sum(b4)
                if m_tot <= 0 and sum(b4) > 0:
                    m_tot = sum(b4)
                if m_tot > 0:
                    if sum(b4) == 0:
                        base_q = m_tot // 4
                        b4 = [base_q, base_q, base_q, m_tot - 3 * base_q]
                    elif sum(b4) != m_tot:
                        diff = m_tot - sum(b4)
                        b4[3] = max(0, b4[3] + diff)
                        if sum(b4) != m_tot:
                            base_q = m_tot // 4
                            b4 = [base_q, base_q, base_q, m_tot - 3 * base_q]
                p_weeks[pkey] = b4
                p_totals[pkey] = m_tot

            if len(periods) > 1:
                all_tot = sum(p_totals.values())
                all_b4 = [0, 0, 0, 0]
                if all_tot > 0:
                    m_list = [p_totals[f"m_{m_idx:02d}"] for m_idx in all_m_indices]
                    if len(m_list) <= 4:
                        for idx_m, mv in enumerate(m_list):
                            all_b4[idx_m] = mv
                    else:
                        for idx_m, mv in enumerate(m_list):
                            bucket = min(3, (idx_m * 4) // len(m_list))
                            all_b4[bucket] += mv
                p_weeks['all'] = all_b4
                p_totals['all'] = all_tot

            items_raw.append({'code': code, 'name': name, 'stage': stage, 'period_weeks': p_weeks, 'period_totals': p_totals})

    return {'ok': True, 'format': fmt, 'doc_date': doc_date, 'periods': periods, 'items': items_raw}


def _explode_part_bom(db, root_part, target_qty, mode='first_stage'):
    results = []
    visited_path = set()

    def _walk(part_obj, needed_qty, level):
        if not part_obj or part_obj.id in visited_path or level > 12:
            return
        cat_txt = part_obj.category or ''
        is_subcontract = ('پیمانکاری' in cat_txt)
        is_raw = ('مواد اولیه' in cat_txt)
        disp = part_obj.name + (f" ـ {part_obj.stage_name}" if part_obj.stage_name and part_obj.stage_name not in part_obj.name else '')

        steps = db.query(RouteStep).filter_by(final_part_id=part_obj.id).order_by(RouteStep.sequence, RouteStep.id).all()
        has_children = any(st.input_part is not None for st in steps)

        if mode == 'first_stage' and is_subcontract and has_children:
            visited_path.add(part_obj.id)
            for st in steps:
                if not st.input_part:
                    continue
                unit_req = _bom_unit_requirement(st)
                if unit_req <= 0:
                    unit_req = float(st.quantity_per_output or 1.0)
                _walk(st.input_part, needed_qty * unit_req, level + 1)
            visited_path.remove(part_obj.id)
            return

        results.append({
            'part_id': part_obj.id,
            'code': part_obj.code,
            'display': disp,
            'stage': part_obj.stage_name or ('مواد اولیه' if is_raw else '—'),
            'category': cat_txt,
            'unit': part_obj.unit or 'عدد',
            'level': level,
            'quantity': max(1, int(round(needed_qty))),
            'raw_quantity': round(needed_qty, 4),
        })

        if mode == 'full_raw' and has_children:
            visited_path.add(part_obj.id)
            for st in steps:
                if not st.input_part:
                    continue
                unit_req = _bom_unit_requirement(st)
                if unit_req <= 0:
                    unit_req = float(st.quantity_per_output or 1.0)
                _walk(st.input_part, needed_qty * unit_req, level + 1)
            visited_path.remove(part_obj.id)

    _walk(root_part, target_qty, 0)

    merged = []
    idx_map = {}
    for item in results:
        pid = item['part_id']
        if pid in idx_map:
            m = merged[idx_map[pid]]
            m['raw_quantity'] = round(m['raw_quantity'] + item['raw_quantity'], 4)
            m['quantity'] = max(1, int(round(m['raw_quantity'])))
        else:
            idx_map[pid] = len(merged)
            merged.append(dict(item))
    return merged


@app.route('/api/mrp/bom-cascade', methods=['POST'])
@roles_required('admin','planning','commerce')
def api_mrp_bom_cascade():
    db = DB()
    try:
        data = request.get_json(silent=True) or request.form
        product_id_raw = str(data.get('product_id') or '').strip()
        part_id_raw = str(data.get('part_id') or '').strip()
        part_code_raw = str(data.get('part_code') or '').strip()
        mode = str(data.get('mode') or 'first_stage').strip()
        if mode not in ('first_stage', 'full_raw'):
            mode = 'first_stage'
        qty_raw = str(data.get('quantity') or '0').strip().replace(',', '')
        target_qty = float(qty_raw or 0)
        if target_qty <= 0:
            return {'ok': False, 'error': 'تعداد سفارش محصول یا قطعه باید بزرگ‌تر از صفر باشد.'}, 400

        if product_id_raw.isdigit():
            prod = db.get(CompanyProduct, int(product_id_raw))
            if not prod:
                return {'ok': False, 'error': 'محصول انتخاب‌شده یافت نشد.'}, 404
            all_rows = []
            for p_item in prod.items:
                if not p_item.part:
                    continue
                sub_qty = target_qty * float(p_item.qty_per_product or 1.0)
                exploded = _explode_part_bom(db, p_item.part, sub_qty, mode=mode)
                all_rows.extend(exploded)
            merged = []
            idx_map = {}
            for item in all_rows:
                pid = item['part_id']
                if pid in idx_map:
                    m = merged[idx_map[pid]]
                    m['raw_quantity'] = round(m['raw_quantity'] + item['raw_quantity'], 4)
                    m['quantity'] = max(1, int(round(m['raw_quantity'])))
                else:
                    idx_map[pid] = len(merged)
                    merged.append(dict(item))
            return {'ok': True, 'root_code': prod.code, 'root_name': prod.name, 'items': merged, 'count': len(merged)}

        root_part = None
        if part_id_raw.isdigit():
            root_part = db.get(Part, int(part_id_raw))
        elif part_code_raw:
            root_part = db.query(Part).filter_by(code=part_code_raw).first()
        if not root_part:
            return {'ok': False, 'error': 'قطعه نهایی انتخاب‌شده در سامانه یافت نشد.'}, 404

        merged = _explode_part_bom(db, root_part, target_qty, mode=mode)
        return {'ok': True, 'root_code': root_part.code, 'root_name': root_part.name, 'items': merged, 'count': len(merged)}
    except Exception as exc:
        return {'ok': False, 'error': f'خطا در محاسبه BOM: {exc}'}, 400

@app.route('/api/mrp/parse-excel', methods=['POST'])
@roles_required('admin','planning','commerce')
def api_mrp_parse_excel():
    f = request.files.get('excel_file')
    if not f or not f.filename:
        return {'ok': False, 'error': 'فایل اکسل انتخاب نشده است.'}, 400
    try:
        parsed = _parse_mrp_excel_stream(f)
        if not parsed.get('ok'):
            return parsed, 400
        db = DB()
        parts_by_code = {str(p.code).strip(): p for p in db.query(Part).filter_by(active=True).all()}
        matched_items = []
        unmatched_codes = []
        for it in parsed['items']:
            p_obj = parts_by_code.get(it['code'])
            if p_obj:
                disp = p_obj.name + (f" ـ {p_obj.stage_name}" if p_obj.stage_name and p_obj.stage_name not in p_obj.name else '')
                matched_items.append({
                    'part_id': p_obj.id,
                    'code': p_obj.code,
                    'display': disp,
                    'period_totals': it['period_totals'],
                    'period_weeks': it['period_weeks'],
                })
            else:
                if any(v > 0 for v in it['period_totals'].values()):
                    unmatched_codes.append(f"{it['code']} ({it['name']})")
        return {
            'ok': True,
            'format': 'ایربگ' if parsed['format'] == 'airbag' else 'کمربند ایمنی',
            'doc_date': parsed['doc_date'],
            'periods': parsed['periods'],
            'matched_items': matched_items,
            'unmatched_codes': unmatched_codes[:30],
            'unmatched_total': len(unmatched_codes),
        }
    except Exception as exc:
        return {'ok': False, 'error': f'خطا در خواندن فایل اکسل: {exc}'}, 400

@app.route('/mrp/new', methods=['GET'])
@roles_required('admin','planning','commerce')
def new_mrp():
    db=DB()
    return render_template('mrp_new.html',program=None,parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),company_products=db.query(CompanyProduct).order_by(CompanyProduct.name).all(), start_j='',end_j='',form_data=request.form,form_error=None)

@app.route('/mrp/<int:program_id>/edit', methods=['GET','POST'])
@roles_required('admin','planning','commerce')
def edit_mrp(program_id):
    db=DB(); program=db.get(MRPProgram,program_id)
    if not program: abort(404)
    return render_template('mrp_new.html', program=program, parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(), company_products=db.query(CompanyProduct).order_by(CompanyProduct.name).all(), start_j=gregorian_to_jalali_text(program.start_date), end_j=gregorian_to_jalali_text(program.end_date), form_data=request.form, form_error=None)

@app.route('/mrp', methods=['GET','POST'])
@roles_required('admin','planning','commerce')
def mrp():
    db=DB()
    if request.method=='POST':
        try:
            pid=request.form.get('program_id','').strip()
            title=request.form.get('title','').strip()
            start=jalali_to_gregorian_text(request.form.get('start_date')); end=jalali_to_gregorian_text(request.form.get('end_date'))
            program_type=(request.form.get('program_type') or 'قطعی').strip()
            if program_type not in ('قطعی','پیش‌بینی'): program_type='قطعی'
            try:
                horizon_weeks=int(request.form.get('horizon_weeks') or 4)
            except Exception:
                horizon_weeks=4
            if horizon_weeks not in (4,8,9,13,26,52):
                horizon_weeks=4 if program_type=='قطعی' else 13
            if not title or end<start: raise ValueError('نام برنامه و بازه تاریخ معتبر الزامی است.')
            rows=[]
            ids=request.form.getlist('part_id'); totals=request.form.getlist('total_quantity'); weeklys=request.form.getlist('weekly'); w1=request.form.getlist('week1'); w2=request.form.getlist('week2'); w3=request.form.getlist('week3'); w4=request.form.getlist('week4')
            for i,(part_id,total) in enumerate(zip(ids,totals)):
                if not part_id: continue
                part=db.get(Part,int(part_id)); qty=int(total)
                if not part or qty<=0: raise ValueError('کالا یا مقدار کل معتبر نیست.')
                is_weekly=(i < len(weeklys) and weeklys[i]=='1')
                vals=[int(x[i] or 0) for x in (w1,w2,w3,w4)] if is_weekly else []
                if is_weekly and (any(x<0 for x in vals) or sum(vals)!=qty): raise ValueError('جمع مقادیر چهار هفته باید دقیقاً برابر مقدار کل همان کالا باشد.')
                rows.append((part.id,qty,is_weekly,vals))
            if not rows: raise ValueError('حداقل یک کالا به برنامه اضافه کنید.')
            # Prevent parallel active MRP programs for the same part during overlapping date ranges.
            current_id=int(pid) if pid.isdigit() else None
            for part_id,qty,is_weekly,vals in rows:
                conflicts=db.query(MRPProgramItem).join(MRPProgram).filter(
                    MRPProgramItem.part_id==part_id,
                    MRPProgram.program_type==program_type,
                    MRPProgram.start_date<=end,
                    MRPProgram.end_date>=start
                ).all()
                if any(x.program_id != current_id for x in conflicts):
                    part=db.get(Part,part_id)
                    raise ValueError(f'برای قطعه «{part.code} - {part.name}» در این بازه یک برنامه {program_type} دیگر وجود دارد. مقدار برنامه قبلی را ویرایش کنید یا نوع برنامه را تغییر دهید.')
            if pid:
                program=db.get(MRPProgram,int(pid))
                if not program: abort(404)
                import json
                old={'title':program.title,'start':str(program.start_date),'end':str(program.end_date),'items':[{'code':x.part.code,'qty':x.total_quantity,'weekly':x.weekly,'weeks':[w.quantity for w in sorted(x.weeks,key=lambda z:z.week_no)]} for x in program.items]}
                db.add(MRPProgramRevision(program_id=program.id,version=program.version,snapshot=json.dumps(old,ensure_ascii=False),changed_by=session.get('username','')))
                program.version+=1
                for item in list(program.items): db.delete(item)
                db.flush()
            else:
                program=MRPProgram(title=title,start_date=start,end_date=end,program_type=program_type,horizon_weeks=horizon_weeks,created_by=session.get('username','')); db.add(program); db.flush()
            program.title=title; program.start_date=start; program.end_date=end; program.program_type=program_type; program.horizon_weeks=horizon_weeks
            for part_id,qty,is_weekly,vals in rows:
                item=MRPProgramItem(program_id=program.id,part_id=part_id,total_quantity=qty,weekly=is_weekly); db.add(item); db.flush()
                if is_weekly:
                    for n,val in enumerate(vals,1): db.add(MRPProgramWeek(item_id=item.id,week_no=n,quantity=val))
            db.commit(); log('ثبت/ویرایش برنامه MRP',program.title+' نسخه '+str(program.version)); flash('برنامه ذخیره شد.','success'); return redirect(url_for('mrp'))
        except Exception as exc:
            db.rollback()
            msg=str(exc) or 'اطلاعات برنامه معتبر نیست.'
            program=db.get(MRPProgram,int(request.form.get('program_id'))) if request.form.get('program_id','').isdigit() else None
            return render_template('mrp_new.html', program=program, parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(), company_products=db.query(CompanyProduct).order_by(CompanyProduct.name).all(), start_j='', end_j='', form_data=request.form, form_error=msg)
    today=datetime.now().date(); plans=db.query(MRPProgram).order_by(MRPProgram.start_date.desc(),MRPProgram.id.desc()).all()
    return render_template('mrp.html',plans=plans,today=today,parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),program=None)

# برنامه MRP پس از ثبت برنامه‌ریزی قابل اجراست و تأیید بازرگانی ندارد.

@app.route('/inventory', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def inventory():
    db=DB()
    def balance(part_id, location, contractor_id):
        total=0.0
        for row in db.query(InventoryTransaction).filter_by(part_id=part_id, location=location, contractor_id=contractor_id).all():
            if row.txn_type=='ورود': total += row.quantity
            elif row.txn_type=='خروج': total -= row.quantity
        return total
    if request.method=='POST':
        try:
            part_id=int(request.form.get('part_id')); contractor_id=int(request.form['contractor_id']) if request.form.get('contractor_id') else None
            source=request.form.get('location','انبار قطعات').strip(); txn_type=request.form.get('txn_type','ورود'); qty=float(request.form.get('quantity'))
            if qty<=0 or txn_type not in ['ورود','خروج','انتقال']: raise ValueError('مقدار یا نوع عملیات نامعتبر است')
            if not db.get(Part,part_id): raise ValueError('قطعه نامعتبر است')
            destination=request.form.get('destination','').strip()
            if txn_type in ['خروج','انتقال'] and balance(part_id,source,contractor_id)+1e-9 < qty:
                raise ValueError('موجودی مبدأ کافی نیست؛ ثبت خروج یا انتقال بیش از موجودی مجاز نیست.')
            txn_date=parse_system_date(request.form.get('txn_date'))
            ref=request.form.get('reference','').strip() or ('گردش-'+datetime.now().strftime('%Y%m%d%H%M%S%f'))
            notes=request.form.get('notes','').strip()
            if txn_type=='انتقال':
                if not destination or destination==source: raise ValueError('مقصد انتقال را درست انتخاب کنید')
                db.add(InventoryTransaction(txn_date=txn_date,part_id=part_id,contractor_id=contractor_id,location=source,txn_type='خروج',quantity=qty,reference=ref,notes='انتقال به '+destination+'؛ '+notes))
                db.add(InventoryTransaction(txn_date=txn_date,part_id=part_id,contractor_id=None,location=destination,txn_type='ورود',quantity=qty,reference=ref,notes='انتقال از '+source+'؛ '+notes))
            else:
                db.add(InventoryTransaction(txn_date=txn_date,part_id=part_id,contractor_id=contractor_id,location=source,txn_type=txn_type,quantity=qty,reference=ref,notes=notes))
            db.commit(); log('ثبت گردش انبار', '%s %s %s'%(db.get(Part,part_id).code,txn_type,qty)); flash('گردش کالا ثبت شد.','success'); return redirect(url_for('inventory'))
        except Exception as exc:
            db.rollback(); flash(str(exc) if str(exc) else 'اطلاعات گردش کالا معتبر نیست.','error')
    txns=db.query(InventoryTransaction).order_by(InventoryTransaction.txn_date.desc(),InventoryTransaction.id.desc()).limit(300).all()
    balances={}
    for t in db.query(InventoryTransaction).all():
        key=(t.part_id,t.location,t.contractor_id); balances[key]=balances.get(key,0)+(t.quantity if t.txn_type=='ورود' else -t.quantity if t.txn_type=='خروج' else 0)
    return render_template('inventory.html',txns=txns,parts=db.query(Part).filter_by(active=True).all(),contractors=db.query(Contractor).filter_by(active=True).all(),balances=balances)

@app.route('/receipts', methods=['GET'])
@roles_required('admin','commerce')
def receipts():
    return _receipts_page()

@app.route('/receipts/new', methods=['GET','POST'], endpoint='receipt_new')
@roles_required('admin','commerce')
def receipt_new():
    return _receipt_new_page()

def _receipts_page():
    db=DB()
    receipts_rows=db.query(Receipt).order_by(Receipt.id.desc()).limit(500).all()
    rows=[]
    for r in receipts_rows:
        rows.append({'kind':'مجوز ورود','document_no':r.document_no or str(r.id),'date':r.receipt_date,'part':r.part,'quantity':r.quantity,'unit':r.unit or 'عدد','counterparty':r.counterparty_name or (r.contractor.name if r.contractor else '—'),'warehouse':r.warehouse or 'انبار قطعات','document_type':r.document_type or 'خرید داخلی','url':url_for('receipt_edit',document_no=r.document_no or r.id)})
    for doc in db.query(TransferDocument).order_by(TransferDocument.id.desc()).all():
        for line in db.query(TransferLine).filter_by(document_id=doc.id).all():
            rows.append({'kind':'انتقال','document_no':doc.document_no,'date':doc.transfer_date,'part':line.part,'quantity':line.quantity,'unit':line.unit,'counterparty':doc.source_name,'warehouse':doc.destination_name,'document_type':line.document_type,'url':url_for('transfer_edit',doc_id=doc.id)})
    rows.sort(key=lambda x: (x['date'] or datetime.min.date(), x['document_no']), reverse=True)
    return render_template('receipts.html',receipts=rows)

def _apply_bom_material_consumption(db, receipt_lines, contractor, document_no, txn_date):
    """Apply BOM consumption atomically for first and subsequent production stages.

    First-stage cutting/injection consumes raw material by gross weight and records
    the gross-net difference as scrap. Later stages consume one or more predecessor
    parts using RouteStep.quantity_per_output; no scrap is recorded for those stages.
    """
    if not contractor:
        return
    contractor_loc = str(contractor.contractor_code or contractor.name)
    requirements = {}
    scrap_totals = {}
    consumption_notes = {}

    for output_part, output_qty in receipt_lines:
        rows = db.query(RouteStep).filter_by(final_part_id=output_part.id).all()
        if not rows:
            raise ValueError('برای قطعه ' + output_part.code + '، BOM تعریف نشده است.')

        # First production stage: raw material is consumed by gross weight.
        if output_part.category == 'پیمانکاری فلزی' and output_part.stage_name == 'برشکاری':
            expected_category = 'مواد اولیه فلزی'
        elif output_part.category == 'پیمانکاری پلیمری' and output_part.stage_name in ('تزریق پلاستیک', 'تزریق و پلیسه گیری'):
            expected_category = 'مواد اولیه پلیمری'
        else:
            expected_category = None

        if expected_category:
            material_rows = [r for r in rows if r.input_part and r.input_part.category == expected_category]
            if not material_rows:
                raise ValueError('برای قطعه تولیدی ' + output_part.code + '، BOM مواد اولیه ' + expected_category + ' ثبت نشده است.')
            for row in material_rows:
                if row.gross_weight_g is None or row.net_weight_g is None or row.gross_weight_g <= 0 or row.net_weight_g <= 0 or row.gross_weight_g < row.net_weight_g:
                    raise ValueError('وزن خالص و ناخالص BOM برای قطعه ' + output_part.code + ' معتبر یا کامل نیست.')
                raw = row.input_part
                gross_g = float(row.gross_weight_g) * float(output_qty)
                scrap_g = (float(row.gross_weight_g) - float(row.net_weight_g)) * float(output_qty)
                unit = (raw.unit or 'کیلوگرم').strip()
                if unit == 'گرم':
                    gross_qty, scrap_qty = gross_g, scrap_g
                elif unit == 'تن':
                    gross_qty, scrap_qty = gross_g / 1000000.0, scrap_g / 1000000.0
                else:
                    gross_qty, scrap_qty = gross_g / 1000.0, scrap_g / 1000.0
                requirements[raw.id] = (raw, requirements.get(raw.id, (raw, 0.0))[1] + gross_qty)
                scrap_totals[raw.id] = scrap_totals.get(raw.id, 0.0) + scrap_qty
                consumption_notes[raw.id] = 'مصرف مواد اولیه طبق BOM مرحله اول'
        else:
            # Subsequent stage: consume every predecessor part in the BOM.
            predecessor_rows = [r for r in rows if r.input_part and r.input_part.category in ('پیمانکاری فلزی', 'پیمانکاری پلیمری')]
            if not predecessor_rows:
                raise ValueError('برای قطعه مرحله ' + (output_part.stage_name or output_part.code) + '، قطعه پیش‌نیاز در BOM تعریف نشده است.')
            for row in predecessor_rows:
                ratio = float(row.quantity_per_output or 0)
                if ratio <= 0:
                    raise ValueError('مقدار مصرف پیش‌نیاز ' + row.input_part.code + ' در BOM باید بیشتر از صفر باشد.')
                needed = ratio * float(output_qty)
                predecessor = row.input_part
                requirements[predecessor.id] = (predecessor, requirements.get(predecessor.id, (predecessor, 0.0))[1] + needed)
                consumption_notes[predecessor.id] = 'مصرف قطعه پیش‌نیاز طبق BOM مرحله ' + (output_part.stage_name or '')

    # Validate all required components before writing any consumption transaction.
    for part_id, (component, needed) in requirements.items():
        balance = sum((tx.quantity if tx.txn_type == 'ورود' else -tx.quantity if tx.txn_type == 'خروج' else 0)
                      for tx in db.query(InventoryTransaction).filter_by(part_id=part_id, location=contractor_loc, contractor_id=contractor.id).all())
        if balance + 1e-9 < needed:
            raise ValueError('موجودی پیش‌نیاز ' + component.code + ' نزد پیمانکار ' + contractor.name + ' کافی نیست؛ موجودی: ' + str(round(balance, 6)) + '، مصرف موردنیاز: ' + str(round(needed, 6)) + ' ' + (component.unit or 'عدد'))

    for part_id, (component, needed) in requirements.items():
        db.add(InventoryTransaction(txn_date=txn_date, part_id=part_id, contractor_id=contractor.id,
            location=contractor_loc, txn_type='خروج', quantity=needed, reference=document_no,
            notes=consumption_notes.get(part_id, 'مصرف طبق BOM')))
        scrap_qty = scrap_totals.get(part_id, 0.0)
        if scrap_qty > 1e-12:
            if (component.category or '') == 'مواد اولیه پلیمری':
                sprue_part = db.query(Part).filter_by(code='SPRUE-' + component.code).first()
                if not sprue_part:
                    sprue_part = Part(
                        code='SPRUE-' + component.code,
                        name='راهگاه ' + component.name,
                        category='مواد اولیه پلیمری',
                        unit=component.unit or 'کیلوگرم',
                        stage1_cutting=False,
                        active=True,
                        notes='ایجاد خودکار جهت ثبت راهگاه پلیمری نزد پیمانکار'
                    )
                    db.add(sprue_part)
                    db.flush()
                db.add(InventoryTransaction(txn_date=txn_date, part_id=sprue_part.id, contractor_id=contractor.id,
                    location=contractor_loc, txn_type='ورود', quantity=scrap_qty, reference=document_no,
                    notes='ثبت خودکار راهگاه پلیمری نزد پیمانکار بر اساس اختلاف وزن ناخالص و خالص BOM'))
            else:
                db.add(InventoryTransaction(txn_date=txn_date, part_id=part_id, contractor_id=None,
                    location='انبار ضایعات', txn_type='ورود', quantity=scrap_qty, reference=document_no,
                    notes='ثبت خودکار ضایعات بر اساس اختلاف وزن ناخالص و خالص BOM مرحله اول'))


@app.route('/receipts/<document_no>/edit', methods=['GET','POST'])
@roles_required('admin','commerce')
def receipt_edit(document_no):
    db=DB(); rows=db.query(Receipt).filter_by(document_no=document_no).order_by(Receipt.id).all()
    if not rows: abort(404)
    warehouses=['انبار قطعات','انبار مواد اولیه','انبار ضایعات','انبار در جریان مشهد']
    if request.method=='POST':
        try:
            cp_raw=request.form.get('counterparty','').strip(); warehouse=request.form.get('warehouse','').strip()
            if not cp_raw or warehouse not in warehouses: raise ValueError('طرف مقابل و انبار را مشخص کنید.')
            contractor=None
            for c in db.query(Contractor).filter_by(active=True).all():
                if cp_raw in (c.name,str(c.contractor_code or ''),(str(c.contractor_code or '')+' - '+c.name).strip(' -')): contractor=c; break
            cp_name=contractor.name if contractor else cp_raw
            codes=request.form.getlist('part_code[]'); qtys=request.form.getlist('quantity[]'); units=request.form.getlist('unit[]'); types=request.form.getlist('document_type[]'); notes=request.form.getlist('line_notes[]'); dests=request.form.getlist('destination_contractor[]')
            lines=[]
            for i,code in enumerate(codes):
                if not code.strip(): continue
                part=db.query(Part).filter_by(code=code.strip(),active=True).first(); q=float(qtys[i]); typ=types[i] if i<len(types) else ''
                if not part or q<=0 or typ not in ['خرید داخلی','رسید محصول خرید خدمات']: raise ValueError('اطلاعات یکی از اقلام نامعتبر است.')
                if typ == 'رسید محصول خرید خدمات' and contractor is None: raise ValueError('برای رسید محصول خرید خدمات باید پیمانکار تولیدکننده به‌عنوان طرف مقابل انتخاب شود.')
                dest=None; raw=dests[i].strip() if i<len(dests) else ''
                if warehouse=='انبار در جریان مشهد':
                    dest=next((c for c in db.query(Contractor).filter_by(active=True).all() if raw in (c.name,str(c.contractor_code or ''),(str(c.contractor_code or '')+' - '+c.name).strip(' -'))),None)
                    if not dest: raise ValueError('پیمانکار مقصد هر قلم را انتخاب کنید.')
                lines.append((part,q,part.unit or 'عدد',typ,notes[i] if i<len(notes) else '',dest))
            if not lines: raise ValueError('حداقل یک قلم لازم است.')
            # Rebuild the source contractor balance by removing this document's prior ledger first,
            # then validate all required withdrawals together before adding replacement rows.
            db.query(InventoryTransaction).filter_by(reference=document_no).delete(synchronize_session=False)
            if contractor:
                source_loc=str(contractor.contractor_code or contractor.name)
                required={}
                for part,q,unit,typ,note,dest in lines:
                    # Service-production receipt consumes BOM raw material; it does NOT
                    # require or withdraw an identical finished-part code from contractor stock.
                    if typ == 'رسید محصول خرید خدمات': continue
                    if dest is not None and dest.id==contractor.id: continue
                    required[part.id]=(part,required.get(part.id,(part,0))[1]+q)
                for pid,(part,total_qty) in required.items():
                    bal=sum((tx.quantity if tx.txn_type=='ورود' else -tx.quantity if tx.txn_type=='خروج' else 0) for tx in db.query(InventoryTransaction).filter_by(part_id=pid,location=source_loc,contractor_id=contractor.id).all())
                    if bal+1e-9<total_qty: raise ValueError('موجودی پیمانکار مبدأ برای قطعه '+part.code+' کافی نیست.')
            # Remove old receipt rows and replace them while retaining the document number.
            for r in rows: db.delete(r)
            now=parse_system_date(request.form.get('receipt_date'))
            for part,q,unit,typ,note,dest in lines:
                db.add(Receipt(receipt_date=now,contractor_id=contractor.id if contractor else None,part_id=part.id,quantity=q,quality_status='سالم',notes=note,document_no=document_no,counterparty_type='طرف مقابل',counterparty_name=cp_name,warehouse=warehouse,destination_contractor_id=dest.id if dest else None,unit=unit or 'عدد',document_type=typ))
                loc=str(dest.contractor_code or dest.name) if dest else warehouse; cid=dest.id if dest else None
                db.add(InventoryTransaction(txn_date=now,part_id=part.id,contractor_id=cid,location=loc,txn_type='ورود',quantity=q,reference=document_no,notes='اصلاح مجوز ورود؛ '+cp_name))
                if contractor and typ != 'رسید محصول خرید خدمات' and contractor.id != (dest.id if dest else None):
                    source_loc=str(contractor.contractor_code or contractor.name)
                    db.add(InventoryTransaction(txn_date=now,part_id=part.id,contractor_id=contractor.id,location=source_loc,txn_type='خروج',quantity=q,reference=document_no,notes='خروج بابت اصلاح مجوز ورود '+document_no))
            db.flush()
            bom_receipt_lines=[(part,q) for part,q,unit,typ,note,dest in lines if typ == 'رسید محصول خرید خدمات']
            _apply_bom_material_consumption(db, bom_receipt_lines, contractor, document_no, now)
            db.commit(); log('ویرایش مجوز ورود',document_no); flash('مجوز ورود و موجودی‌های مرتبط اصلاح شد.','success'); return redirect(url_for('receipts'))
        except Exception as exc: db.rollback(); flash(str(exc) or 'خطا در ویرایش مجوز ورود','error')
    rows=db.query(Receipt).filter_by(document_no=document_no).order_by(Receipt.id).all()
    return render_template('receipt_edit.html',rows=rows,parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),contractors=db.query(Contractor).filter_by(active=True).all(),suppliers=db.query(Supplier).filter_by(active=True).all(),warehouses=warehouses)

def _receipt_new_page():
    db=DB()
    warehouses=['انبار قطعات','انبار مواد اولیه','انبار ضایعات','انبار در جریان مشهد']
    if request.path == '/receipts/new' and request.method=='POST':
        try:
            cp_raw=request.form.get('counterparty','').strip()
            contractor_id=None
            cp_name=cp_raw
            for candidate in db.query(Contractor).filter_by(active=True).all():
                if cp_raw in (candidate.name, str(candidate.contractor_code or ''), (str(candidate.contractor_code or '')+' - '+candidate.name).strip(' -')):
                    contractor_id=candidate.id; cp_name=candidate.name; break
            warehouse=request.form.get('warehouse','').strip()
            if warehouse not in warehouses: raise ValueError('انبار تحویل‌گیرنده را انتخاب کنید.')
            if not cp_name: raise ValueError('طرف مقابل را مشخص کنید.')
            part_codes=request.form.getlist('part_code[]'); quantities=request.form.getlist('quantity[]'); units=request.form.getlist('unit[]'); line_notes=request.form.getlist('line_notes[]'); dest_values=request.form.getlist('destination_contractor[]'); doc_types=request.form.getlist('document_type[]')
            lines=[]
            for i,code in enumerate(part_codes):
                if not code.strip(): continue
                part=db.query(Part).filter_by(code=code.strip(),active=True).first(); qty=float(quantities[i])
                if not part or qty<=0: raise ValueError('کد کالا یا مقدار یکی از اقلام نامعتبر است: '+code)
                dest_raw=dest_values[i].strip() if i<len(dest_values) else ''
                line_dest=None
                if warehouse=='انبار در جریان مشهد':
                    for candidate in db.query(Contractor).filter_by(active=True).all():
                        if dest_raw in (candidate.name,str(candidate.contractor_code or ''),(str(candidate.contractor_code or '')+' - '+candidate.name).strip(' -')): line_dest=candidate; break
                    if not line_dest: raise ValueError('پیمانکار مقصد هر ردیف را با کد یا نام معتبر انتخاب کنید.')
                typ=doc_types[i] if i<len(doc_types) else '';
                if typ not in ['خرید داخلی','رسید محصول خرید خدمات']: raise ValueError('نوع سند هر قلم را انتخاب کنید.')
                if typ == 'رسید محصول خرید خدمات' and contractor_id is None: raise ValueError('برای رسید محصول خرید خدمات باید پیمانکار تولیدکننده را به‌عنوان طرف مقابل انتخاب کنید.')
                # Unit is always taken from the master part record, never from editable form text.
                lines.append((part,qty,part.unit or 'عدد',line_notes[i] if i<len(line_notes) else '',line_dest,typ))
            if not lines: raise ValueError('حداقل یک قلم کالا باید ثبت شود.')
            # Validate the complete source withdrawal by part before writing any ledger rows.
            if contractor_id:
                source_contractor=db.get(Contractor,contractor_id)
                source_loc=str(source_contractor.contractor_code or source_contractor.name)
                required={}
                for part,qty,unit,line_note,line_dest,doc_type in lines:
                    # Production receipts are validated against BOM raw material below,
                    # not against an identical finished-part balance at the contractor.
                    if doc_type == 'رسید محصول خرید خدمات': continue
                    if line_dest is not None and line_dest.id == contractor_id: continue
                    required[part.id]=(part,required.get(part.id,(part,0))[1]+qty)
                for pid,(part,total_qty) in required.items():
                    source_balance=sum((tx.quantity if tx.txn_type=='ورود' else -tx.quantity if tx.txn_type=='خروج' else 0) for tx in db.query(InventoryTransaction).filter_by(part_id=pid,location=source_loc,contractor_id=contractor_id).all())
                    if source_balance + 1e-9 < total_qty:
                        raise ValueError('موجودی پیمانکار مبدأ برای قطعه '+part.code+' کافی نیست؛ موجودی: '+str(source_balance)+'، مقدار موردنیاز: '+str(total_qty))
            now=datetime.now().date(); doc_no='VR-'+now.strftime('%Y%m%d')+'-'+str((db.query(Receipt).count()+1)).zfill(5)
            for part,qty,unit,line_note,line_dest,doc_type in lines:
                r=Receipt(receipt_date=now,contractor_id=contractor_id,part_id=part.id,quantity=qty,quality_status='سالم',notes=' | '.join(x for x in [line_note,request.form.get('notes','').strip()] if x),document_no=doc_no,counterparty_type='طرف مقابل',counterparty_name=cp_name,warehouse=warehouse,destination_contractor_id=line_dest.id if line_dest else None,unit=unit,document_type=doc_type)
                db.add(r); db.flush()
                if warehouse=='انبار در جریان مشهد':
                    # انبار در جریان فقط ثبت سندی است؛ موجودی به پیمانکار مقصد هر ردیف تخصیص می‌یابد.
                    loc=str(line_dest.contractor_code or line_dest.name); stock_contractor_id=line_dest.id
                else:
                    loc=warehouse; stock_contractor_id=None
                db.add(InventoryTransaction(txn_date=now,part_id=part.id,contractor_id=stock_contractor_id,location=loc,txn_type='ورود',quantity=qty,reference=doc_no,notes='مجوز ورود از '+cp_name+'؛ '+('در جریان به مقصد '+line_dest.name if line_dest else warehouse)))
                if contractor_id and doc_type != 'رسید محصول خرید خدمات' and contractor_id != (line_dest.id if line_dest else None):
                    source_contractor=db.get(Contractor,contractor_id)
                    source_loc=str(source_contractor.contractor_code or source_contractor.name)
                    db.add(InventoryTransaction(txn_date=now,part_id=part.id,contractor_id=contractor_id,location=source_loc,txn_type='خروج',quantity=qty,reference=doc_no,notes='خروج بابت مجوز ورود '+doc_no))
            db.flush()
            bom_receipt_lines=[(part,qty) for part,qty,unit,line_note,line_dest,doc_type in lines if doc_type == 'رسید محصول خرید خدمات']
            _apply_bom_material_consumption(db, bom_receipt_lines, db.get(Contractor, contractor_id) if contractor_id else None, doc_no, now)
            db.commit(); log('ثبت مجوز ورود',doc_no+' / '+cp_name+' / '+str(len(lines))+' قلم'); flash('مجوز ورود با شماره '+doc_no+' ثبت شد.','success'); return redirect(url_for('receipts'))
        except Exception as exc:
            db.rollback(); flash(str(exc) or 'اطلاعات مجوز ورود معتبر نیست.','error')
    if request.path == '/receipts/new':
        return render_template('receipt_form.html',parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),contractors=db.query(Contractor).filter_by(active=True).order_by(Contractor.name).all(),suppliers=db.query(Supplier).filter_by(active=True).order_by(Supplier.name).all(),warehouses=warehouses,document_types=['خرید داخلی','رسید محصول خرید خدمات'])
    return redirect(url_for('receipts'))


TRANSFER_TYPES=['عودت جهت اصلاح','برگشت قطعه اصلاح‌شده','انتقال بین انبار','برگشت ضایعات','ضایعات']
COMPANY_WAREHOUSES=['انبار قطعات','انبار مواد اولیه','انبار ضایعات','انبار در جریان مشهد']
def transfer_location(db, raw):
    raw=(raw or '').strip()
    for c in db.query(Contractor).filter_by(active=True).all():
        if raw in (c.name,str(c.contractor_code or ''),(str(c.contractor_code or '')+' - '+c.name).strip(' -')):
            return c.name,c.id,str(c.contractor_code or c.name),c.id
    if raw in COMPANY_WAREHOUSES: return raw,None,raw,None
    raise ValueError('مبدأ یا مقصد باید از انبارهای شرکت یا پیمانکاران فعال انتخاب شود.')
def apply_transfer_ledger(db, doc, lines, sign=1):
    for part,qty,unit,typ,note in lines:
        for name,cid,loc,contractor_id,txn in [(doc.source_name,doc.source_contractor_id,doc.source_name,doc.source_contractor_id,'خروج'),(doc.destination_name,doc.destination_contractor_id,doc.destination_name,doc.destination_contractor_id,'ورود')]:
            db.add(InventoryTransaction(txn_date=doc.transfer_date,part_id=part.id,contractor_id=contractor_id,location=loc,txn_type=txn,quantity=qty,reference=doc.document_no,notes=typ+'؛ '+(note or '')))

@app.route('/transfers',methods=['GET'])
@roles_required('admin','commerce','planning')
def transfers():
    return redirect(url_for('receipts'))

@app.route('/transfers/new',methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def transfer_new(): return transfer_form(None)

@app.route('/transfers/<int:doc_id>/edit',methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def transfer_edit(doc_id): return transfer_form(doc_id)

def transfer_form(doc_id):
    db=DB(); doc=db.get(TransferDocument,doc_id) if doc_id else None
    oldlines=db.query(TransferLine).filter_by(document_id=doc_id).all() if doc else []
    if doc_id and not doc: abort(404)
    if request.method=='POST':
        try:
            source=transfer_location(db,request.form.get('source')); dest=transfer_location(db,request.form.get('destination'))
            if source[0]==dest[0]: raise ValueError('مبدأ و مقصد نمی‌توانند یکسان باشند.')
            dt=iran_today()
            codes=request.form.getlist('part_code[]'); qtys=request.form.getlist('quantity[]'); units=request.form.getlist('unit[]'); types=request.form.getlist('document_type[]'); notes=request.form.getlist('line_notes[]'); lines=[]
            for i,code in enumerate(codes):
                if not code.strip(): continue
                part=db.query(Part).filter_by(code=code.strip(),active=True).first(); q=float(qtys[i]); typ=types[i] if i<len(types) else ''
                if not part or q<=0 or typ not in TRANSFER_TYPES: raise ValueError('کد کالا، مقدار یا نوع سند یکی از اقلام نامعتبر است.')
                lines.append((part,q,part.unit or 'عدد',typ,notes[i] if i<len(notes) else ''))
            if not lines: raise ValueError('حداقل یک قلم کالا اضافه کنید.')
            if doc:
                # Remove the old effect and validate the replacement against the restored balances.
                db.query(InventoryTransaction).filter_by(reference=doc.document_no).delete(synchronize_session=False)
                for ln in oldlines: db.delete(ln)
                db.flush()
            else:
                doc=TransferDocument(document_no='TR-'+datetime.now().strftime('%Y%m%d')+'-'+str(db.query(TransferDocument).count()+1).zfill(5),transfer_date=dt,source_name=source[0],source_contractor_id=source[1],destination_name=dest[0],destination_contractor_id=dest[1],notes=request.form.get('notes','').strip()); db.add(doc); db.flush()
            doc.transfer_date=dt; doc.source_name=source[0]; doc.source_contractor_id=source[1]; doc.destination_name=dest[0]; doc.destination_contractor_id=dest[1]; doc.notes=request.form.get('notes','').strip()
            # Validate aggregate quantities per part to prevent duplicate rows bypassing stock control.
            required={}
            for part,q,unit,typ,note in lines:
                required[part.id]=(part,required.get(part.id,(part,0))[1]+q)
            source_loc=source[2]; source_cid=source[3]
            for pid,(part,total_qty) in required.items():
                bal=sum((t.quantity if t.txn_type=='ورود' else -t.quantity if t.txn_type=='خروج' else 0) for t in db.query(InventoryTransaction).filter_by(part_id=pid,location=source_loc,contractor_id=source_cid).all())
                if bal+1e-9<total_qty: raise ValueError('موجودی مبدأ برای '+part.code+' کافی نیست؛ موجودی: '+str(bal)+'، مقدار موردنیاز: '+str(total_qty))
            for part,q,unit,typ,note in lines:
                db.add(TransferLine(document_id=doc.id,part_id=part.id,quantity=q,unit=unit,document_type=typ,notes=note))
                db.add(InventoryTransaction(txn_date=dt,part_id=part.id,contractor_id=source_cid,location=source_loc,txn_type='خروج',quantity=q,reference=doc.document_no,notes=typ+'؛ '+note))
                db.add(InventoryTransaction(txn_date=dt,part_id=part.id,contractor_id=dest[3],location=dest[2],txn_type='ورود',quantity=q,reference=doc.document_no,notes=typ+'؛ '+note))
            db.commit(); log('ثبت/ویرایش انتقال بین انبار',doc.document_no); flash('سند انتقال ذخیره شد: '+doc.document_no,'success'); return redirect(url_for('receipts'))
        except Exception as exc: db.rollback(); flash(str(exc) or 'خطا در ثبت انتقال','error')
    doc=db.get(TransferDocument,doc_id) if doc_id else None; oldlines=db.query(TransferLine).filter_by(document_id=doc_id).all() if doc else []
    return render_template('transfer_form.html',doc=doc,lines=oldlines,now_date=gregorian_to_jalali_text(iran_today()),parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),contractors=db.query(Contractor).filter_by(active=True).all(),warehouses=COMPANY_WAREHOUSES,types=TRANSFER_TYPES)

@app.route('/initial-balances')
@roles_required('admin','commerce','planning')
def initial_balances():
    db=DB(); docs=db.query(InitialBalanceDocument).order_by(InitialBalanceDocument.document_date.desc(), InitialBalanceDocument.id.desc()).all()
    rows=[]
    for d in docs:
        lines=db.query(InitialBalanceLine).filter_by(document_id=d.id).all()
        rows.append({'doc':d,'count':len(lines),'total':sum(x.quantity for x in lines)})
    return render_template('initial_balances.html', rows=rows)

@app.route('/initial-balances/new', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def initial_balance_new(): return initial_balance_form(None)

@app.route('/initial-balances/<int:doc_id>/edit', methods=['GET','POST'])
@roles_required('admin','commerce','planning')
def initial_balance_edit(doc_id): return initial_balance_form(doc_id)

def initial_balance_form(doc_id):
    db=DB(); doc=db.get(InitialBalanceDocument,doc_id) if doc_id else None
    if doc_id and not doc: abort(404)
    oldlines=db.query(InitialBalanceLine).filter_by(document_id=doc_id).all() if doc else []
    if request.method=='POST':
        try:
            raw=request.form.get('location','').strip()
            loc=transfer_location(db,raw)
            dt=iran_today()
            codes=request.form.getlist('part_code[]'); quantities=request.form.getlist('quantity[]'); units=request.form.getlist('unit[]'); notes=request.form.getlist('line_notes[]')
            lines=[]
            for i,code in enumerate(codes):
                if not code.strip(): continue
                part=db.query(Part).filter_by(code=code.strip(),active=True).first()
                q=float(quantities[i])
                if not part or q<=0: raise ValueError('کد کالا یا مقدار یکی از اقلام معتبر نیست.')
                lines.append((part,q,part.unit or 'عدد',notes[i] if i<len(notes) else ''))
            if not lines: raise ValueError('حداقل یک قلم کالا وارد کنید.')
            if doc:
                db.query(InventoryTransaction).filter_by(reference=doc.document_no).delete(synchronize_session=False)
                for x in oldlines: db.delete(x)
                db.flush()
            else:
                doc=InitialBalanceDocument(document_no='OB-'+datetime.now().strftime('%Y%m%d')+'-'+str(db.query(InitialBalanceDocument).count()+1).zfill(5),document_date=dt,location_name=loc[0],contractor_id=loc[1],notes=request.form.get('notes','').strip())
                db.add(doc); db.flush()
            doc.document_date=dt; doc.location_name=loc[0]; doc.contractor_id=loc[1]; doc.notes=request.form.get('notes','').strip()
            for part,q,unit,note in lines:
                db.add(InitialBalanceLine(document_id=doc.id,part_id=part.id,quantity=q,unit=unit,notes=note))
                db.add(InventoryTransaction(txn_date=dt,part_id=part.id,contractor_id=loc[3],location=loc[2],txn_type='ورود',quantity=q,reference=doc.document_no,notes='مانده اولیه؛ '+note))
            db.commit(); log('ثبت/ویرایش مانده اولیه',doc.document_no); flash('سند مانده اولیه ذخیره شد: '+doc.document_no,'success'); return redirect(url_for('initial_balances'))
        except Exception as exc:
            db.rollback(); flash(str(exc) or 'خطا در ثبت مانده اولیه','error')
    doc=db.get(InitialBalanceDocument,doc_id) if doc_id else None
    oldlines=db.query(InitialBalanceLine).filter_by(document_id=doc_id).all() if doc else []
    return render_template('initial_balance_form.html',doc=doc,lines=oldlines,now_date=gregorian_to_jalali_text(iran_today()),parts=db.query(Part).filter_by(active=True).order_by(Part.code).all(),contractors=db.query(Contractor).filter_by(active=True).all(),warehouses=COMPANY_WAREHOUSES)

@app.route('/fiscal-years', methods=['GET','POST'])
@roles_required('admin')
def fiscal_years():
    db=DB()
    if request.method=='POST':
        try:
            fy=FiscalYear(name=request.form.get('name','').strip(),start_date=parse_system_date(request.form.get('start_date')),end_date=parse_system_date(request.form.get('end_date')))
            if fy.end_date<fy.start_date: raise ValueError()
            db.add(fy); db.commit(); log('تعریف سال مالی',fy.name); flash('سال مالی ثبت شد.','success'); return redirect(url_for('fiscal_years'))
        except Exception: db.rollback(); flash('اطلاعات سال مالی معتبر نیست.','error')
    return render_template('fiscal_years.html',years=db.query(FiscalYear).order_by(FiscalYear.start_date.desc()).all())

@app.route('/fiscal-years/<int:fy_id>/activate',methods=['POST'])
@roles_required('admin')
def activate_fiscal_year(fy_id):
    db=DB(); fy=db.get(FiscalYear,fy_id)
    if not fy or fy.closed: abort(400)
    for x in db.query(FiscalYear).all(): x.active=False
    fy.active=True; db.commit(); log('انتخاب سال مالی فعال',fy.name); return redirect(url_for('fiscal_years'))

@app.route('/fiscal-years/<int:fy_id>/close',methods=['POST'])
@roles_required('admin')
def close_fiscal_year(fy_id):
    db=DB(); fy=db.get(FiscalYear,fy_id)
    if not fy: abort(404)
    fy.closed=True; fy.active=False; db.commit(); log('بستن سال مالی',fy.name); return redirect(url_for('fiscal_years'))

REPORT_CATALOG = [
    {'key':'contractors','group':'پیمانکاران','title':'عملکرد پیمانکاران','desc':'مقایسه مقدار تحویل، تحویل سالم و مردودی به تفکیک پیمانکار','icon':'♙'},
    {'key':'program_performance','group':'تولید و برنامه‌ریزی','title':'عملکرد برنامه تولید؛ تحویل و مانده','desc':'مقدار برنامه، تحویل سالم، مردودی، مانده و درصد پیشرفت هر کد کالا','icon':'📊'},
    {'key':'otd','group':'تولید و برنامه‌ریزی','title':'گزارش OTD (تحویل به‌موقع پیمانکاران)','desc':'ارزیابی نظم تحویل هفتگی (۲۵٪ به ازای هر هفته دارای ارسال سالم) یا بازه ماهانه بر اساس سهم قرارداد','icon':'⏱'},
    {'key':'mrp_realization','group':'تولید و برنامه‌ریزی','title':'گزارش تحقق MRP','desc':'محاسبه درصد تحقق مقداری برنامه MRP برای همه قطعات و سهم پیمانکاران','icon':'📈'},
    {'key':'otif','group':'تولید و برنامه‌ریزی','title':'گزارش OTIF (تحویل به‌موقع و کامل)','desc':'برآیند شاخص OTD و درصد تحقق MRP برای ارزیابی جامع تحویل در زمان و مقدار درست','icon':'🎯'},
    {'key':'contractor_weekly_schedule','group':'تولید و برنامه‌ریزی','title':'برنامه تحویل هفتگی و بدهی معوق پیمانکاران','desc':'تعهد هفته جاری، روزهای مانده تا پایان هفته، بدهی معوق هفته‌های قبل و مانده کل تا پایان برنامه','icon':'📅'},
    {'key':'monthly_kpi_trend','group':'مدیریتی','title':'روند ماهانه و شاخص‌های جامع (OTD، MRP، OTIF، کیفیت و سهم)','desc':'تحلیل روند ماهانه شمسی بر اساس برنامه یا رسید همراه با OTD، تحقق MRP، OTIF، نرخ سلامت کیفیت و پایبندی به سهم قرارداد','icon':'📉'},
    {'key':'mrp','group':'تولید و برنامه‌ریزی','title':'برنامه‌های MRP','desc':'برنامه‌های ثبت‌شده و مقادیر برنامه‌ریزی‌شده به تفکیک قطعه','icon':'▥'},
    {'key':'receipts','group':'دریافت قطعات','title':'ریز تحویل قطعات','desc':'سوابق رسید، مقدار، پیمانکار و وضعیت کنترل کیفیت','icon':'⇄'},
    {'key':'inventory','group':'موجودی و گردش کالا','title':'گردش و مانده موجودی','desc':'گردش ثبت‌شده و مانده محاسباتی بر اساس محل و قطعه','icon':'▦'},
    {'key':'bom','group':'مواد اولیه و BOM','title':'ساختار BOM قطعات','desc':'اقلام ورودی، مرحله مصرف و ضرایب تعریف‌شده در BOM','icon':'⚙'},
    {'key':'contracts','group':'قراردادها','title':'وضعیت قراردادها','desc':'قراردادها، پیمانکاران، اقلام تحت پوشش و بازه اعتبار','icon':'▧'},
    {'key':'contractor_bom_shortage','group':'مواد اولیه و BOM','title':'مواد و پیش‌نیاز نزد پیمانکار (BOM و برنامه)','desc':'محاسبه نیاز مواد و پیش‌نیاز طبق BOM و برنامه، موجودی نزد پیمانکار و کسری یا مازاد بر اساس درصد سهم','icon':'🧮'},
    {'key':'management','group':'مدیریتی','title':'خلاصه تأمین و تولید','desc':'شاخص‌های کلیدی سفارش، تحویل، مردودی و برنامه‌ریزی','icon':'▣'},
]

REPORT_COLUMNS = {
 'contractors':['پیمانکار','کد قطعه','نام قطعه','کل تحویل','تحویل سالم','مردودی','تعداد اسناد'],
 'program_performance':['برنامه','شروع برنامه','پایان برنامه','کد قطعه','نام قطعه','مرحله قطعه پیمانکاری','مقدار برنامه','تحویل سالم','مردودی','مانده برنامه','درصد پیشرفت','وضعیت اجرا'],
 'otd':['برنامه','پیمانکار','سهم قرارداد (٪)','کد قطعه','نام قطعه','مرحله قطعه','نوع برنامه','هفته ۱','هفته ۲','هفته ۳','هفته ۴','هفته‌های دارای ارسال','درصد OTD'],
 'mrp_realization':['برنامه','شروع برنامه','پایان برنامه','پیمانکار','سهم قرارداد (٪)','کد قطعه','نام قطعه','مرحله قطعه','مقدار کل برنامه','مقدار تعهد (سهم)','تحویل سالم','مردودی','مانده تعهد','درصد تحقق MRP'],
 'otif':['برنامه','پیمانکار','سهم قرارداد (٪)','کد قطعه','نام قطعه','مرحله قطعه','نوع برنامه','درصد OTD','درصد تحقق MRP','شاخص OTIF (٪)','وضعیت OTIF کامل'],
 'contractor_weekly_schedule':['برنامه','پیمانکار','کد قطعه','نام قطعه','مرحله قطعه','هفته جاری','روز مانده تا پایان هفته','تعهد هفته جاری','بدهی معوق هفته‌های قبل','جمع قابل تحویل تا پایان این هفته','تحویل سالم کل','مانده تا پایان برنامه','برنامه هفته‌های آینده'],
 'monthly_kpi_trend':['ماه شمسی','محور مبنا','پیمانکار','مقدار تعهد/برنامه','تحویل سالم','مردودی','میانگین OTD (٪)','میانگین تحقق MRP (٪)','شاخص OTIF (٪)','نرخ سلامت کیفیت FTT (٪)','درصد مردودی (٪)','پایبندی به سهم قرارداد (٪)'],
 'mrp':['برنامه','شروع','پایان','کد قطعه','نام قطعه','مقدار برنامه'],
 'receipts':['شماره سند','تاریخ','پیمانکار/طرف مقابل','کد قطعه','نام قطعه','مقدار','وضعیت کیفیت','انبار'],
 'inventory':['نوع موجودی / انبار','محل نگهداری','پیمانکار / طرف حساب','کد قطعه','نام قطعه','مرحله قطعه','گروه کالا','واحد','مجموع ورود','مجموع خروج','مانده مواد و کالا'],
 'bom':['کد قطعه نهایی','نام قطعه نهایی','مرحله قطعه پیمانکاری','واحد قطعه','پیش‌نیاز ۱','پیش‌نیاز ۲','پیش‌نیاز ۳','پیش‌نیاز ۴','پیش‌نیاز ۵'],
 'contracts':['شماره قرارداد','عنوان قرارداد','پیمانکار','کد قطعه','نام قطعه','شروع','پایان','وضعیت'],
 'contractor_bom_shortage':['برنامه','پیمانکار','مرحله پیمانکاری','سهم قرارداد (٪)','قطعه برنامه','تعداد برنامه','تعداد تأمین‌شده','مانده برنامه','قلم BOM','واحد','موجودی مواد نزد پیمانکار','تعداد نیاز براساس برنامه','کسری مواد براساس درصد سهم'],
 'management':['شاخص','مقدار'],
}

def _report_filters(db):
    from sqlalchemy import func
    contractor_id=request.args.get('contractor_id','').strip()
    part_q=request.args.get('part','').strip()
    status=request.args.get('status','').strip()
    start_raw=request.args.get('start','').strip(); end_raw=request.args.get('end','').strip()
    start=end=None
    try:
        if start_raw: start=jalali_to_gregorian_text(start_raw)
        if end_raw: end=jalali_to_gregorian_text(end_raw)
    except Exception:
        flash('قالب تاریخ باید شمسی و به شکل ۱۴۰۵/۰۱/۰۱ باشد.','error')
        start=end=None
    return contractor_id,part_q,status,start,end

def _date_ok(value,start,end):
    if value is None: return True
    return (not start or value >= start) and (not end or value <= end)

def _active_and_upcoming_programs(db):
    """Return MRP programs whose end_date has not passed yet (current & upcoming)."""
    today = iran_today()
    return (
        db.query(MRPProgram)
        .filter(MRPProgram.end_date >= today)
        .order_by(MRPProgram.start_date.asc(), MRPProgram.id.asc())
        .all()
    )


def _bom_unit_requirement(step: RouteStep) -> float:
    """Calculate required input quantity per 1 unit of final_part in input_part's unit."""
    inp = step.input_part
    if not inp:
        return 0.0
    mult = float(step.quantity_per_output or 1.0)
    is_raw = (inp.category or '').startswith('مواد اولیه')
    if is_raw and step.gross_weight_g is not None and float(step.gross_weight_g) > 0:
        gross_g = float(step.gross_weight_g) * mult
        unit = (inp.unit or 'کیلوگرم').strip()
        if unit == 'گرم':
            return gross_g
        if unit == 'تن':
            return gross_g / 1_000_000.0
        return gross_g / 1_000.0
    return mult




def _compute_contractor_weekly_obligations(db, start=None, end=None, part_match=None, contractor_id=''):
    from datetime import timedelta
    today = datetime.now().date()
    programs = db.query(MRPProgram).filter(MRPProgram.program_type == 'قطعی').order_by(MRPProgram.start_date.desc(), MRPProgram.id.desc()).all()
    active_lines = (
        db.query(ContractLine)
        .join(Contract)
        .filter(Contract.active == True)
        .all()
    )
    out = []
    for pr in programs:
        if start and pr.end_date < start:
            continue
        if end and pr.start_date > end:
            continue
        total_days = max((pr.end_date - pr.start_date).days + 1, 1)
        w_bounds = []
        for w_idx in range(4):
            w_start = pr.start_date + timedelta(days=(total_days * w_idx) // 4)
            w_end = pr.start_date + timedelta(days=((total_days * (w_idx + 1)) // 4) - 1)
            if w_idx == 3 or w_end > pr.end_date:
                w_end = pr.end_date
            if w_start > pr.end_date:
                w_start = pr.end_date
            w_bounds.append((w_start, w_end))

        if today < pr.start_date:
            cur_w_idx = 0
            days_left_week = (w_bounds[0][1] - today).days + 1
            cur_week_label = f'هفته ۱ (شروع {gregorian_to_jalali_text(w_bounds[0][0])})'
        elif today > pr.end_date:
            cur_w_idx = 4
            days_left_week = 0
            cur_week_label = 'پایان برنامه'
        else:
            cur_w_idx = 3
            for idx_b, (ws_d, we_d) in enumerate(w_bounds):
                if ws_d <= today <= we_d:
                    cur_w_idx = idx_b
                    break
            days_left_week = max(0, (w_bounds[cur_w_idx][1] - today).days)
            cur_week_label = f'هفته {cur_w_idx + 1} (تا {gregorian_to_jalali_text(w_bounds[cur_w_idx][1])})'

        for it in pr.items:
            if not it.part:
                continue
            if part_match and not part_match(it.part):
                continue
            base_qty = float(it.total_quantity or 0.0)
            stage_label = it.part.stage_name or '—'
            week_qty_map = {wk.week_no: float(wk.quantity or 0.0) for wk in it.weeks}
            if not it.weekly or not week_qty_map:
                q_each = base_qty / 4.0
                week_qty_map = {1: q_each, 2: q_each, 3: q_each, 4: base_qty - 3 * q_each}

            matching_lines = [
                ln for ln in active_lines
                if ln.part_id == it.part_id
                and ln.contract.start_date <= pr.end_date
                and ln.contract.end_date >= pr.start_date
                and (not contractor_id or str(ln.contract.contractor_id) == str(contractor_id))
            ]
            if not matching_lines and contractor_id:
                continue
            allocations = matching_lines if matching_lines else [None]
            for ln in allocations:
                c_name = ln.contract.contractor.name if ln else 'بدون قرارداد فعال'
                c_id = ln.contract.contractor_id if ln else None
                share_factor = (float(ln.share_percent or 0.0) / 100.0) if ln else 1.0
                target_total = base_qty * share_factor

                rec_q = db.query(Receipt).filter(
                    Receipt.part_id == it.part_id,
                    Receipt.receipt_date >= pr.start_date,
                    Receipt.receipt_date <= pr.end_date
                )
                if c_id:
                    rec_q = rec_q.filter(Receipt.contractor_id == c_id)
                good_qty = 0.0
                for r in rec_q.all():
                    qs = r.quality_status or ''
                    if 'مردود' not in qs and 'رد' not in qs:
                        good_qty += float(r.quantity or 0.0)

                w_targets = [week_qty_map.get(w_n, 0.0) * share_factor for w_n in range(1, 5)]
                if cur_w_idx == 0 and today < pr.start_date:
                    past_due_cum = 0.0
                    cur_week_target = w_targets[0]
                    future_parts = [f'هفته {w_n}: {int(round(w_targets[w_n-1]))}' for w_n in range(2, 5) if w_targets[w_n-1] > 0]
                elif cur_w_idx >= 4:
                    past_due_cum = sum(w_targets)
                    cur_week_target = 0.0
                    future_parts = []
                else:
                    past_due_cum = sum(w_targets[:cur_w_idx])
                    cur_week_target = w_targets[cur_w_idx]
                    future_parts = [f'هفته {w_n}: {int(round(w_targets[w_n-1]))}' for w_n in range(cur_w_idx + 2, 5) if w_targets[w_n-1] > 0]

                backlog_prev = max(0.0, past_due_cum - good_qty)
                surplus_from_prev = max(0.0, good_qty - past_due_cum)
                cur_week_net = max(0.0, cur_week_target - surplus_from_prev)
                due_by_end_of_week = round(backlog_prev + cur_week_net, 2)
                rem_program = max(0.0, round(target_total - good_qty, 2))
                future_str = ' | '.join(future_parts) if future_parts else '—'

                out.append({
                    'program_id': pr.id,
                    'program_title': pr.title,
                    'contractor_id': c_id,
                    'contractor_name': c_name,
                    'part_id': it.part_id,
                    'part_code': it.part.code,
                    'part_name': it.part.name,
                    'stage_label': stage_label,
                    'cur_week_label': cur_week_label,
                    'days_left_week': days_left_week,
                    'cur_week_target': round(cur_week_target, 2),
                    'backlog_prev': round(backlog_prev, 2),
                    'due_by_end_of_week': due_by_end_of_week,
                    'good_qty': round(good_qty, 2),
                    'rem_program': rem_program,
                    'future_str': future_str,
                })
    return out


def _evaluate_mrp_otd_otif(db, start, end, part_match, contractor_id, program_id_filter=''):
    from datetime import timedelta
    programs_q = db.query(MRPProgram).order_by(MRPProgram.start_date.desc(), MRPProgram.id.desc())
    if program_id_filter and str(program_id_filter).isdigit():
        programs_q = programs_q.filter(MRPProgram.id == int(program_id_filter))
    programs = programs_q.all()

    active_lines = (
        db.query(ContractLine)
        .join(Contract)
        .filter(Contract.active == True)
        .all()
    )

    results = []
    for pr in programs:
        if not _date_ok(pr.start_date, start, end):
            continue
        total_days = max((pr.end_date - pr.start_date).days + 1, 1)
        # Split program period into 4 sequential weekly buckets
        w_bounds = []
        for w_idx in range(4):
            w_start = pr.start_date + timedelta(days=(total_days * w_idx) // 4)
            w_end = pr.start_date + timedelta(days=((total_days * (w_idx + 1)) // 4) - 1)
            if w_idx == 3 or w_end > pr.end_date:
                w_end = pr.end_date
            if w_start > pr.end_date:
                w_start = pr.end_date
            w_bounds.append((w_start, w_end))

        for it in pr.items:
            if not it.part or not part_match(it.part):
                continue
            base_qty = float(it.total_quantity or 0.0)
            stage_label = it.part.stage_name or '—'
            is_weekly = bool(it.weekly)
            week_qty_map = {wk.week_no: float(wk.quantity or 0.0) for wk in it.weeks}

            matching_lines = [
                ln for ln in active_lines
                if ln.part_id == it.part_id
                and ln.contract.start_date <= pr.end_date
                and ln.contract.end_date >= pr.start_date
                and (not contractor_id or str(ln.contract.contractor_id) == str(contractor_id))
            ]

            if not matching_lines and contractor_id:
                continue

            allocations = matching_lines if matching_lines else [None]
            for ln in allocations:
                c_name = ln.contract.contractor.name if ln else 'کل برنامه (بدون تفکیک قرارداد)'
                c_id = ln.contract.contractor_id if ln else None
                share_pct = float(ln.share_percent or 0.0) if ln else 100.0
                share_factor = (share_pct / 100.0) if ln else 1.0
                target_qty = base_qty * share_factor

                rec_q = db.query(Receipt).filter(
                    Receipt.part_id == it.part_id,
                    Receipt.receipt_date >= pr.start_date,
                    Receipt.receipt_date <= pr.end_date
                )
                if c_id:
                    rec_q = rec_q.filter(Receipt.contractor_id == c_id)
                recs = rec_q.all()

                good_qty = 0.0
                bad_qty = 0.0
                good_dates = []
                for r in recs:
                    qs = r.quality_status or ''
                    q_val = float(r.quantity or 0.0)
                    if 'مردود' in qs or 'رد' in qs:
                        bad_qty += q_val
                    else:
                        good_qty += q_val
                        if r.receipt_date:
                            good_dates.append(r.receipt_date)

                rem_qty = max(0.0, target_qty - good_qty)
                realization_pct = round((good_qty / target_qty) * 100.0, 2) if target_qty > 0 else 0.0

                if is_weekly:
                    week_statuses = []
                    active_weeks = 0
                    delivered_weeks = 0
                    for w_idx in range(4):
                        w_no = w_idx + 1
                        w_plan = week_qty_map.get(w_no, 0.0)
                        ws_d, we_d = w_bounds[w_idx]
                        has_delivery = any(ws_d <= d <= we_d for d in good_dates)
                        if w_plan <= 0:
                            week_statuses.append('بدون برنامه')
                        else:
                            active_weeks += 1
                            if has_delivery:
                                delivered_weeks += 1
                                week_statuses.append('ارسال شد (✓)')
                            else:
                                week_statuses.append('بدون ارسال (✕)')
                    otd_pct = round((delivered_weeks / active_weeks) * 100.0, 2) if active_weeks > 0 else 0.0
                    weeks_summary = f'{delivered_weeks} از {active_weeks} هفته'
                    prog_mode = 'هفتگی (۴ هفته‌ای)'
                else:
                    week_statuses = ['—', '—', '—', '—']
                    otd_pct = 100.0 if good_qty > 0 else 0.0
                    weeks_summary = 'تحویل در بازه ماهانه' if good_qty > 0 else 'بدون ارسال در بازه'
                    prog_mode = 'ماهانه / کلی'

                # OTIF = (OTD% * Realization%) / 100
                otif_pct = round((otd_pct * min(realization_pct, 100.0)) / 100.0, 2)
                is_full_otif = 'بله (کامل و به‌موقع)' if (otd_pct >= 99.99 and realization_pct >= 99.99 and bad_qty <= 0) else 'خیر'

                results.append({
                    'program_title': pr.title,
                    'start_j': gregorian_to_jalali_text(pr.start_date),
                    'end_j': gregorian_to_jalali_text(pr.end_date),
                    'contractor_name': c_name,
                    'stage_label': stage_label,
                    'share_pct': round(share_pct, 2),
                    'part_code': it.part.code,
                    'part_name': it.part.name,
                    'prog_mode': prog_mode,
                    'week_statuses': week_statuses,
                    'weeks_summary': weeks_summary,
                    'otd_pct': otd_pct,
                    'base_qty': round(base_qty, 4),
                    'target_qty': round(target_qty, 4),
                    'good_qty': round(good_qty, 4),
                    'bad_qty': round(bad_qty, 4),
                    'rem_qty': round(rem_qty, 4),
                    'realization_pct': realization_pct,
                    'otif_pct': otif_pct,
                    'is_full_otif': is_full_otif,
                })
    return results



def _jalali_ym_label(dt_val):
    if not dt_val:
        return 'نامشخص'
    j_txt = gregorian_to_jalali_text(dt_val)
    parts = j_txt.split('/')
    months = {
        '01': 'فروردین', '02': 'اردیبهشت', '03': 'خرداد',
        '04': 'تیر', '05': 'مرداد', '06': 'شهریور',
        '07': 'مهر', '08': 'آبان', '09': 'آذر',
        '10': 'دی', '11': 'بهمن', '12': 'اسفند'
    }
    if len(parts) >= 2:
        m_name = months.get(parts[1], parts[1])
        return f"{parts[0]}/{parts[1]} ({m_name})"
    return j_txt


def _build_monthly_kpi_trend(db, start, end, part_match, contractor_id, trend_axis='program'):
    from datetime import timedelta
    trend_axis = trend_axis if trend_axis in ('program', 'receipt') else 'program'
    active_lines = (
        db.query(ContractLine)
        .join(Contract)
        .filter(Contract.active == True)
        .all()
    )
    programs = db.query(MRPProgram).order_by(MRPProgram.start_date.asc(), MRPProgram.id.asc()).all()
    receipts_all = db.query(Receipt).all()

    # Pre-aggregate total good receipts per (part_id, program_id) to compute contract share compliance
    prog_part_good_all = {}
    for pr in programs:
        for it in pr.items:
            if not it.part or not part_match(it.part):
                continue
            tot_g = 0.0
            for r in receipts_all:
                if r.part_id == it.part_id and pr.start_date <= r.receipt_date <= pr.end_date:
                    qs = r.quality_status or ''
                    if not ('مردود' in qs or 'رد' in qs):
                        tot_g += float(r.quantity or 0.0)
            prog_part_good_all[(pr.id, it.part_id)] = tot_g

    # Bucket accumulator keyed by (sort_key, month_label, contractor_name)
    buckets = {}

    def _get_bucket(sort_key, m_label, c_name):
        k = (sort_key, m_label, c_name)
        if k not in buckets:
            buckets[k] = {
                'month_label': m_label,
                'contractor_name': c_name,
                'target_sum': 0.0,
                'good_sum': 0.0,
                'bad_sum': 0.0,
                'otd_sum': 0.0,
                'otd_cnt': 0,
                'real_sum': 0.0,
                'real_cnt': 0,
                'otif_sum': 0.0,
                'otif_cnt': 0,
                'share_comp_sum': 0.0,
                'share_comp_cnt': 0,
            }
        return buckets[k]

    if trend_axis == 'program':
        for pr in programs:
            if not _date_ok(pr.start_date, start, end):
                continue
            j_start = gregorian_to_jalali_text(pr.start_date)
            sort_key = j_start[:7] if len(j_start) >= 7 else j_start
            m_label = _jalali_ym_label(pr.start_date)

            total_days = max((pr.end_date - pr.start_date).days + 1, 1)
            w_bounds = []
            for w_idx in range(4):
                w_start = pr.start_date + timedelta(days=(total_days * w_idx) // 4)
                w_end = pr.start_date + timedelta(days=((total_days * (w_idx + 1)) // 4) - 1)
                if w_idx == 3 or w_end > pr.end_date:
                    w_end = pr.end_date
                if w_start > pr.end_date:
                    w_start = pr.end_date
                w_bounds.append((w_start, w_end))

            for it in pr.items:
                if not it.part or not part_match(it.part):
                    continue
                base_qty = float(it.total_quantity or 0.0)
                is_weekly = bool(it.weekly)
                week_qty_map = {wk.week_no: float(wk.quantity or 0.0) for wk in it.weeks}
                all_part_good = prog_part_good_all.get((pr.id, it.part_id), 0.0)

                matching_lines = [
                    ln for ln in active_lines
                    if ln.part_id == it.part_id
                    and ln.contract.start_date <= pr.end_date
                    and ln.contract.end_date >= pr.start_date
                    and (not contractor_id or str(ln.contract.contractor_id) == str(contractor_id))
                ]
                if not matching_lines and contractor_id:
                    continue
                allocations = matching_lines if matching_lines else [None]

                for ln in allocations:
                    c_name = ln.contract.contractor.name if ln else 'کل برنامه'
                    c_id = ln.contract.contractor_id if ln else None
                    share_pct = float(ln.share_percent or 0.0) if ln else 100.0
                    target_qty = base_qty * (share_pct / 100.0 if ln else 1.0)

                    good_q = 0.0
                    bad_q = 0.0
                    good_dates = []
                    for r in receipts_all:
                        if r.part_id == it.part_id and pr.start_date <= r.receipt_date <= pr.end_date:
                            if c_id and r.contractor_id != c_id:
                                continue
                            qs = r.quality_status or ''
                            qv = float(r.quantity or 0.0)
                            if 'مردود' in qs or 'رد' in qs:
                                bad_q += qv
                            else:
                                good_q += qv
                                if r.receipt_date:
                                    good_dates.append(r.receipt_date)

                    if is_weekly:
                        active_w = 0
                        deliv_w = 0
                        for w_idx in range(4):
                            if week_qty_map.get(w_idx + 1, 0.0) > 0:
                                active_w += 1
                                ws_d, we_d = w_bounds[w_idx]
                                if any(ws_d <= d <= we_d for d in good_dates):
                                    deliv_w += 1
                        otd_p = (deliv_w / active_w * 100.0) if active_w > 0 else 0.0
                    else:
                        otd_p = 100.0 if good_q > 0 else 0.0

                    real_p = (good_q / target_qty * 100.0) if target_qty > 0 else 0.0
                    otif_p = (otd_p * min(real_p, 100.0)) / 100.0

                    if ln and share_pct > 0 and all_part_good > 0:
                        actual_share_pct = (good_q / all_part_good) * 100.0
                        comp_p = min(100.0, (actual_share_pct / share_pct) * 100.0)
                    elif ln and share_pct > 0:
                        comp_p = 0.0
                    else:
                        comp_p = real_p

                    b = _get_bucket(sort_key, m_label, c_name)
                    b['target_sum'] += target_qty
                    b['good_sum'] += good_q
                    b['bad_sum'] += bad_q
                    b['otd_sum'] += otd_p; b['otd_cnt'] += 1
                    b['real_sum'] += real_p; b['real_cnt'] += 1
                    b['otif_sum'] += otif_p; b['otif_cnt'] += 1
                    b['share_comp_sum'] += comp_p; b['share_comp_cnt'] += 1
    else:
        # Receipt date axis
        for r in receipts_all:
            if not r.part or not part_match(r.part) or not _date_ok(r.receipt_date, start, end):
                continue
            if contractor_id and str(r.contractor_id or '') != str(contractor_id):
                continue
            j_dt = gregorian_to_jalali_text(r.receipt_date)
            sort_key = j_dt[:7] if len(j_dt) >= 7 else j_dt
            m_label = _jalali_ym_label(r.receipt_date)
            c_name = r.contractor.name if r.contractor else (r.counterparty_name or 'شرکت / متفرقه')
            qv = float(r.quantity or 0.0)
            qs = r.quality_status or ''
            is_bad = ('مردود' in qs or 'رد' in qs)

            # Match active contract share for this part on receipt date if available
            matched_ln = next(
                (ln for ln in active_lines
                 if ln.part_id == r.part_id
                 and (not r.contractor_id or ln.contract.contractor_id == r.contractor_id)
                 and ln.contract.start_date <= r.receipt_date <= ln.contract.end_date),
                None
            )
            share_pct = float(matched_ln.share_percent or 100.0) if matched_ln else 100.0

            b = _get_bucket(sort_key, m_label, c_name)
            if is_bad:
                b['bad_sum'] += qv
            else:
                b['good_sum'] += qv
                b['otd_sum'] += 100.0; b['otd_cnt'] += 1
                b['real_sum'] += 100.0; b['real_cnt'] += 1
                b['otif_sum'] += 100.0; b['otif_cnt'] += 1
                comp_val = 100.0 if share_pct > 0 else 0.0
                b['share_comp_sum'] += comp_val; b['share_comp_cnt'] += 1

    out_rows = []
    for (sort_key, m_label, c_name), b in sorted(buckets.items(), key=lambda item: (item[0][0], item[0][2])):
        tot_deliv = b['good_sum'] + b['bad_sum']
        ftt_pct = round((b['good_sum'] / tot_deliv) * 100.0, 2) if tot_deliv > 0 else 0.0
        rej_pct = round((b['bad_sum'] / tot_deliv) * 100.0, 2) if tot_deliv > 0 else 0.0
        otd_avg = round(b['otd_sum'] / b['otd_cnt'], 2) if b['otd_cnt'] > 0 else 0.0
        real_avg = round(b['real_sum'] / b['real_cnt'], 2) if b['real_cnt'] > 0 else 0.0
        otif_avg = round(b['otif_sum'] / b['otif_cnt'], 2) if b['otif_cnt'] > 0 else 0.0
        share_comp_avg = round(b['share_comp_sum'] / b['share_comp_cnt'], 2) if b['share_comp_cnt'] > 0 else 0.0
        axis_title = 'بر اساس ماه شروع برنامه MRP' if trend_axis == 'program' else 'بر اساس ماه ثبت رسید'
        out_rows.append([
            m_label,
            axis_title,
            c_name,
            round(b['target_sum'], 2),
            round(b['good_sum'], 2),
            round(b['bad_sum'], 2),
            otd_avg,
            real_avg,
            otif_avg,
            ftt_pct,
            rej_pct,
            share_comp_avg,
        ])
    return out_rows


def _contractor_stock_map(db):
    """Compute current balance per (part_id, contractor_id) at contractor location."""
    contractors_by_id = {c.id: c for c in db.query(Contractor).all()}
    balances = {}
    for tx in db.query(InventoryTransaction).all():
        if not tx.contractor_id:
            continue
        c = contractors_by_id.get(tx.contractor_id)
        expected_loc = str(c.contractor_code or c.name) if c else None
        if expected_loc and tx.location != expected_loc:
            continue
        key = (tx.part_id, tx.contractor_id)
        if tx.txn_type == 'ورود':
            balances[key] = balances.get(key, 0.0) + float(tx.quantity or 0.0)
        elif tx.txn_type == 'خروج':
            balances[key] = balances.get(key, 0.0) - float(tx.quantity or 0.0)
    return balances



def _personal_part_filter_ids(db):
    u = current_user()
    if not u or u.role == 'contractor_view':
        return None
    if not session.get('my_parts_filter_enabled'):
        return None
    cat_raw = (session.get('my_parts_filter_category') or '').strip()
    q = db.query(PersonalPart.part_id).filter_by(user_id=u.id)
    if cat_raw.isdigit():
        q = q.filter(PersonalPart.category_id == int(cat_raw))
    return {row[0] for row in q.all()}

def build_report_data(db,key,filters):
    contractor_id,part_q,status,start,end=filters
    rows=[]
    allowed_personal_ids = _personal_part_filter_ids(db)
    def part_match(part):
        if not part:
            return False
        if allowed_personal_ids is not None and part.id not in allowed_personal_ids:
            return False
        return not part_q or part_q.lower() in (part.code or '').lower() or part_q.lower() in (part.name or '').lower()
    if key=='contractors':
        q=db.query(Receipt).order_by(Receipt.receipt_date.desc())
        if contractor_id: q=q.filter(Receipt.contractor_id==int(contractor_id))
        grouped={}
        for r in q.all():
            if not _date_ok(r.receipt_date,start,end) or not part_match(r.part): continue
            name=r.contractor.name if r.contractor else (r.counterparty_name or '—')
            k=(name,r.part.code,r.part.name)
            x=grouped.setdefault(k,{'total':0,'good':0,'bad':0,'docs':set()})
            x['total']+=r.quantity
            if 'مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or ''): x['bad']+=r.quantity
            else: x['good']+=r.quantity
            if r.document_no: x['docs'].add(r.document_no)
        for (name,code,pname),x in grouped.items(): rows.append([name,code,pname,x['total'],x['good'],x['bad'],len(x['docs'])])
    elif key=='otd':
        sel_prog = request.args.get('mrp_program_id', '').strip()
        eval_rows = _evaluate_mrp_otd_otif(db, start, end, part_match, contractor_id, sel_prog)
        for ev in eval_rows:
            if status and status not in ev['prog_mode'] and status not in ev['weeks_summary']:
                continue
            rows.append([
                ev['program_title'],
                ev['contractor_name'],
                ev['share_pct'],
                ev['part_code'],
                ev['part_name'],
                ev['stage_label'],
                ev['prog_mode'],
                ev['week_statuses'][0],
                ev['week_statuses'][1],
                ev['week_statuses'][2],
                ev['week_statuses'][3],
                ev['weeks_summary'],
                ev['otd_pct'],
            ])
    elif key=='mrp_realization':
        sel_prog = request.args.get('mrp_program_id', '').strip()
        eval_rows = _evaluate_mrp_otd_otif(db, start, end, part_match, contractor_id, sel_prog)
        for ev in eval_rows:
            if status and status not in ev['program_title']:
                continue
            rows.append([
                ev['program_title'],
                ev['start_j'],
                ev['end_j'],
                ev['contractor_name'],
                ev['share_pct'],
                ev['part_code'],
                ev['part_name'],
                ev['stage_label'],
                ev['base_qty'],
                ev['target_qty'],
                ev['good_qty'],
                ev['bad_qty'],
                ev['rem_qty'],
                ev['realization_pct'],
            ])
    elif key=='contractor_weekly_schedule':
        w_rows = _compute_contractor_weekly_obligations(db, start, end, part_match, contractor_id)
        for wr in w_rows:
            if status and status not in wr['cur_week_label'] and status not in wr['program_title']:
                continue
            rows.append([
                wr['program_title'],
                wr['contractor_name'],
                wr['part_code'],
                wr['part_name'],
                wr['stage_label'],
                wr['cur_week_label'],
                wr['days_left_week'],
                wr['cur_week_target'],
                wr['backlog_prev'],
                wr['due_by_end_of_week'],
                wr['good_qty'],
                wr['rem_program'],
                wr['future_str'],
            ])
    elif key=='otif':
        sel_prog = request.args.get('mrp_program_id', '').strip()
        eval_rows = _evaluate_mrp_otd_otif(db, start, end, part_match, contractor_id, sel_prog)
        for ev in eval_rows:
            if status and status not in ev['is_full_otif'] and status not in ev['prog_mode']:
                continue
            rows.append([
                ev['program_title'],
                ev['contractor_name'],
                ev['share_pct'],
                ev['part_code'],
                ev['part_name'],
                ev['stage_label'],
                ev['prog_mode'],
                ev['otd_pct'],
                ev['realization_pct'],
                ev['otif_pct'],
                ev['is_full_otif'],
            ])
    elif key=='monthly_kpi_trend':
        trend_axis = request.args.get('trend_axis', 'program').strip()
        m_rows = _build_monthly_kpi_trend(db, start, end, part_match, contractor_id, trend_axis=trend_axis)
        for mr in m_rows:
            if status and status not in mr[0] and status not in mr[2]:
                continue
            rows.append(mr)
    elif key=='program_performance':
        progress_filter = request.args.get('progress_filter', '').strip()
        prog_min_raw = request.args.get('prog_min', '').strip()
        prog_max_raw = request.args.get('prog_max', '').strip()
        try:
            prog_min_val = float(prog_min_raw) if prog_min_raw != '' else None
        except ValueError:
            prog_min_val = None
        try:
            prog_max_val = float(prog_max_raw) if prog_max_raw != '' else None
        except ValueError:
            prog_max_val = None

        q=db.query(MRPProgramItem).join(MRPProgram).order_by(MRPProgram.start_date.desc(), MRPProgram.id.desc())
        for it in q.all():
            pr=it.program
            if not part_match(it.part) or not _date_ok(pr.start_date,start,end): continue
            if status and status not in (pr.title or '') and status not in ('تکمیل‌شده','در حال اجرا','آتی','معوق'): continue
            rq=db.query(Receipt).filter(Receipt.part_id==it.part_id, Receipt.receipt_date>=pr.start_date, Receipt.receipt_date<=pr.end_date)
            if contractor_id: rq=rq.filter(Receipt.contractor_id==int(contractor_id))
            received=0.0; rejected=0.0
            for rec in rq.all():
                qs=rec.quality_status or ''
                if 'مردود' in qs or 'رد' in qs:
                    rejected += float(rec.quantity or 0)
                else:
                    received += float(rec.quantity or 0)
            balance=max(float(it.total_quantity or 0)-received,0)
            progress=(received/float(it.total_quantity)*100) if it.total_quantity else 0.0
            prog_rounded = round(progress, 1)

            if progress_filter == 'zero' and prog_rounded > 0:
                continue
            elif progress_filter == 'partial' and not (0 < prog_rounded < 100):
                continue
            elif progress_filter == 'complete' and prog_rounded < 100:
                continue
            elif progress_filter == 'incomplete' and prog_rounded >= 100:
                continue
            if prog_min_val is not None and prog_rounded < prog_min_val:
                continue
            if prog_max_val is not None and prog_rounded > prog_max_val:
                continue

            today=iran_today()
            if balance<=0: state='تکمیل‌شده'
            elif today<pr.start_date: state='آتی'
            elif today>pr.end_date: state='معوق'
            else: state='در حال اجرا'
            if status and status in ('تکمیل‌شده','در حال اجرا','آتی','معوق') and status!=state: continue
            stage_txt = it.part.stage_name or '—'
            rows.append([pr.title,gregorian_to_jalali_text(pr.start_date),gregorian_to_jalali_text(pr.end_date),it.part.code,it.part.name,stage_txt,it.total_quantity,received,rejected,balance,prog_rounded,state])
    elif key=='mrp':
        q=db.query(MRPProgramItem).join(MRPProgram).order_by(MRPProgram.start_date.desc())
        for it in q.all():
            pr=it.program
            if not part_match(it.part) or not _date_ok(pr.start_date,start,end): continue
            if status and status not in pr.title: continue
            rows.append([pr.title,gregorian_to_jalali_text(pr.start_date),gregorian_to_jalali_text(pr.end_date),it.part.code,it.part.name,it.total_quantity])
    elif key=='receipts':
        q=db.query(Receipt).order_by(Receipt.receipt_date.desc())
        if contractor_id: q=q.filter(Receipt.contractor_id==int(contractor_id))
        for r in q.all():
            if not part_match(r.part) or not _date_ok(r.receipt_date,start,end) or (status and status not in (r.quality_status or '')): continue
            who=r.contractor.name if r.contractor else (r.counterparty_name or '—')
            rows.append([r.document_no or '-',gregorian_to_jalali_text(r.receipt_date),who,r.part.code,r.part.name,r.quantity,r.quality_status,r.warehouse])
    elif key=='inventory':
        warehouse_filter = request.args.get('warehouse', '').strip()
        inv_kind_filter = request.args.get('inv_kind', '').strip()
        part_cat_filter = request.args.get('part_category', '').strip()

        def _classify_inventory(loc_name, c_obj, p_obj):
            loc_s = (loc_name or '').strip()
            p_code = (p_obj.code or '') if p_obj else ''
            p_name = (p_obj.name or '') if p_obj else ''
            if p_code.startswith('SPRUE-') or 'راهگاه' in p_name:
                return 'راهگاه پلیمری'
            if loc_s == 'انبار ضایعات' or 'ضایعات' in loc_s:
                return 'ضایعات'
            if loc_s == 'انبار مواد اولیه':
                return 'انبار مواد اولیه'
            if loc_s == 'انبار قطعات':
                return 'انبار قطعات'
            if c_obj is not None:
                return 'موجودی نزد پیمانکار'
            return loc_s or 'انبار شرکت'

        grouped = {}
        for t in db.query(InventoryTransaction).all():
            if not t.part or not part_match(t.part) or not _date_ok(t.txn_date, start, end):
                continue
            if contractor_id and str(t.contractor_id or '') != contractor_id:
                continue
            if part_cat_filter and (t.part.category or '') != part_cat_filter:
                continue
            if warehouse_filter and (t.location or '').strip() != warehouse_filter:
                continue

            kind_label = _classify_inventory(t.location, t.contractor, t.part)
            if inv_kind_filter and kind_label != inv_kind_filter:
                continue

            who = t.contractor.name if t.contractor else 'شرکت'
            k = (
                kind_label,
                t.location or '—',
                who,
                t.part.code,
                t.part.name,
                t.part.stage_name or '—',
                t.part.category or '—',
                t.part.unit or 'عدد',
            )
            x = grouped.setdefault(k, {'in': 0.0, 'out': 0.0})
            if t.txn_type == 'ورود':
                x['in'] += float(t.quantity or 0.0)
            elif t.txn_type == 'خروج':
                x['out'] += float(t.quantity or 0.0)

        for k, x in grouped.items():
            bal = x['in'] - x['out']
            if abs(bal) <= 1e-9:
                continue
            rows.append([*k, round(x['in'], 4), round(x['out'], 4), round(bal, 4)])
    elif key=='bom':
        grouped_bom = {}
        ordered_finals = []
        for step in db.query(RouteStep).order_by(RouteStep.final_part_id, RouteStep.sequence, RouteStep.id).all():
            fp = step.final_part
            if not fp:
                continue
            inp = step.input_part
            if part_q and not (part_match(fp) or (inp and part_match(inp))):
                continue
            if fp.id not in grouped_bom:
                grouped_bom[fp.id] = {'part': fp, 'steps': []}
                ordered_finals.append(fp.id)
            grouped_bom[fp.id]['steps'].append(step)

        def _format_prereq_cell(st):
            inp = st.input_part
            if not inp:
                return '—'
            qty_txt = _format_fa_number(st.quantity_per_output)
            u_txt = inp.unit or 'عدد'
            is_raw = (inp.category or '').startswith('مواد اولیه')
            if is_raw and (st.net_weight_g is not None or st.gross_weight_g is not None):
                net_txt = _format_fa_number(st.net_weight_g) if st.net_weight_g is not None else '—'
                gross_txt = _format_fa_number(st.gross_weight_g) if st.gross_weight_g is not None else '—'
                return f'{inp.code} - {inp.name} (ضریب {qty_txt} {u_txt} | خالص {net_txt}g / ناخالص {gross_txt}g)'
            return f'{inp.code} - {inp.name} (ضریب {qty_txt} {u_txt})'

        for fp_id in ordered_finals:
            entry = grouped_bom[fp_id]
            fp = entry['part']
            st_list = entry['steps']
            stage_title = fp.stage_name or (st_list[0].stage.name if st_list and st_list[0].stage else '—')
            prereq_cells = [_format_prereq_cell(st_list[i]) if i < len(st_list) else '—' for i in range(5)]
            if len(st_list) > 5:
                extra_txt = ' ، '.join(_format_prereq_cell(st) for st in st_list[4:])
                prereq_cells[4] = extra_txt
            rows.append([
                fp.code,
                fp.name,
                stage_title,
                fp.unit or 'عدد',
                *prereq_cells
            ])
    elif key=='contracts':
        q=db.query(Contract).order_by(Contract.start_date.desc())
        if contractor_id: q=q.filter(Contract.contractor_id==int(contractor_id))
        for c in q.all():
            if not _date_ok(c.start_date,start,end): continue
            for line in c.lines:
                if not part_match(line.part): continue
                st='خاتمه‌یافته' if not c.active else ('منقضی' if c.end_date<iran_today() else 'فعال')
                if status and status not in st: continue
                rows.append([c.contract_no or '-',c.name,c.contractor.name,line.part.code,line.part.name,gregorian_to_jalali_text(c.start_date),gregorian_to_jalali_text(c.end_date),st])
    elif key=='contractor_bom_shortage':
        selected_program_id = request.args.get('mrp_program_id', '').strip()
        valid_programs = _active_and_upcoming_programs(db)
        valid_program_map = {p.id: p for p in valid_programs}
        if selected_program_id.isdigit() and int(selected_program_id) in valid_program_map:
            target_programs = [valid_program_map[int(selected_program_id)]]
        else:
            target_programs = valid_programs

        stock_map = _contractor_stock_map(db)
        all_steps = db.query(RouteStep).order_by(RouteStep.final_part_id, RouteStep.sequence, RouteStep.id).all()
        steps_by_final = {}
        for st in all_steps:
            if st.input_part:
                steps_by_final.setdefault(st.final_part_id, []).append(st)

        active_lines = (
            db.query(ContractLine)
            .join(Contract)
            .filter(Contract.active == True)
            .all()
        )

        for pr in target_programs:
            if not _date_ok(pr.start_date, start, end):
                continue
            for it in pr.items:
                if not part_match(it.part):
                    continue
                bom_rows = steps_by_final.get(it.part_id, [])
                if not bom_rows:
                    continue
                base_qty = float(it.total_quantity or 0.0)
                stage_label = it.part.stage_name or '—'

                matching_lines = [
                    ln for ln in active_lines
                    if ln.part_id == it.part_id
                    and ln.contract.start_date <= pr.end_date
                    and ln.contract.end_date >= pr.start_date
                    and (not contractor_id or str(ln.contract.contractor_id) == contractor_id)
                ]

                if not matching_lines and contractor_id:
                    continue

                allocations = matching_lines if matching_lines else [None]
                for ln in allocations:
                    c_name = ln.contract.contractor.name if ln else 'بدون قرارداد فعال'
                    c_id = ln.contract.contractor_id if ln else None
                    share_pct = float(ln.share_percent or 0.0) if ln else 0.0
                    share_factor = share_pct / 100.0

                    # Supplied (good receipts) during this program window
                    rec_q = db.query(Receipt).filter(
                        Receipt.part_id == it.part_id,
                        Receipt.receipt_date >= pr.start_date,
                        Receipt.receipt_date <= pr.end_date
                    )
                    if c_id:
                        rec_q = rec_q.filter(Receipt.contractor_id == c_id)
                    supplied_qty = 0.0
                    for rec in rec_q.all():
                        qs = rec.quality_status or ''
                        if 'مردود' not in qs and 'رد' not in qs:
                            supplied_qty += float(rec.quantity or 0.0)

                    # Remaining production based on share vs total program
                    allocated_target = base_qty * share_factor if c_id else base_qty
                    remaining_share_qty = max(0.0, allocated_target - supplied_qty)
                    remaining_100_qty = max(0.0, base_qty - supplied_qty)

                    for st in bom_rows:
                        inp = st.input_part
                        unit_req = _bom_unit_requirement(st)
                        req_share_rem = remaining_share_qty * unit_req
                        on_hand = stock_map.get((inp.id, c_id), 0.0) if c_id else 0.0
                        balance_diff = round(on_hand - req_share_rem, 4)
                        inp_stage = (inp.stage_name or '').strip()
                        inp_label = f'{inp.code} - {inp.name} ({inp_stage})' if inp_stage else f'{inp.code} - {inp.name}'

                        rows.append([
                            pr.title,
                            c_name,
                            stage_label,
                            round(share_pct, 2),
                            f'{it.part.code} - {it.part.name}',
                            base_qty,
                            round(supplied_qty, 4),
                            round(remaining_share_qty, 4),
                            inp_label,
                            inp.unit or 'عدد',
                            round(on_hand, 4),
                            round(req_share_rem, 4),
                            balance_diff,
                        ])
    elif key=='management':
        receipts=db.query(Receipt).all(); orders=db.query(ProductionOrder).all(); contracts=db.query(Contract).filter_by(active=True).all()
        total=sum(r.quantity for r in receipts if _date_ok(r.receipt_date,start,end))
        rejected=sum(r.quantity for r in receipts if ('مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or '')) and _date_ok(r.receipt_date,start,end))
        open_orders=[o for o in orders if ('تکمیل' not in (o.status or '') and 'لغو' not in (o.status or '')) and _date_ok(o.due_date,start,end)]
        metrics=[('تعداد پیمانکاران فعال',db.query(Contractor).filter_by(active=True).count()),('تعداد قطعات فعال',db.query(Part).filter_by(active=True).count()),('تعداد قراردادهای فعال',len(contracts)),('تعداد درخواست‌های باز',len(open_orders)),('مجموع مقدار رسید ثبت‌شده',total),('مجموع مقدار مردودی ثبت‌شده',rejected)]
        rows=[[a,b] for a,b in metrics]
    return rows

@app.route('/reports')
@roles_required('admin','commerce','planning')
def reports():
    catalog=REPORT_CATALOG if current_user().role in ['admin','commerce'] else [x for x in REPORT_CATALOG if x['key'] in ['program_performance','contractor_weekly_schedule','mrp','bom']]
    return render_template('reports.html',catalog=catalog)

@app.route('/reports/<key>')
@roles_required('admin','commerce','planning')
def report_detail(key):
    allowed=['program_performance','otd','mrp_realization','otif','contractor_weekly_schedule','mrp','bom'] if current_user().role=='planning' else list(REPORT_COLUMNS)
    if key not in REPORT_COLUMNS or key not in allowed: abort(403)
    db=DB(); filters=_report_filters(db); rows=build_report_data(db,key,filters)
    contractors=db.query(Contractor).order_by(Contractor.name).all()
    # chart data is derived from the exact filtered report rows.
    chart_labels=[]; chart_values=[]; chart_items=[]; summary_cards=[]
    contractor_id_val, part_q_val, status_val, start_val, end_val = filters
    allowed_personal_ids_detail = _personal_part_filter_ids(db)
    def _pm_local(p):
        if not p:
            return False
        if allowed_personal_ids_detail is not None and p.id not in allowed_personal_ids_detail:
            return False
        return not part_q_val or part_q_val.lower() in (p.code or '').lower() or part_q_val.lower() in (p.name or '').lower()

    if key=='contractors':
        chart_labels=[str(r[0]) for r in rows[:12]]; chart_values=[float(r[3] or 0) for r in rows[:12]]
    elif key=='receipts':
        agg={}
        for r in rows: agg[r[1]]=agg.get(r[1],0)+float(r[5] or 0)
        chart_labels=list(agg.keys())[-12:]; chart_values=[agg[x] for x in chart_labels]
    elif key=='program_performance':
        sorted_pp = sorted(rows, key=lambda r: (float(r[10] or 0), str(r[3])))
        for r in sorted_pp[:15]:
            p_code = str(r[3])
            p_name = str(r[4])
            p_stage = str(r[5])
            val = float(r[10] or 0)
            chart_labels.append(p_code)
            chart_values.append(val)
            chart_items.append({
                'code': p_code,
                'name': p_name,
                'stage': p_stage if p_stage != '—' else '',
                'value': val,
                'suffix': '٪'
            })
    elif key in ('otd', 'mrp_realization', 'otif'):
        val_idx = {'otd': 12, 'mrp_realization': 13, 'otif': 9}[key]
        metric_title = {'otd': 'میانگین کل OTD همه پیمانکاران', 'mrp_realization': 'میانگین کل تحقق MRP', 'otif': 'میانگین کل شاخص OTIF'}[key]
        overall_avg = round(sum(float(r[val_idx] or 0) for r in rows) / len(rows), 1) if rows else 0.0
        unique_contractors = len({str(r[1] if key != 'mrp_realization' else r[3]) for r in rows})
        summary_cards = [
            {'label': metric_title, 'value': f"{overall_avg}٪"},
            {'label': 'تعداد رکوردهای ارزیابی‌شده', 'value': str(len(rows))},
            {'label': 'تعداد پیمانکاران / طرف حساب', 'value': str(unique_contractors)},
        ]
        m_trend = _build_monthly_kpi_trend(db, start_val, end_val, _pm_local, contractor_id_val, trend_axis='program')
        m_col_idx = {'otd': 6, 'mrp_realization': 7, 'otif': 8}[key]
        agg_m = {}
        for mr in m_trend:
            m_lbl = str(mr[0]).split(' ')[0]
            agg_m.setdefault(m_lbl, []).append(float(mr[m_col_idx] or 0))
        for m_lbl, vals_list in list(agg_m.items())[:12]:
            avg_v = round(sum(vals_list) / len(vals_list), 1)
            chart_labels.append(m_lbl)
            chart_values.append(avg_v)
            chart_items.append({
                'code': m_lbl,
                'name': '',
                'stage': '',
                'value': avg_v,
                'suffix': ''
            })
    elif key=='monthly_kpi_trend':
        agg_m = {}
        for r in rows:
            lbl = f"{r[0]} - {r[2]}" if contractor_id_val else str(r[0])
            agg_m.setdefault(lbl, []).append(float(r[8] or 0))
        chart_labels = list(agg_m.keys())[:12]
        chart_values = [round(sum(agg_m[k])/len(agg_m[k]), 2) for k in chart_labels]
    title=next(x['title'] for x in REPORT_CATALOG if x['key']==key)
    active_programs = _active_and_upcoming_programs(db)
    all_programs = db.query(MRPProgram).filter(MRPProgram.program_type == 'قطعی').order_by(MRPProgram.start_date.desc(), MRPProgram.id.desc()).all()
    locations_list = sorted({(tx.location or '').strip() for tx in db.query(InventoryTransaction.location).all() if (tx.location or '').strip()})
    categories_list = sorted({(p.category or '').strip() for p in db.query(Part.category).all() if (p.category or '').strip()})
    return render_template('report_detail.html',key=key,title=title,columns=REPORT_COLUMNS[key],rows=rows,contractors=contractors,filters=request.args,chart_labels=chart_labels,chart_values=chart_values,chart_items=chart_items,summary_cards=summary_cards,active_programs=active_programs,all_programs=all_programs,locations_list=locations_list,categories_list=categories_list)

@app.route('/reports/<key>/export')
@roles_required('admin','commerce','planning')
def report_export(key):
    allowed=['program_performance','otd','mrp_realization','otif','contractor_weekly_schedule','mrp','bom'] if current_user().role=='planning' else list(REPORT_COLUMNS)
    if key not in REPORT_COLUMNS or key not in allowed: abort(403)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from io import BytesIO
    from flask import send_file
    db=DB(); rows=build_report_data(db,key,_report_filters(db)); wb=Workbook(); ws=wb.active
    ws.title='گزارش'
    ws.append([next(x['title'] for x in REPORT_CATALOG if x['key']==key)])
    ws.append(REPORT_COLUMNS[key])
    for row in rows: ws.append(row)
    ws.freeze_panes='A3'; ws.auto_filter.ref=ws.dimensions
    for cell in ws[1]: cell.font=Font(name='Tahoma',bold=True,color='FFFFFF',size=14); cell.fill=PatternFill('solid',fgColor='26345B'); cell.alignment=Alignment(horizontal='center')
    for cell in ws[2]: cell.font=Font(name='Tahoma',bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='167D70'); cell.alignment=Alignment(horizontal='center')
    for col in ws.columns:
        letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(c.value or '')) for c in col)+3,14),38)
        for cell in col: cell.alignment=Alignment(horizontal='right',vertical='center')
    output=BytesIO(); wb.save(output); output.seek(0)
    return send_file(output,as_attachment=True,download_name=f'{key}_report.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

def _personal_report_rows(db, user_id, category_id=None):
    q = db.query(PersonalPart).filter_by(user_id=user_id).join(Part).order_by(Part.code)
    if category_id:
        q = q.filter(PersonalPart.category_id == int(category_id))
    selected = q.all()
    rows = []
    for saved in selected:
        part = saved.part
        items = (db.query(MRPProgramItem).join(MRPProgram)
                 .filter(MRPProgramItem.part_id == part.id)
                 .order_by(MRPProgram.start_date.desc(), MRPProgram.id.desc()).all())
        if not items:
            receipts = db.query(Receipt).filter(Receipt.part_id == part.id).all()
            good = sum(float(r.quantity or 0) for r in receipts if not ('مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or '')))
            rejected = sum(float(r.quantity or 0) for r in receipts if ('مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or '')))
            rows.append([part.code, part.name, saved.category.name if saved.category else 'بدون دسته‌بندی', 'بدون برنامه', '—', '—', 0, good, rejected, 0, 'بدون برنامه'])
            continue
        for item in items:
            program = item.program
            receipts = db.query(Receipt).filter(Receipt.part_id == part.id,
                Receipt.receipt_date >= program.start_date,
                Receipt.receipt_date <= program.end_date).all()
            good = sum(float(r.quantity or 0) for r in receipts if not ('مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or '')))
            rejected = sum(float(r.quantity or 0) for r in receipts if ('مردود' in (r.quality_status or '') or 'رد' in (r.quality_status or '')))
            planned = float(item.total_quantity or 0)
            shortage = max(planned - good, 0)
            if planned <= 0:
                state = 'برنامه صفر'
            elif good <= 0:
                state = 'تأمین‌نشده'
            elif shortage > 0:
                state = 'دارای کسری'
            else:
                state = 'تأمین کامل'
            rows.append([part.code, part.name, saved.category.name if saved.category else 'بدون دسته‌بندی',
                program.title, gregorian_to_jalali_text(program.start_date), gregorian_to_jalali_text(program.end_date),
                planned, good, rejected, shortage, state])
    return rows


@app.route('/my-parts/toggle-report-filter', methods=['POST'])
@login_required
def my_parts_toggle_report_filter():
    user = current_user()
    if user.role not in ['admin', 'commerce', 'planning']:
        abort(403)
    cur_state = bool(session.get('my_parts_filter_enabled'))
    if 'enabled' in request.form:
        session['my_parts_filter_enabled'] = request.form.get('enabled') == '1'
    elif 'category_id' in request.form:
        session['my_parts_filter_enabled'] = True
    else:
        session['my_parts_filter_enabled'] = not cur_state
    if 'category_id' in request.form:
        session['my_parts_filter_category'] = request.form.get('category_id', '').strip()
    if session['my_parts_filter_enabled']:
        flash('فیلتر قطعات شخصی روی همه گزارش‌ها فعال شد.', 'success')
    else:
        flash('فیلتر قطعات شخصی روی گزارش‌ها غیرفعال شد؛ همه قطعات نمایش داده می‌شوند.', 'info')
    next_url = request.form.get('next') or request.referrer or url_for('reports')
    return redirect(next_url)


@app.route('/products', methods=['GET', 'POST'])
@roles_required('admin', 'planning', 'commerce')
def products():
    db = DB()
    if request.method == 'POST':
        try:
            code_val = request.form.get('code', '').strip()
            name_val = request.form.get('name', '').strip()
            cat_val = request.form.get('category', '').strip() or 'محصول نهایی'
            notes_val = request.form.get('notes', '').strip() or None
            if not code_val or not name_val:
                raise ValueError('کد محصول و نام محصول الزامی است.')
            if db.query(CompanyProduct).filter_by(code=code_val).first():
                raise ValueError('این کد محصول قبلاً ثبت شده است.')
            part_ids = request.form.getlist('item_part_id')
            qtys = request.form.getlist('item_qty')
            chosen = []
            for pid_s, q_s in zip(part_ids, qtys):
                if not str(pid_s).isdigit():
                    continue
                p_obj = db.get(Part, int(pid_s))
                q_num = float(str(q_s or '1').replace(',', ''))
                if p_obj and q_num > 0:
                    chosen.append((p_obj.id, q_num))
            if not chosen:
                raise ValueError('حداقل یک قطعه یا پیش‌نیاز با مقدار معتبر برای محصول انتخاب کنید.')
            prod = CompanyProduct(code=code_val, name=name_val, category=cat_val, notes=notes_val)
            db.add(prod)
            db.flush()
            for pid_val, q_val in chosen:
                db.add(CompanyProductItem(product_id=prod.id, part_id=pid_val, qty_per_product=q_val))
            db.commit()
            log('تعریف محصول', f'{code_val} - {name_val}')
            flash('محصول و اقلام پیش‌نیاز آن با موفقیت ثبت شد.', 'success')
            return redirect(url_for('products'))
        except Exception as exc:
            db.rollback()
            flash(str(exc) or 'خطا در ثبت محصول.', 'error')
    try:
        all_products = db.query(CompanyProduct).order_by(CompanyProduct.id.desc()).all()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        try:
            Base.metadata.create_all(engine)
            all_products = db.query(CompanyProduct).order_by(CompanyProduct.id.desc()).all()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
            all_products = []
    all_parts = db.query(Part).filter_by(active=True).order_by(Part.code).all()
    return render_template('products.html', products=all_products, parts=all_parts)

@app.route('/products/<int:product_id>/delete', methods=['POST'])
@roles_required('admin', 'planning', 'commerce')
def delete_product(product_id):
    db = DB()
    prod = db.get(CompanyProduct, product_id)
    if not prod:
        abort(404)
    lbl = f'{prod.code} - {prod.name}'
    db.delete(prod)
    db.commit()
    log('حذف محصول', lbl)
    flash('محصول حذف شد.', 'success')
    return redirect(url_for('products'))

@app.route('/my-parts', methods=['GET', 'POST'])
@login_required
def my_parts():
    user = current_user()
    if user.role not in ['admin', 'commerce', 'planning']:
        abort(403)
    db = DB()
    if request.method == 'POST':
        import re
        raw_codes = request.form.get('part_code', '').strip()
        category_raw = request.form.get('category_id', '').strip()
        category = db.query(PersonalCategory).filter_by(id=int(category_raw), user_id=user.id).first() if category_raw.isdigit() else None
        tokens = [t.strip() for t in re.split(r'[,،\n\r;\t]+', raw_codes) if t.strip()]
        extracted = []
        for tk in tokens:
            if ' - ' in tk:
                extracted.append(tk.split(' - ', 1)[0].strip())
            else:
                extracted.append(tk)
        added_cnt = 0
        dup_cnt = 0
        missing_tokens = []
        for cd in extracted:
            part = db.query(Part).filter_by(code=cd).first()
            if not part:
                missing_tokens.append(cd)
                continue
            if db.query(PersonalPart).filter_by(user_id=user.id, part_id=part.id).first():
                dup_cnt += 1
                continue
            db.add(PersonalPart(user_id=user.id, part_id=part.id, category_id=category.id if category else None))
            added_cnt += 1
        if added_cnt > 0:
            db.commit()
            log('افزودن قطعات به فهرست شخصی', f'{added_cnt} قطعه')
            flash(f'{added_cnt} قطعه به فهرست شخصی شما اضافه شد.', 'success')
        if dup_cnt > 0:
            flash(f'{dup_cnt} قطعه قبلاً در فهرست شخصی شما وجود داشت.', 'warning')
        if missing_tokens:
            flash('کدهای یافت‌نشده: ' + '، '.join(missing_tokens[:8]), 'error')
        total_saved_now = db.query(PersonalPart).filter_by(user_id=user.id).count()
        if request.form.get('enable_report_filter') == '1' and total_saved_now > 0:
            session['my_parts_filter_enabled'] = True
            if category:
                session['my_parts_filter_category'] = str(category.id)
        return redirect(url_for('my_parts'))
    saved = db.query(PersonalPart).filter_by(user_id=user.id).join(Part).order_by(Part.code).all()
    categories = db.query(PersonalCategory).filter_by(user_id=user.id).order_by(PersonalCategory.name).all()
    parts=db.query(Part).filter_by(active=True).order_by(Part.code).all()
    return render_template('my_parts.html', saved=saved, categories=categories, parts=parts)

@app.route('/my-parts/category', methods=['POST'])
@login_required
def my_parts_add_category():
    user=current_user()
    if user.role not in ['admin','commerce','planning']: abort(403)
    name=request.form.get('name','').strip()
    if not name or len(name)>80:
        flash('نام دسته‌بندی را وارد کنید (حداکثر ۸۰ نویسه).','error')
    else:
        db=DB()
        if db.query(PersonalCategory).filter_by(user_id=user.id,name=name).first():
            flash('این دسته‌بندی قبلاً ساخته شده است.','warning')
        else:
            db.add(PersonalCategory(user_id=user.id,name=name)); db.commit()
            flash('دسته‌بندی شخصی ساخته شد.','success')
    return redirect(url_for('my_parts'))

@app.route('/my-parts/<int:item_id>/category', methods=['POST'])
@login_required
def my_parts_set_category(item_id):
    user=current_user()
    if user.role not in ['admin','commerce','planning']: abort(403)
    db=DB(); saved=db.query(PersonalPart).filter_by(id=item_id,user_id=user.id).first()
    if not saved: abort(404)
    raw=request.form.get('category_id','').strip()
    category=db.query(PersonalCategory).filter_by(id=int(raw),user_id=user.id).first() if raw.isdigit() else None
    saved.category_id=category.id if category else None; db.commit()
    flash('دسته‌بندی قطعه به‌روزرسانی شد.','success')
    return redirect(url_for('my_parts'))

@app.route('/my-parts/<int:item_id>/remove', methods=['POST'])
@login_required
def my_parts_remove(item_id):
    user=current_user()
    if user.role not in ['admin','commerce','planning']: abort(403)
    db=DB(); saved=db.query(PersonalPart).filter_by(id=item_id,user_id=user.id).first()
    if not saved: abort(404)
    code=saved.part.code; db.delete(saved); db.commit(); log('حذف قطعه از فهرست شخصی',code)
    flash('قطعه از فهرست شخصی شما حذف شد؛ سوابق اصلی سامانه تغییری نکرد.','success')
    return redirect(url_for('my_parts'))

@app.route('/my-parts/report')
@login_required
def my_parts_report():
    user=current_user()
    if user.role not in ['admin','commerce','planning']: abort(403)
    db=DB(); categories=db.query(PersonalCategory).filter_by(user_id=user.id).order_by(PersonalCategory.name).all()
    category_id=request.args.get('category_id','').strip()
    if category_id and (not category_id.isdigit() or not db.query(PersonalCategory).filter_by(id=int(category_id),user_id=user.id).first()): abort(403)
    rows=_personal_report_rows(db,user.id,category_id or None)
    columns=['کد کالا','نام کالا','دسته‌بندی شخصی','برنامه','شروع برنامه','پایان برنامه','مقدار برنامه','تأمین سالم','مردودی','کسری برنامه','وضعیت تأمین']
    return render_template('my_parts_report.html',rows=rows,columns=columns,categories=categories,category_id=category_id)

@app.route('/my-parts/report/export')
@login_required
def my_parts_report_export():
    user=current_user()
    if user.role not in ['admin','commerce','planning']: abort(403)
    from openpyxl import Workbook
    from io import BytesIO
    from flask import send_file
    db=DB(); category_id=request.args.get('category_id','').strip()
    if category_id and (not category_id.isdigit() or not db.query(PersonalCategory).filter_by(id=int(category_id),user_id=user.id).first()): abort(403)
    rows=_personal_report_rows(db,user.id,category_id or None)
    wb=Workbook(); ws=wb.active; ws.title='گزارش شخصی'
    ws.append(['گزارش برنامه و تأمین قطعات شخصی']); ws.append(['کد کالا','نام کالا','دسته‌بندی شخصی','برنامه','شروع برنامه','پایان برنامه','مقدار برنامه','تأمین سالم','مردودی','کسری برنامه','وضعیت تأمین'])
    for row in rows: ws.append(row)
    ws.freeze_panes='A3'; ws.auto_filter.ref=ws.dimensions
    for col in ws.columns:
        letter=col[0].column_letter
        ws.column_dimensions[letter].width=min(max(max(len(str(c.value or '')) for c in col)+3,14),36)
    output=BytesIO(); wb.save(output); output.seek(0)
    return send_file(output,as_attachment=True,download_name='personal_parts_report.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/audit')
@roles_required('admin')
def audit():
    logs=DB().query(AuditLog).order_by(AuditLog.created_at.desc()).limit(250).all()
    return render_template('audit.html', logs=logs)

@app.errorhandler(403)
def forbidden(e): return render_template('message.html', title='دسترسی غیرمجاز', message='شما اجازه دسترسی به این بخش را ندارید.'),403
@app.errorhandler(404)
def not_found(e): return render_template('message.html', title='یافت نشد', message='صفحه یا رکورد موردنظر پیدا نشد.'),404

# Seed demo admin and initial production stages.
with app.app_context():
    db=DB()
    if not db.query(User).filter_by(username='admin').first():
        db.add(User(username='admin', display_name='مدیر اصلی', role='admin', password_hash=generate_password_hash(os.environ.get('INITIAL_ADMIN_PASSWORD','Ra-85248524')), must_change_password=True))
    # One-time credential migration for existing installations: reset the demo admin password once.
    _admin_reset = db.query(AppSetting).filter_by(key='admin_password_reset_v0926').first()
    if not _admin_reset:
        _admin_user = db.query(User).filter_by(username='admin').first()
        if _admin_user:
            _admin_user.password_hash = generate_password_hash(os.environ.get('INITIAL_ADMIN_PASSWORD','Ra-85248524'))
            _admin_user.must_change_password = False
        db.add(AppSetting(key='admin_password_reset_v0926', value='done'))
    for i, name in enumerate(['برشکاری','سختکاری','شات','آبکاری','رنگ','تنش‌زدایی','مونتاژ','تزریق پلاستیک','پلیسه‌گیری','تزریق و پلیسه گیری'], start=1):
        stage = db.query(Stage).filter_by(name=name).first()
        expected_group = 'پلیمری' if name in PLASTIC_STAGES else 'فلزی'
        if not stage:
            db.add(Stage(name=name, sequence=i, group_name=expected_group))
        elif stage.group_name != expected_group:
            # Repair legacy databases where plastic stages were incorrectly stored as metal.
            stage.group_name = expected_group
    # Backfill legacy contractors with permanent sequential five-digit usernames.
    legacy_without_code=db.query(Contractor).filter((Contractor.contractor_code==None)|(Contractor.contractor_code=='')).order_by(Contractor.id).all()
    existing_nums=[int(x.contractor_code) for x in db.query(Contractor).filter(Contractor.contractor_code.isnot(None)).all() if str(x.contractor_code).isdigit() and len(str(x.contractor_code))==5]
    next_num=max([10000]+existing_nums)+1
    for contractor in legacy_without_code:
        if next_num<=99999: contractor.contractor_code=str(next_num); next_num+=1
    # Existing user login names remain unchanged; personnel_code is initialized from username.
    for user in db.query(User).all():
        if not user.personnel_code: user.personnel_code=user.username
    # Keep only the approved master stages active; legacy values remain inactive for history.
    approved=set(METAL_STAGES+PLASTIC_STAGES)
    for st in db.query(Stage).all():
        if st.name not in approved: st.active=False
        else: st.group_name='پلیمری' if st.name in PLASTIC_STAGES else 'فلزی'
    # Normalize legacy stage names/groups while retaining IDs referenced by historical parts.
    aliases={'شات':'شات بلاست','تنش‌گیری':'تنش گیری','پلیسه‌گیری':'پلیسه گیری'}
    for old,new in aliases.items():
        old_stage=db.query(Stage).filter_by(name=old).first(); new_stage=db.query(Stage).filter_by(name=new).first()
        if old_stage and not new_stage:
            old_stage.name=new
        elif old_stage and new_stage:
            for part in db.query(Part).filter_by(stage_name=old).all(): part.stage_name=new
            old_stage.active=False
    for old in ['آبکاری / رنگ','آبکاری/رنگ']:
        st=db.query(Stage).filter_by(name=old).first()
        if st: st.active=False
    db.commit()
    import_initial_workbook()
    if not db.query(AuditLog).first():
        db.add(AuditLog(username='system', action='راه‌اندازی اولیه', details='نسخه آزمایشی ایجاد شد.')); db.commit()

@app.teardown_appcontext
def shutdown_session(exception=None): DB.remove()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
