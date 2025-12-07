import sqlite3
import os
from datetime import datetime

DATABASE = 'synaapz.db'

STATUS_LOOKUPS = """
CREATE TABLE IF NOT EXISTS lkp_status (
    name TEXT PRIMARY KEY NOT NULL,
    sort_order INTEGER
);
"""

STAGE_LOOKUPS = """
CREATE TABLE IF NOT EXISTS lkp_stage (
    name TEXT PRIMARY KEY NOT NULL,
    sort_order INTEGER
);
"""

PRIORITY_LOOKUPS = """
CREATE TABLE IF NOT EXISTS lkp_priority (
    name TEXT PRIMARY KEY NOT NULL,
    sort_order INTEGER
);
"""

ENVIRONMENT_LOOKUPS = """
CREATE TABLE IF NOT EXISTS lkp_environment (
    name TEXT PRIMARY KEY NOT NULL,
    status TEXT
);
"""

CATEGORIES_TABLE = """
CREATE TABLE IF NOT EXISTS categories (
    cat_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    status TEXT
);
"""

SUBCATEGORIES_TABLE = """
CREATE TABLE IF NOT EXISTS subcategories (
    scat_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    status TEXT,
    category_id TEXT,
    FOREIGN KEY (category_id) REFERENCES categories (cat_id)
);
"""

PROJECTS_TABLE = """
CREATE TABLE IF NOT EXISTS projects (
    prj_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT,
    start_date TEXT,
    end_date TEXT
);
"""

COLUMN_SETTINGS_TABLE = """
CREATE TABLE IF NOT EXISTS column_settings (
    column_name TEXT PRIMARY KEY NOT NULL,
    display_name TEXT NOT NULL,
    column_type TEXT NOT NULL,
    is_visible INTEGER NOT NULL DEFAULT 1,
    is_default INTEGER NOT NULL DEFAULT 1,
    is_locked INTEGER NOT NULL DEFAULT 0,
    is_filterable INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0
);
"""

WIKI_GROUPS_TABLE = """
CREATE TABLE IF NOT EXISTS wiki_groups (
    group_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

WIKI_PAGES_TABLE = """
CREATE TABLE IF NOT EXISTS wiki_pages (
    page_id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (group_id) REFERENCES wiki_groups (group_id) ON DELETE CASCADE
);
"""

FAQ_PAGES_TABLE = """
CREATE TABLE IF NOT EXISTS faq_pages (
    page_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

TASKS_TABLE = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    status_name TEXT NOT NULL,
    project_id TEXT,
    category_id TEXT,
    subcategory_id TEXT,
    environment_name TEXT,
    priority_name TEXT,
    stage_name TEXT,
    created_at TEXT NOT NULL,
    due_date TEXT,
    is_archived INTEGER NOT NULL DEFAULT 0,
    archived_at TEXT,
    is_deleted INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT,
    text_col_1 TEXT,
    text_col_2 TEXT,
    text_col_3 TEXT,
    text_col_4 TEXT,
    text_col_5 TEXT,
    text_col_6 TEXT,
    text_col_7 TEXT,
    text_col_8 TEXT,
    text_col_9 TEXT,
    text_col_10 TEXT,
    FOREIGN KEY (project_id) REFERENCES projects (prj_id),
    FOREIGN KEY (category_id) REFERENCES categories (cat_id),
    FOREIGN KEY (subcategory_id) REFERENCES subcategories (scat_id),
    FOREIGN KEY (environment_name) REFERENCES lkp_environment (name),
    FOREIGN KEY (priority_name) REFERENCES lkp_priority (name),
    FOREIGN KEY (status_name) REFERENCES lkp_status (name),
    FOREIGN KEY (stage_name) REFERENCES lkp_stage (name)
);
"""

INITIAL_STATUS = [
    # No default data - user will add their own
]

INITIAL_PRIORITY = [
    # No default data - user will add their own
]

INITIAL_STAGE = [
    # No default data - user will add their own
]

INITIAL_ENVIRONMENT = [
    # No default data - user will add their own
]

INITIAL_CATEGORIES = [
    # No default data - user will add their own
]

INITIAL_PROJECTS = [
    # No default data - user will add their own
]

INITIAL_SUBCATEGORIES = [
    # No default data - user will add their own
]

INITIAL_COLUMN_SETTINGS = [
    # Primary (always visible, locked)
    ('id', 'Task ID', 'number', 1, 1, 1, 0, 0),
    ('title', 'Task Name', 'text', 1, 1, 1, 0, 1),
    ('status_name', 'Status', 'lookup_status', 1, 1, 1, 1, 2),
    
    # Task Content (all visible by default)
    ('text_col_10', 'Task Description', 'text', 1, 1, 0, 0, 3),
    ('text_col_9', 'Comments', 'text', 1, 1, 0, 0, 4),
    ('text_col_7', 'URL', 'text', 1, 1, 0, 0, 5),
    ('text_col_6', 'File', 'text', 1, 1, 0, 0, 6),
    
    # Task Category (all visible except Category)
    ('text_col_8', 'Task Group', 'text', 1, 1, 0, 0, 7),
    ('project_id', 'Task Project', 'lookup_projects', 1, 1, 0, 1, 8),
    ('subcategory_id', 'Sub-Category', 'lookup_subcategories', 1, 1, 0, 1, 9),
    ('category_id', 'Category', 'lookup_categories', 0, 1, 0, 1, 10),
    
    # Task Data (only Priority and Assigned To visible by default)
    ('priority_name', 'Priority', 'lookup_priority', 1, 1, 0, 1, 11),
    ('text_col_2', 'Assigned To', 'text', 1, 1, 0, 0, 12),
    ('stage_name', 'Stage', 'lookup_stage', 0, 1, 0, 1, 13),
    ('environment_name', 'Environment', 'lookup_environment', 0, 1, 0, 1, 14),
    ('text_col_1', 'Service/Component', 'text', 0, 1, 0, 0, 15),
    ('due_date', 'Due Date', 'date', 0, 1, 0, 0, 16),
    ('created_at', 'Created Date', 'date', 0, 1, 0, 0, 17),
    ('text_col_3', 'Stakeholders', 'text', 0, 0, 0, 0, 18),
    ('text_col_4', 'Dependencies', 'text', 0, 0, 0, 0, 19),
    ('text_col_5', 'Blocked By', 'text', 0, 0, 0, 0, 20),
]

def init_db():
    conn = None
    try:
        db_exists = os.path.exists(DATABASE)
        
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        def insert_data_if_empty(table_name, data, columns):
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            count = cursor.fetchone()[0]
            
            if count == 0:
                print(f"Inserting initial data into {table_name}...")
                placeholders = ', '.join(['?'] * len(columns))
                sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
                cursor.executemany(sql, data)

        cursor.execute(STATUS_LOOKUPS)
        cursor.execute(STAGE_LOOKUPS)
        cursor.execute(PRIORITY_LOOKUPS)
        cursor.execute(ENVIRONMENT_LOOKUPS)
        cursor.execute(CATEGORIES_TABLE)
        cursor.execute(PROJECTS_TABLE)
        cursor.execute(SUBCATEGORIES_TABLE)
        cursor.execute(COLUMN_SETTINGS_TABLE)
        cursor.execute(TASKS_TABLE)
        cursor.execute(WIKI_GROUPS_TABLE)
        cursor.execute(WIKI_PAGES_TABLE)
        cursor.execute(FAQ_PAGES_TABLE)

        insert_data_if_empty('lkp_status', INITIAL_STATUS, ['name', 'sort_order'])
        insert_data_if_empty('lkp_priority', INITIAL_PRIORITY, ['name', 'sort_order'])
        insert_data_if_empty('lkp_stage', INITIAL_STAGE, ['name', 'sort_order'])
        insert_data_if_empty('lkp_environment', INITIAL_ENVIRONMENT, ['name', 'status'])
        insert_data_if_empty('categories', INITIAL_CATEGORIES, ['cat_id', 'name', 'status'])
        insert_data_if_empty('projects', INITIAL_PROJECTS, ['prj_id', 'name', 'description', 'status', 'start_date', 'end_date'])
        insert_data_if_empty('subcategories', INITIAL_SUBCATEGORIES, ['scat_id', 'name', 'status', 'category_id'])
        insert_data_if_empty('column_settings', INITIAL_COLUMN_SETTINGS, 
                           ['column_name', 'display_name', 'column_type', 'is_visible', 'is_default', 'is_locked', 'is_filterable', 'sort_order'])

        conn.commit()
        
        if not db_exists:
            print("✅ Database initialized successfully!")
        else:
            print("✅ Database schema verified.")
            
        conn.close()
        
    except sqlite3.Error as e:
        print(f"❌ Database error: {e}")
        if conn:
            conn.rollback()
            conn.close()
        raise

if __name__ == '__main__':
    init_db()
