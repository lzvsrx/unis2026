import streamlit as st
import sqlite3
import hashlib
import pandas as pd
from datetime import datetime, date, timedelta
import io
from PIL import Image
import re
from gtts import gTTS
import tempfile
import qrcode
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

import plotly.express as px
import random

st.set_page_config(
    page_title="Unis Estágio e Emprego",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

# -----------------------------------------------------------------------------
# 2. UTILS & ACCESSIBILITY & SECURITY
# -----------------------------------------------------------------------------
def inject_custom_css():
    st.markdown("""
    <style>
        /* Moderniza Botões */
        .stButton > button {
            border-radius: 12px;
            font-weight: 600;
            border: none;
            transition: all 0.3s ease;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .stButton > button:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.2);
        }
        
        /* Moderniza Inputs */
        .stTextInput > div > div > input {
            border-radius: 10px;
            padding: 10px 15px;
        }
        
        /* Cards de Métricas */
        [data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.05);
            padding: 20px;
            border-radius: 15px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            backdrop-filter: blur(10px);
            box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        }
        
        /* Tabs Modernas */
        .stTabs [data-baseweb="tab-list"] {
            gap: 10px;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px;
            padding: 10px 20px;
        }
        
        /* Expander Moderno */
        .streamlit-expanderHeader {
            border-radius: 10px;
            background-color: rgba(255, 255, 255, 0.02);
        }
        
        /* Responsividade Mobile e Auto-Ajuste */
        @media (max-width: 768px) {
            .stApp { padding-top: 10px; }
            .stButton > button { 
                width: 100%; 
                margin-bottom: 8px; 
                padding: 12px;
            }
            .stTextInput > div > div > input {
                font-size: 16px; /* Evita zoom no iOS */
            }
            [data-testid="stMetric"] {
                margin-bottom: 10px;
                padding: 15px;
            }
            h1 { font-size: 1.8rem !important; }
            h2 { font-size: 1.5rem !important; }
            h3 { font-size: 1.2rem !important; }
            
            /* Ajuste de tabelas para scroll horizontal */
            .stDataFrame { overflow-x: auto; display: block; }
        }
    </style>
    """, unsafe_allow_html=True)

def check_login_attempts():
    """Verifica se o usuário está bloqueado por muitas tentativas falhas."""
    if 'login_attempts' not in st.session_state: st.session_state['login_attempts'] = 0
    if 'lockout_time' not in st.session_state: st.session_state['lockout_time'] = None

    if st.session_state['lockout_time']:
        if datetime.now() < st.session_state['lockout_time']:
            remaining = (st.session_state['lockout_time'] - datetime.now()).seconds
            st.error(f"🔒 Sistema bloqueado temporariamente por segurança. Aguarde {remaining} segundos.")
            return False
        else:
            # Tempo expirou, resetar
            st.session_state['lockout_time'] = None
            st.session_state['login_attempts'] = 0
    return True

def register_failed_login():
    """Registra falha de login e bloqueia se necessário."""
    st.session_state['login_attempts'] += 1
    if st.session_state['login_attempts'] >= 3:
        st.session_state['lockout_time'] = datetime.now() + timedelta(seconds=30)
        st.error("⚠️ 3 tentativas falhas. Conta bloqueada por 30 segundos.")
    else:
        attempts_left = 3 - st.session_state['login_attempts']
        st.warning(f"Credenciais incorretas. Você tem mais {attempts_left} tentativas antes do bloqueio temporário.")

BRAILLE_MAP = {
    'a': '⠁', 'b': '⠃', 'c': '⠉', 'd': '⠙', 'e': '⠑', 'f': '⠋', 'g': '⠛', 'h': '⠓', 'i': '⠊', 'j': '⠚',
    'k': '⠅', 'l': '⠇', 'm': '⠍', 'n': '⠝', 'o': '⠕', 'p': '⠏', 'q': '⠟', 'r': '⠗', 's': '⠎', 't': '⠞',
    'u': '⠥', 'v': '⠧', 'w': '⠺', 'x': '⠭', 'y': '⠽', 'z': '⠵',
    '1': '⠼⠁', '2': '⠼⠃', '3': '⠼⠉', '4': '⠼⠙', '5': '⠼⠑', '6': '⠼⠋', '7': '⠼⠛', '8': '⠼⠓', '9': '⠼⠊', '0': '⠼⠚',
    ' ': ' ', '.': '⠲', ',': '⠂', ';': '⠆', ':': '⠒', '!': '⠖', '?': '⠦',
    'á': '⠷', 'é': '⠮', 'í': '⠌', 'ó': '⠬', 'ú': '⠾', 'â': '⠡', 'ê': '⠣', 'ô': '⠹', 'ã': '⠜', 'õ': '⠪', 'ç': '⠯'
}

def to_braille(text):
    result = ""
    for char in str(text).lower():
        result += BRAILLE_MAP.get(char, char)
    return result

def text_to_speech(text):
    if not text or not text.strip(): return
    try:
        tts = gTTS(text=text, lang='pt')
        fp = io.BytesIO()
        tts.write_to_fp(fp)
        st.audio(fp, format='audio/mp3')
    except Exception as e:
        # Silencioso para não poluir a interface se falhar conexão
        pass

def generate_qrcode(text):
    if not text or not text.strip(): return None
    try:
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill='black', back_color='white')
        return img
    except Exception:
        return None

def accessible_write(text, header_level=0):
    """
    Exibe texto com opções de acessibilidade ativadas.
    header_level: 0=text, 1=title, 2=header, 3=subheader, 4=markdown
    """
    if header_level == 1:
        st.title(text)
    elif header_level == 2:
        st.header(text)
    elif header_level == 3:
        st.subheader(text)
    elif header_level == 4:
        st.markdown(text)
    else:
        st.write(text)
        
    if st.session_state.get('access_braille'):
        st.markdown(f"<span style='font-size: 1.5em; color: yellow;'>{to_braille(text)}</span>", unsafe_allow_html=True)
        
    if st.session_state.get('access_qrcode'):
        img = generate_qrcode(text)
        if img:
            # Converte imagem PIL para bytes para exibir no streamlit
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            st.image(buf, width=150, caption="QR Code para Leitura")

    if st.session_state.get('access_audio'):
        # Adiciona um botão/player único para cada bloco de texto para não tocar tudo de uma vez
        if st.button(f"🔊 Ouvir: {text[:20]}...", key=f"tts_{hash(text)}"):
             text_to_speech(text)


# -----------------------------------------------------------------------------
# 3. CONFIGURATION & CSS
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Unis Estágio e Emprego", layout="wide", page_icon="🎓")

# --- CSS Personalizado ---
st.markdown("""
<style>
    .stApp { background-color: #c0c0c0; } 
    .stSidebar { background-color: #0b0b64 !important; } 
    .stSidebar .sidebar-content { color: #ffffff; } 
    .stSidebar p, .stSidebar label, .stSidebar div { color: #ffffff !important; }
    .stTitle { color: #ffffff !important; } 
    .stHeader, .stText, .stMarkdown h1, .stMarkdown h2, .stMarkdown h3 { color: #ffffff !important; } 
    .stMarkdown p { color: #ffffff; } 
    .social-icons { 
        display: flex;
        gap: 15px;
        margin-top: 20px;
        justify-content: center;
    }
    .social-icons a { 
        color: #ffffff; 
        text-decoration: none; 
        font-size: 24px;
        transition: color 0.3s;
    } 
    .social-icons a:hover { color: #c0c0c0; }
    .logo { position: absolute; top: 10px; left: 10px; width: 50px; } 
    .stAppHeader { background-color: #0b0b64; }
    
    /* Melhorias visuais para formulários e botões */
    .stButton>button {
        color: white;
        background-color: #0b0b64;
        border: none;
        border-radius: 5px;
        padding: 10px 24px;
    }
    .stButton>button:hover {
        background-color: #11119c;
        color: white;
    }
    .stTextInput>div>div>input {
        color: #0b0b64;
    }
    .success-message {
        padding: 10px;
        background-color: #d4edda;
        color: #155724;
        border-radius: 5px;
        margin-bottom: 10px;
    }
    .error-message {
        padding: 10px;
        background-color: #f8d7da;
        color: #721c24;
        border-radius: 5px;
        margin-bottom: 10px;
    }
    div[data-testid="stExpander"] details summary p {
        color: #11119c !important;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 4. DATABASE CORE
# -----------------------------------------------------------------------------
def get_db_connection():
    """Retorna uma conexão com SQLite configurada para Foreign Keys."""
    try:
        conn = sqlite3.connect('unis_jobs.db')
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    except sqlite3.Error as e:
        st.error(f"Erro ao conectar ao banco de dados: {e}")
        return None

def ensure_schema_integrity(conn):
    """Verifica e repara automaticamente o esquema do banco de dados (Self-Healing)."""
    c = conn.cursor()
    
    # Definição do Esquema Esperado
    schema = {
        'students': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'name': 'TEXT',
            'ra': 'TEXT UNIQUE',
            'cpf': 'TEXT UNIQUE',
            'email': 'TEXT UNIQUE',
            'password': 'TEXT',
            'course': 'TEXT',
            'period': 'TEXT',
            'city': 'TEXT',
            'photo': 'BLOB',
            'disability': 'TEXT'
        },
        'companies': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'name': 'TEXT',
            'cnpj': 'TEXT UNIQUE',
            'address': 'TEXT',
            'phone': 'TEXT',
            'email': 'TEXT UNIQUE',
            'password': 'TEXT',
            'photo': 'BLOB',
            'description': 'TEXT'
        },
        'jobs': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'company_id': 'INTEGER',
            'company_name': 'TEXT',
            'website_link': 'TEXT',
            'work_area': 'TEXT',
            'duration': 'TEXT',
            'address': 'TEXT',
            'salary': 'REAL',
            'contact_phone': 'TEXT',
            'status': 'TEXT',
            'job_type': "TEXT DEFAULT 'Emprego'",
            'description': 'TEXT',
            'FOREIGN KEY(company_id)': 'REFERENCES companies(id)'
        },
        'applications': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'student_id': 'INTEGER',
            'job_id': 'INTEGER',
            'resume': 'BLOB',
            'status': 'TEXT',
            'start_date': 'TEXT',
            'end_date': 'TEXT',
            'feedback_comment': 'TEXT',
            'student_effort': 'TEXT',
            'performance_score': 'INTEGER',
            'FOREIGN KEY(student_id)': 'REFERENCES students(id)',
            'FOREIGN KEY(job_id)': 'REFERENCES jobs(id)'
        },
        'admins': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'username': 'TEXT UNIQUE',
            'password': 'TEXT'
        },
        'support_chats': {
            'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
            'user_id': 'INTEGER',
            'user_role': 'TEXT',
            'sender': 'TEXT',
            'message': 'TEXT',
            'timestamp': 'DATETIME DEFAULT CURRENT_TIMESTAMP',
            'read_by_admin': 'BOOLEAN DEFAULT 0'
        }
    }

    for table, columns in schema.items():
        # 1. Criar tabela se não existir
        col_defs = []
        foreign_keys = []
        for col_name, col_type in columns.items():
            if col_name.startswith('FOREIGN'):
                foreign_keys.append(f"{col_name} {col_type}")
            else:
                col_defs.append(f"{col_name} {col_type}")
        
        full_defs = col_defs + foreign_keys
        create_query = f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(full_defs)})"
        try:
            c.execute(create_query)
        except sqlite3.OperationalError as e:
            # Tentar criar sem FK se der erro, ou apenas logar
            st.error(f"Erro ao criar tabela {table}: {e}")
        
        # 2. Verificar colunas ausentes (Self-Healing)
        try:
            c.execute(f"PRAGMA table_info({table})")
            existing_cols = {row[1] for row in c.fetchall()}
            
            for col_name, col_type in columns.items():
                if col_name.startswith('FOREIGN'): continue 
                
                if col_name not in existing_cols:
                    try:
                        # Extrair tipo básico para ALTER TABLE
                        alter_type = col_type.split('PRIMARY')[0].split('UNIQUE')[0].strip()
                        c.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {alter_type}")
                    except sqlite3.OperationalError:
                        pass 
        except Exception:
            pass

    conn.commit()

def init_db():
    conn = get_db_connection()
    if not conn: return
    try:
        ensure_schema_integrity(conn)
        
        # Admin padrão
        c = conn.cursor()
        c.execute("SELECT * FROM admins WHERE username = 'admin'")
        if not c.fetchone():
            admin_pass = hashlib.sha256("admin123".encode()).hexdigest()
            c.execute("INSERT INTO admins (username, password) VALUES (?, ?)", ('admin', admin_pass))
            
        conn.commit()
    except sqlite3.Error as e:
        st.error(f"Erro ao inicializar banco de dados: {e}")
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 5. VALIDATIONS
# -----------------------------------------------------------------------------
def is_valid_email(email):
    """Verifica se o email tem formato válido."""
    pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
    return re.match(pattern, email) is not None

def validate_cpf(cpf):
    """Valida CPF (algoritmo oficial)."""
    cpf = re.sub(r'\D', '', str(cpf))
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
        
    def calc_digit(digits):
        s = sum(int(d) * w for d, w in zip(digits, range(len(digits) + 1, 1, -1)))
        r = (s * 10) % 11
        return 0 if r == 10 else r

    if calc_digit(cpf[:9]) != int(cpf[9]):
        return False
    if calc_digit(cpf[:10]) != int(cpf[10]):
        return False
    return True

def validate_cnpj(cnpj):
    """Valida CNPJ (algoritmo oficial)."""
    cnpj = re.sub(r'\D', '', str(cnpj))
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
        
    def calc_digit(digits, weights):
        s = sum(int(d) * w for d, w in zip(digits, weights))
        r = s % 11
        return 0 if r < 2 else 11 - r

    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    if calc_digit(cnpj[:12], w1) != int(cnpj[12]):
        return False
    if calc_digit(cnpj[:13], w2) != int(cnpj[13]):
        return False
    return True

def validate_password_strength(password):
    """Verifica se a senha é forte o suficiente."""
    if len(password) < 6:
        return False, "A senha deve ter pelo menos 6 caracteres."
    return True, ""

def safe_image_display(image_data, caption="", width=200):
    """Tenta exibir uma imagem de forma segura, evitando crashes."""
    if image_data:
        try:
            image = Image.open(io.BytesIO(image_data))
            st.image(image, caption=caption, width=width)
        except Exception:
            st.warning(f"Não foi possível carregar a imagem: {caption}")
    else:
        st.info("Sem imagem disponível.")

# -----------------------------------------------------------------------------
# 6. AUTHENTICATION & SECURITY
# -----------------------------------------------------------------------------
def make_hashes(password):
    return hashlib.sha256(str.encode(password)).hexdigest()

def check_hashes(password, hashed_text):
    if make_hashes(password) == hashed_text:
        return hashed_text
    return False

# -----------------------------------------------------------------------------
# 7. USER MANAGEMENT
# -----------------------------------------------------------------------------
def login_user(email, password, table, email_col='email'):
    conn = get_db_connection()
    if not conn: return []
    try:
        c = conn.cursor()
        c.execute(f'SELECT * FROM {table} WHERE {email_col} =? AND password =?', (email, make_hashes(password)))
        data = c.fetchall()
        return data
    except sqlite3.Error:
        return []
    finally:
        conn.close()

def add_student(name, ra, cpf, email, password, course, period, city, photo, disability):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO students (name, ra, cpf, email, password, course, period, city, photo, disability) VALUES (?,?,?,?,?,?,?,?,?,?)',
                  (name, ra, cpf, email, make_hashes(password), course, period, city, photo, disability))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    except sqlite3.Error as e:
        st.error(f"Erro de banco de dados: {e}")
        return False
    finally:
        conn.close()

def add_admin(username, password):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO admins (username, password) VALUES (?,?)',
                  (username, make_hashes(password)))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    except sqlite3.Error as e:
        st.error(f"Erro de banco de dados: {e}")
        return False
    finally:
        conn.close()

def add_company(name, cnpj, address, phone, email, password, photo):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO companies (name, cnpj, address, phone, email, password, photo) VALUES (?,?,?,?,?,?,?)',
                  (name, cnpj, address, phone, email, make_hashes(password), photo))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    except sqlite3.Error as e:
        st.error(f"Erro de banco de dados: {e}")
        return False
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 8. JOB MANAGEMENT
# -----------------------------------------------------------------------------
def add_job(company_id, company_name, website_link, work_area, duration, address, salary, contact_phone, status, job_type):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO jobs (company_id, company_name, website_link, work_area, duration, address, salary, contact_phone, status, job_type) VALUES (?,?,?,?,?,?,?,?,?,?)',
                  (company_id, company_name, website_link, work_area, duration, address, salary, contact_phone, status, job_type))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao adicionar vaga: {e}")
        return False
    finally:
        conn.close()

def delete_job(job_id):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('DELETE FROM jobs WHERE id=?', (job_id,))
        c.execute('DELETE FROM applications WHERE job_id=?', (job_id,)) # Remove candidaturas associadas
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao excluir vaga: {e}")
        return False
    finally:
        conn.close()

def get_jobs(company_id=None):
    conn = get_db_connection()
    if not conn: return pd.DataFrame()
    try:
        if company_id:
            df = pd.read_sql_query(f"SELECT * FROM jobs WHERE company_id={company_id}", conn)
        else:
            df = pd.read_sql_query("SELECT * FROM jobs", conn)
        return df
    except Exception as e:
        st.error(f"Erro ao buscar vagas: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 9. APPLICATION MANAGEMENT
# -----------------------------------------------------------------------------
def add_application(student_id, job_id, resume):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        # Verifica se já aplicou
        c.execute('SELECT * FROM applications WHERE student_id=? AND job_id=?', (student_id, job_id))
        if c.fetchone():
            return False
        
        c.execute('INSERT INTO applications (student_id, job_id, resume, status) VALUES (?,?,?,?)',
                  (student_id, job_id, resume, 'Pendente'))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao candidatar-se: {e}")
        return False
    finally:
        conn.close()

def get_applications(company_id=None):
    conn = get_db_connection()
    if not conn: return pd.DataFrame()
    try:
        query = """
            SELECT a.id as 'ID Candidatura', s.name as 'Aluno', s.email as 'Email Aluno', 
                   j.work_area as 'Vaga', j.company_name as 'Empresa', a.status as 'Status', a.resume,
                   a.start_date, a.end_date, a.feedback_comment, a.student_effort, a.performance_score
            FROM applications a
            JOIN students s ON a.student_id = s.id
            JOIN jobs j ON a.job_id = j.id
        """
        if company_id:
            query += f" WHERE j.company_id = {company_id}"
            
        df = pd.read_sql_query(query, conn)
        return df
    except Exception as e:
        st.error(f"Erro ao buscar candidaturas: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

def update_application_status(app_id, status, start_date=None, end_date=None, feedback_comment=None, student_effort=None, performance_score=None):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        query = "UPDATE applications SET status = ?"
        params = [status]
        
        if start_date:
            query += ", start_date = ?"
            params.append(start_date)
            
        if end_date:
            query += ", end_date = ?"
            params.append(end_date)
            
        if feedback_comment is not None:
            query += ", feedback_comment = ?"
            params.append(feedback_comment)
            
        if student_effort is not None:
            query += ", student_effort = ?"
            params.append(student_effort)
            
        if performance_score is not None:
            query += ", performance_score = ?"
            params.append(performance_score)
            
        query += " WHERE id = ?"
        params.append(app_id)
        
        c.execute(query, tuple(params))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao atualizar candidatura: {e}")
        return False
    finally:
        conn.close()

def update_student_profile(student_id, email, course, period, city, photo_blob=None, disability=None):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        query = "UPDATE students SET email=?, course=?, period=?, city=?, disability=?"
        params = [email, course, period, city, disability]
        
        if photo_blob:
            query += ", photo=?"
            params.append(photo_blob)
            
        query += " WHERE id=?"
        params.append(student_id)
        
        c.execute(query, tuple(params))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao atualizar perfil: {e}")
        return False
    finally:
        conn.close()

def update_company_profile(company_id, email, address, phone, description, photo_blob=None):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        query = "UPDATE companies SET email=?, address=?, phone=?, description=?"
        params = [email, address, phone, description]
        
        if photo_blob:
            query += ", photo=?"
            params.append(photo_blob)
            
        query += " WHERE id=?"
        params.append(company_id)
        
        c.execute(query, tuple(params))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao atualizar perfil: {e}")
        return False
    finally:
        conn.close()

def update_job(job_id, work_area, salary, address, duration, contact_phone, website_link, job_type, description):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute("""
            UPDATE jobs 
            SET work_area=?, salary=?, address=?, duration=?, contact_phone=?, website_link=?, job_type=?, description=?
            WHERE id=?
        """, (work_area, salary, address, duration, contact_phone, website_link, job_type, description, job_id))
        conn.commit()
        return True
    except sqlite3.Error as e:
        st.error(f"Erro ao atualizar vaga: {e}")
        return False
    finally:
        conn.close()

def get_admin_stats():
    conn = get_db_connection()
    if not conn: return {}
    try:
        stats = {}
        c = conn.cursor()
        
        # Totais
        c.execute("SELECT COUNT(*) FROM students")
        stats['students'] = c.fetchone()[0]
        
        c.execute("SELECT COUNT(*) FROM companies")
        stats['companies'] = c.fetchone()[0]
        
        c.execute("SELECT COUNT(*) FROM jobs")
        stats['jobs'] = c.fetchone()[0]
        
        c.execute("SELECT COUNT(*) FROM applications")
        stats['applications'] = c.fetchone()[0]
        
        # Vagas por Tipo
        df_jobs = pd.read_sql_query("SELECT job_type, COUNT(*) as count FROM jobs GROUP BY job_type", conn)
        stats['jobs_by_type'] = df_jobs
        
        # Candidaturas por Status
        df_apps = pd.read_sql_query("SELECT status, COUNT(*) as count FROM applications GROUP BY status", conn)
        stats['apps_by_status'] = df_apps
        
        return stats
    except Exception as e:
        st.error(f"Erro ao buscar estatísticas: {e}")
        return {}
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 10. CHAT & SUPPORT SYSTEM
# -----------------------------------------------------------------------------
def send_chat_message(user_id, user_role, sender, message):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO support_chats (user_id, user_role, sender, message) VALUES (?,?,?,?)',
                  (user_id, user_role, sender, message))
        conn.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()

def get_chat_history(user_id, user_role):
    conn = get_db_connection()
    if not conn: return []
    try:
        c = conn.cursor()
        c.execute('SELECT sender, message, timestamp FROM support_chats WHERE user_id=? AND user_role=? ORDER BY timestamp ASC', (user_id, user_role))
        return c.fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()

def get_support_users():
    conn = get_db_connection()
    if not conn: return []
    try:
        c = conn.cursor()
        # Get unique users who have chatted
        c.execute('''
            SELECT DISTINCT user_id, user_role 
            FROM support_chats 
            WHERE sender='user' OR sender='bot'
        ''')
        users = c.fetchall()
        
        result = []
        for uid, role in users:
            # Get user name
            table = 'students' if role == 'student' else 'companies'
            name_col = 'name'
            c.execute(f"SELECT {name_col} FROM {table} WHERE id=?", (uid,))
            user_row = c.fetchone()
            name = user_row[0] if user_row else "Desconhecido"
            
            # Check for unread messages
            c.execute("SELECT COUNT(*) FROM support_chats WHERE user_id=? AND user_role=? AND sender='user' AND read_by_admin=0", (uid, role))
            unread = c.fetchone()[0]
            
            result.append({'id': uid, 'role': role, 'name': name, 'unread': unread})
            
        return result
    except sqlite3.Error:
        return []
    finally:
        conn.close()

def mark_chat_read(user_id, user_role):
    conn = get_db_connection()
    if not conn: return
    try:
        conn.execute("UPDATE support_chats SET read_by_admin=1 WHERE user_id=? AND user_role=? AND sender='user'", (user_id, user_role))
        conn.commit()
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 11. REPORTING
# -----------------------------------------------------------------------------
def generate_full_report_pdf():
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()
    
    # Title
    elements.append(Paragraph("Relatório Geral - Unis Estágio e Emprego", styles['Title']))
    elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", styles['Normal']))
    elements.append(Spacer(1, 12))
    
    conn = get_db_connection()
    if not conn: return None
    
    try:
        # Students
        elements.append(Paragraph("Alunos Cadastrados", styles['Heading2']))
        df_students = pd.read_sql_query("SELECT name, ra, course, email FROM students", conn)
        if not df_students.empty:
            data = [['Nome', 'RA', 'Curso', 'Email']] + df_students.values.tolist()
            t = Table(data)
            t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                                   ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                                   ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                   ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                                   ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                                   ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                                   ('GRID', (0, 0), (-1, -1), 1, colors.black)]))
            elements.append(t)
        else:
             elements.append(Paragraph("Nenhum aluno cadastrado.", styles['Normal']))
        elements.append(Spacer(1, 12))

        # Companies
        elements.append(Paragraph("Empresas Cadastradas", styles['Heading2']))
        df_companies = pd.read_sql_query("SELECT name, cnpj, email, phone FROM companies", conn)
        if not df_companies.empty:
            data = [['Nome', 'CNPJ', 'Email', 'Telefone']] + df_companies.values.tolist()
            t = Table(data)
            t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                                   ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                                   ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                   ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                                   ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                                   ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                                   ('GRID', (0, 0), (-1, -1), 1, colors.black)]))
            elements.append(t)
        else:
             elements.append(Paragraph("Nenhuma empresa cadastrada.", styles['Normal']))
        elements.append(Spacer(1, 12))

        # Jobs
        elements.append(Paragraph("Vagas Cadastradas", styles['Heading2']))
        # Check if job_type column exists (it should, but just in case)
        try:
            df_jobs = pd.read_sql_query("SELECT company_name, work_area, job_type, status FROM jobs", conn)
            headers = ['Empresa', 'Vaga', 'Tipo', 'Status']
        except:
            df_jobs = pd.read_sql_query("SELECT company_name, work_area, status FROM jobs", conn)
            headers = ['Empresa', 'Vaga', 'Status']
            
        if not df_jobs.empty:
            data = [headers] + df_jobs.values.tolist()
            t = Table(data)
            t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                                   ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                                   ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                   ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                                   ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                                   ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                                   ('GRID', (0, 0), (-1, -1), 1, colors.black)]))
            elements.append(t)
        else:
             elements.append(Paragraph("Nenhuma vaga cadastrada.", styles['Normal']))
        elements.append(Spacer(1, 12))
        
        doc.build(elements)
        buffer.seek(0)
        return buffer
        
    except Exception as e:
        # Log error in console/ui
        print(f"PDF Error: {e}")
        return None
    finally:
        conn.close()

# -----------------------------------------------------------------------------
# 12. HELP & TUTORIAL SYSTEM
# -----------------------------------------------------------------------------
def show_help_guide(user_role=None):
    accessible_write("📘 Guia de Uso - Unis Estágio e Emprego", 1)
    
    st.markdown("""
    Bem-vindo ao sistema de carreiras do Grupo Unis! Este guia foi criado para ajudar você a aproveitar ao máximo todas as funcionalidades da plataforma.
    Selecione abaixo o seu perfil para ver o passo a passo detalhado.
    """)
    
    if user_role is None:
        st.info("Você está visualizando o guia público. Faça login para ver opções específicas do seu perfil.")
        
        with st.expander("🎓 Sou Aluno - Primeiros Passos", expanded=True):
            st.markdown("""
            **1. Cadastro:**
            - No menu lateral, selecione **"🎓 Cadastro Aluno"**.
            - Preencha seus dados pessoais, RA e curso.
            - **Importante:** Se você tiver alguma necessidade especial, marque a opção de acessibilidade correspondente.
            
            **2. Login:**
            - Vá em **"🔐 Login"** > aba **"Aluno"**.
            - Use seu email e senha cadastrados.
            - Resolva o desafio matemático de segurança.
            
            **O que você pode fazer:**
            - ✅ Visualizar vagas de estágio, trainee e emprego.
            - ✅ Candidatar-se com um clique (enviando seu currículo).
            - ✅ Acompanhar o status das suas candidaturas.
            - ✅ Receber feedback das empresas sobre seu desempenho.
            """)
            
        with st.expander("🏢 Sou Empresa - Como Contratar"):
            st.markdown("""
            **1. Cadastro:**
            - No menu lateral, selecione **"🏢 Cadastro Empresa"**.
            - Informe CNPJ, nome e contatos.
            
            **2. Login:**
            - Vá em **"🔐 Login"** > aba **"Empresa"**.
            
            **O que você pode fazer:**
            - ✅ Divulgar vagas ilimitadas.
            - ✅ Receber currículos diretamente na plataforma.
            - ✅ Gerenciar processos seletivos.
            - ✅ Avaliar candidatos e dar feedback estruturado.
            """)
            
    elif user_role == 'student':
        with st.expander("🎓 Guia do Aluno", expanded=True):
            st.markdown("""
            ### 🔍 Encontrando Vagas
            1. No menu lateral, clique em **"🎓 Vagas Disponíveis"**.
            2. Você verá uma lista com todas as oportunidades.
            3. Use os filtros para buscar por área, tipo (Estágio/Emprego) ou cidade.
            4. Clique em **"Ver Detalhes"** para saber mais sobre a vaga.
            
            ### 📝 Candidatando-se
            1. Dentro dos detalhes da vaga, clique no botão **"Candidatar-se"**.
            2. Você precisará anexar seu currículo (PDF) se ainda não tiver feito isso recentemente.
            
            ### 📊 Acompanhando Processos
            1. Vá em **"📄 Minhas Candidaturas"**.
            2. Aqui você vê o status de cada vaga:
               - 🟡 **Pendente:** A empresa ainda não analisou.
               - 🟢 **Aprovado:** Parabéns! A empresa entrará em contato.
               - 🔴 **Reprovado:** Infelizmente não foi dessa vez.
               - ⚫ **Encerrado:** A vaga foi fechada.
            3. **Feedback:** Se a empresa avaliou seu desempenho, você verá uma nota e comentários para ajudar no seu desenvolvimento profissional.
            
            ### 👤 Editando Perfil
            - Vá em **"👤 Meu Perfil"** para atualizar sua foto, curso ou corrigir dados errados.
            """)

    elif user_role == 'company':
        with st.expander("🏢 Guia da Empresa", expanded=True):
            st.markdown("""
            ### ➕ Criando uma Vaga
            1. No menu lateral, clique em **"➕ Cadastrar Vaga"**.
            2. Preencha todos os campos: título, salário, descrição detalhada, requisitos.
            3. Clique em **Salvar**. A vaga fica visível imediatamente para os alunos.
            
            ### 📋 Gerenciando Vagas
            1. Vá em **"📋 Gerenciar Vagas"**.
            2. Aqui você pode **Editar** informações de uma vaga ou **Excluir** vagas antigas.
            
            ### 👥 Selecionando Candidatos
            1. Vá em **"👥 Candidatos"**.
            2. Selecione a vaga que deseja analisar.
            3. Você verá a lista de alunos interessados.
            4. **Ações:**
               - 📄 **Ver Currículo:** Baixa o PDF do aluno.
               - ✅ **Aprovar/Reprovar:** Muda o status no painel do aluno.
               - ⭐ **Avaliar:** Dê uma nota e feedback sobre o desempenho do aluno (muito importante para o aprendizado deles!).
            
            ### 👤 Perfil da Empresa
            - Mantenha seus dados de contato e descrição atualizados na aba **"👤 Meu Perfil"**.
            """)

    elif user_role == 'admin':
        with st.expander("🛡️ Guia do Administrador", expanded=True):
            st.markdown("""
            ### 📊 Visão Geral
            - O **Dashboard** mostra estatísticas em tempo real de todo o sistema.
            - Use os gráficos para entender o engajamento de alunos e empresas.
            
            ### 🛠️ Moderação
            - Em **"📋 Gerenciar Vagas"**, você pode excluir qualquer vaga que viole as regras.
            - Em **"👥 Gerenciar Usuários"**, você tem acesso à lista completa de cadastros.
            
            ### 💬 Suporte
            - Verifique a aba **"💬 Suporte ao Usuário"** regularmente.
            - Responda dúvidas de alunos e empresas diretamente pelo chat integrado.
            """)

# -----------------------------------------------------------------------------
# 13. MAIN APPLICATION
# -----------------------------------------------------------------------------
def main():
    init_db()
    inject_custom_css()
    
    # Inicialização da Sessão
    if 'logged_in' not in st.session_state:
        st.session_state['logged_in'] = False
        st.session_state['user_role'] = None
        st.session_state['user_info'] = None
        
    # Inicialização Acessibilidade
    if 'access_audio' not in st.session_state: st.session_state['access_audio'] = False
    if 'access_braille' not in st.session_state: st.session_state['access_braille'] = False
    if 'access_qrcode' not in st.session_state: st.session_state['access_qrcode'] = False

    # Menu Lateral
    with st.sidebar:
        st.image("logo/logo.png", width=150) # Logo placeholder ou URL
        st.title("Menu")
        
        # --- Acessibilidade ---
        with st.expander("♿ Acessibilidade", expanded=True):
            st.session_state['access_audio'] = st.checkbox("🔊 Leitor de Tela (Áudio)", value=st.session_state['access_audio'])
            st.session_state['access_braille'] = st.checkbox("⠃⠗⠇ Tradutor Braille", value=st.session_state['access_braille'])
            st.session_state['access_qrcode'] = st.checkbox("📸 QR Code para Leitura", value=st.session_state['access_qrcode'])
            if st.checkbox("👁️ Alto Contraste (Amarelo/Preto)"):
                st.markdown("""
                <style>
                    .stApp { background-color: #000000 !important; }
                    p, h1, h2, h3, h4, h5, h6, label, div, span { color: #FFFF00 !important; }
                    .stSidebar { background-color: #333333 !important; }
                    .stButton>button { background-color: #FFFF00 !important; color: #000000 !important; border: 2px solid #FFFFFF !important; }
                    .stTextInput>div>div>input { background-color: #333333 !important; color: #FFFF00 !important; }
                </style>
                """, unsafe_allow_html=True)

        
        if not st.session_state['logged_in']:
            menu_option = st.radio("Navegação", ["🔐 Login", "🎓 Cadastro Aluno", "🏢 Cadastro Empresa", "🛡️ Cadastro Admin", "❓ Como Usar"])
        else:
            st.write(f"Bem-vindo(a), {st.session_state['user_info'][1] if st.session_state['user_role'] != 'admin' else 'Administrador'}!")
            if st.session_state['user_role'] == 'student':
                menu_option = st.radio("Painel Aluno", ["🎓 Vagas Disponíveis", "📄 Minhas Candidaturas", "👤 Meu Perfil", "💬 Chat com Suporte", "❓ Como Usar"])
            elif st.session_state['user_role'] == 'company':
                menu_option = st.radio("Painel Empresa", ["➕ Cadastrar Vaga", "📋 Gerenciar Vagas", "👥 Candidatos", "👤 Meu Perfil", "💬 Chat com Suporte", "❓ Como Usar"])
            elif st.session_state['user_role'] == 'admin':
                # Check for unread messages to show notification badge
                unread_count = 0
                try:
                    conn = get_db_connection()
                    c = conn.cursor()
                    c.execute("SELECT COUNT(*) FROM support_chats WHERE sender='user' AND read_by_admin=0")
                    unread_count = c.fetchone()[0]
                    conn.close()
                except: pass
                
                support_label = f"💬 Suporte ao Usuário ({unread_count})" if unread_count > 0 else "💬 Suporte ao Usuário"
                menu_option = st.radio("Painel Admin", ["📊 Visão Geral", "📋 Gerenciar Vagas", "👥 Gerenciar Usuários", "📑 Relatórios", support_label, "❓ Como Usar"])
                
                # Normalize menu option back to base string for logic
                if "Suporte ao Usuário" in menu_option:
                    menu_option = "Suporte ao Usuário"
            
            if st.button("Sair"):
                st.session_state['logged_in'] = False
                st.session_state['user_role'] = None
                st.session_state['user_info'] = None
                st.rerun()

        # Links Sociais
        st.markdown("---")
        st.markdown("### Redes Sociais")
        
        # Inject FontAwesome
        st.markdown('<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">', unsafe_allow_html=True)
        
        st.markdown("""
        <div class="social-icons">
            <a href="https://www.facebook.com/grupounis/#" target="_blank" title="Facebook"><i class="fab fa-facebook"></i></a>
            <a href="https://www.instagram.com/grupounis" target="_blank" title="Instagram"><i class="fab fa-instagram"></i></a>
            <a href="https://www.linkedin.com/school/grupounis/?originalSubdomain=br" target="_blank" title="LinkedIn"><i class="fab fa-linkedin"></i></a>
            <a href="https://x.com/GrupoUnis" target="_blank" title="X (Twitter)"><i class="fab fa-twitter"></i></a>
        </div>
        """, unsafe_allow_html=True)

    # --- Lógica das Telas ---
    
    # 1. LOGIN
    if not st.session_state['logged_in'] and menu_option == "🔐 Login":
        accessible_write("🔐 Acesso ao Sistema", 2)
        
        # Verificação de Segurança (Bloqueio)
        if not check_login_attempts():
            st.stop()
        
        # Gerar CAPTCHA Matemático se não existir
        if 'captcha_num1' not in st.session_state:
            st.session_state['captcha_num1'] = random.randint(1, 10)
            st.session_state['captcha_num2'] = random.randint(1, 10)
        
        tab1, tab2, tab3 = st.tabs(["🎓 Aluno", "🏢 Empresa", "🛡️ Administrador"])
        
        def check_captcha(user_ans):
             correct = st.session_state['captcha_num1'] + st.session_state['captcha_num2']
             try:
                 return int(user_ans) == correct
             except:
                 return False

        with tab1:
            email = st.text_input("Email do Aluno")
            password = st.text_input("Senha", type="password", key="pass_student")
            captcha_ans = st.text_input(f"Quanto é {st.session_state['captcha_num1']} + {st.session_state['captcha_num2']}?", key="cap_student")
            
            if st.button("Entrar como Aluno"):
                if check_captcha(captcha_ans):
                    user = login_user(email, password, 'students')
                    if user:
                        st.session_state['login_attempts'] = 0 # Reset attempts
                        st.session_state['logged_in'] = True
                        st.session_state['user_role'] = 'student'
                        st.session_state['user_info'] = user[0]
                        
                        # Ativação Automática de Acessibilidade
                        try:
                            if len(user[0]) > 10: # Verifica se existe a coluna disability
                                disability_type = user[0][10]
                                if disability_type == "Visual":
                                    st.session_state['access_audio'] = True
                                    st.session_state['access_braille'] = True
                                    st.toast("Acessibilidade Visual Ativada!", icon="👁️")
                                elif disability_type == "Auditiva":
                                    st.toast("Acessibilidade Auditiva Ativada!", icon="👂")
                                elif disability_type == "Motora":
                                    st.toast("Acessibilidade Motora Ativada!", icon="🦾")
                                elif disability_type == "Mental":
                                    st.toast("Acessibilidade Mental Ativada!", icon="🧠")
                        except Exception:
                            pass
                            
                        st.rerun()
                    else:
                        register_failed_login()
                else:
                    st.error("CAPTCHA Incorreto. Tente novamente.")
                    st.session_state['captcha_num1'] = random.randint(1, 10)
                    st.session_state['captcha_num2'] = random.randint(1, 10)
                    st.rerun()

        with tab2:
            email = st.text_input("Email da Empresa")
            password = st.text_input("Senha", type="password", key="pass_company")
            captcha_ans = st.text_input(f"Quanto é {st.session_state['captcha_num1']} + {st.session_state['captcha_num2']}?", key="cap_company")
            
            if st.button("Entrar como Empresa"):
                if check_captcha(captcha_ans):
                    user = login_user(email, password, 'companies')
                    if user:
                        st.session_state['login_attempts'] = 0
                        st.session_state['logged_in'] = True
                        st.session_state['user_role'] = 'company'
                        st.session_state['user_info'] = user[0]
                        st.rerun()
                    else:
                        register_failed_login()
                else:
                    st.error("CAPTCHA Incorreto.")
                    st.session_state['captcha_num1'] = random.randint(1, 10)
                    st.session_state['captcha_num2'] = random.randint(1, 10)
                    st.rerun()
                    
        with tab3:
            username = st.text_input("Usuário Admin")
            password = st.text_input("Senha", type="password", key="pass_admin")
            captcha_ans = st.text_input(f"Quanto é {st.session_state['captcha_num1']} + {st.session_state['captcha_num2']}?", key="cap_admin")
            
            if st.button("Entrar como Admin"):
                if check_captcha(captcha_ans):
                    user = login_user(username, password, 'admins', email_col='username')
                    if user:
                        st.session_state['login_attempts'] = 0
                        st.session_state['logged_in'] = True
                        st.session_state['user_role'] = 'admin'
                        st.session_state['user_info'] = user[0]
                        st.rerun()
                    else:
                        register_failed_login()
                else:
                    st.error("CAPTCHA Incorreto.")
                    st.session_state['captcha_num1'] = random.randint(1, 10)
                    st.session_state['captcha_num2'] = random.randint(1, 10)
                    st.rerun()

    # X. HELP SECTION (Generic Handler for all roles)
    if menu_option == "❓ Como Usar":
        show_help_guide(st.session_state.get('user_role'))

    # 2. CADASTRO ALUNO
    elif not st.session_state['logged_in'] and menu_option == "🎓 Cadastro Aluno":
        accessible_write("🎓 Cadastro de Aluno", 2)
        with st.form("student_form"):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("Nome Completo")
                ra = st.text_input("RA")
                cpf = st.text_input("CPF")
                email = st.text_input("Email")
            with col2:
                password = st.text_input("Senha", type="password")
                course = st.text_input("Curso")
                period = st.text_input("Período")
                city = st.text_input("Cidade")
                disability = st.selectbox("Tipo de Deficiência", ["Nenhuma", "Visual", "Auditiva", "Motora", "Mental"])
            
            photo_file = st.file_uploader("Foto de Perfil", type=['jpg', 'png', 'jpeg'])
            
            submitted = st.form_submit_button("Cadastrar")
            if submitted:
                # Validações Rigorosas
                errors = []
                
                if not name: errors.append("Nome é obrigatório.")
                if not ra: errors.append("RA é obrigatório.")
                if not course: errors.append("Curso é obrigatório.")
                
                if not is_valid_email(email):
                    errors.append("Formato de email inválido.")
                
                if not validate_cpf(cpf):
                    errors.append("CPF inválido. Verifique os dígitos.")
                
                pass_valid, pass_msg = validate_password_strength(password)
                if not pass_valid:
                    errors.append(pass_msg)
                
                if errors:
                    for err in errors:
                        st.error(f"❌ {err}")
                else:
                    photo_blob = photo_file.read() if photo_file else None
                    if add_student(name, ra, cpf, email, password, course, period, city, photo_blob, disability):
                        st.success("Aluno cadastrado com sucesso! Faça login.")
                    else:
                        st.error("Erro ao cadastrar. Verifique se RA, CPF ou Email já existem.")

    # 3. CADASTRO EMPRESA
    elif not st.session_state['logged_in'] and menu_option == "🏢 Cadastro Empresa":
        accessible_write("🏢 Cadastro de Empresa", 2)
        with st.form("company_form"):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("Nome da Empresa")
                cnpj = st.text_input("CNPJ")
                email = st.text_input("Email")
                password = st.text_input("Senha", type="password")
            with col2:
                address = st.text_input("Endereço")
                phone = st.text_input("Telefone")
            
            photo_file = st.file_uploader("Logo da Empresa", type=['jpg', 'png', 'jpeg'])
            
            submitted = st.form_submit_button("Cadastrar")
            if submitted:
                # Validações Rigorosas
                errors = []
                
                if not name: errors.append("Nome da Empresa é obrigatório.")
                if not cnpj: errors.append("CNPJ é obrigatório.")
                if not email: errors.append("Email é obrigatório.")
                if not password: errors.append("Senha é obrigatória.")
                
                if email and not is_valid_email(email):
                    errors.append("Formato de email inválido.")
                
                if cnpj and not validate_cnpj(cnpj):
                    errors.append("CNPJ inválido. Verifique os dígitos.")
                
                if password:
                    pass_valid, pass_msg = validate_password_strength(password)
                    if not pass_valid:
                        errors.append(pass_msg)
                
                if errors:
                    for err in errors:
                        st.error(f"❌ {err}")
                else:
                    photo_blob = photo_file.read() if photo_file else None
                    if add_company(name, cnpj, address, phone, email, password, photo_blob):
                        st.success("Empresa cadastrada com sucesso! Faça login.")
                    else:
                        st.error("Erro ao cadastrar. Verifique se CNPJ ou Email já existem.")

    # 4. CADASTRO ADMIN
    elif not st.session_state['logged_in'] and menu_option == "🛡️ Cadastro Admin":
        accessible_write("🛡️ Cadastro de Administrador", 2)
        with st.form("admin_form"):
            username = st.text_input("Usuário (Username)")
            password = st.text_input("Senha", type="password")
            confirm_password = st.text_input("Confirmar Senha", type="password")
            
            # Código de segurança opcional para evitar cadastros indevidos
            # security_code = st.text_input("Código de Segurança (Opcional)", type="password")
            
            submitted = st.form_submit_button("Cadastrar Admin")
            if submitted:
                # Validações Rigorosas
                errors = []
                
                if not username: errors.append("Usuário é obrigatório.")
                if not password: errors.append("Senha é obrigatória.")
                
                if password != confirm_password:
                    errors.append("As senhas não coincidem.")
                
                if password:
                    pass_valid, pass_msg = validate_password_strength(password)
                    if not pass_valid:
                        errors.append(pass_msg)
                
                if errors:
                    for err in errors:
                        st.error(f"❌ {err}")
                else:
                    if add_admin(username, password):
                        st.success("Administrador cadastrado com sucesso! Faça login.")
                    else:
                        st.error("Erro ao cadastrar. Usuário já existe.")

    # 5. PAINEL ALUNO
    elif st.session_state['logged_in'] and st.session_state['user_role'] == 'student':
        if menu_option == "🎓 Vagas Disponíveis":
            accessible_write("🎓 Vagas Disponíveis", 2)
            
            # Filtros
            col_filter1, col_filter2 = st.columns(2)
            with col_filter1:
                filter_type = st.multiselect("Filtrar por Tipo", ["Emprego", "Estágio", "Trainee", "Jovem Aprendiz"], default=["Emprego", "Estágio", "Trainee", "Jovem Aprendiz"])
            with col_filter2:
                search_term = st.text_input("Buscar por Cargo ou Empresa")

            df_jobs = get_jobs()
            
            if not df_jobs.empty:
                # Aplicar Filtros
                if 'job_type' in df_jobs.columns:
                     df_jobs = df_jobs[df_jobs['job_type'].isin(filter_type)]
                
                if search_term:
                    df_jobs = df_jobs[df_jobs['work_area'].str.contains(search_term, case=False) | df_jobs['company_name'].str.contains(search_term, case=False)]

                for idx, row in df_jobs.iterrows():
                    # Definir cor do badge baseada no tipo
                    badge_color = "#28a745" if row.get('job_type') == 'Estágio' else "#007bff"
                    job_type_label = row.get('job_type', 'Emprego')
                    
                    with st.expander(f"[{job_type_label}] {row['work_area']} - {row['company_name']}"):
                        st.markdown(f"**Tipo:** <span style='background-color:{badge_color}; padding: 2px 6px; border-radius: 4px; color: white;'>{job_type_label}</span>", unsafe_allow_html=True)
                        st.write(f"**Empresa:** {row['company_name']}")
                        st.write(f"**Site:** {row['website_link']}")
                        st.write(f"**Salário:** R$ {row['salary']}")
                        st.write(f"**Local:** {row['address']}")
                        st.write(f"**Descrição/Duração:** {row['duration']}")
                        st.write(f"**Contato:** {row['contact_phone']}")
                        st.write(f"**Status:** {row['status']}")
                        
                        resume_file = st.file_uploader(f"Envie seu Currículo (PDF) para vaga {row['id']}", type=['pdf'], key=f"res_{row['id']}")
                        if st.button(f"Candidatar-se à vaga {row['id']}", key=f"btn_{row['id']}"):
                            if resume_file:
                                if add_application(st.session_state['user_info'][0], row['id'], resume_file.read()):
                                    st.success("Candidatura enviada com sucesso!")
                                else:
                                    st.warning("Você já se candidatou para esta vaga.")
                            else:
                                st.error("Por favor, anexe seu currículo.")
            else:
                st.info("Nenhuma vaga disponível no momento.")
                
        elif menu_option == "📄 Minhas Candidaturas":
            accessible_write("📄 Minhas Candidaturas", 2)
            conn = sqlite3.connect('unis_jobs.db')
            query = f"""
                SELECT j.company_name, j.work_area, a.status, j.salary, a.start_date, a.end_date, a.feedback_comment, a.student_effort, a.performance_score
                FROM applications a
                JOIN jobs j ON a.job_id = j.id
                WHERE a.student_id = {st.session_state['user_info'][0]}
            """
            df_my_apps = pd.read_sql_query(query, conn)
            conn.close()
            
            if not df_my_apps.empty:
                for idx, row in df_my_apps.iterrows():
                    with st.container(border=True):
                         st.subheader(f"{row['work_area']} na {row['company_name']}")
                         st.write(f"**Status:** {row['Status']}")
                         st.write(f"**Salário:** R$ {row['salary']}")
                         
                         # Feedback Section
                         if row['feedback_comment'] or row['performance_score']:
                             st.markdown("---")
                             st.markdown("### 📝 Avaliação da Empresa")
                             if row['performance_score']:
                                 st.write(f"**Nota de Desenvolvimento:** {row['performance_score']}/10 ⭐")
                             if row['student_effort']:
                                 st.write(f"**Esforço e Dedicação:** {row['student_effort']}")
                             if row['feedback_comment']:
                                 st.info(f"**Comentário:** {row['feedback_comment']}")
                         
                         # Timer Logic
                         if row['start_date'] and row['Status'] in ['Aprovado', 'Contratado', 'Encerrado']:
                              try:
                                   # Tenta converter string para data
                                   start = datetime.strptime(str(row['start_date']).split()[0], '%Y-%m-%d').date()
                                   
                                   if row['end_date']:
                                        end = datetime.strptime(str(row['end_date']).split()[0], '%Y-%m-%d').date()
                                        is_active = False
                                   else:
                                        end = datetime.now().date()
                                        is_active = True
                                   
                                   delta = end - start
                                   days = delta.days
                                   
                                   if days < 0: days = 0 # Evitar negativos se data futura
                                   
                                   years = days // 365
                                   months = (days % 365) // 30
                                   d = (days % 365) % 30
                                   
                                   duration_str = ""
                                   if years > 0: duration_str += f"{years} anos, "
                                   if months > 0: duration_str += f"{months} meses e "
                                   duration_str += f"{d} dias"
                                   
                                   if is_active:
                                        st.success(f"⏱️ Tempo de Trabalho: **{duration_str}** (Em andamento)")
                                   else:
                                        st.info(f"⏱️ Tempo Total Trabalhado: **{duration_str}** (Encerrado)")
                                        
                              except Exception as e:
                                   pass # Silencioso se erro na data
            else:
                st.info("Você ainda não se candidatou a nenhuma vaga.")
            
        elif menu_option == "👤 Meu Perfil":
            accessible_write("👤 Meu Perfil", 2)
            user = st.session_state['user_info']
            # user structure: id(0), name(1), ra(2), cpf(3), email(4), password(5), course(6), period(7), city(8), photo(9), disability(10)
            
            tab_view, tab_edit = st.tabs(["👁️ Visualizar", "✏️ Editar"])
            
            with tab_view:
                col_p1, col_p2 = st.columns([1, 2])
                with col_p1:
                     if user[9]: 
                        safe_image_display(user[9], caption="Foto Atual", width=200)
                     else:
                        st.image("https://via.placeholder.com/150", width=150, caption="Sem foto")
                with col_p2:
                     st.markdown(f"### {user[1]}")
                     st.write(f"**RA:** {user[2]}")
                     st.write(f"**Curso:** {user[6]} - {user[7]}º Período")
                     st.write(f"**Email:** {user[4]}")
                     st.write(f"**Cidade:** {user[8]}")
                     st.write(f"**Deficiência:** {user[10]}")

            with tab_edit:
                with st.form("edit_student_profile"):
                    st.subheader("Editar Informações")
                    
                    new_email = st.text_input("Email", value=user[4])
                    new_course = st.text_input("Curso", value=user[6])
                    new_period = st.text_input("Período", value=user[7])
                    new_city = st.text_input("Cidade", value=user[8])
                    
                    dis_options = ["Nenhuma", "Visual", "Auditiva", "Motora", "Mental"]
                    current_dis = user[10] if user[10] in dis_options else "Nenhuma"
                    new_disability = st.selectbox("Deficiência", dis_options, index=dis_options.index(current_dis))
                    
                    new_photo = st.file_uploader("Nova Foto de Perfil (Deixe vazio para manter)", type=['jpg', 'png'])
                    
                    submitted = st.form_submit_button("Salvar Alterações")
                    if submitted:
                        if not is_valid_email(new_email):
                            st.error("Email inválido.")
                        else:
                            photo_blob = new_photo.read() if new_photo else None
                            # Se não enviou nova foto, passa None para a função DB, que deve tratar isso?
                            # Minha função DB update_student_profile trata photo_blob=None como "não atualizar" se eu fiz certo?
                            # Verificando a função DB: if photo_blob: query += ", photo=?" ...
                            # Sim, se photo_blob for None, não atualiza a foto. PERFEITO.
                            
                            if update_student_profile(user[0], new_email, new_course, new_period, new_city, photo_blob, new_disability):
                                st.success("Perfil atualizado! As alterações aparecerão no próximo login.")
                            else:
                                st.error("Erro ao atualizar perfil.")

        elif menu_option == "💬 Chat com Suporte":
            accessible_write("💬 Chat com Suporte", 2)
            st.info("Descreva seu problema abaixo. Um administrador será notificado.")
            
            user_id = st.session_state['user_info'][0]
            role = 'student'
            
            # Display History
            history = get_chat_history(user_id, role)
            if not history:
                # Initial greeting if empty
                st.chat_message("assistant").write("Olá! Sou o assistente virtual. Como posso ajudar?")
            
            for sender, msg, _ in history:
                if sender == 'user':
                    st.chat_message("user").write(msg)
                elif sender == 'admin':
                    st.chat_message("assistant").write(f"👨‍💼 Admin: {msg}")
                else:
                    st.chat_message("assistant").write(f"🤖 Bot: {msg}")
            
            # Input
            if prompt := st.chat_input("Digite sua mensagem..."):
                # Save user message
                send_chat_message(user_id, role, 'user', prompt)
                
                # Bot auto-reply
                send_chat_message(user_id, role, 'bot', "Recebi sua mensagem. O administrador foi notificado e responderá em breve.")
                
                st.rerun()

    # 5. PAINEL EMPRESA
    elif st.session_state['logged_in'] and st.session_state['user_role'] == 'company':
        if menu_option == "➕ Cadastrar Vaga":
            accessible_write("➕ Cadastrar Nova Vaga", 2)
            with st.form("job_form"):
                work_area = st.text_input("Área de Trabalho / Título")
                website = st.text_input("Link do Site da Empresa", value=st.session_state['user_info'][5] if len(st.session_state['user_info']) > 5 else "")
                duration = st.text_input("Tempo de Trabalho / Descrição")
                address = st.text_input("Endereço da Vaga")
                salary = st.number_input("Valor de Salário", min_value=0.0)
                contact = st.text_input("Telefone de Contato", value=st.session_state['user_info'][4])
                job_type = st.selectbox("Tipo de Vaga", ["Emprego", "Estágio", "Trainee", "Jovem Aprendiz"])
                status = st.selectbox("Status", ["Aberta", "Fechada", "Pausada"])
                
                if st.form_submit_button("Publicar Vaga"):
                    add_job(st.session_state['user_info'][0], st.session_state['user_info'][1], 
                            website, work_area, duration, address, salary, contact, status, job_type)
                    st.success("Vaga publicada com sucesso!")
        
        elif menu_option == "📋 Gerenciar Vagas":
            st.header("📋 Minhas Vagas")
            df_jobs = get_jobs(st.session_state['user_info'][0])
            if not df_jobs.empty:
                for idx, row in df_jobs.iterrows():
                    with st.expander(f"📝 {row['work_area']} (ID: {row['id']}) - {row['status']}"):
                        # Tab system for Edit vs View logic if needed, but Form is enough
                        with st.form(key=f"edit_job_{row['id']}"):
                            st.subheader("Editar Vaga")
                            col_e1, col_e2 = st.columns(2)
                            with col_e1:
                                e_area = st.text_input("Área de Atuação", value=row['work_area'])
                                e_salary = st.number_input("Salário", value=float(row['salary']), min_value=0.0)
                                e_address = st.text_input("Local", value=row['address'])
                                e_link = st.text_input("Site", value=row['website_link'])
                            with col_e2:
                                e_duration = st.text_input("Duração", value=row['duration'])
                                e_contact = st.text_input("Contato", value=row['contact_phone'])
                                
                                type_opts = ["Emprego", "Estágio", "Trainee", "Jovem Aprendiz"]
                                curr_type = row['job_type'] if row['job_type'] in type_opts else "Emprego"
                                e_type = st.selectbox("Tipo", type_opts, index=type_opts.index(curr_type))
                                
                                e_desc = st.text_area("Descrição Detalhada", value=row.get('description', '') if row.get('description') else "")
                            
                            if st.form_submit_button("💾 Salvar Alterações"):
                                if update_job(row['id'], e_area, e_salary, e_address, e_duration, e_contact, e_link, e_type, e_desc):
                                    st.success("Vaga atualizada com sucesso!")
                                    st.rerun()
                                else:
                                    st.error("Erro ao atualizar vaga.")
                        
                        st.markdown("---")
                        col_del1, col_del2 = st.columns([4, 1])
                        with col_del2:
                            if st.button(f"🗑️ Excluir", key=f"del_job_{row['id']}"):
                                delete_job(row['id'])
                                st.success("Vaga excluída.")
                                st.rerun()
            else:
                st.info("Nenhuma vaga cadastrada.")

        elif menu_option == "👥 Candidatos":
            accessible_write("👥 Candidatos às Vagas", 2)
            df_apps = get_applications(st.session_state['user_info'][0])
            if not df_apps.empty:
                for idx, row in df_apps.iterrows():
                    with st.expander(f"{row['Aluno']} - {row['Vaga']} ({row['Status']})"):
                        st.write(f"**Email:** {row['Email Aluno']}")
                        st.write(f"**Status Atual:** {row['Status']}")
                        
                        if row['start_date']:
                            st.write(f"**Início:** {row['start_date']}")
                        if row['end_date']:
                             st.write(f"**Término:** {row['end_date']}")

                        if row['resume']:
                            st.download_button("Baixar Currículo", row['resume'], file_name=f"curriculo_{row['Aluno']}.pdf", key=f"dl_{row['ID Candidatura']}")
                        
                        st.divider()
                        st.write("Atualizar Status:")
                        
                        col_s1, col_s2, col_s3 = st.columns(3)
                        with col_s1:
                             # Define index seguro
                             status_opts = ["Pendente", "Aprovado", "Reprovado", "Contratado", "Encerrado"]
                             curr_idx = status_opts.index(row['Status']) if row['Status'] in status_opts else 0
                             new_status = st.selectbox("Novo Status", status_opts, key=f"st_{row['ID Candidatura']}", index=curr_idx)
                        
                        start_d = None
                        end_d = None
                        
                        with col_s2:
                             if new_status in ["Aprovado", "Contratado"]:
                                  # Se já tem data, usa ela, senão hoje
                                  default_start = datetime.strptime(str(row['start_date']).split()[0], '%Y-%m-%d').date() if row['start_date'] else datetime.now().date()
                                  start_d = st.date_input("Data de Início", value=default_start, key=f"sd_{row['ID Candidatura']}")
                             if new_status == "Encerrado":
                                  default_end = datetime.strptime(str(row['end_date']).split()[0], '%Y-%m-%d').date() if row['end_date'] else datetime.now().date()
                                  end_d = st.date_input("Data de Término", value=default_end, key=f"ed_{row['ID Candidatura']}")

                        with col_s3:
                             st.write("") # Spacer
                             st.write("") 
                             if st.button("Salvar Alterações", key=f"btn_up_{row['ID Candidatura']}"):
                                  update_application_status(row['ID Candidatura'], new_status, start_d, end_d)
                                  st.success("Status atualizado!")
                                  st.rerun()
                        
                        # --- Área de Avaliação (Feedback) ---
                        if new_status in ["Contratado", "Encerrado"]:
                            st.markdown("---")
                            st.subheader("📝 Avaliação do Aluno")
                            
                            with st.form(key=f"feedback_form_{row['ID Candidatura']}"):
                                feedback_comment = st.text_area("Comentário sobre o desempenho", value=row['feedback_comment'] if row['feedback_comment'] else "")
                                student_effort = st.text_input("Esforço e Dedicação (Ex: Excelente, Proativo)", value=row['student_effort'] if row['student_effort'] else "")
                                performance_score = st.slider("Nota de Desenvolvimento (0 a 10)", 0, 10, value=int(row['performance_score']) if row['performance_score'] else 5)
                                
                                if st.form_submit_button("Salvar Avaliação"):
                                    # Update using the enhanced update function (assumes function signature updated)
                                    update_application_status(row['ID Candidatura'], new_status, start_d, end_d, feedback_comment, student_effort, performance_score)
                                    st.success("Avaliação registrada com sucesso!")
                                    st.rerun()

            else:
                st.info("Nenhum candidato ainda.")

        elif menu_option == "� Meu Perfil":
            accessible_write("👤 Perfil da Empresa", 2)
            user = st.session_state['user_info']
            
            # Fetch fresh data
            conn = get_db_connection()
            if conn:
                 try:
                     fresh_user = conn.execute("SELECT * FROM companies WHERE id=?", (user[0],)).fetchone()
                     if fresh_user: user = fresh_user
                 except: pass
                 finally: conn.close()
            
            # Schema: id(0), name(1), cnpj(2), address(3), phone(4), email(5), password(6), photo(7), description(8)
            
            tab_view, tab_edit = st.tabs(["👁️ Visualizar", "✏️ Editar"])
            
            with tab_view:
                 col_c1, col_c2 = st.columns([1, 2])
                 with col_c1:
                      if user[7]: 
                           safe_image_display(user[7], width=200)
                      else:
                           st.image("https://via.placeholder.com/150", width=150, caption="Sem Logo")
                 with col_c2:
                      st.markdown(f"### {user[1]}")
                      st.write(f"**CNPJ:** {user[2]}")
                      st.write(f"**Email:** {user[5]}")
                      st.write(f"**Telefone:** {user[4]}")
                      st.write(f"**Endereço:** {user[3]}")
                      if len(user) > 8 and user[8]:
                           st.write(f"**Descrição:** {user[8]}")
            
            with tab_edit:
                 with st.form("edit_company_profile"):
                      new_email = st.text_input("Email", value=user[5])
                      new_address = st.text_input("Endereço", value=user[3])
                      new_phone = st.text_input("Telefone", value=user[4])
                      
                      current_desc = user[8] if len(user) > 8 and user[8] else ""
                      new_desc = st.text_area("Descrição da Empresa", value=current_desc)
                      
                      new_logo = st.file_uploader("Novo Logo (Deixe vazio para manter)", type=['jpg', 'png'])
                      
                      if st.form_submit_button("Salvar Alterações"):
                           logo_blob = new_logo.read() if new_logo else None
                           if update_company_profile(user[0], new_email, new_address, new_phone, new_desc, logo_blob):
                                st.success("Perfil atualizado! As alterações aparecerão no próximo login.")
                           else:
                                st.error("Erro ao atualizar.")

        elif menu_option == "�� Chat com Suporte":
            accessible_write("💬 Chat com Suporte", 2)
            st.info("Descreva seu problema abaixo. Um administrador será notificado.")
            
            user_id = st.session_state['user_info'][0]
            role = 'company'
            
            # Display History
            history = get_chat_history(user_id, role)
            if not history:
                st.chat_message("assistant").write("Olá! Sou o assistente virtual. Como posso ajudar sua empresa?")
            
            for sender, msg, _ in history:
                if sender == 'user':
                    st.chat_message("user").write(msg)
                elif sender == 'admin':
                    st.chat_message("assistant").write(f"👨‍💼 Admin: {msg}")
                else:
                    st.chat_message("assistant").write(f"🤖 Bot: {msg}")
            
            # Input
            if prompt := st.chat_input("Digite sua mensagem..."):
                send_chat_message(user_id, role, 'user', prompt)
                send_chat_message(user_id, role, 'bot', "Recebi sua mensagem. O administrador foi notificado e responderá em breve.")
                st.rerun()

    # 6. PAINEL ADMIN
    elif st.session_state['logged_in'] and st.session_state['user_role'] == 'admin':
        if menu_option == "📊 Visão Geral":
            accessible_write("📊 Dashboard Administrativo", 2)
            
            stats = get_admin_stats()
            
            if stats:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Alunos", stats.get('students', 0))
                col2.metric("Empresas", stats.get('companies', 0))
                col3.metric("Vagas", stats.get('jobs', 0))
                col4.metric("Candidaturas", stats.get('applications', 0))
                
                st.markdown("---")
                
                c1, c2 = st.columns(2)
                
                with c1:
                    st.subheader("Vagas por Tipo")
                    df_jobs_type = stats.get('jobs_by_type', pd.DataFrame())
                    if not df_jobs_type.empty:
                        fig1 = px.pie(df_jobs_type, values='count', names='job_type', 
                                     title='Distribuição de Vagas', 
                                     hole=0.4, # Donut chart looks more modern
                                     color_discrete_sequence=px.colors.sequential.RdBu)
                        fig1.update_traces(textposition='inside', textinfo='percent+label')
                        fig1.update_layout(showlegend=False, 
                                          paper_bgcolor="rgba(0,0,0,0)",
                                          plot_bgcolor="rgba(0,0,0,0)")
                        st.plotly_chart(fig1, use_container_width=True)
                    else:
                        st.info("Sem dados de vagas.")
                        
                with c2:
                    st.subheader("Candidaturas por Status")
                    df_apps_status = stats.get('apps_by_status', pd.DataFrame())
                    if not df_apps_status.empty:
                         fig2 = px.bar(df_apps_status, x='status', y='count', 
                                      title='Status das Candidaturas', 
                                      color='status',
                                      color_discrete_sequence=px.colors.qualitative.Pastel)
                         fig2.update_layout(xaxis_title="Status", yaxis_title="Quantidade",
                                           paper_bgcolor="rgba(0,0,0,0)",
                                           plot_bgcolor="rgba(0,0,0,0)")
                         st.plotly_chart(fig2, use_container_width=True)
                    else:
                        st.info("Sem dados de candidaturas.")
            else:
                st.error("Não foi possível carregar as estatísticas.")
            
        elif menu_option == "📋 Gerenciar Vagas":
            st.header("📋 Todas as Vagas")
            df_jobs = get_jobs()
            st.dataframe(df_jobs)
            st.subheader("Administração de Vagas")
            job_id_del = st.number_input("ID da Vaga para Excluir", min_value=0, step=1)
            if st.button("Excluir Vaga (Admin)"):
                delete_job(job_id_del)
                st.success("Vaga removida pelo administrador.")
                st.rerun()

        elif menu_option == "👥 Gerenciar Usuários":
            accessible_write("👥 Usuários Cadastrados", 2)
            conn = sqlite3.connect('unis_jobs.db')
            st.subheader("Alunos")
            st.dataframe(pd.read_sql_query("SELECT id, name, email, course FROM students", conn))
            st.subheader("Empresas")
            st.dataframe(pd.read_sql_query("SELECT id, name, email, cnpj FROM companies", conn))
            conn.close()

        elif menu_option == "📑 Relatórios":
            accessible_write("📑 Relatórios do Sistema", 2)
            st.write("Gere relatórios completos em PDF com todas as informações do sistema.")
            
            if st.button("Gerar Relatório Completo (PDF)"):
                with st.spinner("Gerando PDF..."):
                    pdf_buffer = generate_full_report_pdf()
                    if pdf_buffer:
                        st.success("Relatório gerado com sucesso!")
                        st.download_button(
                            label="⬇️ Baixar Relatório PDF",
                            data=pdf_buffer,
                            file_name=f"relatorio_unis_jobs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                            mime="application/pdf"
                        )
                    else:
                        st.error("Erro ao gerar relatório.")

        elif menu_option == "Suporte ao Usuário":
            accessible_write("Central de Suporte", 2)
            
            col_list, col_chat = st.columns([1, 2])
            
            with col_list:
                st.subheader("Solicitações")
                users = get_support_users()
                if not users:
                    st.info("Nenhuma solicitação.")
                    selected_user = None
                else:
                    # Create labels with unread indicators
                    user_map = {}
                    user_labels = []
                    for u in users:
                        label = f"{'🔴 ' if u['unread'] > 0 else ''}{u['name']} ({'Aluno' if u['role']=='student' else 'Empresa'})"
                        user_map[label] = u
                        user_labels.append(label)
                    
                    selected_label = st.radio("Selecione um usuário:", user_labels)
                    selected_user = user_map[selected_label]
            
            with col_chat:
                if selected_user:
                    st.subheader(f"Chat com {selected_user['name']}")
                    
                    # Mark as read
                    if selected_user['unread'] > 0:
                        mark_chat_read(selected_user['id'], selected_user['role'])
                    
                    history = get_chat_history(selected_user['id'], selected_user['role'])
                    
                    container = st.container(height=400)
                    with container:
                        for sender, msg, ts in history:
                            if sender == 'user':
                                with st.chat_message("user", avatar="👤"):
                                    st.write(msg)
                                    st.caption(ts)
                            elif sender == 'admin':
                                with st.chat_message("assistant", avatar="🛡️"):
                                    st.write(msg)
                                    st.caption(ts)
                            else:
                                with st.chat_message("assistant", avatar="🤖"):
                                    st.write(msg)
                                    st.caption(ts)
                    
                    if prompt := st.chat_input("Responder usuário..."):
                        send_chat_message(selected_user['id'], selected_user['role'], 'admin', prompt)
                        st.rerun()
                else:
                    st.info("Selecione um usuário para visualizar o chat.")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Sistema de Auto-Recuperação de Erros Críticos
        st.error("🚨 Ocorreu um erro inesperado. O sistema de auto-recuperação registrou o problema.")
        
        # Log do erro para análise
        with open("crash_log.txt", "a") as f:
            f.write(f"{datetime.now()} - {str(e)}\n")
            
        st.error(f"Detalhes técnicos: {e}")
        
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            if st.button("🔄 Tentar Recuperar e Recarregar"):
                st.session_state.clear() # Limpa estado que pode ter causado erro
                st.rerun()
        with col_r2:
            st.info("Se o erro persistir, contate o suporte.")
