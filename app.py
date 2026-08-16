import os
import easyocr

from werkzeug.utils import secure_filename

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm

from flask import Flask, render_template, request, redirect, session, send_file

import mysql.connector


app = Flask(__name__)

app.secret_key = "bike_service_secret"


db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="aditya16",
    database="bike_service_reminder"
)


reader = easyocr.Reader(['en'])

print("Database Connected Successfully!")


# ---------------- HOME / SPLASH SCREEN ----------------

@app.route("/")
def home():
    return render_template("splash.html")


# ---------------- REGISTER ----------------

@app.route("/register")
def register():
    return render_template("register.html")


@app.route("/register", methods=["POST"])
def register_user():

    full_name = request.form["full_name"]
    email = request.form["email"]
    mobile = request.form["mobile"]
    password = request.form["password"]

    cursor = db.cursor()

    sql = """
        INSERT INTO users
        (full_name, email, mobile, password)
        VALUES (%s, %s, %s, %s)
    """

    values = (full_name, email, mobile, password)

    cursor.execute(sql, values)
    db.commit()

    cursor.close()

    return redirect("/login")


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        cursor = db.cursor(dictionary=True)

        sql = """
            SELECT *
            FROM users
            WHERE email=%s AND password=%s
        """

        values = (email, password)

        cursor.execute(sql, values)

        user = cursor.fetchone()

        cursor.close()

        if user:
            session["email"] = email
            return redirect("/dashboard")

        else:
            return "Invalid Email or Password"

    return render_template("login.html")



# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if "email" not in session:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    sql = "SELECT * FROM bikes WHERE owner_email=%s"
    cursor.execute(sql, (session["email"],))

    bikes = cursor.fetchall()

    reminders = []

    for bike in bikes:

        # Insurance Reminder
        if bike["insurance_expiry"]:
            reminders.append(
                f"🛡 Insurance of {bike['bike_name']} expires on {bike['insurance_expiry']}"
            )

        # PUC Reminder
        if bike["puc_expiry"]:
            reminders.append(
                f"📄 PUC of {bike['bike_name']} expires on {bike['puc_expiry']}"
            )

        # Battery Reminder
        if bike["battery_change"]:
            reminders.append(
                f"🔋 Battery changed on {bike['battery_change']} ({bike['bike_name']})"
            )

        # Tyre Reminder
        if bike["tyre_change"]:
            reminders.append(
                f"🛞 Tyre changed on {bike['tyre_change']} ({bike['bike_name']})"
            )

        # KM Reminder
        if (
            bike["current_km"] is not None and
            bike["next_service_km"] is not None
        ):

            if bike["current_km"] >= bike["next_service_km"]:
                reminders.append(
                    f"🔴 Service Due! {bike['bike_name']} has reached {bike['current_km']} KM."
                )

        # Next Service Date
        if bike["next_service"]:
            reminders.append(
                f"📅 Next Service of {bike['bike_name']} is on {bike['next_service']}"
            )

        # DEBUG
        print(
            bike["bike_name"],
            bike["current_km"],
            bike["next_service_km"],
            bike["avg_daily_km"]
        )

        # Maintenance Prediction
        if (
            bike["current_km"] is not None and
            bike["next_service_km"] is not None and
            bike["avg_daily_km"] is not None and
            bike["avg_daily_km"] > 0
        ):

            remaining_km = bike["next_service_km"] - bike["current_km"]

            if remaining_km > 0:

                days_left = remaining_km / bike["avg_daily_km"]

                reminders.append(
                    f"🤖 Prediction: {bike['bike_name']} will need service in about {round(days_left)} days ({remaining_km} KM remaining)."
                )

            else:

                reminders.append(
                    f"🚨 Prediction: {bike['bike_name']} is overdue for service!"
                )

    return render_template(
        "dashboard.html",
        bikes=bikes,
        reminders=reminders
    )


# ---------------- USER PROFILE ----------------

@app.route("/profile", methods=["GET", "POST"])
def profile():

    if "email" not in session:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # Get user details
    cursor.execute(
        "SELECT * FROM users WHERE email=%s",
        (session["email"],)
    )

    user = cursor.fetchone()

    # Update profile
    if request.method == "POST":

        full_name = request.form["full_name"]
        mobile = request.form["mobile"]

        cursor.execute(
            """
            UPDATE users
            SET full_name=%s, mobile=%s
            WHERE email=%s
            """,
            (full_name, mobile, session["email"])
        )

        db.commit()

        return redirect("/profile")

    # Count total bikes
    cursor.execute(
        """
        SELECT COUNT(*) AS total_bikes
        FROM bikes
        WHERE owner_email=%s
        """,
        (session["email"],)
    )

    bike_count = cursor.fetchone()["total_bikes"]

    # Total services and expenses
    cursor.execute(
        """
        SELECT
            COUNT(sr.id) AS total_services,
            COALESCE(SUM(sr.service_cost), 0) AS total_expense,
            MAX(sr.service_date) AS last_service
        FROM service_records sr
        JOIN bikes b ON sr.bike_id = b.id
        WHERE b.owner_email=%s
        """,
        (session["email"],)
    )

    expense_summary = cursor.fetchone()

    return render_template(
        "profile.html",
        user=user,
        bike_count=bike_count,
        expense_summary=expense_summary
    )
# ---------------- ADD BIKE ----------------


@app.route("/add_bike", methods=["GET", "POST"])
def add_bike():

    if "email" not in session:
        return redirect("/")

    if request.method == "POST":

        bike_name = request.form["bike_name"]
        model = request.form["model"]
        last_service = request.form["last_service"]
        next_service = request.form["next_service"]

        insurance_expiry = request.form["insurance_expiry"]
        puc_expiry = request.form["puc_expiry"]
        battery_change = request.form["battery_change"]
        tyre_change = request.form["tyre_change"]

        current_km = request.form["current_km"]
        next_service_km = request.form["next_service_km"]
        avg_daily_km = request.form["avg_daily_km"]

        current_km = request.form["current_km"]
        next_service_km = request.form["next_service_km"]

        avg_daily_km = request.form["avg_daily_km"]

        cursor = db.cursor()

        sql = """
              INSERT INTO bikes
              (
             owner_email,
            bike_name,
            model,
            last_service,
            next_service,
            insurance_expiry,
            puc_expiry,
            battery_change,
            tyre_change,
            current_km,
            next_service_km,
            avg_daily_km
            )
           VALUES
           (
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s
            )
           """

        values = (
    session["email"],
    bike_name,
    model,
    last_service,
    next_service,
    insurance_expiry,
    puc_expiry,
    battery_change,
    tyre_change,
    current_km,
    next_service_km,
    avg_daily_km
)
        cursor.execute(sql, values)
        db.commit()

        return redirect("/dashboard")

    return render_template("add_bike.html")
# ---------------- DELETE BIKE ----------------

@app.route("/delete_bike/<int:id>")
def delete_bike(id):

    cursor = db.cursor()

    sql = "DELETE FROM bikes WHERE id=%s"
    cursor.execute(sql, (id,))
    db.commit()

    return redirect("/dashboard")

    # ---------------- ADD SERVICE ----------------

# ---------------- ADD SERVICE ----------------

@app.route("/add_service/<int:bike_id>", methods=["GET", "POST"])
def add_service(bike_id):

    if "email" not in session:
        return redirect("/")

    if request.method == "POST":

        # Get uploaded bill
        bill_image = request.files.get("bill_image")

        # Save bill image
        if bill_image and bill_image.filename != "":

            filename = secure_filename(bill_image.filename)

            # Create upload folder if it doesn't exist
            upload_folder = os.path.join(
                app.root_path,
                "static",
                "uploads"
            )

            os.makedirs(upload_folder, exist_ok=True)

            filepath = os.path.join(upload_folder, filename)

            bill_image.save(filepath)

            # OCR
            result = reader.readtext(filepath, detail=0)

            print("========== OCR RESULT ==========")
            print(result)
            print("================================")

        # Get service form data
        service_date = request.form["service_date"]
        kilometer = request.form["kilometer"]
        service_cost = request.form["service_cost"]
        notes = request.form["notes"]

        cursor = db.cursor()

        sql = """
        INSERT INTO service_records
        (bike_id, service_date, kilometer, service_cost, notes)
        VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            bike_id,
            service_date,
            kilometer,
            service_cost,
            notes
        )

        cursor.execute(sql, values)
        db.commit()

        return redirect("/dashboard")

    return render_template(
        "add_service.html",
        bike_id=bike_id
    )
    # ---------------- SERVICE HISTORY ----------------

@app.route("/service_history/<int:bike_id>")
def service_history(bike_id):

    if "email" not in session:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    sql = """
    SELECT *
    FROM service_records
    WHERE bike_id=%s
    ORDER BY service_date DESC
    """

    cursor.execute(sql, (bike_id,))

    records = cursor.fetchall()

    return render_template(
        "service_history.html",
        records=records
    )

    # ---------------- EXPENSE TRACKER ----------------

# ---------------- EXPENSE TRACKER ----------------

@app.route("/expense/<int:bike_id>")
def expense(bike_id):

    if "email" not in session:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    sql = """
    SELECT
        SUM(service_cost) AS total_expense,
        COUNT(id) AS total_services,
        MAX(service_date) AS last_service
    FROM service_records
    WHERE bike_id=%s
    """

    cursor.execute(sql, (bike_id,))

    result = cursor.fetchone()

    if result["total_expense"] is None:
        result["total_expense"] = 0

    if result["total_services"] is None:
        result["total_services"] = 0

    return render_template(
        "expense.html",
        expense=result
    )

    # ---------------- NEAREST SERVICE CENTER ----------------
@app.route("/nearest_service")
def nearest_service():

    if "email" not in session:
        return redirect("/")

    return render_template("nearest_service.html")
# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/chat", methods=["GET", "POST"])
def chat():

    if "email" not in session:
        return redirect("/")

    response = ""

    if request.method == "POST":

        message = request.form["message"].lower()

        if "puncture" in message:
            response = "🛞 Tyre ka air pressure check karo aur bike safely side mein park karo."

        elif "battery" in message or "start" in message:
            response = "🔋 Battery weak ho sakti hai. Horn/light check karo aur repeated self-start avoid karo."

        elif "engine" in message or "overheat" in message:
            response = "🌡️ Bike ko immediately stop karke cool hone do. Hot engine par water mat daalo."

        elif "brake" in message:
            response = "🛑 Brake problem serious hai. Bike ride mat karo. Service center se help lo."

        else:
            response = "🤖 Please problem thodi detail mein batao. Main temporary troubleshooting suggest karne ki koshish karunga."

    return render_template("chat.html", response=response)

# ---------------- PDF REPORT ----------------

@app.route("/download_report")
def download_report():

    if "email" not in session:
        return redirect("/")

    cursor = db.cursor(dictionary=True)

    # Get user details
    cursor.execute(
        "SELECT * FROM users WHERE email=%s",
        (session["email"],)
    )

    user = cursor.fetchone()

    # Get bikes and service records
    cursor.execute(
        """
        SELECT
            b.bike_name,
            b.model,
            sr.service_date,
            sr.kilometer,
            sr.service_cost,
            sr.notes
        FROM bikes b
        LEFT JOIN service_records sr
            ON b.id = sr.bike_id
        WHERE b.owner_email=%s
        ORDER BY sr.service_date DESC
        """,
        (session["email"],)
    )

    records = cursor.fetchall()

    # Create reports folder
    report_folder = "static/reports"

    if not os.path.exists(report_folder):
        os.makedirs(report_folder)

    filename = "bike_service_report.pdf"
    filepath = os.path.join(report_folder, filename)

    # Create PDF
    pdf = canvas.Canvas(filepath, pagesize=A4)

    width, height = A4

    y = height - 30 * mm

    # Title
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(25 * mm, y, "Bike Service Reminder System")

    y -= 12 * mm

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(25 * mm, y, "Service & Expense Report")

    y -= 12 * mm

    # User information
    pdf.setFont("Helvetica", 10)

    pdf.drawString(
        25 * mm,
        y,
        f"User: {user['full_name']}"
    )

    y -= 6 * mm

    pdf.drawString(
        25 * mm,
        y,
        f"Email: {user['email']}"
    )

    y -= 12 * mm

    # Total expense
    total_expense = 0
    total_services = 0

    for record in records:

        if record["service_cost"] is not None:
            total_expense += float(record["service_cost"])
            total_services += 1

    pdf.setFont("Helvetica-Bold", 11)

    pdf.drawString(
        25 * mm,
        y,
        f"Total Services: {total_services}"
    )

    y -= 6 * mm

    pdf.drawString(
        25 * mm,
        y,
        f"Total Maintenance Expense: Rs. {total_expense:.2f}"
    )

    y -= 12 * mm

    # Service records
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(25 * mm, y, "Service Records")

    y -= 8 * mm

    pdf.setFont("Helvetica", 9)

    for record in records:

        if y < 30 * mm:

            pdf.showPage()
            y = height - 25 * mm

            pdf.setFont("Helvetica", 9)

        bike = record["bike_name"]
        model = record["model"]
        date = record["service_date"] or "-"
        km = record["kilometer"] or "-"
        cost = record["service_cost"] or 0
        notes = record["notes"] or "-"

        pdf.drawString(
            25 * mm,
            y,
            f"Bike: {bike} ({model})"
        )

        y -= 5 * mm

        pdf.drawString(
            30 * mm,
            y,
            f"Date: {date} | KM: {km} | Cost: Rs. {cost}"
        )

        y -= 5 * mm

        pdf.drawString(
            30 * mm,
            y,
            f"Notes: {notes}"
        )

        y -= 8 * mm

    pdf.save()

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename
    )
if __name__ == "__main__":
    app.run(debug=True)
if __name__ == "__main__":
    app.run(debug=True)