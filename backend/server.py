from flask import Flask, g, jsonify, request
import mysql.connector

from appointments import register_appointments
from auth import register_auth
from db_config import (
    DatabaseConfigurationError,
    connect_database,
    get_database_settings,
)
from payments import register_payments
from maintenance import register_maintenance
from workshop_email import register_email
from validation import customer_values, vehicle_values, spare_part_values

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

# SQL identifiers come from these fixed definitions. Values are bound separately.
RESOURCES = {
    "customers": (
        "CUSTOMER", "Customer_ID",
        ("Cus_Name", "Phone", "Email", "Street_Address", "Zip_Code"),
        customer_values,
    ),
    "vehicles": (
        "VEHICLE", "Vehicle_ID",
        ("License_Plate", "VIN", "Make", "Model", "Year", "Color", "Customer_ID"),
        vehicle_values,
    ),
    "spare-parts": (
        "spare_parts", "part_id",
        ("part_name", "quantity", "minimum_stock", "unit_price"),
        spare_part_values,
    ),
}


def connect():
    return connect_database()


register_auth(app, connect)
register_email(app, connect)
register_appointments(app, connect)
register_payments(app, connect)
register_maintenance(app, connect)


@app.errorhandler(mysql.connector.Error)
def database_error(error):
    if error.errno == 1062:
        return {"error": "That username, customer account, email, registration plate, or VIN is already in use."}, 409
    if error.errno == 1451:
        return {"error": "This record still has linked records. Remove or reassign them first."}, 409
    if error.errno == 1452:
        return {"error": "The selected customer profile no longer exists."}, 409
    if error.errno == 1045:
        try:
            target = get_database_settings().safe_description()
        except DatabaseConfigurationError:
            target = "database settings are incomplete"
        app.logger.error(
            "MySQL authentication denied (1045); %s. Check the configured credentials "
            "and the MySQL account's matching host permissions.",
            target,
        )
        return {
            "error": "MySQL access denied (1045). Check WORKSHOP_DB_USER, WORKSHOP_DB_PASSWORD, "
                     "and the MySQL account's host permissions. The password is not logged."
        }, 503
    if error.errno == 2003:
        app.logger.error("Cannot reach MySQL server (2003); check host, port, and server status.")
        return {"error": "Cannot reach the MySQL server. Check WORKSHOP_DB_HOST and WORKSHOP_DB_PORT."}, 503
    if error.errno == 1049:
        app.logger.error("Configured MySQL database does not exist (1049).")
        return {"error": "The configured MySQL database does not exist. Check WORKSHOP_DB_NAME."}, 503
    if error.errno == 1146:
        app.logger.error("A required MySQL table is missing (1146); review schema and migrations.")
        return {"error": "A required MySQL table is missing. Review the schema and documented migrations."}, 503
    app.logger.error("MySQL operation failed (error %s)", error.errno)
    return {"error": "Unable to complete the database operation. Check the MySQL setup."}, 503


@app.errorhandler(DatabaseConfigurationError)
def database_configuration_error(error):
    app.logger.error("MySQL configuration problem: %s", error)
    return {"error": str(error)}, 503


@app.route("/api/<resource>", methods=["GET", "POST"])
@app.route("/api/<resource>/<int:record_id>", methods=["GET", "PUT", "DELETE"])
def records(resource, record_id=None):
    if resource not in RESOURCES:
        return {"error": "Unknown record type."}, 404

    customer = g.account["Role"] == "customer"
    if customer and resource == "spare-parts":
        return {"error": "Only workshop staff can manage spare parts."}, 403

    if customer:
        own_profile = (
            resource == "customers"
            and record_id == g.account["Customer_ID"]
            and request.method in {"GET", "PUT"}
        )
        own_vehicles = (
            resource == "vehicles" and record_id is None and request.method in {"GET", "POST"}
        )
        if not (own_profile or own_vehicles):
            return {"error": "You can only access your own profile and register or view your own vehicles."}, 403

    table, key, fields, validate = RESOURCES[resource]
    if request.method in {"POST", "PUT"}:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Provide a JSON object."}, 400
        if customer and resource == "vehicles":
            data["Customer_ID"] = g.account["Customer_ID"]
        try:
            values = validate(data)
        except ValueError as error:
            return {"error": str(error)}, 400

    with connect() as connection, connection.cursor(dictionary=True, buffered=True) as cursor:
        if request.method == "GET" and record_id is None:
            query = (request.args.get("q") or "").strip()
            searchable = {
                "customers": ("Cus_Name", "Phone", "Email", "Street_Address", "Zip_Code"),
                "vehicles": ("License_Plate", "VIN", "Make", "Model", "Year", "Color", "Customer_ID"),
            }.get(resource, ())
            quote = chr(96)
            where = " OR ".join(
                f"CAST({quote + column + quote if column == 'Year' else column} AS CHAR) LIKE %s"
                for column in searchable
            )
            search_params = tuple([f"%{query}%"] * len(searchable)) if query else ()

            if customer:
                sql = "SELECT * FROM VEHICLE WHERE Customer_ID = %s"
                params = [g.account["Customer_ID"]]
                if query:
                    sql += f" AND ({where})"
                    params.extend(search_params)
                cursor.execute(sql + " ORDER BY Vehicle_ID DESC", tuple(params))
            elif query and searchable:
                cursor.execute(
                    f"SELECT * FROM {table} WHERE ({where}) ORDER BY {key} DESC",
                    search_params,
                )
            else:
                cursor.execute(f"SELECT * FROM {table} ORDER BY {key} DESC")
            return jsonify(cursor.fetchall())

        if request.method == "POST":
            names = ", ".join(f"`{field}`" for field in fields)
            placeholders = ", ".join(["%s"] * len(fields))
            cursor.execute(f"INSERT INTO {table} ({names}) VALUES ({placeholders})", values)
            record_id = cursor.lastrowid
        else:
            lock = "" if request.method == "GET" else " FOR UPDATE"
            cursor.execute(f"SELECT * FROM {table} WHERE {key} = %s{lock}", (record_id,))
            record = cursor.fetchone()
            if record is None:
                return {"error": "Record not found."}, 404
            if request.method == "GET":
                return jsonify(record)
            if request.method == "DELETE":
                cursor.execute(f"DELETE FROM {table} WHERE {key} = %s", (record_id,))
                connection.commit()
                return "", 204

            assignments = ", ".join(f"`{field}` = %s" for field in fields)
            cursor.execute(f"UPDATE {table} SET {assignments} WHERE {key} = %s", (*values, record_id))

        cursor.execute(f"SELECT * FROM {table} WHERE {key} = %s", (record_id,))
        record = cursor.fetchone()
        connection.commit()
        return jsonify(record), 201 if request.method == "POST" else 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)



