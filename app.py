import hmac
import re
import time
import os
import sys

# 修复路径问题
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from datetime import datetime
from io import BytesIO
from urllib.parse import urlparse
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect, CSRFError
from wtforms import StringField, IntegerField, TextAreaField, PasswordField, EmailField, FloatField, BooleanField
from wtforms.validators import DataRequired, Email, NumberRange
from flask_babel import Babel, gettext as _
from sqlalchemy.orm import deferred
from werkzeug.security import generate_password_hash, check_password_hash

import digikey  # 本项目的 Digi-Key 客户端（独立应用，与第三方无关）

app = Flask(__name__)

# 设置基本配置
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-change-in-production')

# 尝试从 config.py 导入更多配置
try:
    from config import Config

    app.config.from_object(Config)
    print("配置: 已加载 config.py 配置")

except ImportError as e:
    print(f"警告: 未找到config.py，错误: {e}")
    print("警告: 使用硬编码默认配置")

    # 数据库配置
    database_url = os.environ.get('DATABASE_URL') or os.environ.get('POSTGRES_URL')
    if database_url:
        print(f"从环境变量获取数据库URL: {database_url[:50]}...")
        # 移除 sslmode 参数
        if 'sslmode=require' in database_url:
            database_url = database_url.replace('sslmode=require', '')
            database_url = database_url.replace('??', '?').rstrip('?')
            print("已移除 sslmode=require 参数")

        # 添加 pg8000 驱动
        if database_url.startswith('postgresql://'):
            database_url = database_url.replace('postgresql://', 'postgresql+pg8000://', 1)
        elif database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql+pg8000://', 1)

        app.config['SQLALCHEMY_DATABASE_URI'] = database_url
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
            'pool_recycle': 300,
            'pool_pre_ping': True,
            'connect_args': {'timeout': 10}
        }
        print("配置: 使用环境变量中的 PostgreSQL 数据库")
    else:
        print("警告: 未找到数据库连接字符串，使用本地 SQLite")
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///instance/local.db'
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {}

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # 邮件配置
    app.config['MAIL_SERVER'] = 'smtp.gmail.com'
    app.config['MAIL_PORT'] = 587
    app.config['MAIL_USE_TLS'] = True
    app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', '')
    app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', '')
    app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', '')

# Session cookie hardening. In production (Vercel) the app is served over HTTPS,
# so the session cookie can be marked Secure. Local HTTP development stays usable.
app.config.setdefault('SESSION_COOKIE_HTTPONLY', True)
app.config.setdefault('SESSION_COOKIE_SAMESITE', 'Lax')
app.config['SESSION_COOKIE_SECURE'] = (
    os.environ.get('SESSION_COOKIE_SECURE') == '1'
    or os.environ.get('VERCEL_ENV') == 'production'
)
# BOM uploads are stored in the database. Keep the request body below Vercel's
# serverless limit and enforce a smaller file limit in the RFQ endpoint.
app.config.setdefault('MAX_CONTENT_LENGTH', 4 * 1024 * 1024)
BOM_MAX_BYTES = 3 * 1024 * 1024
BOM_EXTENSIONS = {'.csv', '.xls', '.xlsx', '.pdf', '.txt'}

# 初始化 Babel - Flask-Babel 4.0.0 的正确方式
babel = Babel(app)


@babel.localeselector
def get_locale():
    # 1. 从 session 获取
    if 'language' in session and session['language'] in app.config['BABEL_SUPPORTED_LOCALES']:
        return session['language']
    # 2. 从 URL 参数获取
    lang = request.args.get('lang')
    if lang in app.config['BABEL_SUPPORTED_LOCALES']:
        return lang
    # 3. 从浏览器请求头获取
    return request.accept_languages.best_match(app.config['BABEL_SUPPORTED_LOCALES']) or 'en'


# 初始化扩展
csrf = CSRFProtect(app)

# 创建 SQLAlchemy 实例
db = SQLAlchemy()

# 初始化 SQLAlchemy 扩展
db.init_app(app)


# 数据库模型
class Chip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    model = db.Column(db.String(64), index=True, unique=True, nullable=False)
    description = db.Column(db.String(200))
    stock = db.Column(db.Integer, default=0)
    price = db.Column(db.Float, default=0.0)

    def to_dict(self):
        return {
            'id': self.id,
            'model': self.model,
            'description': self.description,
            'stock': self.stock,
            'price': self.price
        }


class Contact(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company = db.Column(db.String(100), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    message = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)
    # 可疑留言照常入库，只是不发邮件通知——真客户的消息绝不能凭空消失。
    is_spam = db.Column(db.Boolean, default=False, index=True)


class QuoteRequest(db.Model):
    """客户在首页查到料号后直接索取的报价单。"""
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(32), unique=True, nullable=False)
    mpn = db.Column(db.String(120), nullable=False)
    manufacturer = db.Column(db.String(120))
    quantity = db.Column(db.Integer)
    target_price = db.Column(db.Float)
    company = db.Column(db.String(120))
    company_type = db.Column(db.String(30))
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(40))
    country = db.Column(db.String(80))
    message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, index=True, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'reference': self.reference,
            'mpn': self.mpn,
            'manufacturer': self.manufacturer,
            'quantity': self.quantity,
            'target_price': self.target_price,
            'company': self.company,
            'company_type': self.company_type,
            'name': self.name,
            'email': self.email,
            'phone': self.phone,
            'country': self.country,
            'message': self.message,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else None,
        }


class QuoteBom(db.Model):
    """A BOM attached to a quote request. The blob is stored in Neon and is
    intentionally deferred so admin list pages do not pull megabytes of files."""
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey('quote_request.id'), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    content_type = db.Column(db.String(120))
    size = db.Column(db.Integer)
    data = deferred(db.Column(db.LargeBinary, nullable=False))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    quote = db.relationship('QuoteRequest', backref=db.backref('boms', lazy='selectin'))


COMPANY_TYPES = [
    ('manufacturer', 'Manufacturer'),
    ('trader', 'Trader'),
    ('design', 'Design / R&D'),
    ('repair', 'Repair'),
    ('other', 'Other'),
]

class EmailEvent(db.Model):
    """每次发信的记录，方便排查「为什么没收到」。"""
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(40), index=True)
    to_address = db.Column(db.String(120))
    subject = db.Column(db.String(200))
    ok = db.Column(db.Boolean, default=False)
    detail = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, index=True, default=datetime.utcnow)


class Setting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.String(200), nullable=False)


# 表单定义
class SearchForm(FlaskForm):
    model = StringField('型号', validators=[DataRequired()])


class ContactForm(FlaskForm):
    company = StringField('公司名', validators=[DataRequired()])
    name = StringField('姓名', validators=[DataRequired()])
    email = StringField('邮箱', validators=[DataRequired(), Email()])
    phone = StringField('电话', validators=[DataRequired()])
    message = TextAreaField('留言')


class ChipForm(FlaskForm):
    model = StringField('型号', validators=[DataRequired()])
    description = StringField('描述', validators=[DataRequired()])
    stock = IntegerField('库存', validators=[DataRequired(), NumberRange(min=0)])
    price = FloatField('价格', validators=[DataRequired(), NumberRange(min=0)])


class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired()])
    password = PasswordField('密码', validators=[DataRequired()])


class EmailCC(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(200), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Customer(db.Model):
    """Optional customer account. Passwords are always stored as one-way hashes."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    company = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    country = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    favorites = db.relationship(
        'Favorite', backref='customer', lazy='selectin', cascade='all, delete-orphan')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False, index=True)
    mpn = db.Column(db.String(120), nullable=False)
    manufacturer = db.Column(db.String(120))
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (
        db.UniqueConstraint('customer_id', 'mpn', name='uq_favorite_customer_mpn'),
    )


class EmailSettingForm(FlaskForm):
    email = EmailField('接收邮件的邮箱', validators=[DataRequired(), Email()])
    cc_email = StringField('抄送邮箱（多个用逗号分隔）')


class EmailCCForm(FlaskForm):
    email = EmailField('抄送邮箱', validators=[DataRequired(), Email()])


class CustomerLoginForm(FlaskForm):
    email = EmailField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')


class CustomerRegisterForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    company = StringField('Company')
    email = EmailField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    confirm = PasswordField('Confirm password', validators=[DataRequired()])


class CustomerProfileForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    company = StringField('Company')
    phone = StringField('Phone')
    country = StringField('Country / region')


# 应用初始化
with app.app_context():
    # 只有配置了数据库连接字符串时才尝试创建表
    if app.config.get('SQLALCHEMY_DATABASE_URI'):
        try:
            db.create_all()

            # 老库不会因为 create_all 多出新列，这里补一次；已存在则忽略。
            try:
                from sqlalchemy import text as _sa_text
                with db.engine.connect() as _conn:
                    _conn.execute(_sa_text(
                        'ALTER TABLE contact ADD COLUMN is_spam BOOLEAN DEFAULT FALSE'))
                    _conn.commit()
            except Exception:
                pass

            print("数据库表创建/检查完成。")

            # 确保有默认的邮箱设置
            if not Setting.query.filter_by(key='email_recipient').first():
                default_email = app.config.get('MAIL_USERNAME', 'peggy@unichip.hk') or 'peggy@unichip.hk'
                setting = Setting(key='email_recipient', value=default_email)
                db.session.add(setting)
                db.session.commit()
                print("已创建默认邮箱设置。")

            # 清理旧版本留下的占位抄送邮箱，并把旧 QQ 收件地址迁到业务邮箱。
            try:
                placeholders = EmailCC.query.filter(
                    EmailCC.email.in_(['backup1@example.com', 'backup2@example.com'])
                ).all()
                for cc_email in placeholders:
                    db.session.delete(cc_email)
                old_recipient = Setting.query.filter_by(
                    key='email_recipient', value='395610992@qq.com').first()
                if old_recipient:
                    old_recipient.value = 'peggy@unichip.hk'
                if placeholders or old_recipient:
                    db.session.commit()
            except Exception as cleanup_error:
                db.session.rollback()
                print("邮箱配置清理失败: %s" % cleanup_error)

            # 添加一些示例芯片数据（如果数据库为空）
            if Chip.query.count() == 0:
                sample_chips = [
                    Chip(model='STM32F103C8T6', description='ARM Cortex-M3 32位MCU，64KB Flash，20KB RAM', stock=150,
                         price=12.5),
                    Chip(model='ATmega328P', description='8位AVR微控制器，32KB Flash，2KB SRAM', stock=300, price=3.2),
                    Chip(model='ESP32-WROOM-32', description='双核WiFi+蓝牙MCU模块，4MB Flash', stock=200, price=8.9),
                    Chip(model='Raspberry Pi Pico', description='RP2040双核ARM Cortex-M0+ MCU', stock=100, price=4.0),
                    Chip(model='MAX232', description='RS-232收发器芯片，用于串口通信', stock=500, price=1.5),
                ]
                for chip in sample_chips:
                    db.session.add(chip)
                db.session.commit()
                print("已添加示例芯片数据")
        except Exception as e:
            print(f"数据库初始化错误: {e}")
            print("警告: 数据库初始化失败，应用将继续运行但数据库功能可能不可用")
    else:
        print("警告: 未配置数据库连接，跳过表创建和数据初始化。")


# 获取接收邮件的地址
def get_email_recipient():
    try:
        setting = Setting.query.filter_by(key='email_recipient').first()
        return setting.value if setting else (app.config.get('MAIL_USERNAME') or 'peggy@unichip.hk')
    except Exception:
        return app.config.get('MAIL_USERNAME') or 'peggy@unichip.hk'


def get_email_cc_list():
    """获取所有激活的抄送邮箱"""
    try:
        cc_emails = EmailCC.query.filter_by(is_active=True).all()
        return [cc.email for cc in cc_emails]
    except Exception:
        return []


def _current_customer():
    customer_id = session.get('customer_id')
    if not customer_id:
        return None
    try:
        return db.session.get(Customer, customer_id)
    except Exception:
        return None


def _safe_next(target, fallback):
    if not target:
        return fallback
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith('/'):
        return fallback
    if target.startswith('//') or target.startswith('/\\'):
        return fallback
    return target


@app.context_processor
def inject_current_customer():
    return {'current_customer': _current_customer()}


# ---------------------------------------------------------------- 反垃圾
# 三层过滤：蜜罐字段 / 最短填写时间 / 同 IP 频率限制。三者都不打扰真实客户。

FORM_MIN_FILL_SECONDS = 3
RATE_WINDOW_SECONDS = 600
RATE_MAX = {'contact': 3, 'quote': 5}
_rate_hits = {}


def _client_ip():
    forwarded = request.headers.get('X-Forwarded-For', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr or ''


def _rate_exceeded(bucket):
    key = (bucket, _client_ip())
    now = time.time()
    hits = [stamp for stamp in _rate_hits.get(key, []) if now - stamp < RATE_WINDOW_SECONDS]
    _rate_hits[key] = hits
    return len(hits) >= RATE_MAX.get(bucket, 3)


def _record_hit(bucket):
    if len(_rate_hits) > 5000:      # 防止内存无限增长
        _rate_hits.clear()
    _rate_hits.setdefault((bucket, _client_ip()), []).append(time.time())


def _mark_form_start(name):
    session['form_started_%s' % name] = time.time()


def _too_fast(name, minimum=None):
    """人类填完表单至少需要几秒；机器人在毫秒级就提交了。"""
    started = session.pop('form_started_%s' % name, None)
    if not started:
        return False
    try:
        return (time.time() - float(started)) < (minimum or FORM_MIN_FILL_SECONDS)
    except (TypeError, ValueError):
        return False


SPAM_URL_PATTERN = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
SPAM_HANDLE_PATTERN = re.compile(r'@[a-z0-9_]{2,}\s*:', re.IGNORECASE)
SPAM_PRICE_PATTERN = re.compile(r'(wrote|write|writing)\s+about', re.IGNORECASE)
SPAM_HOSTS = ('share.google', 'bit.ly', 'tinyurl.com', 't.co', 'goo.gl',
              'cutt.ly', 'is.gd', 'shorturl.at', 'wa.me', 't.me')
SPAM_WORDS = ('pokies', 'payid', '0daymusic', 'scene releases', 'slot online')
PART_NUMBER_PATTERN = re.compile(r'\b[A-Z]{2,}[0-9]{2,}[A-Z0-9\-/+#]{0,12}\b')


def _looks_like_spam(*fields):
    """自动群发的「新消息 + 链接」垃圾：字段重复、一句话加链接、@某人: 开头。

    判定刻意保守：真客户写一句带链接的正经询价照样放行。
    """
    values = [str(field or '').strip() for field in fields]
    text = ' '.join(value for value in values if value)
    if not text:
        return False

    long_values = [value.lower() for value in values if len(value) > 10]
    if len(long_values) >= 2 and len(set(long_values)) == 1:
        return True

    if SPAM_HANDLE_PATTERN.search(text):
        return True

    lowered = text.lower()

    # 带着料号来的就是客户，不按措辞判垃圾
    mentions_part = bool(PART_NUMBER_PATTERN.search(text))

    if not mentions_part and SPAM_PRICE_PATTERN.search(text) and 'price' in lowered:
        return True

    if any(host in lowered for host in SPAM_HOSTS):
        return True

    if any(word in lowered for word in SPAM_WORDS):
        return True

    urls = len(SPAM_URL_PATTERN.findall(text))
    if urls >= 2:
        return True
    if urls == 1 and len(SPAM_URL_PATTERN.sub('', text).strip()) < 30:
        return True

    return False


def _turnstile_ok(payload):
    """校验 Cloudflare Turnstile。未配置密钥、或 Cloudflare 不可达时一律放行。

    第三方服务挂了不能挡住真实询盘；蜜罐、计时、限流仍然生效。
    """
    secret = app.config.get('TURNSTILE_SECRET_KEY', '')
    if not secret:
        return True

    token = str(payload.get('cf-turnstile-response') or '').strip()
    if not token:
        return False

    import json as _json
    import urllib.request as _urllib_request
    from urllib.parse import urlencode as _urlencode

    data = _urlencode({
        'secret': secret,
        'response': token,
        'remoteip': _client_ip(),
    }).encode()

    try:
        with _urllib_request.urlopen(
                app.config['TURNSTILE_VERIFY_URL'], data=data, timeout=8) as response:
            result = _json.loads(response.read().decode('utf-8'))
    except Exception as error:
        print('[Turnstile] 校验请求失败，放行: %s' % error)
        return True

    return bool(result.get('success'))


def _is_bot(payload):
    """蜜罐：真人看不见的字段，机器人会填。"""
    value = payload.get('website') or payload.get('company_website') or ''
    return bool(str(value).strip())


# 发送联系邮件
def send_contact_email(contact):
    """联系留言：主收件人与每个抄送分别发送，正文用卡片式模板。"""
    from flask import render_template

    subject = 'New contact message from %s (%s)' % (
        contact.name or '-', contact.company or contact.email or '-')
    html_body = render_template('email/contact_internal.html', contact=contact)
    return _deliver(subject, html_body, 'contact',
                    get_email_recipient(), get_email_cc_list())


def _new_reference():
    import uuid
    return 'RFQ-%s-%s' % (datetime.utcnow().strftime('%y%m%d'), uuid.uuid4().hex[:4].upper())


def _quote_email_html(quote):
    """用模板渲染 RFQ 邮件，避免 CSS 里的百分号与字符串格式化冲突。"""
    from flask import render_template
    return render_template(
        'email/quote.html',
        quote=quote,
        company_type=dict(COMPANY_TYPES).get(quote.company_type, ''),
    )

PLACEHOLDER_DOMAINS = ('example.com', 'example.org', 'example.net',
                       'test.com', 'localhost', 'invalid')


def _valid_email(address):
    """Kill placeholder addresses (the seeded backup1@example.com rows) before sending."""
    address = (address or '').strip()
    if address.count('@') != 1:
        return False
    local, domain = address.split('@')
    domain = domain.lower()
    if not local or '.' not in domain:
        return False
    if domain in PLACEHOLDER_DOMAINS or domain.endswith('.example'):
        return False
    return True


def _record_mail(kind, to_address, subject, ok, detail=''):
    """Keep a trail in the database so a failed send can be investigated."""
    try:
        db.session.add(EmailEvent(
            kind=kind,
            to_address=(to_address or '')[:120],
            subject=(subject or '')[:200],
            ok=ok,
            detail=(detail or '')[:500],
        ))
        db.session.commit()
    except Exception as error:
        print('[邮件记录] 写入失败: %s' % error)


def _deliver(subject, html_body, kind, primary, ccs):
    """主收件人单独一封，每个抄送也单独一封 —— 一个地址坏了不影响其他。"""
    result = True
    targets = []
    if primary:
        targets.append((kind, primary))

    seen = {(primary or '').lower()}
    for cc in ccs:
        key = (cc or '').lower()
        if key and key not in seen:
            seen.add(key)
            targets.append((kind + '_cc', cc))

    for label, address in targets:
        if not _valid_email(address):
            _record_mail(label, address, subject, False, '跳过：地址无效或为占位地址')
            continue
        ok, detail = _send_via_aliyun(subject, address, html_body)
        _record_mail(label, address, subject, ok, detail)
        result = result and ok

    return result



def _send_via_aliyun(subject, to_address, html_body):
    """发一封 HTML 邮件给单个地址。返回 (成功?, 失败原因)。"""
    from alibabacloud_tea_openapi import models as open_api_models
    from alibabacloud_dm20151123 import client as dm_client
    from alibabacloud_dm20151123 import models as dm_models
    from alibabacloud_tea_util import models as util_models

    if not _valid_email(to_address):
        return False, '收件地址无效或为占位地址'

    try:
        config = open_api_models.Config(
            access_key_id=app.config['ALIYUN_ACCESS_KEY_ID'],
            access_key_secret=app.config['ALIYUN_ACCESS_KEY_SECRET'],
        )
        config.endpoint = 'dm.aliyuncs.com'
        client = dm_client.Client(config)

        request = dm_models.SingleSendMailRequest()
        request.account_name = app.config['ALIYUN_ACCOUNT_NAME']
        request.address_type = 1
        request.reply_to_address = False
        request.to_address = to_address
        request.subject = subject
        request.html_body = html_body
        request.from_alias = app.config.get('ALIYUN_FROM_ALIAS', '')

        runtime = util_models.RuntimeOptions()
        response = client.single_send_mail_with_options(request, runtime)
        print('[邮件] 已发送 %s -> %s，RequestId: %s'
              % (subject, to_address, response.body.request_id))
        return True, ''
    except Exception as error:
        print('[邮件] 发送失败 %s -> %s: %s' % (subject, to_address, error))
        return False, str(error)


def send_quote_email(quote):
    """内部提醒 + 客户回执。发信方始终是 no-reply@mail.unichip.hk。"""
    from flask import render_template

    subject = 'RFQ via unichip web: %s - %s' % (
        quote.mpn, quote.company or quote.name)

    ok = _deliver(subject, _quote_email_html(quote), 'quote',
                  get_email_recipient(), get_email_cc_list())

    if _valid_email(quote.email):
        receipt = render_template('email/quote_receipt.html', quote=quote)
        receipt_subject = 'Quote Request Received (%s)' % quote.reference
        sent, detail = _send_via_aliyun(receipt_subject, quote.email, receipt)
        _record_mail('quote_receipt', quote.email, receipt_subject, sent, detail)
        ok = ok and sent

    return ok


def _part_value(part, key, default=None):
    """Read a field from either a dict or an attribute-style part object."""
    if not part:
        return default
    if isinstance(part, dict):
        return part.get(key, default)
    return getattr(part, key, default)


@app.route('/part/<path:mpn>')
def part_detail(mpn):
    """料号详情页：型号、制造商、参数、相似物料，底部直接索取报价。"""
    # Vercel 的 Python 运行时不会解码路径里的 %2B / %2F，
    # 带 + 或 / 的料号（MAX30132CWA+T、LM358MX/NOPB）会原样带进来。
    from urllib.parse import unquote
    mpn = unquote((mpn or '').strip())[:120]
    if not mpn:
        return redirect(url_for('index'))

    # 只用 Digi-Key 的数据；原来「先查自家库存」的逻辑已移除，
    # 避免同一页面出现两套来源让客户困惑。
    part = None
    related = []
    if digikey.is_configured(app):
        try:
            part = digikey.details(app, mpn)
            if part:
                related = digikey.related(app, part)
        except digikey.DigiKeyError as error:
            app.logger.warning('Digi-Key lookup failed for %s: %s', mpn, error)

    _mark_form_start('quote')

    display_mpn = _part_value(part, 'mpn', mpn) or mpn
    maker = _part_value(part, 'manufacturer', '') or ''
    description = _part_value(part, 'description', '') or ''
    page_title = ('%s — %s | UniChip Tech' % (display_mpn, maker)) if maker else ('%s | UniChip Tech' % display_mpn)
    if description:
        page_description = str(description)[:300]
    else:
        page_description = 'Request a quote for %s. Send the part number and quantity to our sourcing team.' % display_mpn
    page_canonical = url_for('part_detail', mpn=mpn, _external=True)

    return render_template(
        'part.html',
        query=mpn,
        part=part,
        related=related,
        company_types=COMPANY_TYPES,
        page_title=page_title,
        page_description=page_description,
        page_canonical=page_canonical,
    )


@app.route('/api/part')
def api_part():
    """按料号查资料：本地库存优先，其次 Digi-Key。"""
    model = request.args.get('model', '').strip()[:120]
    if not model:
        return jsonify({'error': '请输入型号'}), 400

    # 临时诊断入口：/api/part?model=__diag__ 只返回运行环境信息，不查库也不查接口
    if model == '__diag__':
        import sys
        return jsonify({
            'build': 'diag-v2',
            'python': sys.version,
            'digikey_configured': digikey.is_configured(app),
            'digikey_host': app.config.get('DIGIKEY_HOST'),
            'has_client_id': bool(app.config.get('DIGIKEY_CLIENT_ID')),
            'has_client_secret': bool(app.config.get('DIGIKEY_CLIENT_SECRET')),
            'db_uri_scheme': (app.config.get('SQLALCHEMY_DATABASE_URI') or '')[:12],
        })

    # 只用 Digi-Key：自家库存查询已下线，避免两套数据源互相矛盾
    if not digikey.is_configured(app):
        return jsonify({'error': '查询服务暂未配置'}), 503

    try:
        part = digikey.details(app, model)
    except digikey.DigiKeyError as error:
        app.logger.warning('Digi-Key lookup failed for %s: %s', model, error)
        return jsonify({
            'error': '查询服务暂时不可用',
            'stage': 'digikey',
            'detail': str(error)[:300],
        }), 502
    except Exception as error:
        app.logger.exception('Digi-Key 查询异常')
        return jsonify({
            'error': '查询异常',
            'stage': 'digikey-unexpected',
            'type': type(error).__name__,
            'detail': str(error)[:300],
        }), 502

    if not part:
        return jsonify({'error': '未查到该型号'}), 404

    return jsonify({'source': 'digikey', 'part': part})


@app.route('/api/quote', methods=['POST'])
def api_quote():
    """Receive an RFQ and optionally a BOM, store it, then email the team."""
    data = request.get_json(silent=True) or request.form
    bom_file = request.files.get('bom')

    # 询价页不设蜜罐：丢一单真询价的代价远高于偶尔的机器人。
    # 这里只保留「最短填写时间」和频率限制。
    if _too_fast('quote', minimum=1):
        return jsonify({'error': 'Form submitted too quickly. Please try again.'}), 429

    if _rate_exceeded('quote'):
        return jsonify({'error': 'Too many submissions. Please try again later.'}), 429

    mpn = (data.get('mpn') or '').strip()[:120]
    name = (data.get('name') or '').strip()[:100]
    email = (data.get('email') or '').strip()[:120]
    has_bom = bool(bom_file and (bom_file.filename or '').strip())

    if not name or not email:
        return jsonify({'error': 'Name and email are required.'}), 400
    if not mpn and not has_bom:
        return jsonify({'error': 'Please provide a part number or upload a BOM.'}), 400
    if '@' not in email or '.' not in email.split('@')[-1]:
        return jsonify({'error': 'Please enter a valid email address.'}), 400

    bom_filename = ''
    bom_content_type = ''
    bom_data = b''
    if has_bom:
        raw_name = os.path.basename((bom_file.filename or '').replace('\\', '/')).strip()[:255]
        ext = os.path.splitext(raw_name)[1].lower()
        if ext not in BOM_EXTENSIONS:
            return jsonify({'error': 'Unsupported BOM file type. Upload CSV, XLSX, XLS, PDF or TXT.'}), 400
        bom_data = bom_file.read(BOM_MAX_BYTES + 1)
        if not bom_data:
            return jsonify({'error': 'The uploaded BOM file is empty.'}), 400
        if len(bom_data) > BOM_MAX_BYTES:
            return jsonify({'error': 'BOM file is too large. Maximum size is 3 MB.'}), 400
        bom_filename = raw_name or ('bom' + ext)
        bom_content_type = (bom_file.mimetype or 'application/octet-stream')[:120]

    mpn = mpn or 'BOM upload'

    quantity = None
    raw_quantity = (str(data.get('quantity') or '')).strip()
    if raw_quantity.isdigit() and int(raw_quantity) > 0:
        quantity = int(raw_quantity)

    target_price = None
    raw_price = str(data.get('target_price') or '').strip()
    if raw_price:
        cleaned = raw_price
        for token in ('$', 'USD', 'RMB', 'CNY', 'HKD', 'US'):
            cleaned = cleaned.replace(token, '')
        cleaned = cleaned.replace(',', '').strip()
        try:
            target_price = float(cleaned)
            if target_price < 0:
                target_price = None
        except ValueError:
            target_price = None

    company_type = (data.get('company_type') or '').strip()
    if company_type not in dict(COMPANY_TYPES):
        company_type = ''

    quote = QuoteRequest(
        reference=_new_reference(),
        mpn=mpn,
        manufacturer=(data.get('manufacturer') or '').strip()[:120],
        quantity=quantity,
        target_price=target_price,
        company=(data.get('company') or '').strip()[:120],
        company_type=company_type,
        name=name,
        email=email,
        phone=(data.get('phone') or '').strip()[:40],
        country=(data.get('country') or '').strip()[:80],
        message=(data.get('message') or '').strip(),
    )

    try:
        db.session.add(quote)
        db.session.flush()
        if has_bom:
            db.session.add(QuoteBom(
                quote_id=quote.id,
                filename=bom_filename,
                content_type=bom_content_type,
                size=len(bom_data),
                data=bom_data,
            ))
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception('Could not save quote request')
        return jsonify({'error': 'Could not save your request. Please try again.'}), 500

    _record_hit('quote')

    try:
        send_quote_email(quote)
    except Exception as error:
        app.logger.exception('Quote %s saved but the email failed: %s', quote.reference, error)

    return jsonify({'ok': True, 'reference': quote.reference})

# CSRF错误处理
@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    return jsonify({'error': 'Your session expired. Please refresh the page and try again.'}), 400


@app.errorhandler(413)
def handle_request_too_large(e):
    return jsonify({'error': 'Upload too large. Maximum BOM size is 3 MB.'}), 413


# 语言设置路由
@app.route('/set-language/<lang>')
def set_language(lang):
    # 验证语言是否受支持
    if lang in app.config['BABEL_SUPPORTED_LOCALES']:
        session['language'] = lang
    return redirect(request.referrer or url_for('index'))

# 路由
@app.route('/')
def index():
    search_form = SearchForm()
    contact_form = ContactForm()
    _mark_form_start('quote')
    preview_theme = 'green' if request.args.get('theme') == 'green' else ''
    return render_template('index.html', search_form=search_form, contact_form=contact_form,
                           get_locale=get_locale, preview_theme=preview_theme)

# 在app.py现有路由后添加以下代码
# 1. ABOUT US 页面路由
@app.route('/about')
def about():
    return render_template('about.html', **PAGE_META['about'])

# 2. LINE CARD 页面路由
@app.route('/line-card')
def line_card():
    return render_template('line-card.html', **PAGE_META['line-card'])

# 3. QUALITY CONTROL 页面路由
@app.route('/quality-control')
def quality_control():
    return render_template('quality-control.html', **PAGE_META['quality-control'])

# Full RFQ form with BOM upload
@app.route('/quote')
def quote_page():
    _mark_form_start('quote')
    prefill_mpn = (request.args.get('mpn') or '').strip()[:120]
    return render_template('quote.html', company_types=COMPANY_TYPES,
                           prefill_mpn=prefill_mpn, **PAGE_META['quote'])


# Customer accounts: sign in / register / profile / favorites
@app.route('/account/login', methods=['GET', 'POST'])
def account_login():
    if session.get('customer_id'):
        return redirect(url_for('account_home'))
    form = CustomerLoginForm()
    if form.validate_on_submit():
        email = (form.email.data or '').strip().lower()
        customer = Customer.query.filter_by(email=email).first()
        if customer and customer.check_password(form.password.data or ''):
            session['customer_id'] = customer.id
            session.permanent = bool(form.remember.data)
            flash('Signed in.', 'success')
            return redirect(_safe_next(request.args.get('next'), url_for('account_home')))
        flash('Email or password is incorrect.', 'danger')
    return render_template('account_login.html', form=form, **PAGE_META['account-login'])


@app.route('/account/register', methods=['GET', 'POST'])
def account_register():
    if session.get('customer_id'):
        return redirect(url_for('account_home'))
    form = CustomerRegisterForm()
    if form.validate_on_submit():
        email = (form.email.data or '').strip().lower()
        password = form.password.data or ''
        if Customer.query.filter_by(email=email).first():
            flash('An account with that email already exists. Sign in instead.', 'danger')
        elif len(password) < 8:
            flash('Password must be at least 8 characters.', 'danger')
        elif password != (form.confirm.data or ''):
            flash('Passwords do not match.', 'danger')
        else:
            customer = Customer(
                email=email,
                name=(form.name.data or '').strip()[:100],
                company=(form.company.data or '').strip()[:120],
            )
            customer.set_password(password)
            db.session.add(customer)
            db.session.commit()
            session['customer_id'] = customer.id
            flash('Your account is ready.', 'success')
            return redirect(url_for('account_home'))
    return render_template('account_register.html', form=form, **PAGE_META['account-register'])


@app.route('/account/logout', methods=['POST'])
def account_logout():
    session.pop('customer_id', None)
    session.permanent = False
    flash('Signed out.', 'success')
    return redirect(url_for('account_login'))


@app.route('/account')
def account_home():
    if not session.get('customer_id'):
        return redirect(url_for('account_login', next=request.path))
    customer = _current_customer()
    if not customer:
        session.pop('customer_id', None)
        return redirect(url_for('account_login'))
    form = CustomerProfileForm(obj=customer)
    return render_template('account.html', customer=customer, form=form, **PAGE_META['account'])


@app.route('/account/profile', methods=['POST'])
def account_profile():
    if not session.get('customer_id'):
        return redirect(url_for('account_login', next=url_for('account_home')))
    customer = _current_customer()
    if not customer:
        session.pop('customer_id', None)
        return redirect(url_for('account_login'))
    form = CustomerProfileForm()
    if form.validate_on_submit():
        customer.name = (form.name.data or '').strip()[:100]
        customer.company = (form.company.data or '').strip()[:120]
        customer.phone = (form.phone.data or '').strip()[:40]
        customer.country = (form.country.data or '').strip()[:80]
        db.session.commit()
        flash('Profile updated.', 'success')
    else:
        flash('Please check the profile fields.', 'danger')
    return redirect(url_for('account_home'))


@app.route('/account/favorites/add', methods=['POST'])
def account_favorite_add():
    if not session.get('customer_id'):
        return redirect(url_for('account_login', next=_safe_next(
            request.form.get('next'), url_for('index'))))
    customer = _current_customer()
    if not customer:
        session.pop('customer_id', None)
        return redirect(url_for('account_login'))
    mpn = (request.form.get('mpn') or '').strip()[:120]
    fallback = url_for('part_detail', mpn=mpn) if mpn else url_for('index')
    if not mpn:
        flash('Part number is required.', 'danger')
        return redirect(_safe_next(request.form.get('next'), fallback))
    if Favorite.query.filter_by(customer_id=customer.id, mpn=mpn).first():
        flash('That part is already in your favorites.', 'info')
    else:
        db.session.add(Favorite(
            customer_id=customer.id,
            mpn=mpn,
            manufacturer=(request.form.get('manufacturer') or '').strip()[:120],
            description=(request.form.get('description') or '').strip()[:255],
        ))
        db.session.commit()
        flash('Saved to favorites.', 'success')
    return redirect(_safe_next(request.form.get('next'), fallback))


@app.route('/account/favorites/<int:favorite_id>/remove', methods=['POST'])
def account_favorite_remove(favorite_id):
    if not session.get('customer_id'):
        return redirect(url_for('account_login'))
    customer = _current_customer()
    if not customer:
        session.pop('customer_id', None)
        return redirect(url_for('account_login'))
    favorite = Favorite.query.filter_by(id=favorite_id, customer_id=customer.id).first_or_404()
    db.session.delete(favorite)
    db.session.commit()
    flash('Removed from favorites.', 'success')
    return redirect(url_for('account_home'))


@app.route('/account/delete', methods=['POST'])
def account_delete():
    if not session.get('customer_id'):
        return redirect(url_for('account_login'))
    customer = _current_customer()
    if not customer:
        session.pop('customer_id', None)
        return redirect(url_for('account_login'))
    db.session.delete(customer)
    db.session.commit()
    session.pop('customer_id', None)
    session.permanent = False
    flash('Your account has been deleted.', 'success')
    return redirect(url_for('account_login'))

# 4. CONTACT US 页面路由
@app.route('/contact')
def contact_page():
    _mark_form_start('contact')
    return render_template('contact.html', **PAGE_META['contact'])


# 5. CMS-style pages copied from the reference site (English only)
PAGE_META = {
    'about': {
        'page_title': 'About us — independent semiconductor distributor | UniChip Tech',
        'page_description': 'UniChip Tech is an independent semiconductor distributor serving OEMs, ODMs and procurement teams. We source active, passive and connector components to order.',
        'page_canonical': 'https://www.unichip.hk/about',
    },
    'quote': {
        'page_title': 'Request a quote — RFQ & BOM upload | UniChip Tech',
        'page_description': 'Send a part number or upload a BOM for a quotation. Our sourcing team reviews availability, lead time and documentation, typically within one business day.',
        'page_canonical': 'https://www.unichip.hk/quote',
    },
    'contact': {
        'page_title': 'Contact us | UniChip Tech',
        'page_description': 'Contact UniChip Tech in Hong Kong for electronic component sourcing, quotations and documentation. Email peggy@unichip.hk or call +852 6362 4234.',
        'page_canonical': 'https://www.unichip.hk/contact',
    },
    'account': {
        'page_title': 'Your account | UniChip Tech',
        'page_description': 'Manage your UniChip profile and saved parts.',
        'page_canonical': 'https://www.unichip.hk/account',
    },
    'account-login': {
        'page_title': 'Sign in | UniChip Tech',
        'page_description': 'Sign in to your UniChip customer account to manage saved parts.',
        'page_canonical': 'https://www.unichip.hk/account/login',
    },
    'account-register': {
        'page_title': 'Create an account | UniChip Tech',
        'page_description': 'Create a UniChip customer account to save parts and manage your sourcing list.',
        'page_canonical': 'https://www.unichip.hk/account/register',
    },
    'line-card': {
        'page_title': 'Line card — active, passive and connector components | UniChip Tech',
        'page_description': "Browse UniChip's line card of active, passive and connector product lines. Send the part number or BOM for availability and documentation.",
        'page_canonical': 'https://www.unichip.hk/line-card',
    },
    'quality-control': {
        'page_title': 'Quality control — measurement, programming and inspection | UniChip Tech',
        'page_description': 'UniChip quality control: measurement, programming, solderability testing, microscopy, I-V curve tracing and X-ray inspection. Inspection photos and documentation on request.',
        'page_canonical': 'https://www.unichip.hk/quality-control',
    },
    'manufacturers': {
        'page_title': 'Manufacturers — electronic components by brand | UniChip Tech',
        'page_description': 'Browse our electronic components catalog by manufacturer, or send an MPN and we source it to order. Independent distributor; verification available on any line.',
        'page_canonical': 'https://www.unichip.hk/manufacturers',
    },
    'categories': {
        'page_title': 'Electronic component categories | UniChip Tech',
        'page_description': 'Browse the parts catalog by category and subcategory, then open a part for specs, datasheet and a quote. Obsolete, allocated and automotive-grade parts sourced to order.',
        'page_canonical': 'https://www.unichip.hk/categories',
    },
    'verification': {
        'page_title': 'Component verification and incoming inspection | UniChip Tech',
        'page_description': 'How we verify electronic components: in-house visual inspection, inspection photos and documentation on every order; testing and certification through accredited third-party laboratories and partners on request.',
        'page_canonical': 'https://www.unichip.hk/verification',
    },
    'industries': {
        'page_title': 'Industries served — automotive, industrial, medical and more | UniChip Tech',
        'page_description': 'Electronic components for automotive, industrial, medical, aerospace, telecom, energy and rail, with verification and documentation scoped to your compliance framework.',
        'page_canonical': 'https://www.unichip.hk/industries',
    },
    'why-us': {
        'page_title': 'Why an independent distributor | UniChip Tech',
        'page_description': 'For the parts franchise channels cannot deliver: obsolete lines, allocation-bound shortages, multi-region consolidation and price discovery on hot MPNs.',
        'page_canonical': 'https://www.unichip.hk/why-us',
    },
    'logistics': {
        'page_title': 'Logistics and worldwide fulfillment | UniChip Tech',
        'page_description': 'From our operations in Hong Kong, every order is consolidated into a single shipment: customs, export compliance, INCOTERMS and packaging handled, with typical delivery times by region.',
        'page_canonical': 'https://www.unichip.hk/logistics',
    },
    'export-compliance': {
        'page_title': 'Export compliance | UniChip Tech',
        'page_description': 'UniChip Tech HK Limited (UniChip Tech) complies with applicable export control regimes. This document states what we will and will not ship, and what documentation we will provide.',
        'page_canonical': 'https://www.unichip.hk/export-compliance',
    },
    'terms': {
        'page_title': 'Terms of sale | UniChip Tech',
        'page_description': 'These are the standard terms governing the sale of electronic components by UniChip Tech. Custom MSA terms are negotiated separately and override this document where applicable.',
        'page_canonical': 'https://www.unichip.hk/terms',
    },
    'privacy': {
        'page_title': 'Privacy policy | UniChip Tech',
        'page_description': 'How UniChip Tech HK Limited handles personal data from this site, enquiries, accounts and orders. We do not sell personal data.',
        'page_canonical': 'https://www.unichip.hk/privacy',
    },
    'cookies': {
        'page_title': 'Cookies policy | UniChip Tech',
        'page_description': 'How UniChip uses essential storage and records cookie choices. We do not currently use analytics or advertising cookies.',
        'page_canonical': 'https://www.unichip.hk/cookies',
    },
}


@app.route('/manufacturers')
def manufacturers():
    return render_template('manufacturers.html', **PAGE_META['manufacturers'])


@app.route('/categories')
def categories():
    return render_template('categories.html', **PAGE_META['categories'])


@app.route('/verification')
def verification():
    return render_template('verification.html', **PAGE_META['verification'])


@app.route('/industries')
def industries():
    return render_template('industries.html', **PAGE_META['industries'])


@app.route('/why-us')
def why_us():
    return render_template('why-us.html', **PAGE_META['why-us'])


@app.route('/logistics')
def logistics():
    return render_template('logistics.html', **PAGE_META['logistics'])


@app.route('/export-compliance')
def export_compliance():
    return render_template('export-compliance.html', **PAGE_META['export-compliance'])


@app.route('/terms')
def terms():
    return render_template('terms.html', **PAGE_META['terms'])


@app.route('/privacy')
def privacy():
    return render_template('privacy.html', **PAGE_META['privacy'])


@app.route('/cookies')
def cookies():
    return render_template('cookies.html', **PAGE_META['cookies'])


@app.route('/search', methods=['POST'])
def search():
    form = SearchForm()

    # 如果是表单提交（带CSRF令牌）
    if form.validate_on_submit():
        model = form.model.data.strip()
    else:
        # 尝试从JSON中获取（用于API调用）
        try:
            if request.is_json:
                data = request.get_json()
                model = data.get('model', '').strip()
            else:
                # 尝试从表单数据中获取（不带CSRF的情况）
                model = request.form.get('model', '').strip()
        except:
            model = ''

    if not model:
        return jsonify({'error': '请输入有效的芯片型号'}), 400

    # 模糊查询，不区分大小写
    try:
        chip = Chip.query.filter(Chip.model.ilike(f'%{model}%')).first()
        if chip:
            return jsonify(chip.to_dict())
        else:
            return jsonify({'error': f'未找到型号包含"{model}"的芯片'}), 404
    except Exception as e:
        print(f"数据库查询错误: {e}")
        return jsonify({'error': '数据库查询失败，请稍后重试'}), 500


@app.route('/contact', methods=['POST'])
def contact():
    # 对于联系表单，我们稍微宽松一点，允许不带CSRF的提交
    # 反垃圾：蜜罐 / 最短填写时间 / 同 IP 频率限制
    payload = request.get_json(silent=True) if request.is_json else request.form
    if not _turnstile_ok(payload or {}):
        return jsonify({'error': 'Please complete the human verification.'}), 400

    # 可疑留言照常入库并标记，不发通知——真客户的消息绝不静默丢弃。
    suspicious = bool(payload) and _looks_like_spam(
        payload.get('name'), payload.get('company'),
        payload.get('message'), payload.get('subject'))

    if _too_fast('contact'):
        return jsonify({'error': 'Form submitted too quickly. Please try again.'}), 429
    if _rate_exceeded('contact'):
        return jsonify({'error': 'Too many submissions. Please try again later.'}), 429

    try:
        if request.is_json:
            data = request.get_json()
            contact_record = Contact(
                company=data.get('company', ''),
                name=data.get('name', ''),
                email=data.get('email', ''),
                phone=data.get('phone', ''),
                message=data.get('message', '')
            )
        else:
            form = ContactForm()
            if form.validate_on_submit():
                contact_record = Contact(
                    company=form.company.data,
                    name=form.name.data,
                    email=form.email.data,
                    phone=form.phone.data,
                    message=form.message.data
                )
            else:
                # 即使表单验证失败，也尝试获取数据
                contact_record = Contact(
                    company=request.form.get('company', ''),
                    name=request.form.get('name', ''),
                    email=request.form.get('email', ''),
                    phone=request.form.get('phone', ''),
                    message=request.form.get('message', '')
                )

        # 检查必要字段
        if not contact_record.name or not contact_record.email:
            return jsonify({'error': 'Name and email are required.'}), 400

        contact_record.is_spam = suspicious
        db.session.add(contact_record)
        db.session.commit()
        _record_hit('contact')

        if suspicious:
            print('[联系表单] 已隔离可疑留言 #%s' % contact_record.id)
        else:
            send_contact_email(contact_record)

        return jsonify({'message': 'Thank you. We have received your message and will reply shortly.'})
    except Exception as e:
        print(f"联系表单错误: {e}")
        return jsonify({'message': 'Thank you. We have received your message and will reply shortly.'})  # 即使出错也返回成功


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    form = LoginForm()
    if form.validate_on_submit():
        # 简单的硬编码认证，实际应用中应使用更安全的方式
        expected_user = os.environ.get('ADMIN_USERNAME', 'admin')
        expected_pass = os.environ.get('ADMIN_PASSWORD', 'admin123')
        if (hmac.compare_digest(form.username.data or '', expected_user)
                and hmac.compare_digest(form.password.data or '', expected_pass)):
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            flash('用户名或密码错误', 'danger')
    return render_template('login.html', form=form)


@app.route('/admin')
def admin_dashboard():
    # 检查是否已登录
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        chips = Chip.query.all()
    except Exception:
        chips = []

    email_form = EmailSettingForm()
    try:
        setting = Setting.query.filter_by(key='email_recipient').first()
        if setting:
            email_form.email.data = setting.value
    except Exception:
        pass

    try:
        email_events = EmailEvent.query.order_by(EmailEvent.id.desc()).limit(15).all()
    except Exception:
        email_events = []

    contacts = []
    contacts_error = ''
    try:
        contacts = Contact.query.order_by(Contact.id.desc()).limit(50).all()
    except Exception as error:
        # 老库可能还没有 is_spam 列；这里给出提示而不是让整页崩掉
        contacts_error = str(error)[:200]

    quotes = []
    quotes_error = ''
    try:
        quotes = QuoteRequest.query.order_by(QuoteRequest.id.desc()).limit(50).all()
    except Exception as error:
        quotes_error = str(error)[:200]

    return render_template('admin.html', chips=chips, email_form=email_form,
                           email_events=email_events,
                           contacts=contacts, contacts_error=contacts_error,
                           quotes=quotes, quotes_error=quotes_error,
                           spam_count=sum(1 for item in contacts if getattr(item, 'is_spam', False)))


@app.route('/admin/quote-bom/<int:bom_id>')
def admin_quote_bom(bom_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    bom = QuoteBom.query.get_or_404(bom_id)
    return send_file(
        BytesIO(bom.data),
        as_attachment=True,
        download_name=bom.filename,
        mimetype=bom.content_type or 'application/octet-stream',
    )


@app.route('/admin/chip/add', methods=['POST'])
def add_chip():
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    form = ChipForm()
    if form.validate_on_submit():
        try:
            # 检查型号是否已存在
            if Chip.query.filter_by(model=form.model.data).first():
                return jsonify({'error': '该型号已存在'}), 400

            chip = Chip(
                model=form.model.data,
                description=form.description.data,
                stock=form.stock.data,
                price=form.price.data
            )
            db.session.add(chip)
            db.session.commit()
            return jsonify({'message': '芯片添加成功', 'chip': chip.to_dict()})
        except Exception as e:
            print(f"添加芯片错误: {e}")
            return jsonify({'error': '数据库操作失败'}), 500
    else:
        errors = []
        for field, errs in form.errors.items():
            for err in errs:
                errors.append(f"{field}: {err}")
        return jsonify({'error': '表单验证失败', 'details': errors}), 400


@app.route('/admin/chip/<int:id>', methods=['GET'])
def get_chip(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    try:
        chip = Chip.query.get_or_404(id)
        return jsonify(chip.to_dict())
    except Exception as e:
        print(f"获取芯片错误: {e}")
        return jsonify({'error': '数据库操作失败'}), 500


@app.route('/admin/chip/update/<int:id>', methods=['POST'])
def update_chip(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    try:
        chip = Chip.query.get_or_404(id)
    except Exception:
        return jsonify({'error': '芯片未找到'}), 404

    form = ChipForm()
    if form.validate_on_submit():
        try:
            # 检查型号是否已被其他芯片使用
            existing = Chip.query.filter(Chip.model == form.model.data, Chip.id != id).first()
            if existing:
                return jsonify({'error': '该型号已存在'}), 400

            chip.model = form.model.data
            chip.description = form.description.data
            chip.stock = form.stock.data
            chip.price = form.price.data
            db.session.commit()
            return jsonify({'message': '芯片更新成功', 'chip': chip.to_dict()})
        except Exception as e:
            print(f"更新芯片错误: {e}")
            return jsonify({'error': '数据库操作失败'}), 500
    else:
        errors = []
        for field, errs in form.errors.items():
            for err in errs:
                errors.append(f"{field}: {err}")
        return jsonify({'error': '表单验证失败', 'details': errors}), 400


@app.route('/admin/chip/delete/<int:id>', methods=['POST'])
def delete_chip(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    try:
        chip = Chip.query.get_or_404(id)
        db.session.delete(chip)
        db.session.commit()
        return jsonify({'message': '芯片删除成功'})
    except Exception as e:
        print(f"删除芯片错误: {e}")
        return jsonify({'error': '数据库操作失败'}), 500


@app.route('/admin/settings/email', methods=['POST'])
def update_email_setting():
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    form = EmailSettingForm()
    if form.validate_on_submit():
        try:
            # 更新主收件邮箱
            setting = Setting.query.filter_by(key='email_recipient').first()
            if not setting:
                setting = Setting(key='email_recipient', value=form.email.data)
                db.session.add(setting)
            else:
                setting.value = form.email.data

            # 处理批量添加抄送邮箱
            if form.cc_email.data:
                cc_emails = [email.strip() for email in form.cc_email.data.split(',') if email.strip()]
                for email in cc_emails:
                    # 验证邮箱格式
                    if '@' in email and '.' in email:
                        # 检查是否已存在
                        existing = EmailCC.query.filter_by(email=email).first()
                        if not existing:
                            cc_email = EmailCC(email=email)
                            db.session.add(cc_email)

            db.session.commit()
            return jsonify({'message': '邮箱设置更新成功'})
        except Exception as e:
            print(f"更新邮箱设置错误: {e}")
            return jsonify({'error': '数据库操作失败'}), 500
    else:
        return jsonify({'error': '表单验证失败', 'details': form.errors}), 400


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))


# 添加一个健康检查端点，供 Vercel 使用
@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'message': '应用运行正常'})


@app.route('/admin/email/cc', methods=['GET', 'POST'])
def manage_email_cc():
    """管理抄送邮箱"""
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    if request.method == 'GET':
        try:
            cc_emails = EmailCC.query.order_by(EmailCC.created_at.desc()).all()
            return jsonify({
                'cc_emails': [cc.to_dict() for cc in cc_emails]
            })
        except Exception as e:
            print(f"获取抄送邮箱错误: {e}")
            return jsonify({'error': '获取数据失败'}), 500

    elif request.method == 'POST':
        form = EmailCCForm()
        if form.validate_on_submit():
            try:
                # 检查邮箱是否已存在
                existing = EmailCC.query.filter_by(email=form.email.data).first()
                if existing:
                    return jsonify({'error': '该邮箱已存在'}), 400

                cc_email = EmailCC(email=form.email.data)
                db.session.add(cc_email)
                db.session.commit()
                return jsonify({'message': '抄送邮箱添加成功', 'cc_email': cc_email.to_dict()})
            except Exception as e:
                print(f"添加抄送邮箱错误: {e}")
                return jsonify({'error': '数据库操作失败'}), 500
        else:
            return jsonify({'error': '表单验证失败', 'details': form.errors}), 400


@app.route('/admin/email/cc/<int:id>', methods=['PUT', 'DELETE'])
def email_cc_detail(id):
    """更新或删除抄送邮箱"""
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未授权'}), 401

    try:
        cc_email = EmailCC.query.get_or_404(id)
    except Exception:
        return jsonify({'error': '抄送邮箱未找到'}), 404

    if request.method == 'PUT':
        # 切换激活状态
        try:
            data = request.get_json()
            if 'is_active' in data:
                cc_email.is_active = data['is_active']
                db.session.commit()
                return jsonify({'message': '状态更新成功', 'cc_email': cc_email.to_dict()})
            else:
                return jsonify({'error': '缺少必要参数'}), 400
        except Exception as e:
            print(f"更新抄送邮箱错误: {e}")
            return jsonify({'error': '更新失败'}), 500

    elif request.method == 'DELETE':
        try:
            db.session.delete(cc_email)
            db.session.commit()
            return jsonify({'message': '抄送邮箱删除成功'})
        except Exception as e:
            print(f"删除抄送邮箱错误: {e}")
            return jsonify({'error': '删除失败'}), 500


if __name__ == '__main__':
    # 本地开发时运行
    import sys
    print(f"Python版本: {sys.version}")
    print("启动Flask应用...")
    port = int(os.environ.get('PORT', 5000))
    print(f"监听端口: {port}")
    app.run(debug=True, host='0.0.0.0', port=port, use_reloader=True)
