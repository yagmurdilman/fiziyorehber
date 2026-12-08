import os
import sqlite3
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from authlib.integrations.flask_client import OAuth

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "fiziyorehber-gizli-anahtar-2026")

# Admin şifresi (Render ortam değişkeninden veya varsayılan olarak)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin2026!")

# Google OAuth Yapılandırması
oauth = OAuth(app)
google = oauth.register(
    name='google',
    client_id=os.environ.get("GOOGLE_CLIENT_ID"),
    client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

DB_PATH = os.environ.get("DB_PATH", "fiziyorehber.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS Kullanicilar (
            kullanici_id INTEGER PRIMARY KEY AUTOINCREMENT,
            ad_soyad TEXT NOT NULL,
            eposta TEXT UNIQUE NOT NULL,
            sifre TEXT NOT NULL,
            rol TEXT DEFAULT 'hasta',
            kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS Egzersizler (
            egzersiz_id INTEGER PRIMARY KEY AUTOINCREMENT,
            hareket_adi TEXT NOT NULL,
            hedef_bolge TEXT NOT NULL,
            varsayilan_sure INTEGER DEFAULT 30,
            aciklama TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS HazirProgramlar (
            program_id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_adi TEXT NOT NULL,
            hedef_rahatsizlik TEXT,
            aciklama TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS ProgramDetay (
            detay_id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_id INTEGER,
            egzersiz_id INTEGER,
            sira_no INTEGER,
            FOREIGN KEY (program_id) REFERENCES HazirProgramlar(program_id),
            FOREIGN KEY (egzersiz_id) REFERENCES Egzersizler(egzersiz_id)
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS KullaniciProgramlari (
            kullanici_program_id INTEGER PRIMARY KEY AUTOINCREMENT,
            kullanici_id INTEGER,
            program_adi TEXT NOT NULL,
            hareket_listesi TEXT NOT NULL,
            olusturma_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (kullanici_id) REFERENCES Kullanicilar(kullanici_id)
        )
    ''')

    # Varsayılan Admin hesabı yoksa ekle
    c.execute("SELECT COUNT(*) FROM Kullanicilar WHERE rol = 'admin'")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO Kullanicilar (ad_soyad, eposta, sifre, rol) VALUES (?, ?, ?, ?)",
            ("Sistem Yöneticisi", "admin@fiziyorehber.com", generate_password_hash(ADMIN_PASSWORD), "admin")
        )

    # Egzersizler boşsa başlangıç verilerini ekle (5 Paket x 7 Hareket = 35 Hareket)
    c.execute("SELECT COUNT(*) FROM Egzersizler")
    if c.fetchone()[0] == 0:
        egzersizler = [
            ('Sağa/Sola Yavaş Boyun Eğme', 'Boyun', 30, 'Dik otururken başınızı yavaşça sağ omzunuza doğru eğin, 5 saniye bekleyip sol tarafa tekrarlayın.'),
            ('Çene Göğse Eğme', 'Boyun', 30, 'Başınızı yavaşça öne eğerek çenenizi göğsünüze yaklaştırın ve 5 saniye bekleyin.'),
            ('Çene İtme (Chin Tuck)', 'Boyun', 40, 'Karşıya bakarken çenenizi arkaya doğru hafifçe çekin, 5 saniye tutup serbest bırakın.'),
            ('Boyun Rotasyonu', 'Boyun', 30, 'Omuzlar sabitken başınızı yavaşça sağa ve sola çevirerek boyun yan kaslarını esnetin.'),
            ('Üst Trapez Esnetme', 'Boyun', 35, 'Bir elinizle sandalyeyi tutarken diğer elinizle başınızı hafifçe yana doğru destekleyerek esnetin.'),
            ('Levator Scapulae Esnetme', 'Boyun', 35, 'Başınızı 45 derece yana çevirip çenenizi hafifçe aşağı indirerek boyun arka yanını esnetin.'),
            ('İzometrik Boyun Direnci', 'Boyun', 30, 'Avuç içinizi alnınıza koyup başınızla hafifçe öne direnç uygulayın, boynu sabit tutun.'),

            ('Kürek Kemiği Sıkıştırma', 'Sırt', 45, 'Omuzlarınızı geriye alın ve iki kürek kemiğinizi birbirine yaklaştırarak 5 saniye sıkın.'),
            ('Omuz Daireleri', 'Omuz', 30, 'Omuzlarınızı dairesel hareketlerle arkadan öne ve önden arkaya doğru yavaşça çevirin.'),
            ('Göğüs Açma Esnetmesi', 'Sırt', 30, 'Kollarınızı iki yana açıp göğsünüzü öne çıkararak göğüs kaslarınızı esnetin.'),
            ('Duvar Meleği (Wall Angel)', 'Sırt', 40, 'Sırtınızı ve kollarınızı duvara yaslayıp kollarınızı yukarı aşağı yavaşça kaydırın.'),
            ('Kobra Esnetmesi (Hafif)', 'Sırt', 35, 'Yüzüstü pozisyonda dirseklerinizden destek alarak göğsünüzü yerden hafifçe kaldırın.'),
            ('T-Pozisyonu Kol Açma', 'Sırt', 30, 'Kollarınızı T şeklinde yana açıp başparmaklarınızı geriye çevirerek üst sırtı çalıştırın.'),
            ('Kedi Gerinmesi (Üst Sırt)', 'Sırt', 35, 'Elleriniz dizlerinizde otururken sırtınızı kamburlaştırıp ardından göğsünüzü öne açın.'),

            ('Kedi-Deve Esnetmesi', 'Bel', 45, 'Omurganızı yavaşça yukarı doğru yuvarlayın, ardından hafifçe çukurlaştırın.'),
            ('Diz Göğse Çekme', 'Bel', 40, 'Tek dizinizi ellerinizle tutup hafifçe göğsünüze doğru çekerek bel kaslarını esnetin.'),
            ('Otururken Gövde Döndürme', 'Bel', 30, 'Sandalyede dik otururken üst gövdenizi yavaşça sağa ve sola döndürün.'),
            ('Pelvik Eğim (Pelvic Tilt)', 'Bel', 40, 'Bel boşluğunuzu hafifçe geriye bastırarak düzleştirin, 5 saniye bekleyip serbest bırakın.'),
            ('Köprü Kurma (Glute Bridge)', 'Bel', 40, 'Sırtüstü dizler bükülü pozisyonda kalçanızı yavaşça yukarı kaldırıp 3 saniye tutun.'),
            ('Çocuk Pozu Esnetmesi', 'Bel', 45, 'Dizler üzerinde kalçanızı topuklara yaklaştırıp kollarınızı öne uzatarak beli rahatlatın.'),
            ('Yan Gövde Esnetme', 'Bel', 30, 'Bir kolunuzu başınızın üzerine uzatarak gövdenizi yavaşça karşı yöne eğin.'),

            ('Dil Damağa Baskı ile Ağız Açma', 'Çene', 30, 'Dilinizin ucunu üst damağınıza değdirin ve ağzınızı yavaşça kontrollü şekilde açıp kapatın.'),
            ('Dirençli Çene Açma', 'Çene', 40, 'Başparmağınızı çenenizin altına koyup hafif direnç uygulayarak ağzınızı yavaşça açın.'),
            ('Çene Sağa/Sola Kaydırma', 'Çene', 30, 'Ağzınızı hafifçe aralayın, çenenizi zorlamadan yavaşça sağa ve sola kaydırın.'),
            ('Çene Öne Kaydırma', 'Çene', 30, 'Alt dişlerinizi üst dişlerinizin hafifçe önüne gelecek şekilde çenenizi yavaşça öne uzatın.'),
            ('Şakak ve Yanak Masajı', 'Çene', 40, 'Parmak uçlarınızla çene eklemi ve şakak bölgesine dairesel hafif masaj yapın.'),
            ('Kontrollü Yarı Açma', 'Çene', 30, 'Aynada çenenizin sağa sola kaymadığından emin olarak ağzınızı yarıya kadar açıp kapatın.'),
            ('Çene Gevşetme Nefesi', 'Çene', 35, 'Dişlerinizi birbirinden ayırıp dudaklarınızı kapalı tutarak derin nefes alıp çeneyi gevşetin.'),

            ('Kolları Yukarı Uzatma', 'Tüm Vücut', 30, 'Parmaklarınızı birbirine geçirip kollarınızı tavana doğru uzatarak tüm omurgayı esnetin.'),
            ('Ayak Bileği Daireleri', 'Bacak', 30, 'Otururken ayağınızı yerden kaldırıp bileğinizi saat yönünde ve tersine çevirin.'),
            ('Oturarak Diz Uzatma', 'Bacak', 35, 'Sandalyede otururken bir bacağınızı düz öne uzatıp 5 saniye tutun ve indirin.'),
            ('Derin Diyafram Nefesi', 'Tüm Vücut', 40, 'Burnunuzdan 4 saniye nefes alıp karnınızı şişirin, ağzınızdan 6 saniyede yavaşça verin.'),
            ('El Bileği ve Parmak Esnetme', 'Kol', 30, 'Kolunuzu öne uzatıp diğer elinizle parmaklarınızı hafifçe kendinize doğru çekin.'),
            ('Baldır Esnetme', 'Bacak', 35, 'Bir adım öne atıp arka bacağınızı düz tutarak topuğunuzu yere bastırın.'),
            ('Gövde Yan Açma ve Nefes', 'Tüm Vücut', 30, 'Derin nefes alırken kollarınızı iki yandan yukarı kaldırın, verirken yavaşça indirin.')
        ]
        c.executemany(
            "INSERT INTO Egzersizler (hareket_adi, hedef_bolge, varsayilan_sure, aciklama) VALUES (?, ?, ?, ?)",
            egzersizler
        )

        paketler = [
            ('Boyun Düzleşmesi Paketi', 'Boyun Düzleşmesi ve Ağrısı', 'Boyun kaslarını güçlendirip duruşu düzelten 7 temel hareket.'),
            ('Kamburluk Önleme Paketi', 'Kamburluk ve Duruş Bozukluğu', 'Sırt ve omuz bölgesini açarak dik duruş sağlayan 7 hareketlik program.'),
            ('Bel Rahatlatma Paketi', 'Bel Ağrısı ve Sertliği', 'Bel omurlarındaki yükü hafifleten 7 rahatlatıcı esnetme.'),
            ('Çene Eklemi & Kitlenmesi Paketi', 'Çene Kitlenmesi ve TME Rahatsızlığı', 'Çene eklemini rahatlatan ve doğru hizada çalışmasını sağlayan 7 özel egzersiz.'),
            ('Sabah Esnetme & Tüm Vücut Paketi', 'Genel Vücut Sertliği', 'Güne daha zinde başlamak için 7 hareketlik temel tüm vücut programı.')
        ]
        c.executemany(
            "INSERT INTO HazirProgramlar (program_adi, hedef_rahatsizlik, aciklama) VALUES (?, ?, ?)",
            paketler
        )

        detaylar = []
        for p_idx in range(5):
            program_id = p_idx + 1
            for sira in range(7):
                egzersiz_id = p_idx * 7 + sira + 1
                detaylar.append((program_id, egzersiz_id, sira + 1))
        c.executemany(
            "INSERT INTO ProgramDetay (program_id, egzersiz_id, sira_no) VALUES (?, ?, ?)",
            detaylar
        )

    conn.commit()
    conn.close()

init_db()

# --- SAYFA VE AUTH ROTALARI ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/me')
def get_me():
    user = session.get('user')
    return jsonify({"authenticated": bool(user), "user": user})

@app.route('/auth/google')
def google_login():
    if not os.environ.get("GOOGLE_CLIENT_ID"):
        return "Google Client ID tanımlı değil. Lütfen sunucu ortam değişkenlerini ekleyin.", 500
    redirect_uri = url_for('google_callback', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route('/auth/google/callback')
def google_callback():
    token = google.authorize_access_token()
    user_info = token.get('userinfo')
    if not user_info:
        user_info = google.userinfo()

    email = user_info.get('email')
    name = user_info.get('name', email.split('@')[0])

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM Kullanicilar WHERE eposta = ?", (email,))
    row = c.fetchone()

    if not row:
        c.execute(
            "INSERT INTO Kullanicilar (ad_soyad, eposta, sifre, rol) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash("GOOGLE_OAUTH_USER"), "hasta")
        )
        conn.commit()
        c.execute("SELECT * FROM Kullanicilar WHERE eposta = ?", (email,))
        row = c.fetchone()

    conn.close()
    session['user'] = {
        "id": row["kullanici_id"],
        "ad_soyad": row["ad_soyad"],
        "eposta": row["eposta"],
        "rol": row["rol"]
    }
    return redirect('/')

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json or {}
    ad_soyad = data.get('ad_soyad', '').strip()
    eposta = data.get('eposta', '').strip().lower()
    sifre = data.get('sifre', '')

    if not ad_soyad or not eposta or len(sifre) < 4:
        return jsonify({"ok": False, "error": "Lütfen tüm alanları doldurun (şifre en az 4 karakter)."}), 400

    conn = get_db()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT INTO Kullanicilar (ad_soyad, eposta, sifre, rol) VALUES (?, ?, ?, 'hasta')",
            (ad_soyad, eposta, generate_password_hash(sifre))
        )
        conn.commit()
        user_id = c.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"ok": False, "error": "Bu e-posta adresi zaten kayıtlı."}), 400

    conn.close()
    session['user'] = {"id": user_id, "ad_soyad": ad_soyad, "eposta": eposta, "rol": "hasta"}
    return jsonify({"ok": True, "user": session['user']})

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json or {}
    eposta = data.get('eposta', '').strip().lower()
    sifre = data.get('sifre', '')

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM Kullanicilar WHERE eposta = ?", (eposta,))
    row = c.fetchone()
    conn.close()

    if not row or not check_password_hash(row["sifre"], sifre):
        return jsonify({"ok": False, "error": "E-posta veya şifre hatalı."}), 401

    session['user'] = {
        "id": row["kullanici_id"],
        "ad_soyad": row["ad_soyad"],
        "eposta": row["eposta"],
        "rol": row["rol"]
    }
    return jsonify({"ok": True, "user": session['user']})

@app.route('/api/admin-login', methods=['POST'])
def admin_login():
    data = request.json or {}
    sifre = data.get('sifre', '')
    if sifre != ADMIN_PASSWORD:
        return jsonify({"ok": False, "error": "Yönetici şifresi hatalı!"}), 401

    session['user'] = {
        "id": 1,
        "ad_soyad": "Sistem Yöneticisi (Admin)",
        "eposta": "admin@fiziyorehber.com",
        "rol": "admin"
    }
    return jsonify({"ok": True, "user": session['user']})

@app.route('/api/logout', methods=['POST'])
def logout():
    session.pop('user', None)
    return jsonify({"ok": True})

# --- VERİ VE PROGRAM ROTALARI ---

@app.route('/api/paketler')
def get_paketler():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM HazirProgramlar")
    paketler = [dict(r) for r in c.fetchall()]

    for p in paketler:
        c.execute('''
            SELECT e.egzersiz_id, e.hareket_adi, e.hedef_bolge, e.varsayilan_sure, e.aciklama, pd.sira_no
            FROM ProgramDetay pd
            JOIN Egzersizler e ON pd.egzersiz_id = e.egzersiz_id
            WHERE pd.program_id = ?
            ORDER BY pd.sira_no
        ''', (p['program_id'],))
        p['hareketler'] = [dict(h) for h in c.fetchall()]

    conn.close()
    return jsonify(paketler)

@app.route('/api/egzersizler')
def get_egzersizler():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM Egzersizler")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(rows)

@app.route('/api/ozel-program', methods=['GET', 'POST'])
def ozel_program():
    user = session.get('user')
    if not user:
        return jsonify({"ok": False, "error": "Özel programlar için giriş yapmalısınız."}), 401

    conn = get_db()
    c = conn.cursor()

    if request.method == 'POST':
        data = request.json or {}
        program_adi = data.get('program_adi', '').strip()
        hareket_ids = data.get('hareket_ids', [])
        if not program_adi or not hareket_ids:
            conn.close()
            return jsonify({"ok": False, "error": "Program adı ve en az 1 hareket seçmelisiniz."}), 400

        hareket_str = ",".join(str(i) for i in hareket_ids)
        c.execute(
            "INSERT INTO KullaniciProgramlari (kullanici_id, program_adi, hareket_listesi) VALUES (?, ?, ?)",
            (user['id'], program_adi, hareket_str)
        )
        conn.commit()
        conn.close()
        return jsonify({"ok": True})

    c.execute("SELECT * FROM KullaniciProgramlari WHERE kullanici_id = ? ORDER BY olusturma_tarihi DESC", (user['id'],))
    programlar = []
    for r in c.fetchall():
        ids = [int(x) for x in r['hareket_listesi'].split(',') if x.isdigit()]
        hareketler = []
        if ids:
            placeholders = ",".join("?" for _ in ids)
            c.execute(f"SELECT * FROM Egzersizler WHERE egzersiz_id IN ({placeholders})", ids)
            egz_map = {row['egzersiz_id']: dict(row) for row in c.fetchall()}
            hareketler = [egz_map[i] for i in ids if i in egz_map]
        programlar.append({
            "id": r["kullanici_program_id"],
            "program_adi": r["program_adi"],
            "hareketler": hareketler
        })
    conn.close()
    return jsonify({"ok": True, "programlar": programlar})

# --- ADMİN ROTALARI ---

@app.route('/api/admin/ozet')
def admin_ozet():
    user = session.get('user')
    if not user or user.get('rol') != 'admin':
        return jsonify({"ok": False, "error": "Yetkisiz erişim!"}), 403

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT kullanici_id, ad_soyad, eposta, rol, kayit_tarihi FROM Kullanicilar")
    kullanicilar = [dict(r) for r in c.fetchall()]
    c.execute("SELECT * FROM Egzersizler")
    egzersizler = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify({"ok": True, "kullanicilar": kullanicilar, "egzersizler": egzersizler})

@app.route('/api/admin/egzersiz-ekle', methods=['POST'])
def admin_egzersiz_ekle():
    user = session.get('user')
    if not user or user.get('rol') != 'admin':
        return jsonify({"ok": False, "error": "Yetkisiz erişim!"}), 403

    data = request.json or {}
    hareket_adi = data.get('hareket_adi', '').strip()
    hedef_bolge = data.get('hedef_bolge', '').strip()
    sure = int(data.get('varsayilan_sure', 30))
    aciklama = data.get('aciklama', '').strip()

    if not hareket_adi or not hedef_bolge:
        return jsonify({"ok": False, "error": "Hareket adı ve hedef bölge zorunludur."}), 400

    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO Egzersizler (hareket_adi, hedef_bolge, varsayilan_sure, aciklama) VALUES (?, ?, ?, ?)",
        (hareket_adi, hedef_bolge, sure, aciklama)
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
