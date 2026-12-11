from datetime import date
from urllib.parse import quote_plus

import flet as ft

from date_picker import date_picker_field, format_date_for_api

from detail_card import detail_sections


STATUSES = ["Pending", "In Progress", "Completed"]


def _status_color(status):
    return {
        "Pending": "#F87171",
        "Confirmed": "#60A5FA",
        "In Progress": "#F5D98B",
        "Completed": "#4ADE80",
    }.get(status, "#E3E6E8")


def maintenance_controls(page, api, heading, surface, button, render, *, customer_mode=False, readonly=False, on_back=None):
    customer_mode = customer_mode or readonly
    def notify(text):
        if hasattr(page, "show_dialog"):
            page.show_dialog(ft.SnackBar(content=ft.Text(text)))

    def maintenance_card(record):
        labor = float(record["Labor_Cost"])
        parts_cost = float(record["Parts_Cost"])
        total = float(record["Total_Cost"])
        appointment_value = (
            f"#{record['Appointment_ID']} · {record['Appointment_Service']} ({record['Appointment_Date']})"
            if record.get("Appointment_ID")
            else "Walk-in / Unlinked"
        )
        parts_rows = [
            (
                f"{part['Part_Name']} × {part['Quantity_Used']}",
                f"RM {float(part['Line_Total']):,.2f}",
                "#F3F4F6",
            )
            for part in (record.get("parts") or [])
        ] or [("Parts Used", "No spare parts recorded.", "#9CA3AF")]

        sections = [
            (
                "Service Status",
                "#84CC16",
                [
                    (f"Job #{record['Maintenance_ID']} · {record['License_Plate']}", record["Status"], _status_color(record["Status"])),
                    (f"{record['Make']} {record['Model']} ({record['Vehicle_Year']})", record["Customer_Name"], "#F3F4F6"),
                ],
            ),
            (
                "Mileage & Schedule",
                "#2DD4BF",
                [
                    ("Mileage", f"{int(record['Mileage']):,} km", "#4ADE80"),
                    ("Mechanic", record["Mechanic_Name"], "#F3F4F6"),
                    ("Service Date", record["Service_Date"], "#60A5FA"),
                    ("Next Service", record.get("Next_Service_Date") or "--", "#9CA3AF"),
                    ("Appointment", appointment_value, "#A78BFA"),
                ],
            ),
            (
                "Diagnosis & Parts",
                "#FB923C",
                parts_rows,
                [ft.Text(record["Service_Details"], size=13, color="#D1D5DB")],
            ),
            (
                "Service Cost",
                "#60A5FA",
                [
                    ("Labor Cost", f"RM {labor:,.2f}", "#F3F4F6"),
                    ("Service Charge", f"RM {float(record.get('Service_Charge') or 0):,.2f}", "#F3F4F6"),
                    ("Parts Cost", f"RM {parts_cost:,.2f}", "#F3F4F6"),
                    ("Total Cost", f"RM {total:,.2f}", "#4ADE80"),
                ],
            ),
        ]
        footer = None
        if not customer_mode:
            footer = ft.Row([
                ft.TextButton("Parts & Cost", icon=ft.Icons.BUILD_CIRCLE_OUTLINED,
                              on_click=lambda _, item=record: show_parts(item)),
                ft.TextButton("Edit", icon=ft.Icons.EDIT,
                              on_click=lambda _, item=record: show_form(item)),
                ft.TextButton("Delete", icon=ft.Icons.DELETE,
                              on_click=lambda _, item=record: confirm_delete(item)),
            ])
        return surface(detail_sections(sections, footer=footer))

    def show_list(query="", notice=""):
        title = "My Service History" if customer_mode else "Maintenance Management"
        hint = "Plate, mechanic, details, or status" if customer_mode else "ID, plate, customer, mechanic, details, or status"
        search = ft.TextField(
            label="Search maintenance" if not customer_mode else "Search service history",
            hint_text=hint,
            value=query,
            prefix_icon=ft.Icons.SEARCH,
            expand=True,
        )
        message = ft.Text(notice, color="#D79383")
        results = ft.Column(spacing=12)

        def load_results(_=None):
            try:
                term = (search.value or "").strip()
                path = "maintenance" + (f"?q={quote_plus(term)}" if term else "")
                rows = api(path)
            except RuntimeError as error:
                message.value = str(error)
                results.controls = []
                page.update()
                return
            results.controls = [maintenance_card(item) for item in rows]
            if not rows:
                empty = "No maintenance history found for your vehicles." if customer_mode else "No matching maintenance records found."
                results.controls = [surface(ft.Text(empty, color="#A9B0B4"))]
            page.update()

        search.on_submit = load_results
        load_results()

        controls = [heading(title)]
        if not customer_mode:
            controls.append(button("New Maintenance Job", ft.Icons.ADD, lambda _: show_form()))
        controls.extend([
            ft.Row([search, ft.IconButton(icon=ft.Icons.SEARCH, tooltip="Search", on_click=load_results)]),
            message,
            results,
        ])
        if customer_mode and on_back is not None:
            controls.append(ft.TextButton("Back to Portal", on_click=lambda _: on_back()))
        render(controls)

    def show_form(record=None):
        try:
            vehicles = api("vehicles")
            customers = api("customers")
            appointments = api("appointments")
        except RuntimeError as error:
            show_list(notice=str(error))
            return

        if not vehicles:
            render([
                heading("New Maintenance Job"),
                surface(ft.Column([
                    ft.Text("No vehicles are registered yet.", size=17, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
                    ft.Text(
                        "Register a customer and at least one vehicle in Vehicle Management before creating a maintenance job.",
                        color="#A9B0B4",
                    ),
                    ft.TextButton("Back to Maintenance", on_click=lambda _: show_list()),
                ], spacing=12)),
            ])
            return

        customer_names = {item["Customer_ID"]: item["Cus_Name"] for item in customers}
        vehicle_options = [
            ft.DropdownOption(
                key=str(item["Vehicle_ID"]),
                text=f"{item['License_Plate']} · {item['Make']} {item['Model']} ({customer_names.get(item['Customer_ID'], 'Customer')})",
            )
            for item in vehicles
        ]
        vehicle_by_plate = {item["License_Plate"].casefold(): str(item["Vehicle_ID"]) for item in vehicles}

        appointment_options = [ft.DropdownOption(key="", text="None (Walk-in job)")] + [
            ft.DropdownOption(
                key=str(item["appointment_id"]),
                text=f"#{item['appointment_id']} · {item['date']} · {item['plate']} · {item['service_type']}",
            )
            for item in appointments
        ]
        appointment_map = {str(item["appointment_id"]): item for item in appointments}

        appointment = ft.Dropdown(
            label="Appointment (optional)",
            options=appointment_options,
            value=str(record["Appointment_ID"]) if record and record.get("Appointment_ID") else "",
        )
        vehicle = ft.Dropdown(
            label="Vehicle",
            options=vehicle_options,
            value=str(record["Vehicle_ID"]) if record else vehicle_options[0].key,
        )

        def on_appointment_selected(_=None):
            chosen = appointment_map.get(appointment.value or "")
            if chosen:
                matched_vehicle = vehicle_by_plate.get(str(chosen.get("plate", "")).casefold())
                if matched_vehicle:
                    vehicle.value = matched_vehicle
                    page.update()

        appointment.on_select = on_appointment_selected

        mechanic = ft.TextField(label="Mechanic Name", value=record["Mechanic_Name"] if record else "")
        mileage = ft.TextField(label="Mileage (km)", value=str(record["Mileage"]) if record else "0")
        details = ft.TextField(
            label="Service & Diagnosis Details",
            value=record["Service_Details"] if record else "",
            multiline=True,
            min_lines=2,
            max_lines=4,
        )
        labor_cost = ft.TextField(
            label="Labor Cost (RM)",
            value=f"{float(record['Labor_Cost']):.2f}" if record else "0.00",
        )
        service_charge = ft.TextField(
            label="Service Charge (RM, configurable)",
            value=f"{float(record.get('Service_Charge') or 0):.2f}" if record else "0.00",
        )
        status = ft.Dropdown(
            label="Status",
            value=record["Status"] if record else "Pending",
            options=[ft.DropdownOption(key=item, text=item) for item in STATUSES],
        )
        service_date = date_picker_field(
            page,
            "Service Date",
            record["Service_Date"] if record else date.today().isoformat(),
        )
        next_service_date = date_picker_field(
            page,
            "Next Service Date (optional)",
            record["Next_Service_Date"] if record and record.get("Next_Service_Date") else "",
            optional=True,
        )
        notice = ft.Text(color="#D79383")

        def save(_):
            if not vehicle.value:
                notice.value = "Select a vehicle."
                page.update()
                return
            try:
                normalized_service_date = format_date_for_api(service_date.value)
                normalized_next_service_date = format_date_for_api(
                    next_service_date.value, optional=True,
                )
            except ValueError as error:
                notice.value = str(error)
                page.update()
                return
            payload = {
                "appointment_id": int(appointment.value) if appointment.value else None,
                "vehicle_id": int(vehicle.value),
                "mechanic_name": (mechanic.value or "").strip(),
                "mileage": (mileage.value or "").strip(),
                "service_details": (details.value or "").strip(),
                "labor_cost": (labor_cost.value or "").strip() or "0",
                "service_charge": (service_charge.value or "").strip() or "0",
                "status": status.value,
                "service_date": normalized_service_date,
                "next_service_date": normalized_next_service_date,
            }
            try:
                api(
                    f"maintenance/{record['Maintenance_ID']}" if record else "maintenance",
                    "PUT" if record else "POST",
                    payload,
                )
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            notify("Maintenance record saved.")
            show_list()

        title = f"Edit Maintenance #{record['Maintenance_ID']}" if record else "New Maintenance Job"
        actions = [
            button("Save Maintenance", ft.Icons.SAVE, save),
            *(
                [ft.TextButton("Manage Parts Used", icon=ft.Icons.BUILD_CIRCLE_OUTLINED,
                               on_click=lambda _: show_parts(record))]
                if record else []
            ),
            ft.TextButton("Back to Maintenance", on_click=lambda _: show_list()),
        ]
        render([
            heading(title),
            surface(ft.Column([
                appointment, vehicle, mechanic, mileage, details,
                labor_cost, service_charge, status, service_date, next_service_date,
                notice, *actions,
            ], spacing=12)),
        ])

    def show_parts(record):
        try:
            current = api(f"maintenance/{record['Maintenance_ID']}")
            stock = api("spare-parts")
        except RuntimeError as error:
            show_list(notice=str(error))
            return

        available = [item for item in stock if int(item["quantity"]) > 0]
        part_selector = ft.Dropdown(
            label="Spare Part",
            options=[
                ft.DropdownOption(
                    key=str(item["part_id"]),
                    text=f"{item['part_name']} (Stock: {item['quantity']}, RM {float(item['unit_price']):,.2f})",
                )
                for item in available
            ],
            value=str(available[0]["part_id"]) if available else None,
        )
        quantity_input = ft.TextField(label="Quantity Used", value="1")
        notice = ft.Text(color="#D79383")

        def add_part(_):
            if not part_selector.value:
                notice.value = "No in-stock spare part is available."
                page.update()
                return
            try:
                updated = api(f"maintenance/{current['Maintenance_ID']}/parts", "POST", {
                    "part_id": int(part_selector.value),
                    "quantity_used": (quantity_input.value or "").strip(),
                })
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            notify("Spare part added and stock deducted.")
            show_parts(updated)

        def remove_part(part_entry):
            try:
                updated = api(
                    f"maintenance/{current['Maintenance_ID']}/parts/{part_entry['Maintenance_Part_ID']}",
                    "DELETE",
                )
            except RuntimeError as error:
                notice.value = str(error)
                page.update()
                return
            notify("Spare part removed and stock restored.")
            show_parts(updated)

        used_rows = [
            ft.Row([
                ft.Column([
                    ft.Text(part["Part_Name"], weight=ft.FontWeight.BOLD, color="#E3E6E8"),
                    ft.Text(
                        f"Qty {part['Quantity_Used']} × RM {float(part['Unit_Price']):,.2f} = RM {float(part['Line_Total']):,.2f}",
                        color="#A9B0B4",
                        size=12,
                    ),
                ], expand=True, spacing=2),
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE,
                    tooltip="Remove part",
                    icon_color="#D79383",
                    on_click=lambda _, entry=part: remove_part(entry),
                ),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
            for part in (current.get("parts") or [])
        ]
        if not used_rows:
            used_rows = [ft.Text("No spare parts used on this job yet.", color="#A9B0B4")]

        render([
            heading(f"Parts & Cost · Job #{current['Maintenance_ID']}"),
            surface(ft.Column([
                ft.Text(
                    f"{current['License_Plate']} · {current['Make']} {current['Model']} ({current['Customer_Name']})",
                    weight=ft.FontWeight.BOLD,
                    color="#E3E6E8",
                ),
                ft.Text(
                    f"Labor: RM {float(current['Labor_Cost']):,.2f} · "
                    f"Service charge: RM {float(current.get('Service_Charge') or 0):,.2f} · "
                    f"Parts: RM {float(current['Parts_Cost']):,.2f} · "
                    f"Total: RM {float(current['Total_Cost']):,.2f}",
                    color="#9DB9A8",
                    weight=ft.FontWeight.BOLD,
                ),
            ], spacing=6)),
            surface(ft.Column([
                ft.Text("Add Spare Part Used", size=17, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
                part_selector,
                quantity_input,
                notice,
                button("Add Part", ft.Icons.ADD, add_part),
            ], spacing=10)),
            surface(ft.Column([
                ft.Text("Parts Used", size=17, weight=ft.FontWeight.BOLD, color="#F3F4F6"),
                *used_rows,
            ], spacing=10)),
            ft.TextButton("Back to Maintenance", on_click=lambda _: show_list()),
        ])

    def confirm_delete(record):
        def delete(_):
            page.pop_dialog()
            try:
                api(f"maintenance/{record['Maintenance_ID']}", "DELETE")
            except RuntimeError as error:
                show_list(notice=str(error))
                return
            notify("Maintenance record deleted.")
            show_list()

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Delete maintenance record?"),
            content=ft.Text(
                f"Permanently delete Job #{record['Maintenance_ID']} ({record['License_Plate']}) "
                "and restore any deducted spare parts?"
            ),
            actions=[
                ft.TextButton("Keep", on_click=lambda _: page.pop_dialog()),
                ft.TextButton("Delete", on_click=delete),
            ],
        ))

    show_list()


def customer_service_history_controls(page, api, heading, surface, render, on_back):
    controls = [heading("My Service History")]
    try:
        records = api("my-service-history")
    except RuntimeError as error:
        render([
            *controls, surface(ft.Text(str(error))),
            ft.TextButton("Back to Customer Portal", on_click=lambda _: on_back()),
        ])
        return

    if not records:
        controls.append(surface(ft.Text("Completed services will appear here.", color="#A9B0B4")))

    for record in records:
        status = record.get("appointment_status") or "Walk-in / Unlinked"
        schedule_rows = []
        if record.get("appointment_id") is not None:
            schedule_rows.append((
                "Appointment",
                f"#{record['appointment_id']} · {record.get('service_type') or 'Service'}",
                "#F3F4F6",
            ))
            schedule_rows.append((
                "Booked Slot",
                f"{record.get('Appointment_Date') or 'date not recorded'} · {record.get('time_slot') or ''} · {record.get('bay') or ''}".strip(" ·"),
                "#9CA3AF",
            ))
        else:
            schedule_rows.append(("Appointment", "Walk-in / unlinked maintenance", "#9CA3AF"))

        if record.get("Maintenance_ID") is not None:
            schedule_rows.append((
                "Job & Mechanic",
                f"Job #{record['Maintenance_ID']} · {record.get('Mechanic_Name') or 'Mechanic not recorded'}",
                "#F3F4F6",
            ))
            schedule_rows.append(("Mileage", f"{int(record.get('Mileage') or 0):,} km", "#4ADE80"))

        sections = [
            (
                "Service Status",
                "#84CC16",
                [
                    (f"{record.get('plate') or 'Vehicle'} · {record.get('vehicle_model') or ''}".strip(" ·"), status, _status_color(status)),
                    ("Service Date", record.get("Service_Date") or "not recorded", "#60A5FA"),
                ],
            ),
            ("Appointment & Mileage", "#2DD4BF", schedule_rows),
        ]

        if record.get("Maintenance_ID") is not None:
            parts = record.get("parts") or []
            parts_rows = [
                (
                    f"{part['Part_Name']} × {int(part['Quantity_Used'])}",
                    f"RM {float(part['Line_Total']):,.2f}",
                    "#F3F4F6",
                )
                for part in parts
            ] or [("Parts Used", "No spare parts recorded.", "#9CA3AF")]
            sections.append((
                "Diagnosis & Parts",
                "#FB923C",
                parts_rows,
                [ft.Text(record.get("Service_Details") or "No service details recorded.", size=13, color="#D1D5DB")],
            ))
            sections.append((
                "Service Cost",
                "#60A5FA",
                [
                    ("Parts Cost", f"RM {float(record.get('Parts_Cost') or 0):,.2f}", "#F3F4F6"),
                    ("Labour Cost", f"RM {float(record.get('Labor_Cost') or 0):,.2f}", "#F3F4F6"),
                    ("Service Charge", f"RM {float(record.get('Service_Charge') or 0):,.2f}", "#F3F4F6"),
                    ("Total Cost", f"RM {float(record.get('Total_Cost') or 0):,.2f}", "#4ADE80"),
                ],
            ))
        else:
            sections.append((
                "Maintenance Details",
                "#FB923C",
                [("Details", "Maintenance details have not been recorded yet.", "#9CA3AF")],
            ))

        controls.append(surface(detail_sections(sections)))

    controls.append(ft.TextButton("Back to Customer Portal", on_click=lambda _: on_back()))
    render(controls)
