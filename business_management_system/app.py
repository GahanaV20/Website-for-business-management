from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from flask_mysqldb import MySQL
from flask_bcrypt import Bcrypt
from datetime import datetime
import os
from werkzeug.utils import secure_filename

# ✅ Create Flask app only once
app = Flask(__name__)

# ✅ File upload configuration
UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Create folder if it doesn’t exist
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


app.secret_key = '1234'  # Change this to a secure key
bcrypt = Bcrypt(app)

# -----------------------------
# MySQL Configuration
# -----------------------------
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'aahana@18'
app.config['MYSQL_DB'] = 'business_mgmt'

mysql = MySQL(app)

# -----------------------------
# Routes
# -----------------------------

@app.route('/')
def home():
    return render_template('home.html', title="Home | Business Management System")

# -----------------------------
# LOGIN ROUTE
# -----------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password_input = request.form['password']

        # ✅ Validate email domain before checking database
        if not email.lower().endswith("@codeology.com"):
            flash("Invalid email domain! Please use your @codeology.com email.", "danger")
            return redirect(url_for('login'))

        cur = mysql.connection.cursor()
        cur.execute("SELECT user_id, name, email, password, role FROM users WHERE email = %s", [email])
        user = cur.fetchone()
        cur.close()

        if user:
            # user = (user_id, name, email, password, role)
            user_id, name, email, stored_password, role = user

            # Password check (hashed or plain, as in your project)
            if password_input == stored_password or bcrypt.check_password_hash(stored_password, password_input):
                session['user_id'] = user_id
                session['name'] = name
                session['role'] = role
                flash(f"Welcome {name}!", "success")

                # Redirect based on role
                if role == 'Admin':
                    return redirect(url_for('admin_dashboard'))
                elif role == 'PM':
                    return redirect(url_for('pm_dashboard'))
                elif role == 'Employee':
                    return redirect(url_for('employee_dashboard'))
            else:
                flash("Incorrect password!", "danger")
        else:
            flash("Email not found!", "danger")

    return render_template('login.html')


# -----------------------------
# LOGOUT ROUTE
# -----------------------------
@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for('home'))

# -----------------------------
# ADMIN DASHBOARD
# -----------------------------
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'role' in session and session['role'] == 'Admin':
        cur = mysql.connection.cursor()

        # Get search query from GET parameters
        search = request.args.get('search', '')

        if search:
            # Search users by name, email, or role (excluding Admins)
            cur.execute("""
                SELECT * FROM users
                WHERE role != 'Admin' AND (name LIKE %s OR email LIKE %s OR role LIKE %s)
            """, ('%' + search + '%', '%' + search + '%', '%' + search + '%'))
        else:
            # Default: fetch all non-Admin users
            cur.execute("SELECT * FROM users WHERE role != 'Admin'")

        users = cur.fetchall()
        cur.close()
        return render_template('admin_dashboard.html', users=users)
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# ADD USER (Admin Function)
# -----------------------------
@app.route('/add_user', methods=['GET', 'POST'])
def add_user():
    if 'role' in session and session['role'] == 'Admin':
        if request.method == 'POST':
            name = request.form['name']
            email = request.form['email']
            password = request.form['password']
            role = request.form['role']

            cur = mysql.connection.cursor()

            # Hash password before saving
            hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')

            cur.execute("INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                        (name, email, hashed_pw, role))
            mysql.connection.commit()
            cur.close()
            flash(f"{role} added successfully!", "success")
            return redirect(url_for('admin_dashboard'))
        return render_template('add_user.html')
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# DELETE USER (Admin Function)
# -----------------------------
@app.route('/delete_user/<int:user_id>')
def delete_user(user_id):
    if 'role' in session and session['role'] == 'Admin':
        cur = mysql.connection.cursor()
        cur.execute("DELETE FROM users WHERE user_id = %s", [user_id])
        mysql.connection.commit()
        cur.close()
        flash("User deleted successfully!", "info")
        return redirect(url_for('admin_dashboard'))
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# PM DASHBOARD
# -----------------------------
@app.route('/pm_dashboard')
def pm_dashboard():
    if 'role' in session and session['role'] == 'PM':
        cur = mysql.connection.cursor()

        search = request.args.get('search', '')

        # ✅ Fetch all projects assigned to the PM
        query = """
            SELECT 
                p.project_id, 
                p.project_name, 
                p.status, 
                c.client_name, 
                u.name AS pm_name,
                GROUP_CONCAT(e.name SEPARATOR ', ') AS employees
            FROM projects p
            JOIN clients c ON p.client_id = c.client_id
            JOIN users u ON p.pm_id = u.user_id
            LEFT JOIN assignments a ON p.project_id = a.project_id
            LEFT JOIN users e ON a.employee_id = e.user_id
            WHERE p.pm_id = %s
        """
        params = [session['user_id']]

        if search:
            query += """
                AND (
                    p.project_name LIKE %s OR 
                    p.status LIKE %s OR 
                    c.client_name LIKE %s OR 
                    u.name LIKE %s
                )
            """
            params.extend(['%' + search + '%'] * 4)

        query += " GROUP BY p.project_id"

        cur.execute(query, tuple(params))
        projects = cur.fetchall()

        # ✅ Fetch reports related only to PM’s projects
        cur.execute("""
            SELECT 
                r.project_id, 
                r.report_name, 
                r.file_path, 
                r.uploaded_at
            FROM reports r
            JOIN projects p ON r.project_id = p.project_id
            WHERE p.pm_id = %s
            ORDER BY r.uploaded_at DESC
        """, (session['user_id'],))
        all_reports = cur.fetchall()

        # ✅ Group reports by project_id
        reports = {}
        for r in all_reports:
            project_id = r[0]
            if project_id not in reports:
                reports[project_id] = []
            reports[project_id].append({
                'report_name': r[1],
                'file_path': r[2],
                'uploaded_at': r[3]
            })

        cur.close()

        return render_template('pm_dashboard.html', projects=projects, reports=reports)
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))


# -----------------------------
# VIEW UPLOADED REPORT FILE
# -----------------------------
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/add_project', methods=['GET', 'POST'])
def add_project():
    if 'role' not in session or session['role'] != 'PM':
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

    cur = mysql.connection.cursor()
    # Fetch existing clients for dropdown
    cur.execute("SELECT client_id, client_name, company, contact_number, email FROM clients")
    clients = cur.fetchall()
    # Fetch employees for multi-select
    cur.execute("SELECT user_id, name FROM users WHERE role='Employee'")
    employees = cur.fetchall()
    cur.close()

    if request.method == 'POST':
        # Form fields
        project_name = request.form['project_name']
        description = request.form['description']
        status = request.form['status']
        # Client selection
        client_selection = request.form['client_selection']  # 'existing' or 'new'
        employee_ids = request.form.getlist('employee_ids')

        cur = mysql.connection.cursor()
        if client_selection == 'existing':
            client_id = request.form['existing_client_id']
        else:
            # Add new client to database
            client_name = request.form['client_name']
            company = request.form['company']
            contact_number = request.form['contact_number']
            email = request.form['email']
            cur.execute("""
                INSERT INTO clients (client_name, company, contact_number, email)
                VALUES (%s, %s, %s, %s)
            """, (client_name, company, contact_number, email))
            mysql.connection.commit()
            client_id = cur.lastrowid

        # Insert new project
        cur.execute("""
            INSERT INTO projects (project_name, description, status, pm_id, client_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (project_name, description, status, session['user_id'], client_id))
        mysql.connection.commit()
        project_id = cur.lastrowid

        # Assign employees
        for emp_id in employee_ids:
            cur.execute("""
                INSERT INTO assignments (project_id, employee_id)
                VALUES (%s, %s)
            """, (project_id, emp_id))
        mysql.connection.commit()
        cur.close()

        flash("✅ Project added and employees assigned successfully!", "success")
        return redirect(url_for('pm_dashboard'))

    return render_template(
        'add_project.html',
        clients=clients,
        employees=employees
    )

# -----------------------------
# PM - UPLOAD PROJECT REPORT
# -----------------------------
@app.route('/upload_report/<int:project_id>', methods=['POST'])
def upload_report(project_id):
    if 'role' in session and session['role'] == 'PM':
        report_file = request.files['report_file']

        if report_file:
            filename = report_file.filename
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            report_file.save(save_path)

            cur = mysql.connection.cursor()

            # ✅ Store only filename (not full path) in DB
            cur.execute("""
                INSERT INTO reports (project_id, report_name, file_path, uploaded_at, pm_id)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                project_id,
                filename,
                filename,   # file_path just stores filename
                datetime.now(),
                session['user_id']
            ))

            mysql.connection.commit()
            cur.close()

            flash("Report uploaded successfully!", "success")
        else:
            flash("No file selected!", "warning")

        return redirect(url_for('pm_dashboard'))
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# Update Project Status (PM)
# -----------------------------
@app.route('/update_project/<int:project_id>', methods=['GET', 'POST'])
def update_project(project_id):
    if 'role' in session and session['role'] == 'PM':
        cur = mysql.connection.cursor()
        # Fetch project details
        cur.execute("""
            SELECT project_name, description, status, client_id
            FROM projects 
            WHERE project_id=%s AND pm_id=%s
        """, (project_id, session['user_id']))
        project = cur.fetchone()

        # Fetch clients for dropdown
        cur.execute("SELECT client_id, client_name FROM clients")
        clients = cur.fetchall()

        # Fetch all employees to assign
        cur.execute("SELECT user_id, name FROM users WHERE role='Employee'")
        employees = cur.fetchall()

        # Fetch currently assigned employees
        cur.execute("SELECT employee_id FROM assignments WHERE project_id=%s", [project_id])
        assigned_employees = [row[0] for row in cur.fetchall()]

        cur.close()

        # --------------------------
        # POST handling starts here
        # --------------------------
        if request.method == 'POST':
            project_name = request.form['project_name']
            description = request.form['description']
            status = request.form['status']
            client_id = request.form['client_id']
            selected_employees = request.form.getlist('employees')  # Important: getlist() for multiple selection

            cur = mysql.connection.cursor()

            # Update project details
            cur.execute("""
                UPDATE projects
                SET project_name=%s, description=%s, status=%s, client_id=%s
                WHERE project_id=%s AND pm_id=%s
            """, (project_name, description, status, client_id, project_id, session['user_id']))

            # Remove old assignments
            cur.execute("DELETE FROM assignments WHERE project_id=%s", [project_id])

            # Add new assignments
            for emp_id in selected_employees:
                cur.execute("INSERT INTO assignments (project_id, employee_id) VALUES (%s, %s)",
                            (project_id, emp_id))

            mysql.connection.commit()
            cur.close()
            flash("Project updated successfully!", "success")
            return redirect(url_for('pm_dashboard'))
        # --------------------------
        # POST handling ends here
        # --------------------------

        return render_template('update_project.html', project=project, clients=clients,
                               employees=employees, assigned_employees=assigned_employees,
                               project_id=project_id)
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# PM - VIEW ALL PROJECTS
# -----------------------------
@app.route('/all_projects')
def all_projects():
    if 'role' in session and session['role'] == 'PM':
        cur = mysql.connection.cursor()

        # ✅ Fetch all projects (not only those managed by this PM)
        query = """
            SELECT 
                p.project_id, 
                p.project_name, 
                p.status, 
                c.client_name, 
                u.name AS pm_name,
                GROUP_CONCAT(e.name SEPARATOR ', ') AS employees
            FROM projects p
            JOIN clients c ON p.client_id = c.client_id
            JOIN users u ON p.pm_id = u.user_id
            LEFT JOIN assignments a ON p.project_id = a.project_id
            LEFT JOIN users e ON a.employee_id = e.user_id
            GROUP BY p.project_id
            ORDER BY p.project_id DESC
        """

        cur.execute(query)
        all_projects = cur.fetchall()
        cur.close()

        return render_template('all_projects.html', projects=all_projects)
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))


@app.route('/delete_project/<int:project_id>', methods=['POST'])
def delete_project(project_id):
    try:
        cur = mysql.connection.cursor()
        
        # First, delete any assignments linked to the project to maintain referential integrity
        cur.execute("DELETE FROM assignments WHERE project_id = %s", (project_id,))
        
        # Then delete the project itself
        cur.execute("DELETE FROM projects WHERE project_id = %s", (project_id,))
        
        mysql.connection.commit()
        cur.close()
        
        flash('✅ Project deleted successfully!', 'success')
    except Exception as e:
        flash(f'⚠️ Error deleting project: {str(e)}', 'danger')
    
    return redirect(url_for('pm_dashboard'))

# -----------------------------
# EMPLOYEE DASHBOARD
# -----------------------------
@app.route('/employee_dashboard')
def employee_dashboard():
    if 'role' in session and session['role'] == 'Employee':
        cur = mysql.connection.cursor()

        # 🔹 Fetch unread notifications for this employee
        cur.execute("""
            SELECT message, created_at 
            FROM notifications
            WHERE user_id = %s AND is_read = FALSE
            ORDER BY created_at DESC
        """, (session['user_id'],))
        notifications = cur.fetchall()

        # Optional: Mark all as read once viewed
        cur.execute("UPDATE notifications SET is_read = TRUE WHERE user_id = %s", (session['user_id'],))
        mysql.connection.commit()

        # 🔹 Get search query for filtering projects
        search = request.args.get('search', '')

        query = """
            SELECT p.project_id, p.project_name, p.status, c.client_name, u.name AS pm_name
            FROM projects p
            JOIN clients c ON p.client_id = c.client_id
            JOIN users u ON p.pm_id = u.user_id
            JOIN assignments a ON p.project_id = a.project_id
            WHERE a.employee_id = %s
        """
        params = [session['user_id']]

        if search:
            query += " AND (p.project_name LIKE %s OR p.status LIKE %s OR c.client_name LIKE %s OR u.name LIKE %s)"
            params.extend(['%' + search + '%']*4)

        cur.execute(query, tuple(params))
        projects = cur.fetchall()
        cur.close()

        return render_template(
            'employee_dashboard.html',
            projects=projects,
            search=search,
            notifications=notifications
        )
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

@app.route('/employee_update_status/<int:project_id>', methods=['POST'])
def employee_update_status(project_id):
    if 'role' in session and session['role'] == 'Employee':
        new_status = request.form.get('status')
        if new_status:
            cur = mysql.connection.cursor()
            cur.execute("UPDATE projects SET status=%s WHERE project_id=%s", 
                        (new_status, project_id))
            mysql.connection.commit()
            cur.close()
            flash("Status updated successfully!", "success")
        return redirect(url_for('employee_dashboard'))
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

@app.route('/mark_notifications_read')
def mark_notifications_read():
    user_id = session['user_id']
    cursor.execute("UPDATE notifications SET is_read = TRUE WHERE user_id = %s", (user_id,))
    conn.commit()
    return redirect(url_for('employee_dashboard'))


@app.route('/dashboard_data')
def dashboard_data():
    if 'role' in session:
        role = session['role']
        cur = mysql.connection.cursor()

        if role == 'Admin':
            # Admin sees all projects
            cur.execute("SELECT status, COUNT(*) FROM projects GROUP BY status")
        elif role == 'PM':
            # PM sees only their projects
            cur.execute("SELECT status, COUNT(*) FROM projects WHERE pm_id=%s GROUP BY status", (session['user_id'],))
        else:
            # Employee sees only projects assigned to them
            cur.execute("""
                SELECT p.status, COUNT(*) 
                FROM projects p 
                JOIN assignments a ON p.project_id = a.project_id 
                WHERE a.employee_id = %s 
                GROUP BY p.status
            """, (session['user_id'],))

        data = cur.fetchall()
        cur.close()

        # Format data for Chart.js
        labels = [row[0] for row in data]
        counts = [row[1] for row in data]
        return {'labels': labels, 'counts': counts}
    else:
        return {'labels': [], 'counts': []}
@app.route('/project/<int:project_id>')
def project_details(project_id):
    if 'role' not in session:
        flash("Please login first!", "danger")
        return redirect(url_for('login'))

    cur = mysql.connection.cursor()

    # Fetch project details
    cur.execute("""
        SELECT p.project_id, p.project_name, p.description, p.status,
               c.client_name, c.company, c.contact_number, c.email,
               u.name AS pm_name, u.email AS pm_email
        FROM projects p
        JOIN clients c ON p.client_id = c.client_id
        JOIN users u ON p.pm_id = u.user_id
        WHERE p.project_id = %s
    """, [project_id])
    project = cur.fetchone()

    # Fetch assigned employees
    cur.execute("""
        SELECT u.name, u.email
        FROM assignments a
        JOIN users u ON a.employee_id = u.user_id
        WHERE a.project_id = %s
    """, [project_id])
    employees = cur.fetchall()

    cur.close()

    if not project:
        flash("Project not found!", "danger")
        return redirect(url_for(session['role'].lower() + '_dashboard'))

    return render_template('project_details.html', project=project, employees=employees)


@app.route('/employee_all_projects')
def all_projects_employee():
    if 'role' in session and session['role'] == 'Employee':
        cur = mysql.connection.cursor()

        # Fetch unread notifications
        cur.execute("""
            SELECT message, created_at 
            FROM notifications
            WHERE user_id = %s AND is_read = FALSE
            ORDER BY created_at DESC
        """, (session['user_id'],))
        notifications = cur.fetchall()
        cur.execute("UPDATE notifications SET is_read = TRUE WHERE user_id = %s", (session['user_id'],))
        mysql.connection.commit()

        # Get search query
        search = request.args.get('search', '')

        # Fetch ALL projects (not only assigned)
        query = """
            SELECT 
                p.project_id, 
                p.project_name, 
                p.status, 
                c.client_name, 
                u.name AS pm_name,
                GROUP_CONCAT(e.name SEPARATOR ', ') AS employees
            FROM projects p
            JOIN clients c ON p.client_id = c.client_id
            JOIN users u ON p.pm_id = u.user_id
            LEFT JOIN assignments a ON p.project_id = a.project_id
            LEFT JOIN users e ON a.employee_id = e.user_id
            GROUP BY p.project_id
            ORDER BY p.project_id DESC
        """
        cur.execute(query)
        all_projects = cur.fetchall()
        cur.close()

        return render_template(
            'all_projects.html',
            projects=all_projects,
            search=search,
            notifications=notifications
        )
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))


@app.route('/user_details/<int:user_id>')
def user_details(user_id):
    if 'role' in session and session['role'] == 'Admin':
        cur = mysql.connection.cursor()
        
        # Get user info
        cur.execute("SELECT * FROM users WHERE user_id=%s", [user_id])
        user = cur.fetchone()
        
        # Get projects assigned to this user along with PM
        cur.execute("""
            SELECT p.project_name, u.name AS pm_name, p.status
            FROM projects p
            JOIN assignments a ON p.project_id = a.project_id
            JOIN users u ON p.pm_id = u.user_id
            WHERE a.employee_id = %s
        """, [user_id])
        projects = cur.fetchall()  # List of tuples: (project_name, pm_name, status)
        
        cur.close()
        return render_template('user_details.html', user=user, projects=projects)
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))


@app.route('/update_project_status/<int:project_id>', methods=['GET', 'POST'])
def update_project_status(project_id):
    if 'role' in session and session['role'] == 'PM':
        cur = mysql.connection.cursor()

        if request.method == 'POST':
            # Update project status
            new_status = request.form['status']
            cur.execute("UPDATE projects SET status=%s WHERE project_id=%s", (new_status, project_id))
            mysql.connection.commit()
            cur.close()
            flash("Project status updated successfully!", "success")
            return redirect(url_for('pm_dashboard'))

        # GET request: fetch project details
        cur.execute("SELECT project_name, status FROM projects WHERE project_id=%s", (project_id,))
        project = cur.fetchone()
        cur.close()
        return render_template('update_status.html', project=project, project_id=project_id)
    
    else:
        flash("Access denied!", "danger")
        return redirect(url_for('login'))

# -----------------------------
# RUN APP
# -----------------------------
if __name__ == '__main__':
    app.run(debug=True)
