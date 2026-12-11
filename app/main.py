import flet as ft
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

from accounts import account_controls
from detail_card import detail_sections, vehicle_detail_sections
from date_picker import date_picker_field, format_date_for_api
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
    page.bgcolor = "#000000"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(
        color_scheme=ft.ColorScheme(
            primary="#3B82F6",
            on_primary="#FFFFFF",
            surface="#14161B",
            on_surface="#F9FAFB",
            on_surface_variant="#9CA3AF",
            outline="#2A2E38",
            outline_variant="#23262F",
        ),
        scaffold_bgcolor="#000000",
        divider_color="#23262F",
        dialog_theme=ft.DialogTheme(bgcolor="#14161B"),
        snackbar_theme=ft.SnackBarTheme(
            bgcolor="#14161B",
            content_text_style=ft.TextStyle(color="#F9FAFB"),
        ),
    )

    session = None
    appointments = []
    selected_customer_vehicle_id = None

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
                action_button(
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
        username = ft.TextField(
            hint_text="Username",
            prefix_icon=ft.Icons.PERSON_OUTLINE,
            border=ft.InputBorder.NONE,
            bgcolor=ft.Colors.TRANSPARENT,
            color="#F9FAFB",
            hint_style=ft.TextStyle(color="#6B7280"),
            autofocus=True,
        )
        password = ft.TextField(
            hint_text="Password",
            prefix_icon=ft.Icons.LOCK_OUTLINE,
            password=True,
            can_reveal_password=True,
            border=ft.InputBorder.NONE,
            bgcolor=ft.Colors.TRANSPARENT,
            color="#F9FAFB",
            hint_style=ft.TextStyle(color="#6B7280"),
        )
        notice = ft.Text(message, color="#D79383", size=13, text_align=ft.TextAlign.CENTER)

        def sign_in(_):
            nonlocal session
            entered_username = (username.value or "").strip()
            try:
                session = api("login", "POST", {
                    "username": entered_username,
                    "password": password.value or "",
                })
                session["username"] = entered_username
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
        return [
            ft.Container(
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                content=ft.Column(
                    width=420,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    spacing=10,
                    controls=[
                        ft.Container(
                            content=ft.Image(
                                src="timing_auto_login.jpg",
                                width=230,
                                fit=ft.BoxFit.CONTAIN,
                            ),
                            alignment=ft.Alignment.CENTER,
                            padding=ft.Padding.only(top=2, bottom=0),
                        ),
                        ft.Text(
                            "Continue with your Workshop Account",
                            size=13,
                            color="#9CA3AF",
                            text_align=ft.TextAlign.CENTER,
                        ),
                        dark_input(username),
                        dark_input(password),
                        notice,
                        action_button(
                            "Sign In",
                            None,
                            sign_in,
                            variant="primary",
                            height=48,
                        ),
                        ft.Container(
                            padding=ft.Padding.symmetric(vertical=2),
                            content=ft.Row(
                                [
                                    ft.Container(height=1, bgcolor="#23262F", expand=True),
                                    ft.Text("Or", size=12, color="#6B7280"),
                                    ft.Container(height=1, bgcolor="#23262F", expand=True),
                                ],
                                spacing=12,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        ),
                        ft.TextButton("Forgot login ID or password?", on_click=lambda _: render(recovery_controls())),
                        action_button(
                            "Register as a Customer",
                            ft.Icons.PERSON_ADD_OUTLINED,
                            lambda _: render(registration_controls()),
                            variant="secondary",
                            height=44,
                        ),
                        action_button(
                            "Backend Settings",
                            ft.Icons.SETTINGS_OUTLINED,
                            lambda _: show_view("settings"),
                            variant="secondary",
                            height=44,
                        ),
                        ft.Text(
                            "Vehicle Service Management System",
                            size=11,
                            color="#6B7280",
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                ),
            )
        ]

    def recovery_controls():
        email = ft.TextField(label="Verified email address", keyboard_type=ft.KeyboardType.EMAIL)
        username = ft.TextField(label="Login ID (username)")
        code = ft.TextField(label="Six-digit code", max_length=6, keyboard_type=ft.KeyboardType.NUMBER)
        password = ft.TextField(label="New password", password=True, can_reveal_password=True)
        confirm = ft.TextField(label="Confirm new password", password=True, can_reveal_password=True)
        notice = ft.Text()

        def send(_):
            if send_button.disabled:
                return
            address = (email.value or "").strip()
            if not address:
                notice.value = "Enter the email address you verified for this account."
                page.update()
                return
            send_button.disabled = True
            notice.value = "Requesting your login ID and code…"
            page.update()
            try:
                api("recovery/request", "POST", {"email": address})
                notice.value = ("Request received. Check your inbox and spam folder. "
                                "Recovery requires an address verified in Home → Email Settings. "
                                "If you cannot sign in to verify it, contact the workshop.")
            except RuntimeError as error:
                notice.value = str(error)
            finally:
                send_button.disabled = False
                page.update()

        def reset(_):
            if password.value != confirm.value:
                notice.value = "The new passwords do not match."
                page.update()
                return
            try:
                api("recovery/reset", "POST", {"username": (username.value or "").strip(),
                    "code": (code.value or "").strip(), "new_password": password.value or ""})
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            render(login_controls("Password reset. Sign in with your new password."))

        send_button = action_button("Email My ID and Code", ft.Icons.EMAIL, send)
        return [ft.Text("Recover your account", size=24, weight=ft.FontWeight.BOLD), surface(ft.Column([
            ft.Text("Customers and admins can request their login ID and a password reset code."),
            email, send_button, notice,
            ft.Text("To change your password, enter the ID and code from your email."),
            username, code, password, confirm, action_button("Reset Password", ft.Icons.LOCK, reset),
            ft.TextButton("Back to Sign In", on_click=lambda _: show_view("login")),
        ], spacing=12))]

    def email_controls():
        title = heading("Email Settings")
        try:
            state = api("account-email")
        except RuntimeError as error:
            return [title, surface(ft.Text(str(error)))]
        if not state["enabled"]:
            return [title, surface(ft.Text("Ask the workshop administrator to configure email delivery."))]

        verified = state.get("Verified_Address")
        pending = state.get("Pending_Address")
        address = ft.TextField(label="Email address", value=pending or verified or "",
                               keyboard_type=ft.KeyboardType.EMAIL)
        code = ft.TextField(label="Six-digit code", max_length=6, keyboard_type=ft.KeyboardType.NUMBER)
        notice = ft.Text()

        def send_code(_):
            try:
                api("account-email/request", "POST", {"address": (address.value or "").strip()})
                notice.value = "Check your inbox for the six-digit code. It expires in 10 minutes."
            except RuntimeError as error:
                notice.value = str(error)
            page.update()

        def confirm(_):
            try:
                api("account-email/confirm", "POST", {"code": (code.value or "").strip()})
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            show_view("email")
            show_message("Email address verified.")

        return [title, surface(ft.Column([
            ft.Text(f"Verified email: {verified}" if verified else "Verify your address to receive workshop emails."),
            address, action_button("Send Verification Code", ft.Icons.EMAIL, send_code),
            code, action_button("Verify Email", ft.Icons.CHECK, confirm), notice,
        ], spacing=12))]

    def registration_controls():
        fields = {
            "username": ft.TextField(label="Username"),
            "password": ft.TextField(label="Password", password=True, can_reveal_password=True),
            **{name: ft.TextField(label=label) for name, label in FORMS["customers"][2].items()},
        }
        code = ft.TextField(label="Six-digit registration code", max_length=6, keyboard_type=ft.KeyboardType.NUMBER)
        notice = ft.Text(color="#D79383")

        def send_code(_):
            address = (fields["Email"].value or "").strip()
            if not address:
                notice.value = "Enter your email address first."
                page.update()
                return
            send_button.disabled = True
            notice.value = "Sending your registration code…"
            page.update()
            try:
                api("register/email-code", "POST", {"email": address})
                notice.value = f"Check {address} for your code. It expires in 10 minutes."
            except RuntimeError as error:
                notice.value = str(error)
            finally:
                send_button.disabled = False
                page.update()

        send_button = action_button("Send Email Code", ft.Icons.EMAIL, send_code)

        def register(_):
            data = {name: field.value or "" for name, field in fields.items()}
            data["email_code"] = (code.value or "").strip()
            data["username"] = data["username"].strip()
            try:
                response = api("register", "POST", data)
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            render(login_controls(response["message"]))

        return [heading("Register as a Customer"),
                surface(ft.Column([
                    *fields.values(), send_button, code, notice,
                    action_button("Verify Email and Register", ft.Icons.PERSON_ADD, register),
                    ft.TextButton("Back to Sign In", on_click=lambda _: show_view("login")),
                ], spacing=12))]

    def change_password_controls():
        current = ft.TextField(label="Current Password", password=True, can_reveal_password=True)
        new = ft.TextField(label="New Password", password=True, can_reveal_password=True)
        confirm = ft.TextField(label="Confirm New Password", password=True, can_reveal_password=True)
        notice = ft.Text(color="#D79383")

        def save(_):
            nonlocal session, selected_customer_vehicle_id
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
            selected_customer_vehicle_id = None
            render(login_controls("Password changed. Sign in with your new password."))

        return [heading("Change Password"), surface(ft.Column([
            current, new, confirm, notice,
            action_button("Save Password", ft.Icons.LOCK, save),
        ], spacing=12))]

    def sign_out(_):
        nonlocal session, selected_customer_vehicle_id
        try:
            api("logout", "POST")
        except RuntimeError:
            # The local session still ends if the API is temporarily unreachable.
            pass
        session = None
        selected_customer_vehicle_id = None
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
        return ft.Row([
            ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color="#F3F4F6",
                bgcolor="#16181D",
                tooltip="Back to Main Page",
                on_click=go_home,
            ),
            ft.Text(title, size=22, weight=ft.FontWeight.BOLD, color="#F9FAFB"),
        ], spacing=10)

    def surface(content, padding=18, border_radius=20):
        return ft.Container(
            content=content,
            padding=padding,
            border_radius=border_radius,
            bgcolor="#14161B",
            border=ft.Border.all(1, "#23262F"),
        )

    def dark_input(field):
        return ft.Container(
            content=field,
            bgcolor="#16181D",
            border_radius=14,
            border=ft.Border.all(1, "#262932"),
            padding=ft.Padding.symmetric(horizontal=12, vertical=2),
        )

    def action_button(label, icon=None, on_click=None, variant="primary", height=50):
        if variant == "primary":
            base_gradient = ft.LinearGradient(
                begin=ft.Alignment(-1.0, 0.0),
                end=ft.Alignment(1.0, 0.0),
                colors=["#2563EB", "#3B82F6"],
            )
            hover_gradient = ft.LinearGradient(
                begin=ft.Alignment(-1.0, 0.0),
                end=ft.Alignment(1.0, 0.0),
                colors=["#1D4ED8", "#2563EB"],
            )
            border = None
            text_color = "#FFFFFF"
            base_bg = None
            hover_bg = None
        elif variant == "danger":
            base_gradient = None
            hover_gradient = None
            border = ft.Border.all(1, "#7F1D1D")
            text_color = "#FCA5A5"
            base_bg = "#1F1416"
            hover_bg = "#2A171A"
        else:
            base_gradient = None
            hover_gradient = None
            border = ft.Border.all(1, "#262932")
            text_color = "#F3F4F6"
            base_bg = "#16181D"
            hover_bg = "#1E2129"

        btn = ft.Container(
            content=ft.Row(
                [
                    *([ft.Icon(icon, color=text_color, size=20)] if icon else []),
                    ft.Text(label, color=text_color, size=15, weight=ft.FontWeight.W_600),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
            ),
            height=height,
            padding=ft.Padding.symmetric(horizontal=20),
            alignment=ft.Alignment.CENTER,
            border_radius=14,
            bgcolor=base_bg,
            gradient=base_gradient,
            border=border,
            ink=True,
            on_click=on_click,
        )

        def on_hover(e):
            hovered = e.data == "true"
            if variant == "primary":
                btn.gradient = hover_gradient if hovered else base_gradient
            else:
                btn.bgcolor = hover_bg if hovered else base_bg
            btn.update()

        btn.on_hover = on_hover
        return btn

    def action_row(title, subtitle, icon, accent, on_click):
        return ft.Container(
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=10, vertical=10),
            ink=True,
            on_click=on_click,
            content=ft.Row(
                spacing=14,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=44,
                        height=44,
                        border_radius=12,
                        alignment=ft.Alignment.CENTER,
                        bgcolor=ft.Colors.with_opacity(0.16, accent),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, accent)),
                        content=ft.Icon(icon, size=22, color=accent),
                    ),
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(title, size=15, weight=ft.FontWeight.W_600, color="#F3F4F6"),
                            ft.Text(subtitle, size=12, color="#8E929B"),
                        ],
                    ),
                ],
            ),
        )

    def bottom_navigation():
        if session and session["role"] == "customer":
            nav_alias = {
                "customer_add_vehicle": "customer_vehicles",
                "customer_booking": "customer_appointments",
                "maintenance": "customer_service_history",
            }.get(active_view, active_view)
            tabs = [
                (ft.Icons.HOME, "home", "Home"),
                (ft.Icons.DIRECTIONS_CAR_OUTLINED, "customer_vehicles", "My Vehicles"),
                (ft.Icons.CALENDAR_MONTH, "customer_appointments", "My Appointments"),
                (ft.Icons.BUILD_OUTLINED, "customer_service_history", "My Service History"),
                (ft.Icons.PAYMENTS_OUTLINED, "customer_my_payments", "My Payments"),
                (ft.Icons.PERSON_OUTLINE, "customer_profile", "My Account"),
            ]
            bar_width = 352
        else:
            nav_alias = active_view
            tabs = [
                (ft.Icons.HOME, "home", "Home"),
                (ft.Icons.INVENTORY_2_OUTLINED, "inventory", "Inventory"),
                (ft.Icons.CALENDAR_MONTH, "appointments", "Appointments"),
                (ft.Icons.PEOPLE_OUTLINE, "customers", "Customers"),
                (ft.Icons.DIRECTIONS_CAR_OUTLINED, "vehicles", "Vehicles"),
                (ft.Icons.ATTACH_MONEY, "payments", "Payments"),
                (ft.Icons.BUILD_OUTLINED, "maintenance", "Maintenance"),
                (ft.Icons.MANAGE_ACCOUNTS_OUTLINED, "accounts", "Manage Accounts"),
            ]
            bar_width = 404

        def nav_button(icon, view, tooltip):
            selected = nav_alias == view
            return ft.IconButton(
                icon=icon,
                icon_size=20,
                tooltip=tooltip,
                icon_color="#FFFFFF" if selected else "#8E929B",
                bgcolor="#2563EB" if selected else None,
                on_click=lambda e, target=view: show_view(target),
            )

        return ft.Container(
            content=ft.Row(
                [nav_button(icon, view, tip) for icon, view, tip in tabs],
                alignment=ft.MainAxisAlignment.SPACE_AROUND,
                spacing=0,
            ),
            padding=6,
            border_radius=28,
            bgcolor="#14161B",
            border=ft.Border.all(1, "#23262F"),
            width=bar_width,
            alignment=ft.Alignment.CENTER,
        )

    def time_greeting():
        hour = datetime.now().hour
        if hour < 12:
            return "Good Morning"
        if hour < 17:
            return "Good Afternoon"
        return "Good Evening"

    def dashboard_home_controls(hero_title, hero_subtitle, cta_label, cta_action, body_controls):
        display_name = (session or {}).get("username") or "User"

        return [
            ft.Container(height=6),
            ft.Text(
                f"{time_greeting()}, {display_name}!",
                size=26,
                weight=ft.FontWeight.BOLD,
                color="#BFC6D4",
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(height=10),
            ft.Container(
                alignment=ft.Alignment.CENTER,
                content=ft.Container(
                    width=124,
                    height=124,
                    border_radius=62,
                    alignment=ft.Alignment.CENTER,
                    gradient=ft.RadialGradient(
                        colors=[
                            ft.Colors.with_opacity(0.32, "#2563EB"),
                            ft.Colors.with_opacity(0.10, "#1D4ED8"),
                            ft.Colors.TRANSPARENT,
                        ],
                    ),
                    content=ft.Icon(ft.Icons.DIRECTIONS_CAR_ROUNDED, size=50, color="#5A9BFF"),
                ),
            ),
            ft.Text(
                hero_title,
                size=24,
                weight=ft.FontWeight.BOLD,
                color="#F9FAFB",
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                hero_subtitle,
                size=14,
                color="#9CA3AF",
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(height=6),
            action_button(
                cta_label,
                ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED,
                cta_action,
                variant="primary",
                height=50,
            ),
            ft.Container(height=12),
            *body_controls,
        ]

    def home_controls():
        def safe_api(path):
            try:
                return api(path)
            except RuntimeError:
                return []

        vehicles = safe_api("vehicles")
        customers = safe_api("customers") if vehicles else []
        maintenance_rows = safe_api("maintenance") if vehicles else []
        appointment_rows = safe_api("appointments") if vehicles else []

        owners = {row["Customer_ID"]: row["Cus_Name"] for row in customers}
        latest_maint = {}
        for row in maintenance_rows:
            latest_maint.setdefault(row["Vehicle_ID"], row)
        latest_appt = {}
        for row in sorted(appointment_rows, key=lambda r: (r.get("date") or "", r.get("appointment_id") or 0), reverse=True):
            latest_appt.setdefault(row.get("plate"), row)

        if not vehicles:
            hero_title = "No Vehicles Yet"
            hero_subtitle = "Add your First Vehicle to Get Started."
        else:
            hero_title = f"{len(vehicles)} Vehicle{'s' if len(vehicles) != 1 else ''} Registered"
            hero_subtitle = f"{len(parts)} Spare Parts Tracked · Workshop Ready"

        status_palette = {
            "Completed": "#4ADE80",
            "In Progress": "#F5D98B",
            "Confirmed": "#60A5FA",
            "Pending": "#FB923C",
            "Cancelled": "#F87171",
        }
        status_cards = [
            ft.Text(
                "VEHICLE STATUS",
                size=11,
                weight=ft.FontWeight.W_600,
                color="#8E929B",
                style=ft.TextStyle(letter_spacing=1.2),
            ),
        ]
        if not vehicles:
            status_cards.append(surface(ft.Text("No vehicles registered yet.", color="#9CA3AF")))
        else:
            for vehicle in vehicles:
                maint = latest_maint.get(vehicle["Vehicle_ID"])
                appt = latest_appt.get(vehicle["License_Plate"])
                if maint:
                    service_status = maint["Status"]
                elif appt:
                    service_status = appt["appointment_status"]
                else:
                    service_status = "No Active Service"
                status_color = status_palette.get(service_status, "#9CA3AF")

                sections = [
                    (
                        "Vehicle Status",
                        "#84CC16",
                        [
                            (
                                f"{vehicle['Make']} {vehicle['Model']} ({vehicle['Year']})",
                                vehicle["License_Plate"],
                                "#4ADE80",
                            ),
                            ("Current Status", service_status, status_color),
                        ],
                    ),
                    (
                        "Details & Owner",
                        "#2DD4BF",
                        [
                            ("VIN", vehicle.get("VIN"), "#F3F4F6"),
                            ("Colour", vehicle.get("Color"), "#F59E0B"),
                            ("Mileage", f"{int(maint['Mileage']):,} km" if maint else "--", "#4ADE80"),
                            ("Owner", owners.get(vehicle["Customer_ID"], f"#{vehicle['Customer_ID']}"), "#60A5FA"),
                        ],
                    ),
                ]
                if maint:
                    sections.append((
                        "Latest Service",
                        "#60A5FA",
                        [
                            ("Mechanic", maint.get("Mechanic_Name"), "#F3F4F6"),
                            ("Service Date", maint.get("Service_Date"), "#60A5FA"),
                            ("Total Cost", f"RM {float(maint.get('Total_Cost') or 0):,.2f}", "#4ADE80"),
                        ],
                    ))
                elif appt:
                    sections.append((
                        "Latest Appointment",
                        "#60A5FA",
                        [
                            ("Service", appt.get("service_type"), "#F3F4F6"),
                            ("Schedule", f"{appt.get('date')} · {appt.get('bay')}", "#60A5FA"),
                        ],
                    ))
                status_cards.append(surface(detail_sections(sections), padding=16))

        return dashboard_home_controls(
            hero_title,
            hero_subtitle,
            "Add Vehicle",
            lambda _: show_view("vehicles"),
            status_cards,
        )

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
        results_body = ft.Container(content=parts_table(parts, "No spare parts available."))
        results = surface(results_body)

        def filter_parts(_):
            term = (query.value or "").strip().casefold()
            matches = [part for part in parts if term in part["name"].casefold()]
            results_body.content = parts_table(matches, "No matching spare parts.")
            results_body.update()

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
        actions_card = surface(ft.Column([
            action_row("Add Spare Part", "Register a new part and stock threshold", ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, "#3B82F6", lambda _: show_view("add")),
            action_row("Update Spare Part", "Edit stock quantity, minimum, or unit price", ft.Icons.EDIT_OUTLINED, "#2DD4BF", lambda _: show_view("update")),
            action_row("Search Spare Part", "Filter inventory items by part name", ft.Icons.SEARCH, "#A78BFA", lambda _: show_view("search")),
            action_row("Delete Spare Part", "Remove an unused spare part record", ft.Icons.DELETE_OUTLINE, "#F87171", lambda _: show_view("delete")),
        ], spacing=4), padding=8)
        return [
            heading("Current Inventory"),
            actions_card,
            surface(alert_content),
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

    def form_fields(item=None, include_status=False, prevent_past=False):
        item = item or Appointment(0, "", "", "", "", SERVICE_TYPES[0], "", TIME_SLOTS[0], BAYS[0])
        fields = {
            "customer": ft.TextField(label="Customer Name", value=item.customer_name),
            "phone": ft.TextField(label="Phone Number", value=item.phone),
            "plate": ft.TextField(label="Vehicle Plate Number", value=item.plate),
            "model": ft.TextField(label="Vehicle Model", value=item.vehicle_model),
            "service": ft.Dropdown(label="Service Type", value=item.service_type, options=option_list(SERVICE_TYPES)),
            "date": date_picker_field(
                page, "Service Appointment Date", item.date,
                prevent_past=prevent_past,
            ),
            "time": ft.Dropdown(label="Time Slot", value=item.time_slot, options=option_list(TIME_SLOTS)),
            "bay": ft.Dropdown(label="Service Bay", value=item.bay, options=option_list(BAYS)),
            "notes": ft.TextField(label="Notes (optional)", value=item.notes, multiline=True, min_lines=2, max_lines=4),
        }
        if include_status:
            fields["appointment_status"] = ft.Dropdown(label="Appointment Status", value=item.appointment_status, options=option_list(STATUSES))
        return fields

    def validate_form(fields, *, prevent_past=False):
        required = ["customer", "phone", "plate", "model", "service", "date", "time", "bay"]
        if any(not fields[key].value or not str(fields[key].value).strip() for key in required):
            show_message("Please complete all required appointment details.")
            return False
        try:
            selected_date = date.fromisoformat(format_date_for_api(fields["date"].value))
        except ValueError:
            show_message("Use YYYY-MM-DD for the appointment date.")
            return False
        if prevent_past and selected_date < date.today():
            show_message("Choose today or a future date for a new appointment.")
            return False
        return True

    def status_badge(status):
        colors = {"Pending": "#F5D98B", "Confirmed": "#AFC9FF", "In Progress": "#CFA9FF", "Completed": "#9DB9A8", "Cancelled": "#D79383"}
        color = colors.get(status, "#E3E6E8")
        return ft.Container(
            content=ft.Text(status, size=12, color=color, weight=ft.FontWeight.W_600),
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            border_radius=20,
            bgcolor=ft.Colors.with_opacity(0.16, color),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.32, color)),
        )

    def appointment_detail_sections(item):
        status_colors = {
            "Pending": "#F5D98B",
            "Confirmed": "#60A5FA",
            "In Progress": "#A78BFA",
            "Completed": "#4ADE80",
            "Cancelled": "#F87171",
        }
        status_color = status_colors.get(item.appointment_status, "#F3F4F6")
        return [
            (
                "Appointment Status",
                "#84CC16",
                [
                    (f"Appointment #{item.appointment_id}" if item.appointment_id else item.customer_name, item.appointment_status, status_color),
                    ("Service Type", item.service_type, "#F3F4F6"),
                ],
            ),
            (
                "Vehicle & Schedule",
                "#60A5FA",
                [
                    (item.plate, item.vehicle_model, "#4ADE80"),
                    ("Date & Time", f"{item.date} · {item.time_slot}", "#60A5FA"),
                    ("Service Bay", item.bay, "#2DD4BF"),
                ],
            ),
            (
                "Customer & Notes",
                "#FB923C",
                [
                    (item.customer_name, item.phone, "#F3F4F6"),
                    ("Notes", item.notes or "--", "#9CA3AF"),
                ],
            ),
        ]

    def appointment_cards(items):
        if not items:
            return [surface(ft.Text("No appointments found.", color="#A9B0B4"))]
        cards = []
        for item in sorted(items, key=lambda record: (record.date, record.time_slot, record.bay)):
            cards.append(surface(detail_sections(appointment_detail_sections(item)), padding=16))
        return cards

    def appointment_home_controls():
        actions = [
            ("Book Appointment", "Schedule a customer service bay and time slot", ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, "#3B82F6", lambda _: show_view("book_appointment")),
            ("Update / Reschedule", "Modify appointment details, bay, or status", ft.Icons.EDIT_CALENDAR_OUTLINED, "#2DD4BF", lambda _: show_view("edit_appointment")),
            ("View Appointments", "Browse and filter the full booking schedule", ft.Icons.CALENDAR_MONTH_OUTLINED, "#A78BFA", lambda _: show_view("view_appointments")),
            ("Search Appointments", "Look up bookings by customer, phone, or plate", ft.Icons.SEARCH, "#34D399", lambda _: show_view("search_appointments")),
            ("Cancel / Delete", "Cancel an active booking or delete a record", ft.Icons.EVENT_BUSY_OUTLINED, "#F87171", lambda _: show_view("cancel_appointment")),
        ]
        return [
            heading("Service Appointments"),
            surface(ft.Column([action_row(*item) for item in actions], spacing=4), padding=8),
            ft.Container(height=6),
            ft.Text("Appointments", size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
            *appointment_cards(appointments),
        ]

    def book_appointment_controls():
        fields = form_fields(prevent_past=True)

        def save(e):
            if not validate_form(fields, prevent_past=True):
                return
            appointment_date = format_date_for_api(fields["date"].value)
            conflict = active_conflict(appointment_date, fields["time"].value, fields["bay"].value)
            if conflict:
                show_message(conflict_message(appointment_date, fields["time"].value, fields["bay"].value))
                return
            item = Appointment(
                0, fields["customer"].value.strip(), fields["phone"].value.strip(),
                fields["plate"].value.strip().upper(), fields["model"].value.strip(),
                fields["service"].value, appointment_date, fields["time"].value,
                fields["bay"].value, (fields["notes"].value or "").strip(),
            )
            if not save_appointment("appointments", "POST", asdict(item)):
                return
            show_view("view_appointments")

        return [heading("Book Appointment"), surface(ft.Column([*fields.values(), action_button("Save Appointment", ft.Icons.CALENDAR_MONTH, save)], spacing=12))]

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

        return [heading("Update / Reschedule"), surface(ft.Column([selector, *fields.values(), action_button("Save Changes", ft.Icons.SAVE, save)], spacing=12))]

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

        return [heading("Cancel / Delete"), surface(ft.Column([selector, ft.Text("Cancelling keeps a history record and frees the bay. Deleting permanently removes it.", color="#A9B0B4"), action_button("Cancel Appointment", ft.Icons.EVENT_BUSY, cancel, variant="secondary"), action_button("Delete Permanently", ft.Icons.DELETE_FOREVER, delete, variant="danger")], spacing=12))]

    def filtered_appointments(query="", date="", status="All", bay="All"):
        query = query.lower().strip()
        return [item for item in appointments if (not query or query in item.customer_name.lower() or query in item.phone.lower() or query in item.plate.lower()) and (not date or item.date == date) and (status == "All" or item.appointment_status == status) and (bay == "All" or item.bay == bay)]

    def list_appointments_controls(title, search_mode=False):
        query = ft.TextField(label="Customer name, phone, or plate")
        date = date_picker_field(page, "Date (optional)", optional=True)
        status = ft.Dropdown(label="Status", value="All", options=option_list(["All", *STATUSES]))
        bay = ft.Dropdown(label="Service Bay", value="All", options=option_list(["All", *BAYS]))
        results = ft.Column(appointment_cards(appointments), spacing=14)

        def apply_filters(e):
            results.controls = appointment_cards(filtered_appointments(query.value, date.value.strip(), status.value, bay.value))
            page.update()

        filter_controls = [query] if search_mode else []
        filter_controls += [date, status, bay, action_button("Search" if search_mode else "Apply Filters", ft.Icons.SEARCH, apply_filters), ft.Divider(color="#23262F"), results]
        return [heading(title), surface(ft.Column(filter_controls, spacing=12))]

    def customer_vehicle_controls():
        controls = [
            heading("My Vehicles"),
            action_button("Add Vehicle", ft.Icons.ADD, lambda _: show_view("customer_add_vehicle")),
        ]
        try:
            vehicles = api("vehicles")
        except RuntimeError as error:
            return [*controls, surface(ft.Text(str(error)))]
        if not vehicles:
            return [*controls, surface(ft.Text("You haven’t added any vehicles yet."))]
        for vehicle in vehicles:
            controls.append(surface(detail_sections(vehicle_detail_sections(vehicle)), padding=16))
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
            action_button("Save Vehicle", ft.Icons.SAVE, save),
            ft.TextButton("Back to My Vehicles", on_click=lambda _: show_view("customer_vehicles")),
        ], spacing=12))]

    def customer_appointment_controls():
        upcoming = [item for item in appointments if item.appointment_status in {"Pending", "Confirmed"}]
        in_progress = [item for item in appointments if item.appointment_status == "In Progress"]

        def customer_card(item):
            footer = None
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

                footer = ft.TextButton(
                    "Cancel Appointment", icon=ft.Icons.EVENT_BUSY,
                    on_click=request_cancel,
                )
            return surface(detail_sections(appointment_detail_sections(item), footer=footer), padding=16)

        return [
            heading("My Appointments"),
            action_button("Book Appointment", ft.Icons.ADD, lambda _: show_view("customer_booking")),
            ft.Text("Upcoming Appointments", size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
            *(customer_card(item) for item in sorted(upcoming, key=lambda row: (row.date, row.time_slot))),
            *([] if upcoming else [surface(ft.Text("No upcoming appointments.", color="#A9B0B4"))]),
            ft.Text("In Progress", size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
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
                action_button("Add Vehicle", ft.Icons.ADD, lambda _: show_view("customer_add_vehicle")),
            ]

        vehicles = {str(vehicle["Vehicle_ID"]): vehicle for vehicle in vehicles}
        selector = ft.Dropdown(label="Vehicle", options=[
            ft.DropdownOption(key=key, text=f"{vehicle['License_Plate']} · {vehicle['Make']} {vehicle['Model']}")
            for key, vehicle in vehicles.items()
        ])
        fields = form_fields(prevent_past=True)
        notice = ft.Text(color="#D79383")

        def save(_):
            vehicle = vehicles.get(selector.value)
            if vehicle is None:
                notice.value = "Select one of your vehicles."
                page.update()
                return
            if not validate_form(fields, prevent_past=True):
                return
            if not save_appointment("appointments", "POST", {
                "vehicle_id": vehicle["Vehicle_ID"],
                "service_type": fields["service"].value,
                "date": format_date_for_api(fields["date"].value),
                "time_slot": fields["time"].value,
                "bay": fields["bay"].value,
                "notes": fields["notes"].value or "",
            }):
                return
            show_view("customer_appointments")
            show_message("Appointment booked successfully.")

        return [title, surface(ft.Column([
            selector, *(fields[name] for name in ("service", "date", "time", "bay", "notes")),
            notice, action_button("Save Appointment", ft.Icons.CALENDAR_MONTH, save),
            ft.TextButton("Back to My Appointments", on_click=lambda _: show_view("customer_appointments")),
        ], spacing=12))]

    def save_appointment(path, method, data=None):
        try:
            api(path, method, data)
        except RuntimeError as error:
            show_message(str(error))
            return False
        return True

    def customer_home_controls():
        nonlocal selected_customer_vehicle_id

        def safe_api(path):
            try:
                return api(path)
            except RuntimeError:
                return []

        vehicles = safe_api("vehicles")
        appts = safe_api("appointments")
        history = safe_api("my-service-history")
        payments = safe_api("my-payments")
        display_name = (session or {}).get("username") or "User"

        def quick_action_tile(label, icon, accent, on_click):
            return ft.Column(
                [
                    ft.Container(
                        width=62,
                        height=62,
                        border_radius=16,
                        alignment=ft.Alignment.CENTER,
                        bgcolor=ft.Colors.with_opacity(0.16, accent),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, accent)),
                        ink=True,
                        on_click=on_click,
                        content=ft.Icon(icon, size=26, color=accent),
                    ),
                    ft.Text(
                        label,
                        size=12,
                        color="#E5E7EB",
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                expand=True,
            )

        quick_actions_section = ft.Column(
            [
                ft.Text(
                    "Quick Actions",
                    size=14,
                    weight=ft.FontWeight.W_500,
                    color="#9CA3AF",
                ),
                ft.Row(
                    [
                        quick_action_tile("Add Vehicle", ft.Icons.DIRECTIONS_CAR_OUTLINED, "#F59E0B", lambda _: show_view("customer_add_vehicle")),
                        quick_action_tile("Book Service", ft.Icons.CALENDAR_MONTH_OUTLINED, "#60A5FA", lambda _: show_view("customer_booking")),
                        quick_action_tile("Pay Bills", ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, "#F87171", lambda _: show_view("customer_my_payments")),
                        quick_action_tile("History", ft.Icons.BUILD_OUTLINED, "#2DD4BF", lambda _: show_view("customer_service_history")),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    spacing=8,
                ),
            ],
            spacing=12,
        )

        if not vehicles:
            return dashboard_home_controls(
                "No Vehicles Yet",
                "Add your First Vehicle to Get Started.",
                "Add Vehicle",
                lambda _: show_view("customer_add_vehicle"),
                [quick_actions_section],
            )

        vehicle = next(
            (v for v in vehicles if str(v["Vehicle_ID"]) == str(selected_customer_vehicle_id)),
            vehicles[0],
        )
        selected_customer_vehicle_id = vehicle["Vehicle_ID"]
        plate = vehicle["License_Plate"]

        vehicle_appts = [
            a for a in appts
            if a.get("plate") == plate and a.get("appointment_status") != "Cancelled"
        ]
        vehicle_appts.sort(key=lambda a: (a.get("date") or "", a.get("appointment_id") or 0), reverse=True)
        latest_appt = vehicle_appts[0] if vehicle_appts else None

        vehicle_history = [
            h for h in history
            if h.get("Vehicle_ID") == vehicle["Vehicle_ID"] or h.get("plate") == plate
        ]
        latest_hist = vehicle_history[0] if vehicle_history else None
        latest_maint = next((h for h in vehicle_history if h.get("Mileage") is not None), None)

        pending_payments = [p for p in payments if p.get("Payment_Status") == "Pending"]
        pending_total = sum(float(p.get("Amount") or 0) for p in pending_payments)

        if latest_appt:
            vehicle_status = latest_appt["appointment_status"]
        elif latest_hist:
            vehicle_status = "Completed"
        else:
            vehicle_status = "No Active Job"

        if pending_payments:
            bill_value = f"RM {pending_total:,.2f}"
            bill_label = f"PENDING · {len(pending_payments)} BILL{'S' if len(pending_payments) != 1 else ''}"
        elif latest_hist and latest_hist.get("Total_Cost") is not None:
            bill_value = f"RM {float(latest_hist['Total_Cost']):,.2f}"
            bill_label = "LAST SERVICE COST"
        else:
            bill_value = "RM 0.00"
            bill_label = "NO PENDING BILLS"

        if latest_appt:
            appt_value = latest_appt["date"]
            appt_label = f"APPT · {latest_appt['service_type'].upper()}"
        else:
            appt_value = "None"
            appt_label = "NEXT APPOINTMENT"

        if latest_maint and latest_maint.get("Mileage") is not None:
            odo_value = f"{int(latest_maint['Mileage']):,} km"
            odo_label = "ODOMETER"
        else:
            odo_value = str(vehicle["Year"])
            odo_label = "MODEL YEAR"

        def metric_tile(value, label, bg_color, border_color, label_color, on_click):
            return ft.Container(
                expand=True,
                border_radius=16,
                padding=ft.Padding.symmetric(horizontal=14, vertical=14),
                bgcolor=bg_color,
                border=ft.Border.all(1, border_color),
                ink=True,
                on_click=on_click,
                content=ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    value,
                                    size=18,
                                    weight=ft.FontWeight.BOLD,
                                    color="#F9FAFB",
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(
                                    label,
                                    size=10,
                                    weight=ft.FontWeight.W_700,
                                    color=label_color,
                                    style=ft.TextStyle(letter_spacing=0.8),
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                            ],
                            spacing=4,
                            expand=True,
                        ),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color="#6B7280"),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )

        if len(vehicles) > 1:
            def switch_vehicle(e):
                nonlocal selected_customer_vehicle_id
                selected_customer_vehicle_id = int(selector.value)
                show_view("home")

            selector = ft.Dropdown(
                value=str(vehicle["Vehicle_ID"]),
                options=[
                    ft.DropdownOption(
                        key=str(v["Vehicle_ID"]),
                        text=f"{v['Make']} {v['Model']} · {v['License_Plate']}",
                    )
                    for v in vehicles
                ],
                border=ft.InputBorder.NONE,
                text_style=ft.TextStyle(size=19, weight=ft.FontWeight.BOLD, color="#F9FAFB"),
                on_select=switch_vehicle,
                expand=True,
            )
            vehicle_title_widget = selector
        else:
            vehicle_title_widget = ft.Text(
                f"{vehicle['Make']} {vehicle['Model']}",
                size=22,
                weight=ft.FontWeight.BOLD,
                color="#F9FAFB",
                expand=True,
            )

        header_row = ft.Row(
            [
                ft.Container(
                    width=36,
                    height=36,
                    border_radius=10,
                    alignment=ft.Alignment.CENTER,
                    bgcolor="#14161B",
                    border=ft.Border.all(1, "#23262F"),
                    content=ft.Icon(ft.Icons.DIRECTIONS_CAR_ROUNDED, size=20, color="#F9FAFB"),
                ),
                vehicle_title_widget,
                ft.IconButton(
                    icon=ft.Icons.NOTIFICATIONS_NONE_ROUNDED,
                    icon_color="#F87171",
                    tooltip="My Appointments",
                    on_click=lambda _: show_view("customer_appointments"),
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        details_strip = ft.Text(
            f"{plate} · {vehicle['Year']} · {vehicle.get('Color') or 'No colour'} · VIN {vehicle.get('VIN') or '--'}",
            size=12,
            color="#9CA3AF",
        )

        metrics_grid = ft.Column(
            [
                ft.Row(
                    [
                        metric_tile(vehicle_status, f"STATUS · {plate}", "#0E1912", "#1E3A2A", "#4ADE80", lambda _: show_view("customer_appointments")),
                        metric_tile(bill_value, bill_label, "#1A1410", "#3B2A1A", "#FB923C", lambda _: show_view("customer_my_payments")),
                    ],
                    spacing=10,
                ),
                ft.Row(
                    [
                        metric_tile(appt_value, appt_label, "#1A1215", "#3B1E26", "#F87171", lambda _: show_view("customer_appointments")),
                        metric_tile(odo_value, odo_label, "#0E181B", "#1B343E", "#2DD4BF", lambda _: show_view("customer_service_history")),
                    ],
                    spacing=10,
                ),
            ],
            spacing=10,
        )

        return [
            ft.Text(
                f"{time_greeting()}, {display_name}!",
                size=13,
                color="#9CA3AF",
            ),
            header_row,
            details_strip,
            ft.Container(height=6),
            metrics_grid,
            ft.Container(height=12),
            quick_actions_section,
        ]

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
        
        if view == "email":
            active_view = view
            render(email_controls())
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
                    page, "customers", heading, surface, action_button, render, api,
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
                controls = customer_home_controls()
            render(controls)
            return
        if view == "payments":
            active_view = view
            payment_controls(page, api, heading, surface, action_button, render)
            return
        if view == "maintenance":
            active_view = view
            maintenance_controls(page, api, heading, surface, action_button, render)
            return
        if view == "accounts":
            active_view = view
            render(account_controls(page, heading, surface, action_button, render, api, session["role"] == "superadmin"))
            return
        if view in {"customers", "vehicles"}:
            active_view = view
            render(record_controls(page, view, heading, surface, action_button, render, api))
            return
        active_view = "appointments" if view in {"appointments", "book_appointment", "edit_appointment", "cancel_appointment", "search_appointments", "view_appointments"} else ("inventory" if view in {"add", "update", "delete", "search"} else view)
        controls = {
            "home": home_controls(),
            "add": [heading("Add Spare Part"), surface(ft.Column([name_input, quantity_input, minimum_input, price_input, action_button("Add Spare Part", ft.Icons.ADD, add_part)], spacing=12))],
            "update": [heading("Edit Spare Part"), surface(ft.Column([update_selector, update_part_name_input, update_quantity_input, update_minimum_input, update_price_input, action_button("Save Spare Part", ft.Icons.EDIT, update_part), update_message], spacing=12))],
            "delete": [heading("Delete Spare Part"), surface(ft.Column([delete_name_input, action_button("Delete Spare Part", ft.Icons.DELETE, delete_part, variant="danger"), delete_message], spacing=12))],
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
            if active_view not in {"login", "settings"}:
                footer.append(ft.Container(
                    content=bottom_navigation(),
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.only(top=8, bottom=10),
                ))
            if active_view == "home":
                content.append(ft.TextButton("Email Settings", icon=ft.Icons.EMAIL,
                                             on_click=lambda _: show_view("email")))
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
    ft.run(main, assets_dir=str(Path(__file__).resolve().parent / "assets"))
