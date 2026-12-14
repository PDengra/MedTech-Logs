"""Motor local para analizar registros técnicos de laboratorio."""
import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
MAX_LINES = 50_000
LEVELS = ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL', 'UNKNOWN')
ALIASES = {'WARN': 'WARNING', 'FATAL': 'CRITICAL', 'ERR': 'ERROR'}
PATTERN = re.compile(
    r'^\s*(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'
    r'(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+'
    r'\[?(?P<level>DEBUG|INFO|WARN(?:ING)?|ERR(?:OR)?|CRITICAL|FATAL)\]?'
    r'\s*[:| -]?\s*(?P<msg>.*)$', re.I)
RULES = [
    ('Temperatura', r'overheat|overtemp|temperatur|thermal|cooling|fan fail|ventilador'),
    ('Alimentación', r'power supply|power loss|undervoltage|overvoltage|voltage|alimentaci[oó]n|tensi[oó]n|psu'),
    ('Comunicaciones', r'network|ethernet|socket|connection|disconnect|timeout|comunicaci[oó]n|red\b|conexi[oó]n'),
    ('Almacenamiento', r'disk|storage|ssd|filesystem|no space|disco|almacenamiento'),
    ('Memoria', r'out of memory|\bram\b|memory|memoria'),
    ('Software', r'exception|crash|process|service|software|firmware|application|proceso|servicio'),
    ('Sensores', r'sensor|acquisition|adquisici[oó]n|calibraci[oó]n'),
]
RULES = [(name, re.compile(pattern, re.I)) for name, pattern in RULES]
ISSUES = ('WARNING', 'ERROR', 'CRITICAL')


def normalize_level(value):
    level = str(value).strip().upper()
    level = ALIASES.get(level, level)
    return level if level in LEVELS else 'UNKNOWN'


def normalize_time(value):
    """ISO 8601; conserva zona desconocida como fecha sin offset."""
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00').replace(',', '.'))
        if 'T' not in value and ' ' not in value:
            return None
        if stamp.tzinfo is not None:
            stamp = stamp.astimezone(timezone.utc)
        return stamp.isoformat(timespec='milliseconds')
    except ValueError:
        return None


def classify(message):
    for name, pattern in RULES:
        if pattern.search(message):
            return name
    return 'Otros'


def fingerprint(message):
    """Agrupa variantes numéricas sin borrar códigos alfanuméricos (E104)."""
    text = re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', '<ip>', message.casefold())
    text = re.sub(r'(?<![\w])[-+]?\d+(?:[.,]\d+)?(?![\w])', '<n>', text)
    return ' '.join(text.split())


def parse_line(line, line_no):
    stamp, level, msg = None, 'UNKNOWN', line.strip()
    if msg.startswith('{'):
        try:
            obj = json.loads(msg)
            if isinstance(obj, dict) and 'message' in obj:
                stamp = normalize_time(obj.get('timestamp'))
                level = normalize_level(obj.get('level', 'UNKNOWN'))
                msg = str(obj['message'])
        except (ValueError, TypeError, RecursionError):
            pass
    else:
        match = PATTERN.match(msg)
        if match:
            stamp = normalize_time(match['ts'])
            level = normalize_level(match['level'])
            msg = match['msg']
    return (line_no, stamp, level, classify(msg), msg, fingerprint(msg))


def parse_bytes(raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('Archivo vacío o superior a 5 MiB.')
    if b'\x00' in raw:
        raise ValueError('Formato binario o UTF-16 no admitido.')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('El archivo debe estar codificado en UTF-8.') from exc
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        raise ValueError('El archivo supera 50.000 líneas.')
    result = [parse_line(line, i) for i, line in enumerate(lines, 1) if line.strip()]
    if not result:
        raise ValueError('No hay líneas de registro.')
    return result


@contextmanager
def database(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with database(path) as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY, equipment TEXT NOT NULL,
            filename TEXT NOT NULL, sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            UNIQUE(equipment, sha256)
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL,
            line_no INTEGER NOT NULL, timestamp TEXT, level TEXT NOT NULL,
            category TEXT NOT NULL, message TEXT NOT NULL,
            signature TEXT NOT NULL,
            FOREIGN KEY(import_id) REFERENCES imports(id) ON DELETE CASCADE,
            UNIQUE(import_id, line_no)
        );
        CREATE INDEX IF NOT EXISTS idx_events_level ON events(level);
        CREATE INDEX IF NOT EXISTS idx_events_signature ON events(signature);
        ''')


def ingest(path, equipment, filename, raw):
    equipment = equipment.strip()
    if not equipment or len(equipment) > 80:
        raise ValueError('Introduce un alias de equipo de 1 a 80 caracteres.')
    events = parse_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    filename = Path(filename.replace('\\', '/')).name[:160]
    with database(path) as conn:
        cursor = conn.execute('''INSERT OR IGNORE INTO imports
            (equipment, filename, sha256, imported_at) VALUES (?, ?, ?, ?)''',
            (equipment, filename, digest, datetime.now(timezone.utc).isoformat()))
        if cursor.rowcount == 0:
            return 0
        conn.executemany('''INSERT INTO events
            (import_id, line_no, timestamp, level, category, message, signature)
            VALUES (?, ?, ?, ?, ?, ?, ?)''',
            [(cursor.lastrowid, *event) for event in events])
    return len(events)


def read_events(path):
    with database(path) as conn:
        rows = conn.execute('''SELECT i.equipment, i.filename, e.line_no,
            e.timestamp, e.level, e.category, e.message, e.signature
            FROM events e JOIN imports i ON i.id=e.import_id
            ORDER BY e.id''').fetchall()
    return [dict(row) for row in rows]


def recurrence(rows, threshold=2):
    """Repeticiones por equipo, categoría y mensaje normalizado."""
    groups = Counter((r['equipment'], r['category'], r['signature'])
                     for r in rows if r['level'] in ISSUES)
    return [dict(equipment=k[0], category=k[1], signature=k[2], count=n)
            for k, n in groups.most_common() if n >= threshold]


def clear_db(path):
    with database(path) as conn:
        conn.execute('DELETE FROM imports')


def safe_csv(rows):
    """Evita fórmulas activas al abrir el CSV en hojas de cálculo."""
    if not rows:
        return ''
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        cleaned = {}
        for key, value in row.items():
            if isinstance(value, str) and (value.lstrip().startswith(('=', '+', '-', '@'))
                                          or value.startswith(('\t', '\r', '\n'))):
                value = "'" + value
            cleaned[key] = value
        writer.writerow(cleaned)
    return output.getvalue()
