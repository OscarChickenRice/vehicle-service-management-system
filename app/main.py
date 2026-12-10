import flet as ft
from dataclasses import asdict, dataclass
from datetime import datetime

from accounts import account_controls
from payment_ui import customer_payment_controls, payment_controls
from maintenance_ui import customer_service_history_controls, maintenance_controls
from records import (
    FORMS,
    call_api,
    record_controls,
    set_api_base_url,
    get_api_base_url,
)
# Inventory is loaded from MySQL through the Flask API after staff sign in.
parts = []


@dataclass
class Appointment:
    appointment_id: int
    customer_name: str
    phone: str
    plate: str
    vehicle_model: str
    service_type: str
    date: str
    time_slot: str
    bay: str
    notes: str = ""
    appointment_status: str = "Pending"
    customer_id: int | None = None



SERVICE_TYPES = ["Oil Change", "Brake Service", "Diagnostics", "General Maintenance"]
TIME_SLOTS = ["09:00–10:30", "10:30–12:00", "13:30–15:00", "15:00–16:30"]
BAYS = ["Bay 1", "Bay 2", "Bay 3"]
STATUSES = ["Pending", "Confirmed", "In Progress", "Completed", "Cancelled"]


def check_stock(quantity, minimum):
    if quantity == 0:
        return "OUT OF STOCK"
    return "LOW STOCK" if quantity < minimum else "IN STOCK"


async def main(page: ft.Page):
    prefs = ft.SharedPreferences()

    saved_api = await prefs.get("vehicle_service.api_url")

    if saved_api:
        set_api_base_url(saved_api)

    page.title = "Vehicle Service Management System"


    if not page.platform.is_mobile():
        page.window.width = 500
        page.window.height = 700

    page.padding = 0
    page.bgcolor = "#101315"
    page.theme_mode = ft.ThemeMode.DARK

    session = None
    appointments = []

    def api(path, method="GET", payload=None):
        return call_api(path, method, payload, token=session["token"] if session else None)

    def refresh_parts():
        global parts
        rows = api("spare-parts")
        parts = [
            {
                "part_id": row["part_id"],
                "name": row["part_name"],
                "quantity": row["quantity"],
                "minimum": row["minimum_stock"],
                "unit_price": float(row.get("unit_price") or 0),
            }
            for row in rows
        ]
        return parts

    def backend_settings_controls():
        api_input = ft.TextField(
            label="Backend API URL",
            hint_text="http://192.168.1.100:5000/api",
            value=get_api_base_url(),
            keyboard_type=ft.KeyboardType.URL,
        )

        notice = ft.Text(color="#D79383")

        async def save_settings(e):
            url = (api_input.value or "").strip().rstrip("/")

            if not url.startswith(("http://", "https://")):
                notice.value = "Enter a valid HTTP or HTTPS URL."
                page.update()
                return

            if not url.endswith("/api"):
                url += "/api"

            set_api_base_url(url)
            await prefs.set("vehicle_service.api_url", url)

            notice.value = "Backend URL saved successfully."
            page.update()

        return [
            heading("Backend Settings"),
            surface(ft.Column([
                ft.Text(
                    "Configure the Flask server running on your PC.",
                    color="#A9B0B4",
                ),
                api_input,
                notice,
                glass_button(
                    "Save Backend URL",
                    ft.Icons.SAVE,
                    save_settings,
                ),
                ft.TextButton(
                    "Back to Sign In",
                    on_click=lambda _: show_view("login"),
                ),
            ], spacing=12)),
        ]

    def login_controls(message=""):
        username = ft.TextField(label="Username", autofocus=True)
        password = ft.TextField(label="Password", password=True, can_reveal_password=True)
        notice = ft.Text(message, color="#D79383")

        def sign_in(_):
            nonlocal session
            try:
                session = api("login", "POST", {
                    "username": (username.value or "").strip(),
                    "password": password.value or "",
                })
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            if session["role"] in {"admin", "superadmin"}:
                try:
                    refresh_parts()
                except RuntimeError as error:
                    notice.value = str(error)
                    session = None
                    page.update()
                    return
            show_view("home")

        password.on_submit = sign_in
        return [ft.Text("Vehicle Service Management System", size=28, weight=ft.FontWeight.BOLD),
                surface(ft.Column([
                    ft.Text("Sign In", size=22, weight=ft.FontWeight.BOLD),
                    username, password, notice, glass_button("Sign In", ft.Icons.LOGIN, sign_in),
                    ft.TextButton("Register as a Customer", on_click=lambda _: render(registration_controls())),
                    ft.TextButton(
                        "Backend Settings",
                        on_click=lambda _: show_view("settings"),
                    ),
                ], spacing=12))]

    def registration_controls():
        fields = {
            "username": ft.TextField(label="Username"),
            "password": ft.TextField(label="Password", password=True, can_reveal_password=True),
            **{name: ft.TextField(label=label) for name, label in FORMS["customers"][2].items()},
        }
        notice = ft.Text(color="#D79383")

        def register(_):
            data = {name: field.value or "" for name, field in fields.items()}
            data["username"] = data["username"].strip()
            try:
                response = api("register", "POST", data)
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            render(login_controls(response["message"]))

        return [ft.Text("Register as a Customer", size=24, weight=ft.FontWeight.BOLD),
                surface(ft.Column([
                    *fields.values(), notice, glass_button("Register", ft.Icons.PERSON_ADD, register),
                    ft.TextButton("Back to Sign In", on_click=lambda _: show_view("login")),
                ], spacing=12))]

    def change_password_controls():
        current = ft.TextField(label="Current Password", password=True, can_reveal_password=True)
        new = ft.TextField(label="New Password", password=True, can_reveal_password=True)
        confirm = ft.TextField(label="Confirm New Password", password=True, can_reveal_password=True)
        notice = ft.Text(color="#D79383")

        def save(_):
            nonlocal session
            if new.value != confirm.value:
                notice.value = "The new passwords do not match."
                page.update()
                return
            try:
                api("change-password", "POST", {
                    "current_password": current.value or "",
                    "new_password": new.value or "",
                })
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            session = None
            render(login_controls("Password changed. Sign in with your new password."))

        return [heading("Change Password"), surface(ft.Column([
            current, new, confirm, notice,
            glass_button("Save Password", ft.Icons.LOCK, save),
        ], spacing=12))]

    def sign_out(_):
        nonlocal session
        try:
            api("logout", "POST")
        except RuntimeError:
            # The local session still ends if the API is temporarily unreachable.
            pass
        session = None
        show_view("login")

    def go_home(e=None):
        show_view("home")

    def show_message(message):
        page.show_dialog(ft.SnackBar(content=ft.Text(message)))

    def add_part(e):
        name = (name_input.value or "").strip()
        try:
            quantity, minimum = int(quantity_input.value), int(minimum_input.value)
            price = (price_input.value or "").strip()
            if not name or quantity < 0 or minimum < 0 or not price:
                raise ValueError
            api("spare-parts", "POST", {
                "part_name": name,
                "quantity": quantity,
                "minimum_stock": minimum,
                "unit_price": price,
            })
            refresh_parts()
        except ValueError:
            show_message("Please enter valid information.")
            return
        except RuntimeError as error:
            show_message(str(error))
            return
        name_input.value = quantity_input.value = minimum_input.value = price_input.value = ""
        show_view("inventory")
        show_message("Spare part added successfully.")

    def update_part(e):
        selected_id = update_selector.value
        part = next((item for item in parts if str(item["part_id"]) == str(selected_id)), None)
        name = (update_part_name_input.value or "").strip()
        try:
            quantity = int(update_quantity_input.value)
            minimum = int(update_minimum_input.value)
            price = (update_price_input.value or "").strip()
            if part is None or not name or quantity < 0 or minimum < 0 or not price:
                raise ValueError
        except ValueError:
            update_message.value = "Enter a part, name, non-negative whole quantities, and a unit price."
            page.update()
            return
        try:
            api(f"spare-parts/{part['part_id']}", "PUT", {
                "part_name": name,
                "quantity": quantity,
                "minimum_stock": minimum,
                "unit_price": price,
            })
            refresh_parts()
        except RuntimeError as error:
            update_message.value = str(error)
            page.update()
            return
        update_message.value = "Spare part updated successfully."
        show_view("inventory")

    def load_selected_part(_=None):
        part = next((item for item in parts if str(item["part_id"]) == str(update_selector.value)), None)
        if part is None:
            update_part_name_input.value = update_quantity_input.value = ""
            update_minimum_input.value = update_price_input.value = ""
        else:
            update_part_name_input.value = part["name"]
            update_quantity_input.value = str(part["quantity"])
            update_minimum_input.value = str(part["minimum"])
            update_price_input.value = f"{part['unit_price']:.2f}"
        update_message.value = ""
        page.update()

    def delete_part(e):
        name = (delete_name_input.value or "").strip()
        part = next((item for item in parts if item["name"].casefold() == name.casefold()), None)
        if part is None:
            delete_message.value = "Spare part not found."
            page.update()
            return
        try:
            api(f"spare-parts/{part['part_id']}", "DELETE")
            refresh_parts()
        except RuntimeError as error:
            delete_message.value = str(error)
            page.update()
            return
        delete_message.value = "Spare part deleted successfully."
        delete_name_input.value = ""
        show_view("inventory")

    name_input = ft.TextField(label="Spare Part Name")
    quantity_input = ft.TextField(label="Quantity")
    minimum_input = ft.TextField(label="Minimum Stock")
    price_input = ft.TextField(label="Unit Price", hint_text="e.g. 25.50")
    update_selector = ft.Dropdown(label="Select Spare Part", on_select=load_selected_part)
    update_part_name_input = ft.TextField(label="Part Name")
    update_quantity_input = ft.TextField(label="New Quantity")
    update_minimum_input = ft.TextField(label="Minimum Stock")
    update_price_input = ft.TextField(label="Unit Price", hint_text="e.g. 25.50")
    update_message = ft.Text()
    delete_name_input = ft.TextField(label="Spare Part Name")
    delete_message = ft.Text()
    active_view = "home"

    def heading(title):
        return ft.Row([ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color="#E8EAED", tooltip="Back to Main Page", on_click=go_home), ft.Text(title, size=24, weight=ft.FontWeight.BOLD, color="#F3F4F6")])

    def surface(content, padding=18):
        return ft.Container(
            content=content,
            padding=padding,
            border_radius=22,
            bgcolor="#252A2D",
            border=ft.Border.all(1, "#465055"),
            shadow=ft.BoxShadow(blur_radius=18, color="#33000000", offset=(0, 6)),
        )

    def glass_button(label, icon, on_click):
        height = 52
        glass_fill = ft.Colors.with_opacity(0.14, ft.Colors.WHITE)
        glass_border = ft.Colors.with_opacity(0.30, ft.Colors.WHITE)
        hovered_fill = ft.Colors.with_opacity(0.24, ft.Colors.WHITE)
        hovered_border = ft.Colors.with_opacity(0.55, ft.Colors.WHITE)

        button = ft.Container(
            content=ft.Row(
                [ft.Icon(icon, color="#F8FAFC", size=20), ft.Text(label, color="#F8FAFC", weight=ft.FontWeight.W_500)],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10,
            ),
            height=height,
            padding=ft.Padding.symmetric(horizontal=20),
            alignment=ft.Alignment.CENTER,
            border_radius=height // 2,
            blur=ft.Blur(sigma_x=18, sigma_y=18),
            bgcolor=glass_fill,
            border=ft.Border.all(1.0, glass_border),
            ink=True,
            animate=180,
            on_click=on_click,
        )

        def on_hover(e):
            is_hovering = e.data == "true"
            button.bgcolor = hovered_fill if is_hovering else glass_fill
            button.border = ft.Border.all(1.0, hovered_border if is_hovering else glass_border)
            button.scale = ft.Scale(1.03 if is_hovering else 1.0)
            button.update()

        button.on_hover = on_hover
        return button

    def bottom_navigation():
        def nav_button(icon, view):
            selected = active_view == view
            return ft.IconButton(
                icon=icon,
                tooltip=view.title(),
                icon_color="#121416" if selected else "#9AA1A5",
                bgcolor="#F2F4F5" if selected else None,
                on_click=lambda e, target=view: show_view(target),
            )

        return ft.Container(
            content=ft.Row([
                nav_button(ft.Icons.HOME, "home"),
                nav_button(ft.Icons.INVENTORY_2_OUTLINED, "inventory"),
                nav_button(ft.Icons.CALENDAR_MONTH, "appointments"),
                nav_button(ft.Icons.PEOPLE_OUTLINE, "customers"),
                nav_button(ft.Icons.DIRECTIONS_CAR_OUTLINED, "vehicles"),
                nav_button(ft.Icons.ATTACH_MONEY, "payments"),
                nav_button(ft.Icons.BUILD_OUTLINED, "maintenance"),
            ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
            padding=6,
            border_radius=28,
            bgcolor="#202427",
            border=ft.Border.all(1, "#384045"),
            width=360,
            alignment=ft.Alignment.CENTER,
        )

    def home_controls():
        buttons = [("Add Spare Part", ft.Icons.ADD, "add"), ("Update Spare Part", ft.Icons.EDIT, "update"), ("Delete Spare Part", ft.Icons.DELETE, "delete"), ("Search Spare Part", ft.Icons.SEARCH, "search"), ("View Inventory", ft.Icons.INVENTORY_2, "inventory")]
        menu_items = [
            glass_button(label, icon, lambda e, view=view: show_view(view))
            for label, icon, view in buttons
        ]
        return [
            ft.Text("Vehicle Service", size=28, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
            ft.Text("Management System", size=18, color="#9AA1A5"),
            ft.Container(height=16),
            surface(ft.Column([
                glass_button("Manage Accounts", ft.Icons.MANAGE_ACCOUNTS, lambda _: show_view("accounts")),
                glass_button("Payment Management", ft.Icons.ATTACH_MONEY, lambda _: show_view("payments")),
                glass_button("Customer Management", ft.Icons.PEOPLE_OUTLINE, lambda _: show_view("customers")),
                glass_button("Vehicle Management", ft.Icons.DIRECTIONS_CAR_OUTLINED, lambda _: show_view("vehicles")),
                glass_button("Maintenance Management", ft.Icons.BUILD_OUTLINED, lambda _: show_view("maintenance")),
            ], spacing=12)),
            surface(ft.Column([ft.Text("Spare Parts Inventory", size=20, weight=ft.FontWeight.BOLD, color="#F3F4F6"), ft.Text("Choose an action to manage your stock.", color="#A9B0B4"), ft.Container(height=8), *menu_items], spacing=12)),
        ]

    def parts_table(items, empty_message):
        def cell(text, *, width=None, expand=False, bold=False, color="#E3E6E8"):
            return ft.Text(text, width=width, expand=expand, size=13,
                           weight=ft.FontWeight.BOLD if bold else None, color=color)

        header = ft.Row([
            cell("Part Name", expand=True, bold=True),
            cell("Qty", width=38, bold=True),
            cell("Min", width=38, bold=True),
            cell("Price", width=58, bold=True),
            cell("Status", width=85, bold=True),
        ])
        rows = []
        for part in items:
            status = check_stock(part["quantity"], part["minimum"])
            color = "#9DB9A8" if status == "IN STOCK" else "#CD8878"
            rows.append(ft.Row([
                cell(part["name"], expand=True),
                cell(str(part["quantity"]), width=38),
                cell(str(part["minimum"]), width=38),
                cell(f"{part['unit_price']:.2f}", width=58),
                cell(status, width=85, color=color),
            ]))
        return ft.Column([
            header, ft.Divider(color="#3C4448"),
            *(rows or [ft.Text(empty_message, color="#A9B0B4")]),
        ], spacing=11)

    def search_part_controls():
        query = ft.TextField(
            label="Spare Part Name", hint_text="Type any part of a name",
            prefix_icon=ft.Icons.SEARCH,
        )
        results = surface(parts_table(parts, "No spare parts available."))

        def filter_parts(_):
            term = (query.value or "").strip().casefold()
            matches = [part for part in parts if term in part["name"].casefold()]
            results.content = parts_table(matches, "No matching spare parts.")
            results.update()

        query.on_change = filter_parts
        return [heading("Search Spare Part"), query, results]

    def inventory_controls():
        alerts = [
            ft.Text(
                f"{part['name']} is {'out of stock' if part['quantity'] == 0 else 'running low'}! "
                f"Only {part['quantity']} units remaining.",
                color="#D79383", size=16,
            )
            for part in parts if check_stock(part["quantity"], part["minimum"]) != "IN STOCK"
        ]
        alert_content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color="#A5AAAC", size=25),
                ft.Text("Low Stock Alerts", size=21, color="#D79383"),
            ], spacing=12),
            *(alerts or [ft.Text("No low stock items.", color="#A9B0B4")]),
        ], spacing=9)
        return [
            heading("Current Inventory"), surface(alert_content),
            surface(parts_table(parts, "No spare parts available.")),
        ]

    def option_list(values):
        return [ft.DropdownOption(key=value, text=value) for value in values]

    def active_conflict(date, time_slot, bay, exclude_id=None):
        return next((item for item in appointments if item.appointment_id != exclude_id and item.appointment_status != "Cancelled" and item.date == date and item.time_slot == time_slot and item.bay == bay), None)

    def conflict_message(date, time_slot, bay, exclude_id=None):
        open_bays = [candidate for candidate in BAYS if not active_conflict(date, time_slot, candidate, exclude_id)]
        open_slots = [candidate for candidate in TIME_SLOTS if not active_conflict(date, candidate, bay, exclude_id)]
        suggestion = f"Open bay: {open_bays[0]}." if open_bays else (f"Open time in {bay}: {open_slots[0]}." if open_slots else "Please choose another time slot or date.")
        return f"Conflict: {bay} is already booked for {time_slot}. {suggestion}"

    def form_fields(item=None, include_status=False):
        item = item or Appointment(0, "", "", "", "", SERVICE_TYPES[0], "", TIME_SLOTS[0], BAYS[0])
        fields = {
            "customer": ft.TextField(label="Customer Name", value=item.customer_name),
            "phone": ft.TextField(label="Phone Number", value=item.phone),
            "plate": ft.TextField(label="Vehicle Plate Number", value=item.plate),
            "model": ft.TextField(label="Vehicle Model", value=item.vehicle_model),
            "service": ft.Dropdown(label="Service Type", value=item.service_type, options=option_list(SERVICE_TYPES)),
            "date": ft.TextField(label="Date (YYYY-MM-DD)", value=item.date),
            "time": ft.Dropdown(label="Time Slot", value=item.time_slot, options=option_list(TIME_SLOTS)),
            "bay": ft.Dropdown(label="Service Bay", value=item.bay, options=option_list(BAYS)),
            "notes": ft.TextField(label="Notes (optional)", value=item.notes, multiline=True, min_lines=2, max_lines=4),
        }
        if include_status:
            fields["appointment_status"] = ft.Dropdown(label="Appointment Status", value=item.appointment_status, options=option_list(STATUSES))
        return fields

    def validate_form(fields):
        required = ["customer", "phone", "plate", "model", "service", "date", "time", "bay"]
        if any(not fields[key].value or not str(fields[key].value).strip() for key in required):
            show_message("Please complete all required appointment details.")
            return False
        try:
            datetime.strptime(fields["date"].value.strip(), "%Y-%m-%d")
        except ValueError:
            show_message("Use YYYY-MM-DD for the appointment date.")
            return False
        return True

    def status_badge(status):
        colors = {"Pending": "#F5D98B", "Confirmed": "#AFC9FF", "In Progress": "#CFA9FF", "Completed": "#9DB9A8", "Cancelled": "#D79383"}
        return ft.Container(content=ft.Text(status, size=12, color=colors.get(status, "#E3E6E8")), padding=ft.Padding.symmetric(horizontal=10, vertical=5), border_radius=20, bgcolor=ft.Colors.with_opacity(0.16, colors.get(status, "#E3E6E8")))

    def appointment_cards(items):
        if not items:
            return [surface(ft.Text("No appointments found.", color="#A9B0B4"))]
        cards = []
        for item in sorted(items, key=lambda record: (record.date, record.time_slot, record.bay)):
            cards.append(surface(ft.Column([
                ft.Row([ft.Column([ft.Text(item.customer_name, size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"), ft.Text(f"{item.plate} · {item.vehicle_model}", color="#A9B0B4")], expand=True), status_badge(item.appointment_status)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Text(f"{item.service_type} · {item.date} · {item.time_slot}", color="#DDE4E8"),
                ft.Text(f"{item.bay}  |  {item.phone}", color="#A9B0B4"),
                ft.Text(f"Notes: {item.notes}" if item.notes else "No additional notes.", size=12, color="#899296"),
            ], spacing=7)))
        return cards

    def appointment_home_controls():
        buttons = [
            ("Book Appointment", ft.Icons.ADD, "book_appointment"),
            ("Update / Reschedule Appointment", ft.Icons.EDIT_CALENDAR, "edit_appointment"),
            ("Cancel / Delete Appointment", ft.Icons.EVENT_BUSY, "cancel_appointment"),
            ("Search Appointments", ft.Icons.SEARCH, "search_appointments"),
            ("View Appointments", ft.Icons.CALENDAR_MONTH, "view_appointments"),
        ]
        return [
            ft.Text("Service Appointments", size=28, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
            ft.Text("Workshop booking schedule", size=18, color="#9AA1A5"),
            ft.Container(height=16),
            surface(ft.Column([ft.Text("Service Appointments", size=20, weight=ft.FontWeight.BOLD, color="#F3F4F6"), ft.Text("Choose an action to manage your bookings.", color="#A9B0B4"), ft.Container(height=8), *[glass_button(label, icon, lambda e, view=view: show_view(view)) for label, icon, view in buttons]], spacing=12)),
        ]

    def book_appointment_controls():
        fields = form_fields()

        def save(e):
            if not validate_form(fields):
                return
            conflict = active_conflict(fields["date"].value.strip(), fields["time"].value, fields["bay"].value)
            if conflict:
                show_message(conflict_message(fields["date"].value.strip(), fields["time"].value, fields["bay"].value))
                return
            item = Appointment(
                0, fields["customer"].value.strip(), fields["phone"].value.strip(),
                fields["plate"].value.strip().upper(), fields["model"].value.strip(),
                fields["service"].value, fields["date"].value.strip(), fields["time"].value,
                fields["bay"].value, (fields["notes"].value or "").strip(),
            )
            if not save_appointment("appointments", "POST", asdict(item)):
                return
            show_view("view_appointments")

        return [heading("Book Appointment"), surface(ft.Column([*fields.values(), glass_button("Save Appointment", ft.Icons.CALENDAR_MONTH, save)], spacing=12))]

    def edit_appointment_controls():
        editable = [item for item in appointments if item.appointment_status not in {"Cancelled", "Completed"}]
        if not editable:
            return [heading("Update / Reschedule"), surface(ft.Text("There are no active appointments to update.", color="#A9B0B4"))]
        selected = editable[0]
        selector = ft.Dropdown(label="Select Appointment", value=str(selected.appointment_id), options=[ft.DropdownOption(key=str(item.appointment_id), text=f"#{item.appointment_id} · {item.customer_name} · {item.date}") for item in editable])
        fields = form_fields(selected, include_status=True)

        def load_selected(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            mapping = {"customer": item.customer_name, "phone": item.phone, "plate": item.plate, "model": item.vehicle_model, "service": item.service_type, "date": item.date, "time": item.time_slot, "bay": item.bay, "notes": item.notes, "appointment_status": item.appointment_status}
            for key, value in mapping.items():
                fields[key].value = value
            page.update()

        selector.on_select = load_selected

        def save(e):
            if not validate_form(fields):
                return
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            if fields["appointment_status"].value != "Cancelled":
                conflict = active_conflict(fields["date"].value.strip(), fields["time"].value, fields["bay"].value, item.appointment_id)
                if conflict:
                    show_message(conflict_message(fields["date"].value.strip(), fields["time"].value, fields["bay"].value, item.appointment_id))
                    return
            updated = Appointment(
                item.appointment_id, fields["customer"].value.strip(), fields["phone"].value.strip(),
                fields["plate"].value.strip().upper(), fields["model"].value.strip(),
                fields["service"].value, fields["date"].value.strip(), fields["time"].value,
                fields["bay"].value, (fields["notes"].value or "").strip(), fields["appointment_status"].value,
            )
            if not save_appointment(f"appointments/{item.appointment_id}", "PUT", asdict(updated)):
                return
            show_view("view_appointments")

        return [heading("Update / Reschedule"), surface(ft.Column([selector, *fields.values(), glass_button("Save Changes", ft.Icons.SAVE, save)], spacing=12))]

    def cancel_appointment_controls():
        if not appointments:
            return [heading("Cancel / Delete"), surface(ft.Text("No appointments available.", color="#A9B0B4"))]
        selector = ft.Dropdown(label="Select Appointment", value=str(appointments[0].appointment_id), options=[ft.DropdownOption(key=str(item.appointment_id), text=f"#{item.appointment_id} · {item.customer_name} · {item.date} · {item.appointment_status}") for item in appointments])

        def cancel(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            if save_appointment(f"appointments/{item.appointment_id}", "PUT", {**asdict(item), "appointment_status": "Cancelled"}):
                show_view("view_appointments")
                show_message("Appointment cancelled. Its bay and time slot are available again.")

        def delete(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            def confirm(confirm_event):
                page.pop_dialog()
                if save_appointment(f"appointments/{item.appointment_id}", "DELETE"):
                    show_view("view_appointments")
                    show_message("Appointment deleted permanently.")
            dialog = ft.AlertDialog(title=ft.Text("Delete appointment?"), content=ft.Text(f"Permanently delete appointment #{item.appointment_id} for {item.customer_name}?"), actions=[ft.TextButton("Keep", on_click=lambda event: page.pop_dialog()), ft.TextButton("Delete", on_click=confirm)])
            page.show_dialog(dialog)

        return [heading("Cancel / Delete"), surface(ft.Column([selector, ft.Text("Cancelling keeps a history record and frees the bay. Deleting permanently removes it.", color="#A9B0B4"), glass_button("Cancel Appointment", ft.Icons.EVENT_BUSY, cancel), glass_button("Delete Permanently", ft.Icons.DELETE_FOREVER, delete)], spacing=12))]

    def filtered_appointments(query="", date="", status="All", bay="All"):
        query = query.lower().strip()
        return [item for item in appointments if (not query or query in item.customer_name.lower() or query in item.phone.lower() or query in item.plate.lower()) and (not date or item.date == date) and (status == "All" or item.appointment_status == status) and (bay == "All" or item.bay == bay)]

    def list_appointments_controls(title, search_mode=False):
        query = ft.TextField(label="Customer name, phone, or plate")
        date = ft.TextField(label="Date (YYYY-MM-DD, optional)")
        status = ft.Dropdown(label="Status", value="All", options=option_list(["All", *STATUSES]))
        bay = ft.Dropdown(label="Service Bay", value="All", options=option_list(["All", *BAYS]))
        results = ft.Column(appointment_cards(appointments), spacing=14)

        def apply_filters(e):
            results.controls = appointment_cards(filtered_appointments(query.value, date.value.strip(), status.value, bay.value))
            page.update()

        filter_controls = [query] if search_mode else []
        filter_controls += [date, status, bay, glass_button("Search" if search_mode else "Apply Filters", ft.Icons.SEARCH, apply_filters), ft.Divider(color="#465055"), results]
        return [heading(title), surface(ft.Column(filter_controls, spacing=12))]

    def customer_vehicle_controls():
        controls = [
            heading("My Vehicles"),
            glass_button("Add Vehicle", ft.Icons.ADD, lambda _: show_view("customer_add_vehicle")),
        ]
        try:
            vehicles = api("vehicles")
        except RuntimeError as error:
            return [*controls, surface(ft.Text(str(error)))]
        if not vehicles:
            return [*controls, surface(ft.Text("You haven’t added any vehicles yet."))]
        for vehicle in vehicles:
            controls.append(surface(ft.Column([
                ft.Text(vehicle["License_Plate"], size=18, weight=ft.FontWeight.BOLD),
                ft.Text(f"{vehicle['Make']} {vehicle['Model']} · {vehicle['Year']}", color="#A9B0B4"),
            ], spacing=7)))
        return controls

    def customer_add_vehicle_controls():
        fields = {
            name: ft.TextField(label=label)
            for name, label in FORMS["vehicles"][2].items()
        }
        notice = ft.Text(color="#D79383")

        def save(_):
            try:
                api("vehicles", "POST", {name: field.value or "" for name, field in fields.items()})
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            show_view("customer_vehicles")
            show_message("Vehicle added.")

        return [heading("Add Vehicle"), surface(ft.Column([
            *fields.values(), notice,
            glass_button("Save Vehicle", ft.Icons.SAVE, save),
            ft.TextButton("Back to My Vehicles", on_click=lambda _: show_view("customer_vehicles")),
        ], spacing=12))]

    def customer_appointment_controls():
        upcoming = [item for item in appointments if item.appointment_status in {"Pending", "Confirmed"}]
        in_progress = [item for item in appointments if item.appointment_status == "In Progress"]

        def customer_card(item):
            controls = [
                ft.Row([
                    ft.Column([
                        ft.Text(f"Appointment #{item.appointment_id}", size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
                        ft.Text(f"{item.plate} · {item.vehicle_model}", color="#A9B0B4"),
                    ], expand=True),
                    status_badge(item.appointment_status),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Text(f"{item.service_type} · {item.date} · {item.time_slot}", color="#DDE4E8"),
                ft.Text(f"{item.bay} · {item.phone}", color="#A9B0B4"),
                ft.Text(f"Notes: {item.notes}" if item.notes else "No additional notes.", size=12, color="#899296"),
            ]
            if item.appointment_status in {"Pending", "Confirmed"}:
                def request_cancel(_):
                    def confirm(_):
                        page.pop_dialog()
                        try:
                            api(f"my-appointments/{item.appointment_id}/cancel", "POST", {})
                        except RuntimeError as error:
                            show_message(str(error))
                            show_view("customer_appointments")
                            return
                        show_view("customer_appointments")
                        show_message("Appointment cancelled. Any payment record remains unchanged.")

                    page.show_dialog(ft.AlertDialog(
                        title=ft.Text("Cancel appointment?"),
                        content=ft.Text(f"Cancel appointment #{item.appointment_id} for {item.service_type}?"),
                        actions=[
                            ft.TextButton("Keep Appointment", on_click=lambda _: page.pop_dialog()),
                            ft.TextButton("Cancel Appointment", on_click=confirm),
                        ],
                    ))

                controls.append(ft.TextButton(
                    "Cancel Appointment", icon=ft.Icons.EVENT_BUSY,
                    on_click=request_cancel,
                ))
            return surface(ft.Column(controls, spacing=7))

        return [
            heading("My Appointments"),
            glass_button("Book Appointment", ft.Icons.ADD, lambda _: show_view("customer_booking")),
            heading("Upcoming Appointments"),
            *(customer_card(item) for item in sorted(upcoming, key=lambda row: (row.date, row.time_slot))),
            *([] if upcoming else [surface(ft.Text("No upcoming appointments.", color="#A9B0B4"))]),
            heading("In Progress"),
            *(customer_card(item) for item in sorted(in_progress, key=lambda row: (row.date, row.time_slot))),
            *([] if in_progress else [surface(ft.Text("No appointments are currently in progress.", color="#A9B0B4"))]),
        ]

    def customer_booking_controls():
        title = heading("Book Appointment")
        try:
            vehicles = api("vehicles")
        except RuntimeError as error:
            return [title, surface(ft.Text(str(error)))]
        if not vehicles:
            return [
                title, surface(ft.Text("Add a vehicle before booking an appointment.")),
                glass_button("Add Vehicle", ft.Icons.ADD, lambda _: show_view("customer_add_vehicle")),
            ]

        vehicles = {str(vehicle["Vehicle_ID"]): vehicle for vehicle in vehicles}
        selector = ft.Dropdown(label="Vehicle", options=[
            ft.DropdownOption(key=key, text=f"{vehicle['License_Plate']} · {vehicle['Make']} {vehicle['Model']}")
            for key, vehicle in vehicles.items()
        ])
        fields = form_fields()
        notice = ft.Text(color="#D79383")

        def save(_):
            vehicle = vehicles.get(selector.value)
            if vehicle is None:
                notice.value = "Select one of your vehicles."
                page.update()
                return
            if not save_appointment("appointments", "POST", {
                "vehicle_id": vehicle["Vehicle_ID"],
                "service_type": fields["service"].value,
                "date": fields["date"].value,
                "time_slot": fields["time"].value,
                "bay": fields["bay"].value,
                "notes": fields["notes"].value or "",
            }):
                return
            show_view("customer_appointments")
            show_message("Appointment booked successfully.")

        return [title, surface(ft.Column([
            selector, *(fields[name] for name in ("service", "date", "time", "bay", "notes")),
            notice, glass_button("Save Appointment", ft.Icons.CALENDAR_MONTH, save),
            ft.TextButton("Back to My Appointments", on_click=lambda _: show_view("customer_appointments")),
        ], spacing=12))]

    def save_appointment(path, method, data=None):
        try:
            api(path, method, data)
        except RuntimeError as error:
            show_message(str(error))
            return False
        return True

    def show_view(view):
        nonlocal active_view, appointments
        if view == "settings":
            active_view = "settings"
            render(backend_settings_controls())
            return

        if session is None:
            active_view = "login"
            render(login_controls())
            return
        
        if view == "change_password":
            active_view = view
            render(change_password_controls())
            return
        if view in {"add", "update", "delete", "search", "inventory"}:
            try:
                refresh_parts()
            except RuntimeError as error:
                render([heading("Spare Parts Inventory"), surface(ft.Text(str(error)))])
                return
            if view == "update":
                update_selector.options = [
                    ft.DropdownOption(key=str(part["part_id"]), text=part["name"])
                    for part in parts
                ]
                update_selector.value = str(parts[0]["part_id"]) if parts else None
                load_selected_part()
        if view in {
            "appointments", "book_appointment", "edit_appointment", "cancel_appointment",
            "search_appointments", "view_appointments", "customer_appointments",
        }:
            try:
                appointments = [Appointment(**item) for item in api("appointments")]
            except RuntimeError as error:
                render([heading("Appointments"), surface(ft.Text(str(error)))])
                return
        if session["role"] == "customer":
            active_view = view
            if view == "customer_profile":
                controls = record_controls(
                    page, "customers", heading, surface, glass_button, render, api,
                    profile_id=session["customer_id"],
                )
            elif view == "customer_vehicles":
                controls = customer_vehicle_controls()
            elif view == "customer_add_vehicle":
                controls = customer_add_vehicle_controls()
            elif view == "customer_appointments":
                controls = customer_appointment_controls()
            elif view == "customer_booking":
                controls = customer_booking_controls()
            elif view == "customer_my_payments":
                customer_payment_controls(
                    page, api, heading, surface, render,
                    on_back=lambda: show_view("home"),
                )
                return

            elif view in {"customer_service_history", "maintenance"}:
                active_view = view
                customer_service_history_controls(
                    page, api, heading, surface, render,
                    on_back=lambda: show_view("home"),
                )
                return
            else:
                controls = [
                    ft.Text("Customer Portal", size=28, weight=ft.FontWeight.BOLD),
                    surface(ft.Column([
                        glass_button("My Account", ft.Icons.PERSON, lambda _: show_view("customer_profile")),
                        glass_button("My Vehicles", ft.Icons.DIRECTIONS_CAR, lambda _: show_view("customer_vehicles")),
                        glass_button("My Appointments", ft.Icons.CALENDAR_MONTH, lambda _: show_view("customer_appointments")),
                        glass_button("My Service History", ft.Icons.BUILD_OUTLINED, lambda _: show_view("customer_service_history")),
                        glass_button("My Payments", ft.Icons.PAYMENTS_OUTLINED, lambda _: show_view("customer_my_payments")),
                    ], spacing=12)),
                ]
            render(controls)
            return
        if view == "payments":
            active_view = view
            payment_controls(page, api, heading, surface, glass_button, render)
            return
        if view == "maintenance":
            active_view = view
            maintenance_controls(page, api, heading, surface, glass_button, render)
            return
        if view == "accounts":
            active_view = view
            render(account_controls(page, heading, surface, glass_button, render, api, session["role"] == "superadmin"))
            return
        if view in {"customers", "vehicles"}:
            active_view = view
            render(record_controls(page, view, heading, surface, glass_button, render, api))
            return
        active_view = "appointments" if view in {"appointments", "book_appointment", "edit_appointment", "cancel_appointment", "search_appointments", "view_appointments"} else ("inventory" if view in {"add", "update", "delete", "search"} else view)
        controls = {
            "home": home_controls(),
            "add": [heading("Add Spare Part"), name_input, quantity_input, minimum_input, price_input, glass_button("Add Spare Part", ft.Icons.ADD, add_part)],
            "update": [heading("Edit Spare Part"), update_selector, update_part_name_input, update_quantity_input, update_minimum_input, update_price_input, glass_button("Save Spare Part", ft.Icons.EDIT, update_part), update_message],
            "delete": [heading("Delete Spare Part"), delete_name_input, glass_button("Delete Spare Part", ft.Icons.DELETE, delete_part), delete_message],
            "search": search_part_controls(),
            "inventory": inventory_controls(),
            "appointments": appointment_home_controls(),
            "book_appointment": book_appointment_controls(),
            "edit_appointment": edit_appointment_controls(),
            "cancel_appointment": cancel_appointment_controls(),
            "search_appointments": list_appointments_controls("Search Appointments", search_mode=True),
            "view_appointments": list_appointments_controls("Appointment Schedule"),
        }
        render(controls[view])

    def render(controls):
        content = list(controls)
        footer = []
        if session:
            if session["role"] in {"admin", "superadmin"}:
                footer.append(ft.Container(
                    content=bottom_navigation(),
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.only(top=8, bottom=10),
                ))
            if active_view == "home":
                content.append(ft.TextButton(
                    "Change Password", icon=ft.Icons.LOCK,
                    on_click=lambda _: show_view("change_password"),
                ))
            if active_view in {"accounts", "customer_profile"}:
                content.append(ft.TextButton("Sign Out", icon=ft.Icons.LOGOUT, on_click=sign_out))

        page.clean()
        page.add(ft.Column([
            ft.Container(
                content=ft.Column(
                    controls=content,
                    scroll=ft.ScrollMode.ALWAYS,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                expand=True,
                padding=ft.Padding.only(left=16, top=16, right=16, bottom=12),
            ),
            *footer,
        ], expand=True, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        page.update()

    show_view("home")


if __name__ == "__main__":
    ft.run(main)
