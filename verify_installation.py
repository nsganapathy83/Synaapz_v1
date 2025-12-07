#!/usr/bin/env python3
"""
Synaapz Installation Verification Script
This script checks if everything is set up correctly before running the app.
"""

import sys
import os
from pathlib import Path

def print_header():
    print("=" * 60)
    print("  Synaapz v2.0 - Installation Verification")
    print("=" * 60)
    print()

def check_python_version():
    print("✓ Checking Python version...")
    version = sys.version_info
    if version.major >= 3 and version.minor >= 7:
        print(f"  ✅ Python {version.major}.{version.minor}.{version.micro} (OK)")
        return True
    else:
        print(f"  ❌ Python {version.major}.{version.minor}.{version.micro} (Need 3.7+)")
        return False

def check_flask():
    print("\n✓ Checking Flask installation...")
    try:
        import flask
        print(f"  ✅ Flask {flask.__version__} (OK)")
        return True
    except ImportError:
        print("  ❌ Flask not found")
        print("  → Install with: pip install flask")
        return False

def check_files():
    print("\n✓ Checking required files...")
    required_files = [
        'app.py',
        'database.py',
        'static/app.js',
        'static/styles.css',
        'templates/index.html',
        'README.md',
        'QUICKSTART.md'
    ]
    
    all_present = True
    for file_path in required_files:
        if os.path.exists(file_path):
            print(f"  ✅ {file_path}")
        else:
            print(f"  ❌ {file_path} (MISSING)")
            all_present = False
    
    return all_present

def check_write_permissions():
    print("\n✓ Checking write permissions...")
    try:
        test_file = '.write_test_tmp'
        with open(test_file, 'w') as f:
            f.write('test')
        os.remove(test_file)
        print("  ✅ Write permissions (OK)")
        return True
    except Exception as e:
        print(f"  ❌ Cannot write to directory: {e}")
        return False

def check_database():
    print("\n✓ Checking database...")
    if os.path.exists('synaapz.db'):
        size = os.path.getsize('synaapz.db')
        print(f"  ⚠️  Existing database found ({size} bytes)")
        print("  → Will use existing database")
        print("  → To reset: delete synaapz.db and restart")
        return True
    else:
        print("  ℹ️  No database found (will be created on first run)")
        return True

def print_summary(results):
    print("\n" + "=" * 60)
    print("  Summary")
    print("=" * 60)
    
    all_passed = all(results.values())
    
    for check, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status}  {check}")
    
    print("\n" + "-" * 60)
    
    if all_passed:
        print("  🎉 All checks passed! You're ready to run Synaapz.")
        print("\n  Next steps:")
        print("  1. Run:  python app.py")
        print("  2. Open: http://127.0.0.1:5000")
        print("  3. See QUICKSTART.md for usage guide")
    else:
        print("  ⚠️  Some checks failed. Please fix the issues above.")
        print("\n  Common fixes:")
        print("  • Install Flask: pip install flask")
        print("  • Check file permissions")
        print("  • Verify all files are extracted")
    
    print("\n" + "=" * 60)
    return all_passed

def main():
    print_header()
    
    results = {
        'Python Version': check_python_version(),
        'Flask Installation': check_flask(),
        'Required Files': check_files(),
        'Write Permissions': check_write_permissions(),
        'Database Check': check_database()
    }
    
    success = print_summary(results)
    
    return 0 if success else 1

if __name__ == '__main__':
    sys.exit(main())
