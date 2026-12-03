import flet as ft
from dataclasses import dataclass
from datetime import datetime

parts = [
    {"name": "Engine Oil", "quantity": 20, "minimum": 5},
    {"name": "Oil Filter", "quantity": 15, "minimum": 5},
    {"name": "Brake Pad", "quantity": 2, "minimum": 5},
]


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
    status: str = "Scheduled"


appointments = [
    Appointment(1, "Alicia Tan", "012-345 6789", "VAB 1234", "Honda City", "Oil Change", "2026-12-05", "09:00–10:30", "Bay 1", "Please check tyre pressure."),
    Appointment(2, "Daniel Lim", "017-992 4431", "BKM 8890", "Perodua Myvi", "Brake Service", "2026-12-05", "10:30–12:00", "Bay 2", status="Checked-In"),
]

SERVICE_TYPES = ["Oil Change", "Brake Service", "Diagnostics", "General Maintenance"]
TIME_SLOTS = ["09:00–10:30", "10:30–12:00", "13:30–15:00", "15:00–16:30"]
BAYS = ["Bay 1", "Bay 2", "Bay 3"]
STATUSES = ["Scheduled", "Checked-In", "In Progress", "Completed", "Cancelled"]


def check_stock(quantity, minimum):
    return "LOW STOCK" if quantity < minimum else "IN STOCK"


def main(page: ft.Page):
    page.title = "Vehicle Service Management System"
    page.window.width = 500
    page.window.height = 700
    page.scroll = ft.ScrollMode.AUTO
    page.padding = 18
    page.bgcolor = "#101315"
    page.theme_mode = ft.ThemeMode.DARK

    def go_home(e=None):
        show_view("home")

    def show_message(message):
        page.snack_bar = ft.SnackBar(content=ft.Text(message))
        page.snack_bar.open = True
        page.update()

    def add_part(e):
        name = name_input.value.strip()
        try:
            quantity, minimum = int(quantity_input.value), int(minimum_input.value)
            if not name or quantity < 0 or minimum < 0:
                raise ValueError
        except ValueError:
            show_message("Please enter valid information.")
            return
        parts.append({"name": name, "quantity": quantity, "minimum": minimum})
        name_input.value = quantity_input.value = minimum_input.value = ""
        show_message("Spare part added successfully.")

    def update_part(e):
        name = update_name_input.value.strip()
        try:
            quantity = int(update_quantity_input.value)
            if not name or quantity < 0:
                raise ValueError
        except ValueError:
            update_message.value = "Please enter a valid part name and quantity."
            page.update()
            return
        for part in parts:
            if part["name"].lower() == name.lower():
                part["quantity"] = quantity
                update_message.value = "Spare part updated successfully."
                update_name_input.value = update_quantity_input.value = ""
                page.update()
                return
        update_message.value = "Spare part not found."
        page.update()

    def delete_part(e):
        name = delete_name_input.value.strip()
        for part in parts:
            if part["name"].lower() == name.lower():
                parts.remove(part)
                delete_message.value = "Spare part deleted successfully."
                delete_name_input.value = ""
                page.update()
                return
        delete_message.value = "Spare part not found."
        page.update()

    def search_part(e):
        name = search_input.value.strip()
        for part in parts:
            if part["name"].lower() == name.lower():
                search_message.value = f"Found: {part['name']} | Quantity: {part['quantity']} | Minimum stock: {part['minimum']}"
                page.update()
                return
        search_message.value = "Spare part not found."
        page.update()

    name_input = ft.TextField(label="Spare Part Name")
    quantity_input = ft.TextField(label="Quantity")
    minimum_input = ft.TextField(label="Minimum Stock")
    update_name_input = ft.TextField(label="Spare Part Name")
    update_quantity_input = ft.TextField(label="New Quantity")
    update_message = ft.Text()
    delete_name_input = ft.TextField(label="Spare Part Name")
    delete_message = ft.Text()
    search_input = ft.TextField(label="Spare Part Name")
    search_message = ft.Text()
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
                icon_color="#121416" if selected else "#9AA1A5",
                bgcolor="#F2F4F5" if selected else None,
                on_click=lambda e, target=view: show_view(target),
            )

        return ft.Container(
            content=ft.Row([
                nav_button(ft.Icons.HOME, "home"),
                nav_button(ft.Icons.INVENTORY_2_OUTLINED, "inventory"),
                nav_button(ft.Icons.CALENDAR_MONTH, "appointments"),
                nav_button(ft.Icons.SEARCH, "search"),
            ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
            margin=ft.Margin.only(top=42, bottom=6),
            padding=6,
            border_radius=28,
            bgcolor="#202427",
            border=ft.Border.all(1, "#384045"),
            width=320,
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
            surface(ft.Column([ft.Text("Spare Parts Inventory", size=20, weight=ft.FontWeight.BOLD, color="#F3F4F6"), ft.Text("Choose an action to manage your stock.", color="#A9B0B4"), ft.Container(height=8), *menu_items], spacing=12)),
        ]

    def inventory_controls():
        rows, alerts = [], []
        for part in parts:
            status = check_stock(part["quantity"], part["minimum"])
            status_color = "#CD8878" if status == "LOW STOCK" else "#9DB9A8"
            status_icon = ft.Icons.CIRCLE
            rows.append(ft.Row([ft.Text(part["name"], width=145, color="#E3E6E8"), ft.Text(str(part["quantity"]), width=48, color="#E3E6E8"), ft.Row([ft.Icon(status_icon, size=8, color=status_color), ft.Text(status, color=status_color, size=13)], spacing=6)]))
            if status == "LOW STOCK":
                alerts.append(ft.Text(f"{part['name']} is running low! Only {part['quantity']} units remaining.", color="#D79383", size=16))
        alert_content = ft.Column([ft.Row([ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color="#A5AAAC", size=25), ft.Text("Low Stock Alerts", size=21, color="#D79383")], spacing=12), *(alerts or [ft.Text("No low stock items.", color="#A9B0B4")])], spacing=9)
        table_header = ft.Row([ft.Text("Part Name", width=145, weight=ft.FontWeight.BOLD, color="#E3E6E8"), ft.Text("Qty", width=48, weight=ft.FontWeight.BOLD, color="#E3E6E8"), ft.Text("Status", weight=ft.FontWeight.BOLD, color="#E3E6E8")])
        return [surface(alert_content), ft.Container(height=16), surface(ft.Column([ft.Text("Current Inventory", size=21, color="#F3F4F6"), ft.Container(height=6), table_header, ft.Divider(color="#3C4448"), *rows], spacing=11))]

    def option_list(values):
        return [ft.DropdownOption(key=value, text=value) for value in values]

    def active_conflict(date, time_slot, bay, exclude_id=None):
        return next((item for item in appointments if item.appointment_id != exclude_id and item.status != "Cancelled" and item.date == date and item.time_slot == time_slot and item.bay == bay), None)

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
            fields["status"] = ft.Dropdown(label="Status", value=item.status, options=option_list(STATUSES))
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
        colors = {"Scheduled": "#AFC9FF", "Checked-In": "#F5D98B", "In Progress": "#CFA9FF", "Completed": "#9DB9A8", "Cancelled": "#D79383"}
        return ft.Container(content=ft.Text(status, size=12, color=colors.get(status, "#E3E6E8")), padding=ft.Padding.symmetric(horizontal=10, vertical=5), border_radius=20, bgcolor=ft.Colors.with_opacity(0.16, colors.get(status, "#E3E6E8")))

    def appointment_cards(items):
        if not items:
            return [surface(ft.Text("No appointments found.", color="#A9B0B4"))]
        cards = []
        for item in sorted(items, key=lambda record: (record.date, record.time_slot, record.bay)):
            cards.append(surface(ft.Column([
                ft.Row([ft.Column([ft.Text(item.customer_name, size=18, weight=ft.FontWeight.BOLD, color="#F3F4F6"), ft.Text(f"{item.plate} · {item.vehicle_model}", color="#A9B0B4")], expand=True), status_badge(item.status)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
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
            new_id = max((item.appointment_id for item in appointments), default=0) + 1
            appointments.append(Appointment(new_id, fields["customer"].value.strip(), fields["phone"].value.strip(), fields["plate"].value.strip().upper(), fields["model"].value.strip(), fields["service"].value, fields["date"].value.strip(), fields["time"].value, fields["bay"].value, fields["notes"].value.strip()))
            show_message("Appointment booked successfully.")
            show_view("view_appointments")

        return [heading("Book Appointment"), surface(ft.Column([*fields.values(), glass_button("Save Appointment", ft.Icons.CALENDAR_MONTH, save)], spacing=12))]

    def edit_appointment_controls():
        editable = [item for item in appointments if item.status != "Cancelled"]
        if not editable:
            return [heading("Update / Reschedule"), surface(ft.Text("There are no active appointments to update.", color="#A9B0B4"))]
        selected = editable[0]
        selector = ft.Dropdown(label="Select Appointment", value=str(selected.appointment_id), options=[ft.DropdownOption(key=str(item.appointment_id), text=f"#{item.appointment_id} · {item.customer_name} · {item.date}") for item in editable])
        fields = form_fields(selected, include_status=True)

        def load_selected(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            mapping = {"customer": item.customer_name, "phone": item.phone, "plate": item.plate, "model": item.vehicle_model, "service": item.service_type, "date": item.date, "time": item.time_slot, "bay": item.bay, "notes": item.notes, "status": item.status}
            for key, value in mapping.items():
                fields[key].value = value
            page.update()

        selector.on_select = load_selected

        def save(e):
            if not validate_form(fields):
                return
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            if fields["status"].value != "Cancelled":
                conflict = active_conflict(fields["date"].value.strip(), fields["time"].value, fields["bay"].value, item.appointment_id)
                if conflict:
                    show_message(conflict_message(fields["date"].value.strip(), fields["time"].value, fields["bay"].value, item.appointment_id))
                    return
            item.customer_name, item.phone, item.plate, item.vehicle_model = fields["customer"].value.strip(), fields["phone"].value.strip(), fields["plate"].value.strip().upper(), fields["model"].value.strip()
            item.service_type, item.date, item.time_slot, item.bay, item.notes, item.status = fields["service"].value, fields["date"].value.strip(), fields["time"].value, fields["bay"].value, fields["notes"].value.strip(), fields["status"].value
            show_message("Appointment updated successfully.")
            show_view("view_appointments")

        return [heading("Update / Reschedule"), surface(ft.Column([selector, *fields.values(), glass_button("Save Changes", ft.Icons.SAVE, save)], spacing=12))]

    def cancel_appointment_controls():
        if not appointments:
            return [heading("Cancel / Delete"), surface(ft.Text("No appointments available.", color="#A9B0B4"))]
        selector = ft.Dropdown(label="Select Appointment", value=str(appointments[0].appointment_id), options=[ft.DropdownOption(key=str(item.appointment_id), text=f"#{item.appointment_id} · {item.customer_name} · {item.date} · {item.status}") for item in appointments])

        def cancel(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            item.status = "Cancelled"
            show_message("Appointment cancelled. Its bay and time slot are available again.")
            show_view("view_appointments")

        def delete(e):
            item = next(record for record in appointments if record.appointment_id == int(selector.value))
            def confirm(confirm_event):
                appointments.remove(item)
                page.pop_dialog()
                show_message("Appointment deleted permanently.")
                show_view("view_appointments")
            dialog = ft.AlertDialog(title=ft.Text("Delete appointment?"), content=ft.Text(f"Permanently delete appointment #{item.appointment_id} for {item.customer_name}?"), actions=[ft.TextButton("Keep", on_click=lambda event: page.pop_dialog()), ft.TextButton("Delete", on_click=confirm)])
            page.show_dialog(dialog)

        return [heading("Cancel / Delete"), surface(ft.Column([selector, ft.Text("Cancelling keeps a history record and frees the bay. Deleting permanently removes it.", color="#A9B0B4"), glass_button("Cancel Appointment", ft.Icons.EVENT_BUSY, cancel), glass_button("Delete Permanently", ft.Icons.DELETE_FOREVER, delete)], spacing=12))]

    def filtered_appointments(query="", date="", status="All", bay="All"):
        query = query.lower().strip()
        return [item for item in appointments if (not query or query in item.customer_name.lower() or query in item.phone.lower() or query in item.plate.lower()) and (not date or item.date == date) and (status == "All" or item.status == status) and (bay == "All" or item.bay == bay)]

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

    def show_view(view):
        nonlocal active_view
        active_view = "appointments" if view in {"appointments", "book_appointment", "edit_appointment", "cancel_appointment", "search_appointments", "view_appointments"} else (view if view in {"inventory", "search"} else "home")
        controls = {
            "home": home_controls(),
            "add": [heading("Add Spare Part"), name_input, quantity_input, minimum_input, glass_button("Add Spare Part", ft.Icons.ADD, add_part)],
            "update": [heading("Update Spare Part"), update_name_input, update_quantity_input, glass_button("Update Quantity", ft.Icons.EDIT, update_part), update_message],
            "delete": [heading("Delete Spare Part"), delete_name_input, glass_button("Delete Spare Part", ft.Icons.DELETE, delete_part), delete_message],
            "search": [heading("Search Spare Part"), search_input, glass_button("Search", ft.Icons.SEARCH, search_part), search_message],
            "inventory": inventory_controls(),
            "appointments": appointment_home_controls(),
            "book_appointment": book_appointment_controls(),
            "edit_appointment": edit_appointment_controls(),
            "cancel_appointment": cancel_appointment_controls(),
            "search_appointments": list_appointments_controls("Search Appointments", search_mode=True),
            "view_appointments": list_appointments_controls("Appointment Schedule"),
        }
        page.clean()
        page.add(ft.Stack([
            ft.Container(
                expand=True,
                gradient=ft.LinearGradient(
                    begin=ft.Alignment.TOP_LEFT,
                    end=ft.Alignment.BOTTOM_RIGHT,
                    colors=["#152A48", "#4B295E", "#173D3B", "#111827"],
                ),
            ),
            ft.Container(
                content=ft.Column(
                    controls=[*controls.get(view, home_controls()), ft.Container(content=bottom_navigation(), alignment=ft.Alignment.CENTER, expand=True)],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    expand=True,
                ),
                expand=True,
            ),
        ], expand=True))
        page.update()

    show_view("home")


ft.run(main)
