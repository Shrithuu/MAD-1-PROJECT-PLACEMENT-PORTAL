import os
from flask import Flask, render_template, redirect, url_for, request, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from datetime import datetime
from models import db, User, StudentProfile, CompanyProfile, PlacementDrive, Application

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

app = Flask(__name__)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///placement.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = "secret123"

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


with app.app_context():
    db.create_all()
    existing_admin = User.query.filter_by(role="admin").first()
    if not existing_admin:
        admin = User(
            username="admin",
            password_hash=generate_password_hash("admin123"),
            role="admin",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()



@app.route("/")
def home():
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(_dashboard_for(current_user.role)))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            if not user.is_active:
                flash("Your account has been deactivated by the administrator.", "danger")
                return redirect(url_for("login"))
            if user.role == "company":
                profile = CompanyProfile.query.filter_by(user_id=user.id).first()
                if profile and profile.approval_status != "Approved":
                    flash("Your company account is pending admin approval.", "warning")
                    return redirect(url_for("login"))
            login_user(user)
            return redirect(url_for(_dashboard_for(user.role)))

        flash("Invalid username or password.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))



@app.route("/register/student", methods=["GET", "POST"])
def register_student():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        full_name = request.form.get("full_name", "").strip()
        department = request.form.get("department", "").strip()
        contact_info = request.form.get("contact_info", "").strip()
        if not username or not password or not full_name or not department or not contact_info:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("register_student"))

        if User.query.filter_by(username=username).first():
            flash("Username already exists. Please choose a different one.", "danger")
            return redirect(url_for("register_student"))

        resume_filename = None
        resume_file = request.files.get("resume")
        if resume_file and resume_file.filename:
            if not allowed_file(resume_file.filename):
                flash("Invalid file type. Only pdf, doc, and docx files are allowed.", "danger")
                return redirect(url_for("register_student"))
            resume_filename = secure_filename(resume_file.filename)
            resume_file.save(os.path.join(app.root_path, "static", "resumes", resume_filename))

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="student",
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()  # get user.id before committing

        profile = StudentProfile(
            user_id=user.id,
            full_name=full_name,
            department=department,
            contact_info=contact_info,
            resume_filename=resume_filename,
        )
        db.session.add(profile)
        db.session.commit()

        flash("Registration successful! Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register_student.html")


@app.route("/register/company", methods=["GET", "POST"])
def register_company():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        company_name = request.form.get("company_name", "").strip()
        hr_contact = request.form.get("hr_contact", "").strip()
        website = request.form.get("website", "").strip() or None

        if not username or not password or not company_name or not hr_contact:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("register_company"))

        if User.query.filter_by(username=username).first():
            flash("Username already exists. Please choose a different one.", "danger")
            return redirect(url_for("register_company"))

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="company",
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()

        profile = CompanyProfile(
            user_id=user.id,
            company_name=company_name,
            hr_contact=hr_contact,
            website=website,
            approval_status="Pending",
        )
        db.session.add(profile)
        db.session.commit()

        flash("Registration successful! Your account is pending admin approval.", "success")
        return redirect(url_for("login"))

    return render_template("register_company.html")



@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    if current_user.role != "admin":
        return "Unauthorized", 403
    total_students = StudentProfile.query.count()
    total_companies = CompanyProfile.query.count()
    total_drives = PlacementDrive.query.count()
    total_applications = Application.query.count()
    return render_template("admin/dashboard.html",
                           total_students=total_students,
                           total_companies=total_companies,
                           total_drives=total_drives,
                           total_applications=total_applications)


@app.route("/admin/companies")
@login_required
def admin_companies():
    if current_user.role != "admin":
        return "Unauthorized", 403
    query = request.args.get("query", "").strip()
    if query:
        filters = [
            CompanyProfile.company_name.ilike(f"%{query}%"),
            CompanyProfile.hr_contact.ilike(f"%{query}%"),
            CompanyProfile.website.ilike(f"%{query}%"),
        ]
        if query.isdigit():
            filters.append(CompanyProfile.id == int(query))
        companies = CompanyProfile.query.filter(db.or_(*filters)).all()
    else:
        companies = CompanyProfile.query.all()
    return render_template("admin/companies.html", companies=companies, query=query)


@app.route("/admin/approve_company/<int:company_id>")
@login_required
def approve_company(company_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    company = CompanyProfile.query.get_or_404(company_id)
    company.approval_status = "Approved"
    db.session.commit()
    flash(f"{company.company_name} has been approved.", "success")
    return redirect(url_for("admin_companies"))


@app.route("/admin/reject_company/<int:company_id>")
@login_required
def reject_company(company_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    company = CompanyProfile.query.get_or_404(company_id)
    company.approval_status = "Rejected"
    db.session.commit()
    flash(f"{company.company_name} has been rejected.", "danger")
    return redirect(url_for("admin_companies"))


@app.route("/admin/drives")
@login_required
def admin_drives():
    if current_user.role != "admin":
        return "Unauthorized", 403
    drives = PlacementDrive.query.all()
    return render_template("admin/drives.html", drives=drives)


@app.route("/admin/approve_drive/<int:drive_id>")
@login_required
def approve_drive(drive_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    drive = PlacementDrive.query.get_or_404(drive_id)
    drive.status = "Approved"
    db.session.commit()
    flash(f"\"{drive.job_title}\" has been approved.", "success")
    return redirect(url_for("admin_drives"))


@app.route("/admin/reject_drive/<int:drive_id>")
@login_required
def reject_drive(drive_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    drive = PlacementDrive.query.get_or_404(drive_id)
    drive.status = "Closed"
    db.session.commit()
    flash(f"\"{drive.job_title}\" has been rejected.", "danger")
    return redirect(url_for("admin_drives"))


@app.route("/admin/students")
@login_required
def admin_students():
    if current_user.role != "admin":
        return "Unauthorized", 403
    query = request.args.get("query", "").strip()
    if query:
        filters = [
            StudentProfile.full_name.ilike(f"%{query}%"),
            StudentProfile.department.ilike(f"%{query}%"),
            StudentProfile.contact_info.ilike(f"%{query}%"),
        ]
        if query.isdigit():
            filters.append(StudentProfile.id == int(query))
        students = StudentProfile.query.filter(db.or_(*filters)).all()
    else:
        students = StudentProfile.query.all()
    return render_template("admin/students.html", students=students, query=query)


@app.route("/admin/applications")
@login_required
def admin_applications():
    if current_user.role != "admin":
        return "Unauthorized", 403
    applications = Application.query.all()
    return render_template("admin/applications.html", applications=applications)


@app.route("/admin/deactivate_user/<int:user_id>")
@login_required
def deactivate_user(user_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own account.", "danger")
        return redirect(request.referrer or url_for("admin_dashboard"))
    user.is_active = False
    db.session.commit()
    flash(f"User '{user.username}' has been deactivated.", "success")
    return redirect(request.referrer or url_for("admin_dashboard"))


@app.route("/admin/activate_user/<int:user_id>")
@login_required
def activate_user(user_id):
    if current_user.role != "admin":
        return "Unauthorized", 403
    user = User.query.get_or_404(user_id)
    user.is_active = True
    db.session.commit()
    flash(f"User '{user.username}' has been activated.", "success")
    return redirect(request.referrer or url_for("admin_dashboard"))



@app.route("/company/create_drive", methods=["GET", "POST"])
@login_required
def create_drive():
    if current_user.role != "company":
        return "Unauthorized", 403

    if request.method == "POST":
        job_title = request.form.get("job_title", "").strip()
        job_description = request.form.get("job_description", "").strip()
        eligibility_criteria = request.form.get("eligibility_criteria", "").strip()
        deadline_str = request.form.get("application_deadline", "").strip()

        if not job_title or not job_description or not eligibility_criteria or not deadline_str:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("create_drive"))

        try:
            application_deadline = datetime.strptime(deadline_str, "%Y-%m-%d")
        except ValueError:
            flash("Invalid date format. Please use the date picker.", "danger")
            return redirect(url_for("create_drive"))

        company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()

        drive = PlacementDrive(
            company_id=company_profile.id,
            job_title=job_title,
            job_description=job_description,
            eligibility_criteria=eligibility_criteria,
            application_deadline=application_deadline,
            status="Pending",
        )
        db.session.add(drive)
        db.session.commit()

        flash("Placement drive created successfully!", "success")
        return redirect(url_for("company_dashboard"))

    return render_template("company/create_drive.html")


@app.route("/company/dashboard")
@login_required
def company_dashboard():
    if current_user.role != "company":
        return "Unauthorized", 403
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    drives = PlacementDrive.query.options(db.joinedload(PlacementDrive.applications)).filter_by(company_id=company_profile.id).all() if company_profile else []
    return render_template("company/dashboard.html", drives=drives)


@app.route("/company/edit_drive/<int:drive_id>", methods=["GET", "POST"])
@login_required
def edit_drive(drive_id):
    if current_user.role != "company":
        return "Unauthorized", 403
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    drive = PlacementDrive.query.get_or_404(drive_id)
    if drive.company_id != company_profile.id:
        return "Unauthorized", 403

    if Application.query.filter_by(drive_id=drive.id).first():
        flash("Cannot modify a drive that already has student applications.", "danger")
        return redirect(url_for("company_dashboard"))

    if request.method == "POST":
        job_title = request.form.get("job_title", "").strip()
        job_description = request.form.get("job_description", "").strip()
        eligibility_criteria = request.form.get("eligibility_criteria", "").strip()
        deadline_str = request.form.get("application_deadline", "").strip()

        if not job_title or not job_description or not eligibility_criteria or not deadline_str:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("edit_drive", drive_id=drive.id))

        try:
            application_deadline = datetime.strptime(deadline_str, "%Y-%m-%d")
        except ValueError:
            flash("Invalid date format. Please use the date picker.", "danger")
            return redirect(url_for("edit_drive", drive_id=drive.id))

        drive.job_title = job_title
        drive.job_description = job_description
        drive.eligibility_criteria = eligibility_criteria
        drive.application_deadline = application_deadline
        db.session.commit()

        flash("Placement drive updated successfully!", "success")
        return redirect(url_for("company_dashboard"))

    return render_template("company/edit_drive.html", drive=drive)


@app.route("/company/delete_drive/<int:drive_id>")
@login_required
def delete_drive(drive_id):
    if current_user.role != "company":
        return "Unauthorized", 403
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    drive = PlacementDrive.query.get_or_404(drive_id)
    if drive.company_id != company_profile.id:
        return "Unauthorized", 403

    if Application.query.filter_by(drive_id=drive.id).first():
        flash("Cannot modify a drive that already has student applications.", "danger")
        return redirect(url_for("company_dashboard"))

    db.session.delete(drive)
    db.session.commit()
    flash("Placement drive deleted successfully.", "success")
    return redirect(url_for("company_dashboard"))


@app.route("/company/close_drive/<int:drive_id>")
@login_required
def close_drive(drive_id):
    if current_user.role != "company":
        return "Unauthorized", 403
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    drive = PlacementDrive.query.get_or_404(drive_id)
    if drive.company_id != company_profile.id:
        return "Unauthorized", 403

    drive.status = "Closed"
    db.session.commit()
    flash("Placement drive has been closed.", "success")
    return redirect(url_for("company_dashboard"))


@app.route("/company/applications/<int:drive_id>")
@login_required
def company_applications(drive_id):
    if current_user.role != "company":
        return "Unauthorized", 403
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    drive = PlacementDrive.query.get_or_404(drive_id)
    if drive.company_id != company_profile.id:
        return "Unauthorized", 403
    applications = Application.query.filter_by(drive_id=drive_id).all()
    return render_template("company/applications.html", drive=drive, applications=applications)


@app.route("/company/update_application/<int:application_id>/<status>")
@login_required
def update_application(application_id, status):
    if current_user.role != "company":
        return "Unauthorized", 403
    if status not in ("Shortlisted", "Selected", "Rejected"):
        return "Invalid status", 400
    application = Application.query.get_or_404(application_id)
    drive = PlacementDrive.query.get_or_404(application.drive_id)
    company_profile = CompanyProfile.query.filter_by(user_id=current_user.id).first()
    if drive.company_id != company_profile.id:
        return "Unauthorized", 403
    application.status = status
    db.session.commit()
    flash(f"Application status updated to {status}.", "success")
    return redirect(url_for("company_applications", drive_id=drive.id))


@app.route("/student/dashboard")
@login_required
def student_dashboard():
    if current_user.role != "student":
        return "Unauthorized", 403
    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    applications = Application.query.filter_by(student_id=student.id).all() if student else []
    stats = {
        "total": len(applications),
        "shortlisted": sum(1 for a in applications if a.status == "Shortlisted"),
        "selected": sum(1 for a in applications if a.status == "Selected"),
        "rejected": sum(1 for a in applications if a.status == "Rejected"),
    }
    return render_template("student/dashboard.html", stats=stats)


@app.route("/student/drives")
@login_required
def student_drives():
    if current_user.role != "student":
        return "Unauthorized", 403
    drives = PlacementDrive.query.filter_by(status="Approved").all()
    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    applied_drive_ids = set()
    if student:
        applied_drive_ids = {
            a.drive_id for a in Application.query.filter_by(student_id=student.id).all()
        }
    return render_template("student/drives.html", drives=drives, applied_drive_ids=applied_drive_ids)


@app.route("/student/apply/<int:drive_id>")
@login_required
def apply_drive(drive_id):
    if current_user.role != "student":
        return "Unauthorized", 403

    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    existing = Application.query.filter_by(student_id=student.id, drive_id=drive_id).first()

    if existing:
        flash("You have already applied for this drive.", "warning")
        return redirect(url_for("student_drives"))

    application = Application(
        student_id=student.id,
        drive_id=drive_id,
        status="Applied",
    )
    db.session.add(application)
    db.session.commit()

    flash("Application submitted successfully!", "success")
    return redirect(url_for("student_drives"))


@app.route("/student/profile")
@login_required
def student_profile():
    if current_user.role != "student":
        return "Unauthorized", 403
    profile = StudentProfile.query.filter_by(user_id=current_user.id).first()
    return render_template("student/profile.html", profile=profile)


@app.route("/student/edit_profile", methods=["GET", "POST"])
@login_required
def student_edit_profile():
    if current_user.role != "student":
        return "Unauthorized", 403
    profile = StudentProfile.query.filter_by(user_id=current_user.id).first()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        department = request.form.get("department", "").strip()
        contact_info = request.form.get("contact_info", "").strip()

        if not full_name or not department or not contact_info:
            flash("All profile fields must be filled.", "danger")
            return redirect(url_for("student_edit_profile"))

        resume_file = request.files.get("resume")
        if resume_file and resume_file.filename:
            if not allowed_file(resume_file.filename):
                flash("Invalid file type. Only pdf, doc, and docx files are allowed.", "danger")
                return redirect(url_for("student_edit_profile"))
            filename = secure_filename(resume_file.filename)
            resume_file.save(os.path.join(app.root_path, "static", "resumes", filename))
            profile.resume_filename = filename

        profile.full_name = full_name
        profile.department = department
        profile.contact_info = contact_info
        db.session.commit()

        flash("Profile updated successfully!", "success")
        return redirect(url_for("student_profile"))

    return render_template("student/edit_profile.html", profile=profile)


@app.route("/student/applications")
@login_required
def student_applications():
    if current_user.role != "student":
        return "Unauthorized", 403
    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    applications = Application.query.filter_by(student_id=student.id).all() if student else []
    return render_template("student/applications.html", applications=applications)



def _dashboard_for(role):
    return {
        "admin": "admin_dashboard",
        "company": "company_dashboard",
        "student": "student_dashboard",
    }[role]


if __name__ == "__main__":
    app.run(debug=True)