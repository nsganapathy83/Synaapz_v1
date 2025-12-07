#!/usr/bin/env python3
"""
Verify Database Schema - Check if Archive columns exist
"""

import sqlite3
import sys

def check_database(db_path='synaapz.db'):
    """Check if the database has all required archive columns"""
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get all columns in tasks table
        cursor.execute("PRAGMA table_info(tasks)")
        columns = cursor.fetchall()
        
        print("=" * 60)
        print("DATABASE SCHEMA CHECK")
        print("=" * 60)
        print(f"\nDatabase: {db_path}")
        print(f"\nTasks table has {len(columns)} columns:\n")
        
        column_names = []
        for col in columns:
            col_id, col_name, col_type, not_null, default_val, pk = col
            column_names.append(col_name)
            print(f"  {col_name:20} {col_type:15} {'NOT NULL' if not_null else ''}")
        
        print("\n" + "=" * 60)
        print("REQUIRED COLUMNS CHECK")
        print("=" * 60)
        
        required = {
            'is_archived': False,
            'is_deleted': False,
            'archived_at': False,
            'deleted_at': False
        }
        
        for col in required.keys():
            if col in column_names:
                required[col] = True
                print(f"✓ {col:20} EXISTS")
            else:
                required[col] = False
                print(f"✗ {col:20} MISSING")
        
        print("\n" + "=" * 60)
        
        all_present = all(required.values())
        
        if all_present:
            print("✓ DATABASE IS READY FOR ARCHIVE FEATURE")
            print("=" * 60)
            
            # Check if any tasks are archived
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE is_archived = 1")
            archived_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE is_archived = 0")
            active_count = cursor.fetchone()[0]
            
            print(f"\nActive tasks: {active_count}")
            print(f"Archived tasks: {archived_count}")
            
        else:
            print("✗ DATABASE IS MISSING REQUIRED COLUMNS")
            print("=" * 60)
            print("\nTO FIX THIS:")
            print("  1. Run: python3 MIGRATE_ADD_ARCHIVE.py")
            print("  2. Restart your Flask app")
        
        conn.close()
        return all_present
        
    except sqlite3.Error as e:
        print(f"✗ Database error: {e}")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

if __name__ == '__main__':
    db_path = sys.argv[1] if len(sys.argv) > 1 else 'synaapz.db'
    check_database(db_path)
