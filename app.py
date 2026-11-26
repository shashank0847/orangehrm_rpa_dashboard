
import os
import csv
import logging

from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    send_file,
)



BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")




from automation import run_employee_automation



EXPORT_DIR = BASE_DIR / "exports"
LOG_DIR = BASE_DIR / "logs"

EXPORT_DIR.mkdir(
    parents=True,
    exist_ok=True
)

LOG_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# ==================================================
# LOGGING CONFIGURATION
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_DIR / "automation.log",
            encoding="utf-8"
        ),
        logging.StreamHandler()
    ],
    force=True
)

logger = logging.getLogger(__name__)




app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

app.config["SECRET_KEY"] = os.getenv(
    "FLASK_SECRET_KEY",
    "change-this-development-secret"
)




@app.get("/")
def index():

    return render_template(
        "index.html"
    )



@app.post("/run-automation")
def run_automation():

    # Accept JSON or form data
    data = request.get_json(silent=True)

    if data is None:
        data = request.form

    
    username = (
        data.get("username") or ""
    ).strip()

    password = (
        data.get("password") or ""
    )

    first_name = (
        data.get("first_name") or ""
    ).strip()

    last_name = (
        data.get("last_name") or ""
    ).strip()

    employee_id = (
        data.get("employee_id") or ""
    ).strip()

    

    missing = []

    if not username:
        missing.append("Username")

    if not password:
        missing.append("Password")

    if not first_name:
        missing.append("First name")

    if not last_name:
        missing.append("Last name")

    if not employee_id:
        missing.append("Employee ID")

    if missing:

        return jsonify(
            success=False,
            message=(
                "Please provide: "
                + ", ".join(missing)
            )
        ), 400

 
    if len(employee_id) > 30:

        return jsonify(
            success=False,
            message="Employee ID must not exceed 30 characters."
        ), 400

    logger.info(
        "Automation requested for Employee ID=%s",
        employee_id
    )

    

    try:

        result = run_employee_automation(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
            employee_id=employee_id
        )

        

        rows = result.get(
            "employees",
            []
        )

        if rows:

            csv_filename = (
                f"employees_{datetime.now():%Y%m%d_%H%M%S}.csv"
            )

            csv_path = EXPORT_DIR / csv_filename

            # Include all keys from all records
            fieldnames = list(
                dict.fromkeys(
                    key
                    for row in rows
                    for key in row.keys()
                )
            )

            with csv_path.open(
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as file:

                writer = csv.DictWriter(
                    file,
                    fieldnames=fieldnames,
                    extrasaction="ignore"
                )

                writer.writeheader()
                writer.writerows(rows)

            result["csv_url"] = (
                "/download/" + csv_filename
            )

            logger.info(
                "CSV exported successfully: %s",
                csv_filename
            )

        else:

            result["csv_url"] = None

            logger.warning(
                "No employee records available for CSV export"
            )

        

        result["inserted"] = {
            "first_name": first_name,
            "last_name": last_name,
            "employee_id": employee_id
        }

        result["success"] = True

        logger.info(
            "Automation completed successfully for Employee ID=%s",
            employee_id
        )

        return jsonify(result), 200

   
    except Exception as exc:

        logger.exception(
            "Automation failed for Employee ID=%s",
            employee_id
        )

        return jsonify(
            success=False,
            message=str(exc)
        ), 500



@app.get("/download/<filename>")
def download(filename):

    # Prevent directory traversal
    if Path(filename).name != filename:

        return jsonify(
            success=False,
            message="Invalid file name"
        ), 400

    safe_path = (
        EXPORT_DIR / filename
    ).resolve()

    if (
        safe_path.parent != EXPORT_DIR.resolve()
        or not safe_path.is_file()
        or safe_path.suffix.lower() != ".csv"
    ):

        return jsonify(
            success=False,
            message="File not found"
        ), 404

    return send_file(
        safe_path,
        as_attachment=True,
        download_name=safe_path.name,
        mimetype="text/csv"
    )



@app.get("/health")
def health():

    return jsonify(
        success=True,
        message="RPA Dashboard is running"
    ), 200




if __name__ == "__main__":

    logger.info(
        "Starting OrangeHRM RPA Dashboard"
    )

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    )
