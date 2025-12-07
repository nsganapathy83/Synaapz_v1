from flask import Flask, render_template, jsonify, request
import sqlite3
from database import DATABASE, init_db
import datetime
import time
import os

# --- 1. App Initialization ---

app = Flask(__name__, static_folder='static', template_folder='templates')

# Function to easily get a database connection
def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    # Set row_factory to sqlite3.Row for dictionary-like access to columns
    conn.row_factory = sqlite3.Row
    return conn

# Helper function to execute and commit SQL (Used for C, U, D)
def execute_crud_sql(sql, params):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params)
        conn.commit()
        conn.close()
        return True
    except sqlite3.Error as e:
        print(f"Database CRUD Error: {e}")
        conn.close()
        return False

# --- 2. Database Initialization on Startup ---

with app.app_context():
    # CRITICAL FIX: Only initialize if DB doesn't exist
    if not os.path.exists(DATABASE):
        init_db()
    else:
        # Verify schema even if DB exists
        init_db()


# --- 3. API Routes ---

# A. Frontend Route: Serves the main HTML file
@app.route('/')
def index():
    """Serves the main application shell (index.html)."""
    return render_template('index.html')


# B. API Route: Fetches all required lookup data for dropdowns
@app.route('/api/lookups', methods=['GET'])
def get_all_lookups():
    """Returns a JSON object containing all static lookup tables."""
    data = {}
    conn = get_db_connection()
    cursor = conn.cursor()

    tables = [
        'lkp_status', 'lkp_stage', 'lkp_priority', 'lkp_environment', 
        'categories', 'projects', 'subcategories'
    ]

    for table in tables:
        try:
            cursor.execute(f"SELECT * FROM {table}")
            rows = [dict(row) for row in cursor.fetchall()]
            data[table] = rows
        except sqlite3.Error as e:
            print(f"Error fetching data from table {table}: {e}")
            data[table] = []

    conn.close()
    return jsonify(data)


# C. API Route: Fetches subcategories filtered by category (required for dynamic dropdowns)
@app.route('/api/subcategories/<category_id>', methods=['GET'])
def get_subcategories_by_category(category_id):
    """Returns subcategories linked to the given category ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT scat_id, name, status FROM subcategories WHERE category_id = ?", 
        (category_id,)
    )
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(subcategories=rows)


# D. API Route: Get Task Table Column Settings (ADMIN)
@app.route('/api/admin/columns', methods=['GET'])
def get_column_settings():
    """Returns the current visibility, type, and default settings for Task table columns."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Fetch all relevant column setting fields including is_locked and is_filterable
    sql = "SELECT column_name, display_name, column_type, is_visible, is_default, is_locked, is_filterable, sort_order FROM column_settings ORDER BY sort_order"
    cursor.execute(sql)
    
    columns = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(columns)


# E. API Route: Save Task Table Column Settings (ADMIN)
@app.route('/api/admin/columns', methods=['POST'])
def save_column_settings():
    """Updates the display_name, visibility, filterable status, and sort_order for columns."""
    if not request.json:
        return jsonify({"error": "Invalid request: JSON data required"}), 400
    
    updated_columns = request.json
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # First, count how many columns are marked as filterable
        filterable_count = sum(1 for col in updated_columns if col.get('is_filterable') == 1)
        if filterable_count > 5:
            return jsonify({"error": "Cannot have more than 5 filterable columns"}), 400
        
        for item in updated_columns:
            # Check if column is locked - locked columns cannot change visibility
            if item.get('is_locked') == 1:
                # Only update display_name, is_filterable, and sort_order for locked columns
                sql = """
                UPDATE column_settings 
                SET sort_order = ?, display_name = ?, is_filterable = ? 
                WHERE column_name = ?
                """
                cursor.execute(sql, (
                    item['sort_order'], 
                    item['display_name'],
                    item.get('is_filterable', 0),
                    item['column_name']
                ))
            else:
                # Update all editable fields for non-locked columns
                sql = """
                UPDATE column_settings 
                SET is_visible = ?, sort_order = ?, display_name = ?, is_filterable = ? 
                WHERE column_name = ?
                """
                cursor.execute(sql, (
                    item['is_visible'], 
                    item['sort_order'], 
                    item['display_name'],
                    item.get('is_filterable', 0),
                    item['column_name']
                ))
        
        conn.commit()
        conn.close()
        return jsonify({"message": "Column settings updated successfully"}), 200

    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": f"Database error during update: {e}"}), 500

# F. API Route: Add a new generic column (ADMIN)
@app.route('/api/admin/columns/add', methods=['POST'])
def add_new_column():
    """Adds a new user-defined column using the next available generic text_col_X slot."""
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # 1. Find the next available generic text_col_X
        # Note: We check columns that are marked as NOT default (is_default = 0)
        cursor.execute("SELECT column_name, is_visible FROM column_settings WHERE column_name LIKE 'text_col_%' AND is_default = 0 ORDER BY sort_order")
        
        existing_generic_cols = [dict(row) for row in cursor.fetchall()]
        
        available_col = None
        for i in range(1, 11): # Check text_col_1 through text_col_10
            col_name_i = f'text_col_{i}'
            
            # Check if this column name exists in settings
            existing_col = next((c for c in existing_generic_cols if c['column_name'] == col_name_i), None)

            if existing_col:
                # If it exists but is currently not visible (was "deleted"), reuse it
                if existing_col['is_visible'] == 0:
                    available_col = col_name_i
                    break
            else:
                # If it doesn't exist at all, this is the first available slot
                available_col = col_name_i
                break
        
        if not available_col:
            return jsonify({"error": "All 10 generic columns are currently in use."}), 400

        # 2. Get the next sort order
        cursor.execute("SELECT MAX(sort_order) FROM column_settings")
        max_sort_order = cursor.fetchone()[0] or 0
        new_sort_order = max_sort_order + 1

        # 3. Insert or Update the column setting
        new_display_name = request.json.get('display_name', f'Custom Field {available_col.split("_")[-1]}')
        
        if existing_col:
            # Update (reactivate) existing generic column
            sql = """
            UPDATE column_settings 
            SET display_name = ?, is_visible = 1, sort_order = ?
            WHERE column_name = ?
            """
            cursor.execute(sql, (new_display_name, new_sort_order, available_col))
        else:
            # Insert new generic column
            sql = """
            INSERT INTO column_settings 
            (column_name, display_name, column_type, is_visible, is_default, is_locked, is_filterable, sort_order) 
            VALUES (?, ?, ?, 1, 0, 0, 0, ?)
            """
            cursor.execute(sql, (available_col, new_display_name, 'text', new_sort_order))

        conn.commit()
        conn.close()
        return jsonify({
            "message": "Column added successfully", 
            "column_name": available_col, 
            "display_name": new_display_name
        }), 201

    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# G. API Route: Delete/Hide a column (ADMIN)
@app.route('/api/admin/columns/delete/<column_name>', methods=['DELETE'])
def delete_column(column_name):
    """Deletes a user-defined column by setting its visibility to 0 and resetting its name."""
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Check if it's a locked column - locked columns cannot be deleted
        cursor.execute("SELECT is_default, is_locked FROM column_settings WHERE column_name = ?", (column_name,))
        result = cursor.fetchone()
        
        if not result:
            return jsonify({"error": "Column not found."}), 404
        
        is_default = result['is_default']
        is_locked = result['is_locked']

        if is_locked == 1:
            return jsonify({"error": "Cannot delete locked columns (Task ID, Task Name, Status)."}), 403

        if is_default == 1:
            # For default columns (not locked), we only set is_visible to 0
            sql = "UPDATE column_settings SET is_visible = 0 WHERE column_name = ?"
            cursor.execute(sql, (column_name,))
            message = "Default column hidden successfully."
        else:
            # For user-added columns, we set is_visible to 0 and reset the display name.
            # We don't physically delete the row to save the text_col_X slot.
            new_display_name = f'Custom Field {column_name.split("_")[-1]}'
            sql = "UPDATE column_settings SET is_visible = 0, display_name = ? WHERE column_name = ?"
            cursor.execute(sql, (new_display_name, column_name))
            message = "User-defined column deleted (hidden) successfully."
            
        conn.commit()
        conn.close()
        return jsonify({"message": message}), 200

    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": str(e)}), 500

@app.route('/api/admin/projects', methods=['POST'])
def create_project():
    """Create a new project"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        data = request.get_json()
        
        # Auto-generate project ID if not provided or empty
        prj_id = data.get('prj_id', '').strip()
        if not prj_id:
            # Generate ID from name: "My Project" -> "prj-my-project"
            name = data.get('name', '').strip()
            if not name:
                return jsonify({"error": "Project name is required"}), 400
            
            # Create base ID from name
            base_id = 'prj-' + name.lower().replace(' ', '-').replace('_', '-')
            # Remove any special characters except hyphens
            base_id = ''.join(c for c in base_id if c.isalnum() or c == '-')
            
            # Check if this ID exists, if so, add number suffix
            prj_id = base_id
            counter = 1
            while True:
                cursor.execute("SELECT COUNT(*) FROM projects WHERE prj_id = ?", (prj_id,))
                if cursor.fetchone()[0] == 0:
                    break
                prj_id = f"{base_id}-{counter}"
                counter += 1
        else:
            # Validate provided ID doesn't have spaces
            if ' ' in prj_id:
                return jsonify({"error": "Project ID cannot contain spaces"}), 400
            
            # Check if ID already exists
            cursor.execute("SELECT COUNT(*) FROM projects WHERE prj_id = ?", (prj_id,))
            if cursor.fetchone()[0] > 0:
                return jsonify({"error": "Project ID already exists"}), 400
        
        # Get other fields
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        status = data.get('status', 'Active')
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        
        if not name:
            return jsonify({"error": "Project name is required"}), 400
        
        # Insert project
        cursor.execute("""
            INSERT INTO projects (prj_id, name, description, status, start_date, end_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (prj_id, name, description, status, start_date, end_date))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            "message": "Project created successfully",
            "prj_id": prj_id,
            "name": name
        }), 201
        
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": str(e)}), 500
        return jsonify({"error": f"Database error during deletion: {e}"}), 500


# ========================================================================
#                        TASK CRUD API ROUTES
# ========================================================================

# 1. GET all tasks
@app.route('/api/tasks', methods=['GET'])
def get_all_tasks():
    """Returns all tasks (non-archived, non-deleted by default) with all their fields."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Get filter parameters (optional)
        include_archived = request.args.get('include_archived', 'false').lower() == 'true'
        include_deleted = request.args.get('include_deleted', 'false').lower() == 'true'
        
        # Query the tasks table directly
        if include_archived and include_deleted:
            sql = "SELECT * FROM tasks ORDER BY created_at DESC"
        elif include_deleted:
            sql = "SELECT * FROM tasks WHERE is_deleted = 1 ORDER BY created_at DESC"
        elif include_archived:
            sql = "SELECT * FROM tasks WHERE is_archived = 1 AND is_deleted = 0 ORDER BY created_at DESC"
        else:
            sql = "SELECT * FROM tasks WHERE is_archived = 0 AND is_deleted = 0 ORDER BY created_at DESC"
        
        cursor.execute(sql)
        tasks = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return jsonify(tasks), 200
        
    except sqlite3.Error as e:
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# 2. GET a single task by ID
@app.route('/api/tasks/<int:task_id>', methods=['GET'])
def get_task(task_id):
    """Returns a single task by its ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        task = cursor.fetchone()
        conn.close()
        
        if task:
            return jsonify(dict(task)), 200
        else:
            return jsonify({"error": "Task not found"}), 404
            
    except sqlite3.Error as e:
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# 3. CREATE a new task
@app.route('/api/tasks', methods=['POST'])
def create_task():
    """Creates a new task. Requires at minimum: title and status_name."""
    if not request.json:
        return jsonify({"error": "Invalid request: JSON data required"}), 400
    
    data = request.json
    
    # Validate required fields
    if 'title' not in data or not data['title'].strip():
        return jsonify({"error": "Title is required"}), 400
    
    if 'status_name' not in data or not data['status_name'].strip():
        return jsonify({"error": "Status is required"}), 400
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Build the INSERT statement dynamically based on provided fields
        # Always include created_at
        fields = ['title', 'status_name', 'created_at']
        values = [data['title'], data['status_name'], datetime.datetime.now().isoformat()]
        
        # Optional fields that might be provided
        optional_fields = [
            'project_id', 'category_id', 'subcategory_id', 'environment_name',
            'priority_name', 'stage_name', 'due_date', 'is_archived',
            'text_col_1', 'text_col_2', 'text_col_3', 'text_col_4', 'text_col_5',
            'text_col_6', 'text_col_7', 'text_col_8', 'text_col_9', 'text_col_10'
        ]
        
        for field in optional_fields:
            if field in data and data[field] is not None:
                fields.append(field)
                values.append(data[field])
        
        # Construct SQL
        placeholders = ', '.join(['?'] * len(fields))
        sql = f"INSERT INTO tasks ({', '.join(fields)}) VALUES ({placeholders})"
        
        cursor.execute(sql, values)
        task_id = cursor.lastrowid
        
        conn.commit()
        conn.close()
        
        return jsonify({
            "message": "Task created successfully",
            "task_id": task_id
        }), 201
        
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# 4. UPDATE an existing task
@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def update_task(task_id):
    """Updates an existing task. Only updates fields that are provided in the request."""
    if not request.json:
        return jsonify({"error": "Invalid request: JSON data required"}), 400
    
    data = request.json
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # First check if task exists
        cursor.execute("SELECT id FROM tasks WHERE id = ?", (task_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Task not found"}), 404
        
        # Build UPDATE statement dynamically
        updatable_fields = [
            'title', 'status_name', 'project_id', 'category_id', 'subcategory_id',
            'environment_name', 'priority_name', 'stage_name', 'due_date', 'is_archived', 'is_deleted',
            'text_col_1', 'text_col_2', 'text_col_3', 'text_col_4', 'text_col_5',
            'text_col_6', 'text_col_7', 'text_col_8', 'text_col_9', 'text_col_10'
        ]
        
        update_fields = []
        update_values = []
        
        for field in updatable_fields:
            if field in data:
                update_fields.append(f"{field} = ?")
                update_values.append(data[field])
        
        # Auto-set timestamps
        from datetime import datetime
        if 'is_archived' in data and data['is_archived'] == 1:
            update_fields.append("archived_at = ?")
            update_values.append(datetime.now().isoformat())
        elif 'is_archived' in data and data['is_archived'] == 0:
            update_fields.append("archived_at = ?")
            update_values.append(None)
            
        if 'is_deleted' in data and data['is_deleted'] == 1:
            update_fields.append("deleted_at = ?")
            update_values.append(datetime.now().isoformat())
        elif 'is_deleted' in data and data['is_deleted'] == 0:
            update_fields.append("deleted_at = ?")
            update_values.append(None)
        
        if not update_fields:
            conn.close()
            return jsonify({"error": "No valid fields to update"}), 400
        
        # Add task_id to the end for the WHERE clause
        update_values.append(task_id)
        
        sql = f"UPDATE tasks SET {', '.join(update_fields)} WHERE id = ?"
        cursor.execute(sql, update_values)
        
        conn.commit()
        conn.close()
        
        return jsonify({"message": "Task updated successfully"}), 200
        
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# 5. DELETE a task (soft delete by default, hard delete optional)
@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def delete_task(task_id):
    """Deletes a task. By default, soft delete (move to trash). Use ?hard=true for permanent deletion."""
    hard_delete = request.args.get('hard', 'false').lower() == 'true'
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Check if task exists
        cursor.execute("SELECT id FROM tasks WHERE id = ?", (task_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Task not found"}), 404
        
        if hard_delete:
            # Permanent deletion
            cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            message = "Task permanently deleted"
        else:
            # Soft delete (move to trash)
            cursor.execute("UPDATE tasks SET is_deleted = 1 WHERE id = ?", (task_id,))
            message = "Task moved to trash successfully"
        
        conn.commit()
        conn.close()
        
        return jsonify({"message": message}), 200
        
    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# ========================================================================
#                    LOOKUP TABLE CRUD APIs - ADMIN
# ========================================================================

ALLOWED_LOOKUP_TABLES = ['categories', 'projects', 'lkp_status', 'lkp_priority', 'lkp_environment', 'subcategories', 'lkp_stage']

# 1. READ (Get all items in a lookup table)
@app.route('/api/data_model/<table_name>', methods=['GET'])
def get_lookup_data(table_name):
    if table_name not in ALLOWED_LOOKUP_TABLES:
        return jsonify({"error": "Invalid lookup table name"}), 400

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        # For subcategories, we join to get the parent category name for display
        if table_name == 'subcategories':
            sql = """
            SELECT 
                s.scat_id, s.name, s.status, s.category_id, c.name AS category_name
            FROM subcategories s
            JOIN categories c ON s.category_id = c.cat_id
            ORDER BY s.name
            """
        elif table_name in ['lkp_status', 'lkp_priority', 'lkp_stage']:
            sql = f"SELECT * FROM {table_name} ORDER BY sort_order"
        else:
            sql = f"SELECT * FROM {table_name} ORDER BY name"
            
        cursor.execute(sql)
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return jsonify(rows)
    except sqlite3.Error as e:
        conn.close()
        return jsonify({"error": f"Database error: {e}"}), 500


# 2. CREATE (Add a new item to a lookup table)
@app.route('/api/data_model/<table_name>', methods=['POST'])
def create_lookup_item(table_name):
    if table_name not in ALLOWED_LOOKUP_TABLES or 'name' not in request.json:
        return jsonify({"error": "Invalid request or missing name field"}), 400
    
    name = request.json.get('name')
    status = request.json.get('status', 'Active')
    sort_order = request.json.get('sort_order', 99)
    category_id = request.json.get('category_id') # For subcategories

    if table_name == 'categories':
        item_id = name.lower().replace(' ', '-').replace('/', '').replace('.', '')[:10]
        sql = "INSERT INTO categories (cat_id, name, status) VALUES (?, ?, ?)"
        if execute_crud_sql(sql, (item_id, name, status)):
            return jsonify({"message": f"{table_name} created", "cat_id": item_id}), 201
    
    elif table_name == 'projects':
        item_id = name.lower().replace(' ', '-').replace('/', '').replace('.', '')[:10]
        sql = "INSERT INTO projects (prj_id, name, status) VALUES (?, ?, ?)"
        if execute_crud_sql(sql, (item_id, name, status)):
            return jsonify({"message": f"{table_name} created", "prj_id": item_id}), 201
    
    elif table_name == 'subcategories' and category_id:
        item_id = name.lower().replace(' ', '-').replace('/', '').replace('.', '')[:10]
        sql = "INSERT INTO subcategories (scat_id, name, status, category_id) VALUES (?, ?, ?, ?)"
        if execute_crud_sql(sql, (item_id, name, status, category_id)):
            return jsonify({"message": f"{table_name} created", "scat_id": item_id}), 201

    elif table_name in ['lkp_environment']:
         sql = f"INSERT INTO {table_name} (name, status) VALUES (?, ?)"
         if execute_crud_sql(sql, (name, status)):
            return jsonify({"message": f"{table_name} created"}), 201
            
    elif table_name in ['lkp_status', 'lkp_priority', 'lkp_stage']:
         sql = f"INSERT INTO {table_name} (name, sort_order) VALUES (?, ?)"
         if execute_crud_sql(sql, (name, sort_order)):
            return jsonify({"message": f"{table_name} created"}), 201

    return jsonify({"error": "Failed to create item or missing required fields"}), 500


# 3. UPDATE (Edit an existing item)
@app.route('/api/data_model/<table_name>/<item_id>', methods=['PUT'])
def update_lookup_item(table_name, item_id):
    if table_name not in ALLOWED_LOOKUP_TABLES or not request.json:
        return jsonify({"error": "Invalid request or unsupported table"}), 400
    
    name = request.json.get('name')
    status = request.json.get('status')
    sort_order = request.json.get('sort_order')
    category_id = request.json.get('category_id') # For subcategories

    if table_name == 'categories':
        sql = "UPDATE categories SET name = ?, status = ? WHERE cat_id = ?"
        params = (name, status, item_id)
    elif table_name == 'projects':
        sql = "UPDATE projects SET name = ?, status = ? WHERE prj_id = ?"
        params = (name, status, item_id)
    elif table_name == 'subcategories':
        sql = "UPDATE subcategories SET name = ?, status = ?, category_id = ? WHERE scat_id = ?"
        params = (name, status, category_id, item_id)
    elif table_name in ['lkp_environment']:
         sql = f"UPDATE {table_name} SET name = ?, status = ? WHERE name = ?"
         params = (name, status, item_id)
    elif table_name in ['lkp_status', 'lkp_priority', 'lkp_stage']:
         sql = f"UPDATE {table_name} SET name = ?, sort_order = ? WHERE name = ?"
         params = (name, sort_order, item_id)
    else:
        return jsonify({"error": "Failed to update item"}), 500

    if execute_crud_sql(sql, params):
        return jsonify({"message": f"{table_name} updated"}), 200

    return jsonify({"error": "Failed to update item"}), 500


# 4. DELETE (Remove an item)
@app.route('/api/data_model/<table_name>/<item_id>', methods=['DELETE'])
def delete_lookup_item(table_name, item_id):
    if table_name not in ALLOWED_LOOKUP_TABLES:
        return jsonify({"error": "Unsupported table for deletion"}), 400
    
    if table_name == 'categories':
        sql = "DELETE FROM categories WHERE cat_id = ?"
    elif table_name == 'projects':
        sql = "DELETE FROM projects WHERE prj_id = ?"
    elif table_name == 'subcategories':
        sql = "DELETE FROM subcategories WHERE scat_id = ?"
    elif table_name in ['lkp_status', 'lkp_priority', 'lkp_environment', 'lkp_stage']:
        # Simple lookups use 'name' as PK
        sql = f"DELETE FROM {table_name} WHERE name = ?"
    else:
        return jsonify({"error": "Failed to delete item"}), 500

    if execute_crud_sql(sql, (item_id,)):
        return jsonify({"message": f"{table_name} deleted"}), 200

    return jsonify({"error": "Failed to delete item"}), 500


# --- 4. Running the App ---

# ========================================================================
# FILE UPLOAD API
# ========================================================================

@app.route('/api/upload/image', methods=['POST'])
def upload_image():
    """Upload an image file"""
    if 'image' not in request.files:
        return jsonify({"error": "No image file"}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    # Create uploads directory if not exists
    upload_dir = os.path.join(app.static_folder, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    
    # Generate unique filename
    timestamp = int(time.time() * 1000)
    ext = os.path.splitext(file.filename)[1]
    filename = f"img_{timestamp}{ext}"
    
    filepath = os.path.join(upload_dir, filename)
    file.save(filepath)
    
    # Return URL path
    url = f"/static/uploads/{filename}"
    return jsonify({"url": url}), 201

# ========================================================================
# WIKI API ROUTES
# ========================================================================

# Get all wiki groups and pages
@app.route('/api/wiki/structure', methods=['GET'])
def get_wiki_structure():
    """Get all wiki groups with their pages"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get groups
    cursor.execute("SELECT * FROM wiki_groups ORDER BY name")
    groups = [dict(row) for row in cursor.fetchall()]
    
    # Get pages for each group
    for group in groups:
        cursor.execute("SELECT * FROM wiki_pages WHERE group_id = ? ORDER BY title", (group['group_id'],))
        group['pages'] = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    return jsonify(groups)

# Create wiki group
@app.route('/api/wiki/groups', methods=['POST'])
def create_wiki_group():
    """Create a new wiki group"""
    data = request.json
    now = datetime.datetime.now().isoformat()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO wiki_groups (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (data['name'], data.get('description', ''), now, now)
    )
    group_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return jsonify({"group_id": group_id, "name": data['name']}), 201

# Update wiki group
@app.route('/api/wiki/groups/<int:group_id>', methods=['PUT'])
def update_wiki_group(group_id):
    """Update wiki group name or description"""
    data = request.json
    now = datetime.datetime.now().isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if 'name' in data:
        cursor.execute("UPDATE wiki_groups SET name = ?, updated_at = ? WHERE group_id = ?", (data['name'], now, group_id))
    if 'description' in data:
        cursor.execute("UPDATE wiki_groups SET description = ?, updated_at = ? WHERE group_id = ?", (data['description'], now, group_id))
    
    conn.commit()
    conn.close()
    return jsonify({"message": "Group updated"})

# Delete wiki group
@app.route('/api/wiki/groups/<int:group_id>', methods=['DELETE'])
def delete_wiki_group(group_id):
    """Delete wiki group and all its pages"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM wiki_groups WHERE group_id = ?", (group_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Group deleted"})

# Create wiki page
@app.route('/api/wiki/pages', methods=['POST'])
def create_wiki_page():
    """Create a new wiki page"""
    data = request.json
    now = datetime.datetime.now().isoformat()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO wiki_pages (group_id, title, content, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (data['group_id'], data['title'], data.get('content', ''), now, now)
    )
    page_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return jsonify({"page_id": page_id, "title": data['title']}), 201

# Get wiki page
@app.route('/api/wiki/pages/<int:page_id>', methods=['GET'])
def get_wiki_page(page_id):
    """Get a single wiki page"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM wiki_pages WHERE page_id = ?", (page_id,))
    page = cursor.fetchone()
    conn.close()
    
    if page:
        return jsonify(dict(page))
    return jsonify({"error": "Page not found"}), 404

# Update wiki page
@app.route('/api/wiki/pages/<int:page_id>', methods=['PUT'])
def update_wiki_page(page_id):
    """Update wiki page content or title"""
    data = request.json
    now = datetime.datetime.now().isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    updates = []
    params = []
    
    if 'title' in data:
        updates.append("title = ?")
        params.append(data['title'])
    if 'content' in data:
        updates.append("content = ?")
        params.append(data['content'])
    if 'group_id' in data:
        updates.append("group_id = ?")
        params.append(data['group_id'])
    
    # Always update updated_at
    updates.append("updated_at = ?")
    params.append(now)
    
    params.append(page_id)
    
    cursor.execute(f"UPDATE wiki_pages SET {', '.join(updates)} WHERE page_id = ?", params)
    conn.commit()
    conn.close()
    return jsonify({"message": "Page updated"})

# Delete wiki page
@app.route('/api/wiki/pages/<int:page_id>', methods=['DELETE'])
def delete_wiki_page(page_id):
    """Delete wiki page"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM wiki_pages WHERE page_id = ?", (page_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Page deleted"})

# ========================================================================
# END WIKI API ROUTES
# ========================================================================


# ========================================================================
#                      FAQ PAGES API
# ========================================================================

@app.route('/api/faq/<page_name>', methods=['GET'])
def get_faq_page(page_name):
    """Get FAQ page content"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT content FROM faq_pages WHERE title = ?",
        (page_name,)
    )
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return jsonify({"content": row['content']})
    return jsonify({"content": ""})

@app.route('/api/faq/<page_name>', methods=['POST'])
def save_faq_page(page_name):
    """Save FAQ page content"""
    content = request.json.get('content', '')
    now = datetime.datetime.now().isoformat()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if page exists
    cursor.execute("SELECT page_id FROM faq_pages WHERE title = ?", (page_name,))
    existing = cursor.fetchone()
    
    if existing:
        # Update existing
        cursor.execute(
            "UPDATE faq_pages SET content = ?, updated_at = ? WHERE title = ?",
            (content, now, page_name)
        )
    else:
        # Insert new
        cursor.execute(
            "INSERT INTO faq_pages (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (page_name, content, now, now)
        )
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True})

# ========================================================================
#                      DATABASE MIGRATION
# ========================================================================

def ensure_is_deleted_column():
    """Ensure is_deleted column exists in tasks table"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Check if column exists
        cursor.execute("PRAGMA table_info(tasks)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'is_deleted' not in columns:
            print("=" * 70)
            print("DATABASE MIGRATION: Adding is_deleted column to tasks table...")
            print("=" * 70)
            cursor.execute("ALTER TABLE tasks ADD COLUMN is_deleted INTEGER NOT NULL DEFAULT 0")
            conn.commit()
            print("✅ is_deleted column added successfully!")
            print("=" * 70)
        else:
            print("✅ Database is up to date (is_deleted column exists)")
        
        conn.close()
    except Exception as e:
        print(f"❌ Migration error: {e}")
        conn.close()

if __name__ == '__main__':
    # Run migration before starting the app
    # Run migrations before starting the app
    ensure_is_deleted_column()

    app.run(debug=True)
