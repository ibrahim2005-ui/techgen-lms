from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
from pathlib import Path
from functools import wraps
from datetime import datetime

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / 'techgen_lms.db'
UPLOAD_FOLDER = BASE_DIR / 'static' / 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

app = Flask(__name__)
app.secret_key = 'change-this-secret-key-for-production'
app.config['UPLOAD_FOLDER'] = str(UPLOAD_FOLDER)
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_course_image(file):
    if not file or not file.filename or not allowed_file(file.filename):
        return None
    safe_name = secure_filename(file.filename)
    stamped_name = f"{int(datetime.now().timestamp())}_{safe_name}"
    file.save(UPLOAD_FOLDER / stamped_name)
    return f"uploads/{stamped_name}"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        price INTEGER NOT NULL DEFAULT 0,
        duration TEXT,
        level TEXT,
        description TEXT,
        image_icon TEXT DEFAULT 'fa-graduation-cap',
        image_path TEXT,
        status TEXT NOT NULL DEFAULT 'available',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS lessons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        video_url TEXT,
        content TEXT,
        sort_order INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY(course_id) REFERENCES courses(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS enrollments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        UNIQUE(user_id, course_id),
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(course_id) REFERENCES courses(id)
    );

    CREATE TABLE IF NOT EXISTS progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        lesson_id INTEGER NOT NULL,
        completed INTEGER NOT NULL DEFAULT 0,
        completed_at TEXT,
        UNIQUE(user_id, lesson_id),
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(lesson_id) REFERENCES lessons(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        wallet_number TEXT,
        transaction_ref TEXT,
        note TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(course_id) REFERENCES courses(id)
    );
    ''')

    course_columns = [row['name'] for row in cur.execute('PRAGMA table_info(courses)').fetchall()]
    if 'image_path' not in course_columns:
        cur.execute('ALTER TABLE courses ADD COLUMN image_path TEXT')

    admin = cur.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
    if not admin:
        cur.execute('''INSERT INTO users (name, email, phone, password_hash, role, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    ('TechGen Admin', 'admin@techgen.com', '01000000000',
                     generate_password_hash('admin123'), 'admin', datetime.now().isoformat()))

    count = cur.execute('SELECT COUNT(*) as c FROM courses').fetchone()['c']
    if count == 0:
        now = datetime.now().isoformat()
        sample_courses = [
            ('Branding بالذكاء الاصطناعي', 'Marketing', 499, '4 أسابيع', 'Beginner', 'كورس عملي لبناء براند احترافي باستخدام أدوات الذكاء الاصطناعي.', 'fa-bullhorn', None, 'available', now),
            ('AI Tools Masterclass', 'AI', 399, '3 أسابيع', 'Beginner', 'تعلم أهم أدوات الذكاء الاصطناعي للدراسة والشغل وصناعة المحتوى.', 'fa-robot', None, 'available', now),
            ('مونتاج من الصفر للاحتراف', 'Montage', 599, '5 أسابيع', 'Beginner', 'تعلم المونتاج العملي باستخدام Premiere Pro وأدوات AI مساعدة.', 'fa-film', None, 'available', now),
        ]
        cur.executemany('''INSERT INTO courses
            (title, category, price, duration, level, description, image_icon, image_path, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', sample_courses)
        lesson_samples = [
            (1, 'مقدمة عن بناء البراند', '', 'في هذا الدرس ستتعرف على أساسيات بناء العلامة التجارية.', 1),
            (1, 'تحليل الجمهور المستهدف', '', 'كيف تفهم العميل وتبني رسالة قوية.', 2),
            (2, 'مقدمة في أدوات AI', '', 'نظرة عامة على أدوات الذكاء الاصطناعي واستخداماتها.', 1),
            (2, 'Prompt Engineering عملي', '', 'كيف تكتب برومبت قوي واحترافي.', 2),
            (3, 'أساسيات Premiere Pro', '', 'واجهة البرنامج وأهم الأدوات.', 1),
            (3, 'بناء فيديو Reels احترافي', '', 'خطوات عملية لصناعة فيديو قصير جذاب.', 2),
        ]
        cur.executemany('INSERT INTO lessons (course_id, title, video_url, content, sort_order) VALUES (?, ?, ?, ?, ?)', lesson_samples)

    conn.commit()
    conn.close()


def current_user():
    if 'user_id' not in session:
        return None
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    conn.close()
    return user


@app.context_processor
def inject_user():
    return {'current_user': current_user()}


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('سجل دخولك الأول.', 'warning')
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or user['role'] != 'admin':
            abort(403)
        return fn(*args, **kwargs)
    return wrapper


def progress_for_course(user_id, course_id):
    conn = get_db()
    total = conn.execute('SELECT COUNT(*) as c FROM lessons WHERE course_id=?', (course_id,)).fetchone()['c']
    done = conn.execute('''SELECT COUNT(*) as c FROM progress p
                           JOIN lessons l ON p.lesson_id=l.id
                           WHERE p.user_id=? AND l.course_id=? AND p.completed=1''', (user_id, course_id)).fetchone()['c']
    conn.close()
    if total == 0:
        return 0
    return round((done / total) * 100)


@app.route('/')
def index():
    conn = get_db()
    courses = conn.execute('SELECT * FROM courses ORDER BY id DESC').fetchall()
    conn.close()
    return render_template('index.html', courses=courses)




@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form['password']
        if len(password) < 6:
            flash('كلمة المرور لازم تكون 6 أحرف على الأقل.', 'danger')
            return redirect(url_for('register'))
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (name, email, phone, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                         (name, email, phone, generate_password_hash(password), 'student', datetime.now().isoformat()))
            conn.commit()
            flash('تم إنشاء الحساب. سجل دخولك الآن.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('الإيميل مستخدم بالفعل.', 'danger')
        finally:
            conn.close()
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            flash('تم تسجيل الدخول بنجاح.', 'success')
            return redirect(url_for('admin_dashboard' if user['role'] == 'admin' else 'student_dashboard'))
        flash('بيانات الدخول غير صحيحة.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('تم تسجيل الخروج.', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def student_dashboard():
    user = current_user()
    conn = get_db()
    enrollments = conn.execute('''SELECT e.*, c.title, c.price, c.duration, c.level, c.description
                                  FROM enrollments e JOIN courses c ON e.course_id=c.id
                                  WHERE e.user_id=? ORDER BY e.id DESC''', (user['id'],)).fetchall()
    rows = []
    for e in enrollments:
        d = dict(e)
        d['progress'] = progress_for_course(user['id'], e['course_id']) if e['status'] == 'approved' else 0
        rows.append(d)
    payments = conn.execute('''SELECT p.*, c.title FROM payments p JOIN courses c ON p.course_id=c.id
                               WHERE p.user_id=? ORDER BY p.id DESC''', (user['id'],)).fetchall()
    conn.close()
    return render_template('student_dashboard.html', enrollments=rows, payments=payments)


@app.route('/course/<int:course_id>')
def course_details(course_id):
    conn = get_db()
    course = conn.execute('SELECT * FROM courses WHERE id=?', (course_id,)).fetchone()
    lessons = conn.execute('SELECT * FROM lessons WHERE course_id=? ORDER BY sort_order ASC', (course_id,)).fetchall()
    enrollment = None
    done_lessons = set()
    if 'user_id' in session:
        enrollment = conn.execute('SELECT * FROM enrollments WHERE user_id=? AND course_id=?', (session['user_id'], course_id)).fetchone()
        done_lessons = {r['lesson_id'] for r in conn.execute('SELECT lesson_id FROM progress WHERE user_id=? AND completed=1', (session['user_id'],)).fetchall()}
    conn.close()
    if not course:
        abort(404)
    return render_template('course_details.html', course=course, lessons=lessons, enrollment=enrollment, done_lessons=done_lessons)


@app.route('/buy/<int:course_id>', methods=['POST'])
@login_required
def buy_course(course_id):
    user = current_user()
    wallet_number = request.form.get('wallet_number', '').strip()
    transaction_ref = request.form.get('transaction_ref', '').strip()
    note = request.form.get('note', '').strip()
    conn = get_db()
    course = conn.execute('SELECT * FROM courses WHERE id=?', (course_id,)).fetchone()
    if not course:
        conn.close()
        abort(404)
    conn.execute('INSERT OR IGNORE INTO enrollments (user_id, course_id, status, created_at) VALUES (?, ?, ?, ?)',
                 (user['id'], course_id, 'pending', datetime.now().isoformat()))
    conn.execute('INSERT INTO payments (user_id, course_id, amount, wallet_number, transaction_ref, note, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                 (user['id'], course_id, course['price'], wallet_number, transaction_ref, note, 'pending', datetime.now().isoformat()))
    conn.commit()
    conn.close()
    flash('تم إرسال طلب الدفع. سيتم تفعيل الكورس بعد مراجعة الأدمن.', 'success')
    return redirect(url_for('student_dashboard'))


@app.route('/lesson/<int:lesson_id>/complete', methods=['POST'])
@login_required
def complete_lesson(lesson_id):
    user = current_user()
    conn = get_db()
    lesson = conn.execute('SELECT * FROM lessons WHERE id=?', (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        abort(404)
    enrollment = conn.execute('SELECT * FROM enrollments WHERE user_id=? AND course_id=? AND status="approved"',
                              (user['id'], lesson['course_id'])).fetchone()
    if not enrollment:
        conn.close()
        flash('لازم يتم تفعيل الكورس الأول.', 'danger')
        return redirect(url_for('course_details', course_id=lesson['course_id']))
    conn.execute('INSERT OR REPLACE INTO progress (user_id, lesson_id, completed, completed_at) VALUES (?, ?, ?, ?)',
                 (user['id'], lesson_id, 1, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    flash('تم تسجيل الدرس كمكتمل.', 'success')
    return redirect(url_for('course_details', course_id=lesson['course_id']))


@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    conn = get_db()
    stats = {
        'courses': conn.execute('SELECT COUNT(*) as c FROM courses').fetchone()['c'],
        'students': conn.execute("SELECT COUNT(*) as c FROM users WHERE role='student'").fetchone()['c'],
        'pending_payments': conn.execute("SELECT COUNT(*) as c FROM payments WHERE status='pending'").fetchone()['c'],
        'approved_enrollments': conn.execute("SELECT COUNT(*) as c FROM enrollments WHERE status='approved'").fetchone()['c'],
    }
    courses = conn.execute('SELECT * FROM courses ORDER BY id DESC').fetchall()
    payments = conn.execute('''SELECT p.*, u.name, u.email, c.title FROM payments p
                               JOIN users u ON p.user_id=u.id
                               JOIN courses c ON p.course_id=c.id
                               ORDER BY p.id DESC''').fetchall()
    conn.close()
    return render_template('admin_dashboard.html', stats=stats, courses=courses, payments=payments)


@app.route('/admin/course/new', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_new_course():
    if request.method == 'POST':
        data = request.form
        conn = get_db()
        cur = conn.cursor()
        cur.execute('''INSERT INTO courses (title, category, price, duration, level, description, image_icon, image_path, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                    (data['title'], data['category'], int(data['price']), data.get('duration'), data.get('level'),
                     data.get('description'), data.get('image_icon') or 'fa-graduation-cap', save_course_image(request.files.get('course_image')), data.get('status'), datetime.now().isoformat()))
        course_id = cur.lastrowid
        conn.commit()
        conn.close()
        flash('تم إضافة الكورس.', 'success')
        return redirect(url_for('admin_lessons', course_id=course_id))
    return render_template('admin_course_form.html', course=None)


@app.route('/admin/course/<int:course_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_edit_course(course_id):
    conn = get_db()
    course = conn.execute('SELECT * FROM courses WHERE id=?', (course_id,)).fetchone()
    if not course:
        conn.close()
        abort(404)
    if request.method == 'POST':
        data = request.form
        conn.execute('''UPDATE courses SET title=?, category=?, price=?, duration=?, level=?, description=?, image_icon=?, image_path=COALESCE(?, image_path), status=? WHERE id=?''',
                     (data['title'], data['category'], int(data['price']), data.get('duration'), data.get('level'),
                      data.get('description'), data.get('image_icon') or 'fa-graduation-cap', save_course_image(request.files.get('course_image')), data.get('status'), course_id))
        conn.commit()
        conn.close()
        flash('تم تعديل الكورس.', 'success')
        return redirect(url_for('admin_dashboard'))
    conn.close()
    return render_template('admin_course_form.html', course=course)


@app.route('/admin/course/<int:course_id>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_course(course_id):
    conn = get_db()
    conn.execute('DELETE FROM courses WHERE id=?', (course_id,))
    conn.commit()
    conn.close()
    flash('تم حذف الكورس.', 'info')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/course/<int:course_id>/lessons', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_lessons(course_id):
    conn = get_db()
    course = conn.execute('SELECT * FROM courses WHERE id=?', (course_id,)).fetchone()
    if not course:
        conn.close()
        abort(404)
    if request.method == 'POST':
        data = request.form
        conn.execute('INSERT INTO lessons (course_id, title, video_url, content, sort_order) VALUES (?, ?, ?, ?, ?)',
                     (course_id, data['title'], data.get('video_url'), data.get('content'), int(data.get('sort_order') or 1)))
        conn.commit()
        flash('تم إضافة الدرس.', 'success')
    lessons = conn.execute('SELECT * FROM lessons WHERE course_id=? ORDER BY sort_order ASC', (course_id,)).fetchall()
    conn.close()
    return render_template('admin_lessons.html', course=course, lessons=lessons)


@app.route('/admin/lesson/<int:lesson_id>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_lesson(lesson_id):
    conn = get_db()
    lesson = conn.execute('SELECT * FROM lessons WHERE id=?', (lesson_id,)).fetchone()
    if not lesson:
        conn.close()
        abort(404)
    course_id = lesson['course_id']
    conn.execute('DELETE FROM lessons WHERE id=?', (lesson_id,))
    conn.commit()
    conn.close()
    flash('تم حذف الدرس.', 'info')
    return redirect(url_for('admin_lessons', course_id=course_id))


@app.route('/admin/payment/<int:payment_id>/<action>', methods=['POST'])
@login_required
@admin_required
def admin_payment_action(payment_id, action):
    if action not in ['approve', 'reject']:
        abort(400)
    conn = get_db()
    payment = conn.execute('SELECT * FROM payments WHERE id=?', (payment_id,)).fetchone()
    if not payment:
        conn.close()
        abort(404)
    new_status = 'approved' if action == 'approve' else 'rejected'
    conn.execute('UPDATE payments SET status=? WHERE id=?', (new_status, payment_id))
    conn.execute('UPDATE enrollments SET status=? WHERE user_id=? AND course_id=?',
                 (new_status, payment['user_id'], payment['course_id']))
    conn.commit()
    conn.close()
    flash('تم تحديث حالة الدفع والاشتراك.', 'success')
    return redirect(url_for('admin_dashboard'))


if __name__ == "__main__":
    import os
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
