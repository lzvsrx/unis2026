import streamlit as st
import sqlite3
import hashlib
import pandas as pd
from datetime import datetime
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

# -----------------------------------------------------------------------------
# 2. UTILS & ACCESSIBILITY
# -----------------------------------------------------------------------------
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

def init_db():
    conn = get_db_connection()
    if not conn: return
    try:
        c = conn.cursor()
        
        # Tabela Alunos
        c.execute('''CREATE TABLE IF NOT EXISTS students (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT,
                        ra TEXT UNIQUE,
                        cpf TEXT UNIQUE,
                        email TEXT UNIQUE,
                        password TEXT,
                        course TEXT,
                        period TEXT,
                        city TEXT,
                        photo BLOB
                    )''')
        
        # Tabela Empresas
        c.execute('''CREATE TABLE IF NOT EXISTS companies (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT,
                        cnpj TEXT UNIQUE,
                        address TEXT,
                        phone TEXT,
                        email TEXT UNIQUE,
                        password TEXT,
                        photo BLOB
                    )''')
        
        # Tabela Vagas
        c.execute('''CREATE TABLE IF NOT EXISTS jobs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        company_id INTEGER,
                        company_name TEXT,
                        website_link TEXT,
                        work_area TEXT,
                        duration TEXT,
                        address TEXT,
                        salary REAL,
                        contact_phone TEXT,
                        status TEXT,
                        job_type TEXT DEFAULT 'Emprego',
                        FOREIGN KEY(company_id) REFERENCES companies(id)
                    )''')
        
        # Tabela Candidaturas
        c.execute('''CREATE TABLE IF NOT EXISTS applications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        student_id INTEGER,
                        job_id INTEGER,
                        resume BLOB,
                        status TEXT,
                        FOREIGN KEY(student_id) REFERENCES students(id),
                        FOREIGN KEY(job_id) REFERENCES jobs(id)
                    )''')
                    
        # Tabela Admin
        c.execute('''CREATE TABLE IF NOT EXISTS admins (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE,
                        password TEXT
                    )''')
        
        # Criar admin padrão se não existir
        c.execute("SELECT * FROM admins WHERE username = 'admin'")
        if not c.fetchone():
            admin_pass = hashlib.sha256("admin123".encode()).hexdigest()
            c.execute("INSERT INTO admins (username, password) VALUES (?, ?)", ('admin', admin_pass))
        
        # Tabela Chat de Suporte
        c.execute('''CREATE TABLE IF NOT EXISTS support_chats (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER,
                        user_role TEXT,
                        sender TEXT,
                        message TEXT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        read_by_admin BOOLEAN DEFAULT 0
                    )''')
            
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

def add_student(name, ra, cpf, email, password, course, period, city, photo):
    conn = get_db_connection()
    if not conn: return False
    try:
        c = conn.cursor()
        c.execute('INSERT INTO students (name, ra, cpf, email, password, course, period, city, photo) VALUES (?,?,?,?,?,?,?,?,?)',
                  (name, ra, cpf, email, make_hashes(password), course, period, city, photo))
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
                   j.work_area as 'Vaga', j.company_name as 'Empresa', a.status as 'Status', a.resume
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
# 12. MAIN APPLICATION
# -----------------------------------------------------------------------------
def main():
    init_db()
    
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
            menu_option = st.radio("Navegação", ["🔐 Login", "🎓 Cadastro Aluno", "🏢 Cadastro Empresa", "🛡️ Cadastro Admin"])
        else:
            st.write(f"Bem-vindo(a), {st.session_state['user_info'][1] if st.session_state['user_role'] != 'admin' else 'Administrador'}!")
            if st.session_state['user_role'] == 'student':
                menu_option = st.radio("Painel Aluno", ["🎓 Vagas Disponíveis", "📄 Minhas Candidaturas", "👤 Meu Perfil", "💬 Chat com Suporte"])
            elif st.session_state['user_role'] == 'company':
                menu_option = st.radio("Painel Empresa", ["➕ Cadastrar Vaga", "📋 Gerenciar Vagas", "👥 Candidatos", "💬 Chat com Suporte"])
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
                menu_option = st.radio("Painel Admin", ["📊 Visão Geral", "📋 Gerenciar Vagas", "👥 Gerenciar Usuários", "📑 Relatórios", support_label])
                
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
        
        tab1, tab2, tab3 = st.tabs(["🎓 Aluno", "🏢 Empresa", "🛡️ Administrador"])
        
        with tab1:
            email = st.text_input("Email do Aluno")
            password = st.text_input("Senha", type="password", key="pass_student")
            if st.button("Entrar como Aluno"):
                user = login_user(email, password, 'students')
                if user:
                    st.session_state['logged_in'] = True
                    st.session_state['user_role'] = 'student'
                    st.session_state['user_info'] = user[0]
                    st.rerun()
                else:
                    st.error("Email ou senha incorretos")

        with tab2:
            email = st.text_input("Email da Empresa")
            password = st.text_input("Senha", type="password", key="pass_company")
            if st.button("Entrar como Empresa"):
                user = login_user(email, password, 'companies')
                if user:
                    st.session_state['logged_in'] = True
                    st.session_state['user_role'] = 'company'
                    st.session_state['user_info'] = user[0]
                    st.rerun()
                else:
                    st.error("Email ou senha incorretos")
                    
        with tab3:
            username = st.text_input("Usuário Admin")
            password = st.text_input("Senha", type="password", key="pass_admin")
            if st.button("Entrar como Admin"):
                user = login_user(username, password, 'admins', email_col='username')
                if user:
                    st.session_state['logged_in'] = True
                    st.session_state['user_role'] = 'admin'
                    st.session_state['user_info'] = user[0]
                    st.rerun()
                else:
                    st.error("Credenciais inválidas")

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
            
            photo_file = st.file_uploader("Foto de Perfil", type=['jpg', 'png', 'jpeg'])
            
            submitted = st.form_submit_button("Cadastrar")
            if submitted:
                if name and email and password and ra:
                    if not is_valid_email(email):
                        st.error("Formato de email inválido.")
                    else:
                        photo_blob = photo_file.read() if photo_file else None
                        if add_student(name, ra, cpf, email, password, course, period, city, photo_blob):
                            st.success("Aluno cadastrado com sucesso! Faça login.")
                        else:
                            st.error("Erro ao cadastrar. Verifique se RA, CPF ou Email já existem.")
                else:
                    st.warning("Preencha os campos obrigatórios.")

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
                if name and email and password and cnpj:
                    if not is_valid_email(email):
                        st.error("Formato de email inválido.")
                    else:
                        photo_blob = photo_file.read() if photo_file else None
                        if add_company(name, cnpj, address, phone, email, password, photo_blob):
                            st.success("Empresa cadastrada com sucesso! Faça login.")
                        else:
                            st.error("Erro ao cadastrar. Verifique se CNPJ ou Email já existem.")
                else:
                    st.warning("Preencha os campos obrigatórios.")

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
                if username and password:
                    if password == confirm_password:
                        if add_admin(username, password):
                            st.success("Administrador cadastrado com sucesso! Faça login.")
                        else:
                            st.error("Erro ao cadastrar. Usuário já existe.")
                    else:
                        st.error("As senhas não coincidem.")
                else:
                    st.warning("Preencha todos os campos.")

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
                SELECT j.company_name, j.work_area, a.status, j.salary
                FROM applications a
                JOIN jobs j ON a.job_id = j.id
                WHERE a.student_id = {st.session_state['user_info'][0]}
            """
            df_my_apps = pd.read_sql_query(query, conn)
            conn.close()
            st.dataframe(df_my_apps)
            
        elif menu_option == "👤 Meu Perfil":
            accessible_write("👤 Meu Perfil", 2)
            user = st.session_state['user_info']
            st.write(f"**Nome:** {user[1]}")
            st.write(f"**RA:** {user[2]}")
            st.write(f"**Curso:** {user[6]}")
            if user[9]: # Photo
                safe_image_display(user[9], caption="Foto de Perfil", width=200)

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
                st.dataframe(df_jobs)
                st.subheader("Excluir Vaga")
                job_to_delete = st.selectbox("Selecione o ID da vaga para excluir", df_jobs['id'].tolist())
                if st.button("Excluir Vaga Selecionada"):
                    delete_job(job_to_delete)
                    st.success("Vaga excluída.")
                    st.rerun()
            else:
                st.info("Nenhuma vaga cadastrada.")

        elif menu_option == "👥 Candidatos":
            accessible_write("👥 Candidatos às Vagas", 2)
            df_apps = get_applications(st.session_state['user_info'][0])
            if not df_apps.empty:
                for idx, row in df_apps.iterrows():
                    with st.expander(f"{row['Aluno']} - {row['Vaga']}"):
                        st.write(f"**Email:** {row['Email Aluno']}")
                        st.write(f"**Status:** {row['Status']}")
                        if row['resume']:
                            st.download_button("Baixar Currículo", row['resume'], file_name=f"curriculo_{row['Aluno']}.pdf")
            else:
                st.info("Nenhum candidato ainda.")

        elif menu_option == "💬 Chat com Suporte":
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
            conn = sqlite3.connect('unis_jobs.db')
            n_students = pd.read_sql_query("SELECT count(*) as c FROM students", conn)['c'][0]
            n_companies = pd.read_sql_query("SELECT count(*) as c FROM companies", conn)['c'][0]
            n_jobs = pd.read_sql_query("SELECT count(*) as c FROM jobs", conn)['c'][0]
            conn.close()
            
            col1, col2, col3 = st.columns(3)
            col1.metric("Alunos", n_students)
            col2.metric("Empresas", n_companies)
            col3.metric("Vagas", n_jobs)
            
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
        st.error("Ocorreu um erro inesperado na aplicação.")
        st.error(f"Detalhes do erro: {e}")
